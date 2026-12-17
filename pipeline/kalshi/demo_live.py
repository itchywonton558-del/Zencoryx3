"""Fail-closed wrapper for Kalshi demo trading.

Three modes, in order of risk:

* ``paper`` (default) — no credentials, no network orders. Uses
  :class:`pipeline.kalshi.paper.PaperAccount` against a quote feed. This is the
  only mode that runs in CI/sandbox.
* ``demo-read`` — signed read-only calls (exchange status, balance, positions)
  against the demo host. Requires ``KALSHI_KEY_ID`` + ``KALSHI_PRIVATE_KEY`` /
  ``KALSHI_PRIVATE_KEY_PATH`` in the environment (GitHub Actions secrets on
  runners; never in git). Proves authentication without risking an order.
* ``demo-trade`` — places real demo orders through the v2
  ``POST /portfolio/events/orders`` endpoint. Requires, *in addition* to the
  credentials: ``--allow-demo-orders`` on the command line **and**
  ``ALLOW_DEMO_ORDERS=1`` in the environment **and** every gate in
  :func:`validate_order_intent` passing. Any failure refuses with an explicit
  reason list and places nothing.

Safety rules (deliberately stricter than the exchange):

* Only the ``demo`` / ``demo-alt`` hosts are ever used; ``prod`` is refused.
* Only the ``v2`` events/orders schema is used (legacy ``/portfolio/orders``
  answers HTTP 410 — see ``tests/test_kalshi_order_schema.py``).
* ``SIMULATED`` inputs are rejected for demo orders (provenance boundary; the
  legacy runner's live path was blocked for the same reason in PR #29).
* POST orders are never auto-retried. A transport error after the POST leaves
  the outcome **unknown** — the caller must reconcile via
  :func:`reconcile_by_client_id` before acting (same pattern as the
  third-party ``KalshiOrderOutcomeUnknown`` in
  ``ryanfrigo/kalshi-ai-trading-bot``).
* Per-order and daily USD notional caps are enforced client-side.

Nothing here is exercised against the live demo host from the sandbox (egress
blocks ``*.kalshi.co``); the evidence for each run is written to
``artifacts/demo_898286d3/`` so a runner with internet can prove or disprove
every claim.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from .client import KalshiClient, Response
from .signing import BASES

ALLOWED_ENVS = ("demo", "demo-alt")
ORDER_SCHEMA = "v2"
RATE_LIMIT_MS = 100  # matches the official starter's 100 ms pacing

LEDGER_PATH = os.path.join("artifacts", "demo_898286d3", "decisions.jsonl")


@dataclass
class DemoPolicy:
    """Client-side risk caps. Defaults are intentionally small."""

    max_notional_per_order_usd: float = 25.0
    max_daily_notional_usd: float = 100.0
    min_edge_vs_market: float = 0.05
    min_orderbook_depth: int = 1
    allowed_envs: tuple[str, ...] = ALLOWED_ENVS
    order_schema: str = ORDER_SCHEMA


@dataclass
class OrderIntent:
    """Everything a demo order needs, before any network call."""

    ticker: str
    side: str            # "yes" | "no"
    action: str          # "buy" | "sell"
    count: int
    yes_price: int | None = None   # cents, 1..99
    no_price: int | None = None    # cents, 1..99
    model_prob: float | None = None
    market_price: float | None = None   # dollars, observed quote
    data_class: str = "UNKNOWN"    # must be OBSERVED or LIVE for demo orders
    strategy_id: str = ""
    prereg_hash: str = ""          # sha256 of the frozen pre-registration
    market_status: str | None = None    # "open" required; None = must check live
    orderbook_depth: int | None = None
    client_order_id: str | None = None
    spent_today_usd: float = 0.0


def _utcnow() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def append_decision(record: dict[str, Any], path: str = LEDGER_PATH) -> str:
    """Append one JSON decision record; returns the path written."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
    return path


# ---------------------------------------------------------------------------
# preflight
# ---------------------------------------------------------------------------

def preflight(client: KalshiClient) -> dict[str, Any]:
    """Read-only authentication + reachability check. Never places orders."""
    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": ok, "detail": detail})

    check("env_is_demo", client.env in ALLOWED_ENVS,
          f"env={client.env}")
    check("base_url_matches_env",
          client.base_url.rstrip("/") == BASES.get(client.env, "").rstrip("/"),
          client.base_url)
    check("key_configured", bool(getattr(client, "_key_id", None)),
          "KALSHI_KEY_ID present" if getattr(client, "_key_id", None)
          else "missing KALSHI_KEY_ID")

    status = client.exchange_status()
    check("exchange_status_reachable", status.ok,
          f"http={status.status} kind={status.error_kind} {status.error}"[:300])

    balance: dict[str, Any] = {}
    if status.ok:
        b = client.balance()
        check("balance_readable", b.ok,
              f"http={b.status} kind={b.error_kind} {b.error}"[:300])
        if b.ok and b.data:
            balance = {"keys": sorted(b.data.keys())}
    else:
        check("balance_readable", False, "skipped: exchange unreachable")

    ok = all(c["ok"] for c in checks)
    return {
        "mode": "demo-read",
        "ok": ok,
        "checked_at": _utcnow(),
        "env": client.env,
        "base_url": client.base_url,
        "checks": checks,
        "balance_shape": balance,
        "note": "read-only: no order was placed or attempted",
    }


# ---------------------------------------------------------------------------
# order gates
# ---------------------------------------------------------------------------

def validate_order_intent(intent: OrderIntent,
                          policy: DemoPolicy | None = None) -> dict[str, Any]:
    """Pure (no-network) gate check. Returns ``{allowed, reasons, notional_usd}``."""
    policy = policy or DemoPolicy()
    reasons: list[str] = []

    side = (intent.side or "").lower()
    action = (intent.action or "").lower()
    if side not in ("yes", "no"):
        reasons.append(f"side must be yes/no, got {intent.side!r}")
    if action not in ("buy", "sell"):
        reasons.append(f"action must be buy/sell, got {intent.action!r}")

    cents_raw = intent.yes_price if side == "yes" else intent.no_price
    cents = 0
    if cents_raw is None:
        reasons.append(f"missing {'yes_price' if side == 'yes' else 'no_price'}")
    else:
        try:
            cents = int(cents_raw)
        except (TypeError, ValueError):
            reasons.append(
                f"price must be an integer 1..99 cents, got {cents_raw!r}")
            cents = 0
        else:
            if not 1 <= cents <= 99:
                reasons.append(f"price must be 1..99 cents, got {cents}")
                cents = 0

    if not isinstance(intent.count, int) or intent.count <= 0:
        reasons.append(f"count must be a positive integer, got {intent.count!r}")
        count = 0
    else:
        count = intent.count

    notional = round((cents / 100) * count, 4) if cents and count else 0.0
    if notional > policy.max_notional_per_order_usd:
        reasons.append(
            f"notional ${notional:.2f} exceeds per-order cap "
            f"${policy.max_notional_per_order_usd:.2f}")
    if intent.spent_today_usd + notional > policy.max_daily_notional_usd:
        reasons.append(
            f"daily notional ${intent.spent_today_usd + notional:.2f} would exceed "
            f"cap ${policy.max_daily_notional_usd:.2f}")

    if policy.order_schema != ORDER_SCHEMA:
        reasons.append(f"order schema must be {ORDER_SCHEMA!r}")
    if (intent.data_class or "").upper() not in ("OBSERVED", "LIVE"):
        reasons.append(
            f"data_class {intent.data_class!r} is not OBSERVED/LIVE: "
            "simulated inputs are rejected for demo orders")
    if not intent.strategy_id:
        reasons.append("strategy_id is required")
    if not intent.prereg_hash:
        reasons.append("prereg_hash is required (strategy must be pre-registered)")
    if intent.market_status is not None and intent.market_status != "open":
        reasons.append(f"market status is {intent.market_status!r}, not 'open'")
    if (intent.orderbook_depth is not None
            and intent.orderbook_depth < policy.min_orderbook_depth):
        reasons.append(
            f"orderbook depth {intent.orderbook_depth} < minimum "
            f"{policy.min_orderbook_depth}")

    if intent.model_prob is not None and intent.market_price is not None:
        edge = float(intent.model_prob) - float(intent.market_price)
        if edge < policy.min_edge_vs_market:
            reasons.append(
                f"edge {edge:+.4f} < minimum {policy.min_edge_vs_market:+.4f}")

    return {"allowed": not reasons, "reasons": reasons,
            "notional_usd": notional, "schema": policy.order_schema}


def _live_market_checks(client: KalshiClient, intent: OrderIntent,
                        policy: DemoPolicy) -> list[str]:
    """Network checks for fields the caller left as None. Returns new reasons."""
    reasons: list[str] = []
    if intent.market_status is None:
        r = client.market(intent.ticker)
        if not r.ok:
            reasons.append(f"market lookup failed: {r.error_kind} {r.error}"[:200])
        else:
            status = (r.data or {}).get("market", r.data or {}).get("status", "")
            if status != "open":
                reasons.append(f"market status is {status!r}, not 'open'")
    if intent.orderbook_depth is None:
        r = client.orderbook(intent.ticker, depth=1)
        if not r.ok:
            reasons.append(f"orderbook lookup failed: {r.error_kind} {r.error}"[:200])
    return reasons


def place_gated_order(client: KalshiClient, intent: OrderIntent,
                      policy: DemoPolicy | None = None,
                      *, allow_demo_orders: bool = False,
                      ledger_path: str = LEDGER_PATH) -> dict[str, Any]:
    """Validate, then (only if allowed) place one v2 demo order.

    Never retries the POST. A transport failure after the POST returns
    ``outcome: "unknown"`` with the ``client_order_id`` to reconcile — the
    caller must check the exchange before acting.
    """
    policy = policy or DemoPolicy()
    record: dict[str, Any] = {
        "ts": _utcnow(), "mode": "demo-trade", "env": client.env,
        "ticker": intent.ticker, "side": intent.side, "action": intent.action,
        "count": intent.count, "strategy_id": intent.strategy_id,
    }

    if client.env not in policy.allowed_envs:
        record.update(placed=False, outcome="refused",
                      reasons=[f"env {client.env!r} not in {list(policy.allowed_envs)}"])
        append_decision(record, ledger_path)
        return record
    if not allow_demo_orders or os.environ.get("ALLOW_DEMO_ORDERS") != "1":
        record.update(placed=False, outcome="refused",
                      reasons=["demo orders not enabled: pass allow_demo_orders "
                               "and set ALLOW_DEMO_ORDERS=1"])
        append_decision(record, ledger_path)
        return record

    gate = validate_order_intent(intent, policy)
    reasons = list(gate["reasons"])
    if not reasons:
        reasons.extend(_live_market_checks(client, intent, policy))
    if not reasons:
        # Defense in depth with the transport-level demo-mutation guard
        # (concurrent session arena/79f523d8, PR #38): when the client carries
        # it, both layers must pass. Absent on older clients -> no-op.
        guard = getattr(client, "_mutations_enabled", None)
        if callable(guard) and not guard():
            reasons.append(
                "client demo-mutation guard refused: pass "
                "allow_demo_mutations=True with KALSHI_ENABLE_DEMO_ORDERS=1 "
                "on a demo host (defense in depth; no request was sent)")
    if reasons:
        record.update(placed=False, outcome="refused", reasons=reasons,
                      notional_usd=gate["notional_usd"])
        append_decision(record, ledger_path)
        return record

    client_order_id = (intent.client_order_id
                       or f"zen898-{int(time.time() * 1000)}")
    resp: Response = client.create_order(
        ticker=intent.ticker, side=intent.side, action=intent.action,
        count=intent.count, yes_price=intent.yes_price,
        no_price=intent.no_price, client_order_id=client_order_id,
        schema=ORDER_SCHEMA)
    record["client_order_id"] = client_order_id
    record["notional_usd"] = gate["notional_usd"]
    record["http_status"] = resp.status
    if resp.ok:
        record.update(placed=True, outcome="acknowledged",
                      exchange=(resp.data or {}))
    elif resp.error_kind == "safety":
        # Transport guard refused before any request: definitively not placed.
        record.update(placed=False, outcome="refused",
                      reasons=[resp.error[:300]])
    elif resp.error_kind == "http" and resp.status in (400, 401, 403, 404, 410, 422):
        # The exchange answered: the order was NOT placed.
        record.update(placed=False, outcome="rejected",
                      reasons=[resp.error[:300]])
    else:
        # Network error / timeout / 5xx after the POST: unknown.
        record.update(placed=False, outcome="unknown",
                      reasons=[f"{resp.error_kind}: {resp.error}"[:300],
                               "reconcile via client_order_id before acting"])
    append_decision(record, ledger_path)
    return record


def reconcile_by_client_id(client: KalshiClient,
                           client_order_id: str) -> dict[str, Any]:
    """Look up an order by client_order_id (safe to retry: GET only)."""
    found = client.find_order_by_client_id(client_order_id)
    return {
        "ts": _utcnow(), "client_order_id": client_order_id,
        "found": found is not None, "order": found,
    }


# ---------------------------------------------------------------------------
# paper-sim: harness check on simulated markets (no creds, no network)
# ---------------------------------------------------------------------------

def run_paper_sim(*, seed: int = 898286,
                  out_dir: str = os.path.join("artifacts", "demo_898286d3"),
                  per_category: int = 2,
                  contracts: int = 10) -> dict[str, Any]:
    """Exercise the paper engine + edge gate on a SIMULATED slate.

    Sensitivity scenarios (model = market + fixed offset) prove the harness
    buys only when the edge gate passes and settles every trade; the P&L
    numbers are mechanics checks, **not** strategy evidence.
    """
    import random as _random

    from ..sim import market_sim
    from .paper import PaperAccount

    os.makedirs(out_dir, exist_ok=True)
    policy = DemoPolicy()
    slate = market_sim.simulate_slate(seed=seed, per_category=per_category,
                                      ticks=120)
    rng = _random.Random(seed + 1)
    acct = PaperAccount()
    decisions = 0
    for m in slate["markets"]:
        last = m["last"]
        ask = float(last["yes_ask"])
        bid = float(last["yes_bid"])
        for scenario, offset in (("edge-plus7", 0.07), ("edge-plus2", 0.02),
                                 ("edge-minus3", -0.03)):
            model = min(0.97, max(0.03, round(last["yes_price"] + offset, 4)))
            side = None
            price = 0.0
            if model - ask >= policy.min_edge_vs_market:
                side, price = "YES", ask
            elif (1 - model) - (1 - bid) >= policy.min_edge_vs_market:
                side, price = "NO", round(1 - bid, 4)
            else:
                continue
            price = min(0.99, max(0.01, price))
            r = acct.buy(ticker=m["market_ticker"], event_ticker=m["event_ticker"],
                         league=m["category"], market_type="moneyline", side=side,
                         price=price, contracts=contracts,
                         strategy_id=f"edge-sim-{scenario}",
                         category="paper-sim-898286d3",
                         quote_size=int(last["contracts_available"]),
                         model_prob=model, ts=m["window"]["to"])
            decisions += 1
            append_decision({"ts": _utcnow(), "mode": "paper-sim",
                             "scenario": scenario, "ticker": m["market_ticker"],
                             "side": side, "price": price, "model_prob": model,
                             "edge": round(model - price if side == "YES"
                                           else (1 - model) - price, 4),
                             "filled": r.get("filled", 0),
                             "data_class": "SIMULATED"},
                            os.path.join(out_dir, "decisions.jsonl"))
    # Settle every event on a seeded fair coin (harness mechanics only).
    # Newer paper engines require an explicit synthetic-settlement opt-in
    # (concurrent session arena/79f523d8, PR #38); pass it when supported.
    import inspect as _inspect

    _settle_kw: dict[str, Any] = {}
    try:
        if "allow_simulated" in _inspect.signature(acct.settle_event).parameters:
            _settle_kw["allow_simulated"] = True
    except (TypeError, ValueError):
        pass
    for m in slate["markets"]:
        resolution = "YES" if rng.random() < 0.5 else "NO"
        acct.settle_event(m["event_ticker"], resolution, **_settle_kw)
    report = acct.report()
    report["data_class"] = "SIMULATED"
    report["seed"] = seed
    report["note"] = ("Harness check on synthetic markets with fair-coin "
                      "settlement. Not strategy evidence. Not tradeable.")
    with open(os.path.join(out_dir, "paper_report.json"), "w",
              encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, sort_keys=True)
    with open(os.path.join(out_dir, "trades.jsonl"), "w",
              encoding="utf-8") as fh:
        for t in acct.trades:
            fh.write(json.dumps(t.to_dict(), sort_keys=True) + "\n")
    report["markets"] = len(slate["markets"])
    report["decisions"] = decisions
    return report


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _client_from_env(env: str, *, allow_mutations: bool = False) -> KalshiClient:
    import inspect as _inspect

    from .signing import Signer, key_id

    kid = os.environ.get("KALSHI_KEY_ID")
    if not kid:
        print("missing KALSHI_KEY_ID", file=sys.stderr)
        raise SystemExit(2)
    try:
        signer = Signer(key_id=key_id())
    except Exception as exc:
        print(f"signer unavailable: {exc}", file=sys.stderr)
        raise SystemExit(2)
    kwargs: dict[str, Any] = {}
    # Transport-level demo-mutation guard (PR #38, when merged): opt in only
    # when the operator explicitly passed --allow-demo-orders for this run.
    if allow_mutations and "allow_demo_mutations" in _inspect.signature(
            KalshiClient).parameters:
        kwargs["allow_demo_mutations"] = True
    return KalshiClient(env=env, signer=signer, key_id_value=kid, **kwargs)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fail-closed Kalshi demo trading")
    ap.add_argument("mode", choices=["preflight", "place", "reconcile",
                                     "paper-sim"],
                    help="preflight=read-only auth check; place=gated order; "
                         "reconcile=look up a client_order_id; "
                         "paper-sim=simulated harness run (no creds)")
    ap.add_argument("--env", default="demo", choices=list(ALLOWED_ENVS))
    ap.add_argument("--intent", default="",
                    help="JSON file with the OrderIntent fields (place mode)")
    ap.add_argument("--allow-demo-orders", action="store_true",
                    help="required for place mode, plus ALLOW_DEMO_ORDERS=1")
    ap.add_argument("--client-order-id", default="",
                    help="client_order_id to reconcile (reconcile mode)")
    ap.add_argument("--out", default=os.path.join("artifacts", "demo_898286d3"),
                    help="directory for evidence JSON")
    args = ap.parse_args(argv)
    os.makedirs(args.out, exist_ok=True)
    if args.mode == "paper-sim":
        result = run_paper_sim(out_dir=args.out)
        print(json.dumps({k: result[k] for k in
                          ("trades", "graded_trades", "wins", "realized_pnl",
                           "roi", "markets", "decisions", "data_class")},
                         indent=2, sort_keys=True))
        return 0
    client = _client_from_env(args.env,
                              allow_mutations=args.allow_demo_orders)

    if args.mode == "preflight":
        result = preflight(client)
        path = os.path.join(args.out, "preflight.json")
        json.dump(result, open(path, "w", encoding="utf-8"), indent=2, sort_keys=True)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["ok"] else 1

    if args.mode == "reconcile":
        if not args.client_order_id:
            print("--client-order-id is required", file=sys.stderr)
            return 2
        result = reconcile_by_client_id(client, args.client_order_id)
        print(json.dumps(result, indent=2, sort_keys=True, default=str))
        return 0 if result["found"] else 1

    # place mode
    if not args.intent:
        print("--intent JSON is required", file=sys.stderr)
        return 2
    raw = json.load(open(args.intent, encoding="utf-8"))
    allowed_keys = set(OrderIntent.__dataclass_fields__)
    intent = OrderIntent(**{k: v for k, v in raw.items() if k in allowed_keys})
    result = place_gated_order(client, intent, allow_demo_orders=args.allow_demo_orders)
    print(json.dumps(result, indent=2, sort_keys=True, default=str))
    return 0 if result.get("placed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
