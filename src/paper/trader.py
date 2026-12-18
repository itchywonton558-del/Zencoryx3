"""Automated paper/simulated trader (T07).

Cycle:
  1. load ONLY strategies that (a) have a frozen pre-registration whose hash is
     published in the tamper-evident ledger and (b) passed ALL validation gates
     on the latest backtest run  (data/backtest_report.json);
  2. build today's signal universe (official data pipeline in CI, SIMULATED
     fixture offline) with both estimators fitted on past rows only (G7);
  3. for each qualifying bet: append the pick to the ledger FIRST (hash
     published before tip), then place the order over the signed Kalshi
     (demo or emulator) HTTP API;
  4. settlement pass reads official results (emulator resolution offline /
     real results in CI), stamps the ledger, and updates categorized
     performance reports.

Every output row carries `data_mode`: "SIMULATED" or "LIVE_DEMO".
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import time
import ipaddress
from typing import Dict, List, Optional
from urllib.parse import urlparse

from ..kalshi.client import KalshiClient, KalshiAPIError
from ..strategy.estimators import basket_report, pairwise_rho
from ..strategy.ledger import Ledger
from ..strategy.pre_registration import assert_can_bet
from ..strategy.registry import STRATEGIES, estimate_pair, fit_estimators
from .performance import PERF_MD, summarize, write_markdown

REPORT_DIR = "reports"
TRADES_PATH = os.path.join(REPORT_DIR, "trades.jsonl")
BACKTEST_PATH = "data/backtest_report.json"


def _trades_path() -> str:
    """Allow the workflow to redirect the trade journal without touching the
    committed research report (``reports/trades.jsonl``)."""
    return os.environ.get("TRADES_PATH", TRADES_PATH)


def is_loopback_base_url(base_url: str) -> bool:
    """Allow only explicit loopback URLs for fixture-backed simulated runs."""
    try:
        parsed = urlparse(base_url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme not in {"http", "https"} or not host:
            return False
        if host == "localhost":
            return True
        return ipaddress.ip_address(host).is_loopback
    except (ValueError, TypeError):
        return False


def validate_execution_target(base_url: str, data_mode: str) -> None:
    """Keep this fixture-backed trader fail-closed pending verified input gates."""
    if data_mode != "SIMULATED":
        raise RuntimeError(
            "LIVE_DEMO is disabled: this trader does not yet validate official "
            "signal provenance, injury/game inputs, or DraftKings pricing. "
            "A real-market intent is not proof of a verified betting edge."
        )
    if not is_loopback_base_url(base_url):
        raise RuntimeError(
            "SIMULATED mode is restricted to a loopback emulator; remote API targets "
            "are refused. No order was sent."
        )


def _today_iso() -> str:
    return dt.date.today().isoformat()


def ticker_for(row: dict) -> str:
    line = int(row["line"]) if row.get("line") is not None else 0
    return f"SIG-{row['game_id']}-{row['stat']}-{line}"


def attach_intent_tickers(bets: List[dict], intents: list) -> List[dict]:
    """Re-point fixture rows onto real exchange tickers named in an intent file.

    The fixture rows carry ``SIG-...`` tickers that exist nowhere on the
    exchange. Each intent row supplies ``ticker`` (a real market) and the prop
    identity (``player`` / ``stat`` / ``line`` / ``side``) it maps to, so a
    signal is only placed where the exchange actually lists a contract.
    """
    by_key = {}
    for it in intents:
        key = (str(it.get("player") or "").lower(),
               str(it.get("stat") or "").lower(),
               it.get("side") or it.get("prop_side"),
               it.get("line"))
        by_key.setdefault(key, it.get("ticker") or it.get("market_ticker"))
    out = []
    for b in bets:
        row = b["row"]
        key = (str(row.get("player") or "").lower(),
               str(row.get("stat") or "").lower(), b["side"],
               row.get("line"))
        tk = by_key.get(key)
        if tk:
            nb = dict(b)
            nb["order_ticker"] = tk
            nb["intent_market"] = tk
            out.append(nb)
    return out


def intent_signals(intents: list, allowed_strategy_ids: set) -> List[dict]:
    """Explicit real-market signals carried by an intent row.

    A real capture (``docs/data/kalshi_sports.json``) knows the exchange ticker
    and the contract terms, but not the fixture player identity, so it cannot be
    remapped by :func:`attach_intent_tickers`. Such a row may instead carry a
    ``signal`` object (``strategy_id``, ``side``, ``stat``, ``player``, ``line``,
    ``model_p``, ``price``, ``edge``) and is turned into a bet directly. The
    strategy must be one that already passed the gates — an intent file cannot
    smuggle in an unvalidated strategy.
    """
    out: List[dict] = []
    for it in intents:
        sig = it.get("signal")
        if not isinstance(sig, dict):
            continue
        sid = sig.get("strategy_id") or it.get("strategy_id")
        if not sid or sid not in allowed_strategy_ids:
            continue
        tk = it.get("ticker") or it.get("market_ticker")
        if not tk:
            continue
        model_p = sig.get("model_p")
        price = sig.get("price") if sig.get("price") is not None \
            else it.get("price")
        if model_p is None or price is None:
            # an order needs a model probability and a reference price; a row
            # without them is a data gap, not a signal
            continue
        out.append({
            "strategy_id": sid,
            "row": {"game_id": it.get("game_id") or sig.get("game_id") or tk,
                    "league": it.get("league") or sig.get("league"),
                    "stat": sig.get("stat") or it.get("stat"),
                    "player": sig.get("player") or it.get("player"),
                    "line": sig.get("line") if sig.get("line") is not None
                            else it.get("line")},
            "side": sig.get("side") or it.get("side") or it.get("prop_side"),
            "model_p": model_p,
            "price": price,
            "edge": sig.get("edge") if sig.get("edge") is not None
                    else it.get("edge"),
            "order_ticker": tk,
            "intent_market": tk,
            "intent_signal": True,
        })
    return out


def event_for(row: dict) -> str:
    return f"EV-{row['game_id']}"


def load_passing_strategies(backtest_path: Optional[str] = None) -> List[dict]:
    """Strategies with ALL gates passed on the latest backtest."""
    backtest_path = backtest_path or BACKTEST_PATH
    if not os.path.exists(backtest_path):
        return []
    with open(backtest_path) as f:
        report = json.load(f)
    out = []
    for sid, res in report.items():
        if isinstance(res, dict) and res.get("validation", {}) and \
                res["validation"].get("passed"):
            out.append({"strategy_id": sid, "metrics": res.get("metrics", {})}
                       )
    return out


def build_signals(past_rows: List[dict], today_rows: List[dict],
                  strategies: List[str]) -> List[dict]:
    """Fit estimators on past rows only; apply frozen strategies to today."""
    bets: List[dict] = []
    if not past_rows or not today_rows:
        return bets
    e1, e2 = fit_estimators(past_rows, past_rows[0].get("league", "?"))
    for r in today_rows:
        r.setdefault("raw_p", r.get("est1_p", r.get("raw_p", 0.5)))
        p1, p2 = estimate_pair(r, e1, e2)
        r["est1_p"], r["est2_p"] = p1, p2
    for sid in strategies:
        fn = STRATEGIES[sid]
        spec = default_spec_for(sid)
        for r in today_rows:
            b = fn(r, spec)
            if b is None:
                continue
            b["strategy_id"] = sid
            b["row"] = r
            bets.append(b)
    return bets


def default_spec_for(sid: str) -> dict:
    from ..strategy.backtest import default_spec
    return default_spec(sid)


def measure_rho(past_rows: List[dict], stat: str = "points") -> float:
    """Measured pairwise rho for same-stat legs within a game (H7)."""
    by_game: Dict[str, List[dict]] = {}
    for r in past_rows:
        if r.get("stat") == stat and r.get("outcome") is not None:
            by_game.setdefault(r["game_id"], []).append(r)
    res_a, res_b = [], []
    for legs in by_game.values():
        if len(legs) >= 2:
            for i in range(len(legs) - 1):
                a, b = legs[i], legs[i + 1]
                res_a.append(a["outcome"] - a["market_p"])
                res_b.append(b["outcome"] - b["market_p"])
    return pairwise_rho(res_a, res_b)


def size_contracts(equity: float, price_cents: int, sizing: dict,
                   book_depth: int) -> int:
    pct = float(sizing.get("pct_equity", 0.02))
    max_usd = float(sizing.get("max_usd", 50.0))
    stake = min(equity * pct, max_usd)
    if price_cents <= 0:
        return 0
    count = int(stake / (price_cents / 100.0))
    return max(0, min(count, int(book_depth), int(sizing.get("max_contracts", 200))))


def _top_depth(book: dict, want: str) -> int:
    # want = 'yes' => buying YES hits yes asks; 'no' hits no asks
    levels = book.get("orderbook", {}).get(want, [])
    # orderbook arrays are bid sides; the ask side we hit = mirror of other side
    other = "no" if want == "yes" else "yes"
    # ask sizes for YES = no-bid sizes (mirror) — depth at best level:
    bids = book.get("orderbook", {}).get(other, [])
    return int(bids[0][1]) if bids else 0


def execute(client: KalshiClient, bets: List[dict], ledger: Ledger,
            specs: Dict[str, dict], data_mode: str,
            rho: float = 0.0,
            signal_source: str = "SIMULATED_FIXTURE") -> List[dict]:
    """Publish pick -> place order -> log. Returns trade records.

    ``signal_source`` is stamped on every pick and trade row. It is
    ``SIMULATED_FIXTURE`` until an official verified slate adapter exists, and
    it is never omitted — a row without a provenance tag cannot be confused
    with a verified pick.
    """
    validate_execution_target(getattr(client, "base_url", ""), data_mode)
    os.makedirs(os.path.dirname(_trades_path()) or ".", exist_ok=True)
    trades: List[dict] = []
    equity = float(client.balance()["balance"])
    seen: set = set()
    # group parlays by game for combo reporting
    combo_groups: Dict[str, List[dict]] = {}
    for b in bets:
        if b["strategy_id"] == "streak_9of10":
            combo_groups.setdefault(b["row"]["game_id"], []).append(b)

    for b in bets:
        row = b["row"]
        tk = b.get("order_ticker") or ticker_for(row)
        side_contract = "yes" if b["side"] == "over" else "no"
        sizing = specs.get(b["strategy_id"], {}).get(
            "sizing", {"pct_equity": 0.02, "max_usd": 50.0})
        # 1) publish pick hash BEFORE the order (tamper-evident, pre-tip)
        pick = {"strategy_id": b["strategy_id"], "ticker": tk,
                "side_contract": side_contract, "prop_side": b["side"],
                "model_p": b["model_p"], "quote_price": b["price"],
                "edge": b["edge"], "league": row.get("league"),
                "stat": row.get("stat"), "player": row.get("player"),
                "data_mode": data_mode, "signal_source": signal_source,
                "ts": time.time()}
        entry = ledger.append("pick", pick)
        pick_hash = entry["hash"]
        if tk in seen:
            # one position per ticker per pass
            continue
        seen.add(tk)
        # 2) fetch live book and cross it
        try:
            m = client.market(tk)
            book = client.order_book(tk)
        except KalshiAPIError:
            continue
        if m.get("status") != "open":
            continue
        if side_contract == "yes":
            ask = int(m["yes_ask"])
        else:
            # best NO ask = 100 - best YES bid
            ask = 100 - int(m["yes_bid"])
        depth = _top_depth(book, side_contract)
        count = size_contracts(equity, ask, sizing, depth)
        if count <= 0:
            continue
        fill_edge = b["model_p"] - ask / 100.0
        try:
            resp = client.place_order(tk, action="buy", side=side_contract,
                                      price=ask, count=count,
                                      client_order_id=f"pt-{pick_hash[:12]}")
        except KalshiAPIError as exc:
            ledger.append("order_error", {"pick_hash": pick_hash,
                                          "error": str(exc)[:200]})
            continue
        order = resp.get("order", {})
        tr = {"ts": time.time(), "pick_hash": pick_hash,
              "order_id": order.get("order_id"), "ticker": tk,
              "strategy_id": b["strategy_id"], "league": row.get("league"),
              "stat": row.get("stat"), "player": row.get("player"),
              "prop_side": b["side"], "side_contract": side_contract,
              "model_p": b["model_p"], "quote_price": b["price"],
              "fill_price": order.get("price", ask), "count": count,
              "stake_usd": round(count * ask / 100.0, 2),
              "fill_edge": round(fill_edge, 4), "edge": b["edge"],
              "status": "filled" if order.get("status") == "filled"
                        else order.get("status", "unknown"),
              "data_mode": data_mode, "signal_source": signal_source,
              "combo": None}
        trades.append(tr)
        ledger.append("order", {"pick_hash": pick_hash,
                                "order_id": tr["order_id"],
                                "fill_price": tr["fill_price"],
                                "count": count})

    # combo (parlay) records: naive product vs rho-adjusted, both printed
    for gid, legs in combo_groups.items():
        if len(legs) < 2:
            continue
        leg_prices = [l["model_p"] for l in legs]
        rep = basket_report(leg_prices, rho)
        combo = {"game_id": gid, "strategy_id": "streak_9of10",
                 "legs": [{"ticker": ticker_for(l["row"]),
                           "side": l["side"], "model_p": l["model_p"]}
                          for l in legs],
                 "pricing": rep, "data_mode": data_mode, "ts": time.time()}
        ledger.append("combo", combo)
        # annotate trade rows
        leg_tk = {ticker_for(l["row"]) for l in legs}
        for tr in trades:
            if tr["ticker"] in leg_tk and tr["strategy_id"] == "streak_9of10":
                tr["combo"] = {"game_id": gid, **rep}

    with open(_trades_path(), "a") as f:
        for tr in trades:
            f.write(json.dumps(tr, sort_keys=True) + "\n")
    return trades


def settle(client: KalshiClient, ledger: Ledger) -> List[dict]:
    """Settlement stamp: match open trades against resolved markets."""
    path = _trades_path()
    if not os.path.exists(path):
        return []
    with open(path) as f:
        rows = [json.loads(l) for l in f if l.strip()]
    changed = []
    for tr in rows:
        if tr.get("settlement"):
            continue
        try:
            m = client.market(tr["ticker"])
        except KalshiAPIError:
            continue
        if m.get("status") != "settled" or not m.get("result"):
            continue
        won = (m["result"] == tr["side_contract"])
        fill = tr["fill_price"] / 100.0
        pnl = tr["count"] * (1.0 - fill) if won else -tr["count"] * fill
        tr["settlement"] = {"won": int(won), "result": m["result"],
                            "pnl_usd": round(pnl, 2),
                            "settled_ts": time.time()}
        tr["status"] = "settled"
        ledger.append("settlement", {"pick_hash": tr["pick_hash"],
                                     "ticker": tr["ticker"],
                                     "result": m["result"], "won": int(won),
                                     "pnl_usd": round(pnl, 2)})
        changed.append(tr)
    if changed:
        with open(path, "w") as f:
            for tr in rows:
                f.write(json.dumps(tr, sort_keys=True) + "\n")
    return changed


def build_slate_rows(today_rows: List[dict], close_in: float = 21600.0,
                     base_ts: Optional[float] = None) -> List[dict]:
    """Signal rows -> emulator slate payload (ticker, seeded mid, latent coin).

    close_in is sent as a duration; the emulator computes close_ts on its own
    sim clock (server authority — client clock bases are never trusted)."""
    out = []
    base = base_ts if base_ts is not None else time.time()
    for r in today_rows:
        line = int(r["line"]) if r.get("line") is not None else 0
        stat = r["stat"]
        if stat == "winner":
            title = f"{r['league']} {r['team']} vs {r['opp']} — winner"
            p_true_demo = r.get("raw_p", 0.5)
        elif stat == "total":
            title = f"{r['game_id']} total O/U {line}"
            p_true_demo = r.get("raw_p", 0.5)
        else:
            title = f"{r.get('player', '?')} {stat} O/U {line}"
            p_true_demo = r.get("raw_p", 0.5)
        out.append({
            "ticker": ticker_for(r), "event_ticker": event_for(r),
            "event_title": f"{r['league']} {r['game_id']}",
            "title": title, "category": r.get("league", "?"),
            "subcategory": stat, "market_p": r.get("market_p", 0.5),
            "p_true_demo": p_true_demo,
            "close_ts": base + close_in,
        })
    return out


def run_pass(base_url: str, key_id: str, pem: str, data_mode: str = "SIMULATED",
             settle_after: bool = False, fast_forward: bool = False,
             n_past_days: int = 60, universe_limit: int = 400,
             allow_synthetic_signals: bool = False,
             signal_source: str = "SIMULATED_FIXTURE",
             intents: Optional[list] = None) -> dict:
    # Reject before client construction or reading signal data. The intent-based
    # live path remains disabled until provenance and price-vs-market gates are
    # independently validated; an exchange ticker alone does not establish edge.
    try:
        validate_execution_target(base_url, data_mode)
    except RuntimeError as exc:
        return {
            "error": str(exc), "blocked": True, "data_mode": data_mode,
            "signal_source": signal_source,
            "warning": "No demo order was sent; live execution remains disabled.",
        }
    client = KalshiClient(key_id=key_id, private_key_pem=pem, base_url=base_url)
    ledger = Ledger(os.environ.get("LEDGER_PATH", "ledger/picks.jsonl"))
    spec_dir = os.environ.get("STRATEGY_DIR", "strategies")

    # Provenance gate: until an official verified slate adapter exists, every
    # signal is a synthetic fixture. Placing orders against the real demo host
    # on synthetic signals is only allowed when the caller says so explicitly;
    # the trades are still stamped SIMULATED_FIXTURE and are never eligible for
    # the verified-performance surface.
    if data_mode == "LIVE_DEMO" and signal_source == "SIMULATED_FIXTURE" \
            and not allow_synthetic_signals:
        return {"error": "LIVE_DEMO refused: signal_source is SIMULATED_FIXTURE. "
                         "Pass allow_synthetic_signals=True to place demo orders "
                         "on synthetic signals; they remain labelled and are not "
                         "verified picks.",
                "blocked": True, "signal_source": signal_source}

    passing = load_passing_strategies()
    if not passing:
        return {"error": "no strategies passed gates (data/backtest_report.json)",
                "signal_source": signal_source, "data_mode": data_mode,
                "warning": ("signals are SIMULATED_FIXTURE; no verified pick "
                            "is published" if signal_source == "SIMULATED_FIXTURE"
                            else "")}

    # Market gate: a real exchange only fills a ticker it actually lists.
    # Synthetic fixtures carry ``SIG-...`` / ``SIM-...`` tickers that exist
    # nowhere on the demo host, so the real-exchange pass must use an intent
    # file of real Kalshi tickers (docs/data/kalshi_sports.json is the capture
    # format). Without it the pass would look like a clean run while placing
    # nothing, which is the exact failure this pipeline must not hide.
    intents: list = list(intents or [])
    if data_mode == "LIVE_DEMO" and not intents:
        ipath = os.environ.get("INTENTS_PATH", "data/demo_intents.jsonl")
        if os.path.exists(ipath):
            with open(ipath, encoding="utf-8") as fh:
                intents = [json.loads(x) for x in fh if x.strip()]
        if not intents:
            return {"error": "LIVE_DEMO refused: no real-market intents at "
                             f"{ipath}. Synthetic tickers do not exist on the "
                             "exchange, so a pass without an intent file would "
                             "place nothing. Publish intents from the real "
                             "capture (docs/data/kalshi_sports.json) first.",
                    "blocked": True, "signal_source": signal_source,
                    "data_mode": data_mode}
        intent_tickers = {it.get("ticker") or it.get("market_ticker")
                          for it in intents} - {None}
        if not intent_tickers:
            return {"error": "LIVE_DEMO refused: the intent file at "
                             f"{ipath} has no ticker / market_ticker fields.",
                    "blocked": True, "signal_source": signal_source,
                    "data_mode": data_mode}
        ledger.append("intent_loaded",
                      {"intent_rows": len(intents),
                       "intent_tickers": sorted(intent_tickers),
                       "intents_path": ipath})
    specs: Dict[str, dict] = {}
    allowed = []
    for p in passing:
        sid = p["strategy_id"]
        try:
            specs[sid] = assert_can_bet(sid, ledger, base_dir=spec_dir)
            allowed.append(sid)
        except Exception as exc:  # noqa: BLE001
            ledger.append("gate_block", {"strategy_id": sid, "reason": str(exc)})

    # signal universe: fixture offline; official feed in CI (data_mode flag)
    from ..data import fixtures
    today = dt.date.today()
    past = fixtures.generate(n_days=n_past_days, seed="sim-2026",
                             start_date=(today - dt.timedelta(days=n_past_days)
                                         ).isoformat())
    todays = fixtures.generate(n_days=1, seed=f"slate-{today.isoformat()}",
                               start_date=today.isoformat())
    if universe_limit:
        todays = todays[:universe_limit]

    bets = build_signals(past, todays, allowed)
    rho = measure_rho(past, "points")

    # push slate to emulator (sim only; real markets exist server-side in CI)
    if data_mode == "SIMULATED":
        try:
            client.request("POST", "/sim/load_slate",
                           json_body={"rows": build_slate_rows(todays),
                                      "close_in": 21600})
        except KalshiAPIError:
            pass

    if data_mode == "LIVE_DEMO" and intents:
        before = len(bets)
        matched = attach_intent_tickers(bets, intents)
        explicit = intent_signals(intents, set(allowed))
        bets = matched + explicit
        ledger.append("intent_remap", {"signals_in": before,
                                       "signals_out": len(bets),
                                       "remapped": len(matched),
                                       "explicit": len(explicit),
                                       "intent_file": os.environ.get(
                                           "INTENTS_PATH", "data/demo_intents.jsonl")})
        if not bets:
            return {"error": f"LIVE_DEMO refused: none of the {before} signals "
                             "match the intent file's player/stat/side/line "
                             "identity, so no order would be placed. Refusing "
                             "rather than reporting a clean no-op pass.",
                    "blocked": True, "signal_source": signal_source,
                    "data_mode": data_mode, "signals": before}

    trades = execute(client, bets, ledger, specs, data_mode, rho=rho,
                     signal_source=signal_source)

    if fast_forward:
        if data_mode == "LIVE_DEMO":
            # The real exchange has no time control; settling early would be a
            # claim about an unsettled market. Record the refusal instead.
            ledger.append("settle_skipped",
                          {"reason": "no time control on the real exchange",
                           "data_mode": data_mode})
        else:
            # demo time control: jump precisely to the next close and settle
            try:
                client.request("POST", "/sim/accelerate",
                               json_body={"to": "next_close"})
            except KalshiAPIError:
                pass
    settled = settle(client, ledger) if (settle_after or fast_forward) else []

    summary = summarize(path=_trades_path())
    write_markdown(summary, path=os.environ.get("PERF_MD", PERF_MD))
    return {"strategies": allowed, "signals": len(bets),
            "trades": len(trades), "settled": len(settled),
            "signal_source": signal_source, "data_mode": data_mode,
            "warning": ("signals are SIMULATED_FIXTURE; trades are labelled and "
                        "are not verified picks" if signal_source == "SIMULATED_FIXTURE"
                        else ""),
            "summary": summary}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Kalshi paper trading pass")
    ap.add_argument("--base-url", default=os.environ.get(
        "KALSHI_BASE_URL", "http://127.0.0.1:8099/trade-api/v2"))
    ap.add_argument("--data-mode", choices=["SIMULATED", "LIVE_DEMO"],
                    default="SIMULATED")
    ap.add_argument("--settle", action="store_true")
    ap.add_argument("--fast-forward", action="store_true",
                    help="sim clock: jump past close and settle (demo only)")
    ap.add_argument("--universe-limit", type=int, default=400)
    ap.add_argument("--allow-synthetic-signals", action="store_true",
                    help="explicitly permit LIVE_DEMO orders on SIMULATED_FIXTURE "
                         "signals; every row is still stamped with its source")
    ap.add_argument("--signal-source", default="SIMULATED_FIXTURE",
                    help="provenance tag written to every pick and trade row")
    ap.add_argument("--intents", default="data/demo_intents.jsonl",
                    help="LIVE_DEMO only: real-market intent file (one JSON "
                         "object per line) that maps fixture rows to exchange "
                         "tickers. A real pass cannot use synthetic SIG- tickers.")
    args = ap.parse_args(argv)

    try:
        validate_execution_target(args.base_url, args.data_mode)
    except RuntimeError as exc:
        ap.error(str(exc))

    key_id = os.environ.get("KALSHI_KEY_ID", "") or open(
        "secrets/kalshi_demo_key_id.txt").read().strip()
    pem = os.environ.get("KALSHI_PRIVATE_KEY", "") or open(
        "secrets/kalshi_demo_key.pem").read()
    if args.intents:
        os.environ.setdefault("INTENTS_PATH", args.intents)
    out = run_pass(args.base_url, key_id, pem, data_mode=args.data_mode,
                   settle_after=args.settle, fast_forward=args.fast_forward,
                   universe_limit=args.universe_limit,
                   allow_synthetic_signals=args.allow_synthetic_signals,
                   signal_source=args.signal_source)
    print(json.dumps(out, indent=2, sort_keys=True, default=str))
    return 0 if "error" not in out else 1


if __name__ == "__main__":
    raise SystemExit(main())
