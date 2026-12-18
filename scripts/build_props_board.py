#!/usr/bin/env python3
"""Build docs/data/props_board.json — the daily 9-of-10 props evidence board.

Joins the LIVE Kalshi demo capture (docs/data/kalshi_sports.json: player-prop markets
with strikes and books) to the OBSERVED per-player game logs collected from official
box scores (data/game_logs/<league>/*.jsonl) through pipeline.core.streaks.

Hard rules, all enforced here:
  * A capture that is not data_class == "LIVE" contributes NO prices.  Synthetic
    fixtures must never leak into the board (tools/fixture_kalshi_sports.py writes
    SYNTHETIC on purpose; this builder refuses it).
  * Every published row keeps the market's own API URL and the box-score URLs behind
    its streak.  Values that cannot be traced to a source stay null with a flag —
    the DraftKings column above all (F-02/F-06: no verified DK feed exists).
  * The bet surface is never emitted by this script.  This is the projection surface;
    publication gates (model, disagreement, luck z, DK edge) live in
    pipeline/core/gates.py and remain closed until their verified inputs exist.

Run:  python3 scripts/build_props_board.py           # write the document
      python3 scripts/build_props_board.py --check    # build in memory, exit 1 on problems
      python3 scripts/build_props_board.py --check-committed  # verify committed capture hash
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from typing import Any

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from pipeline.core import streaks  # noqa: E402

CAPTURE = os.path.join(ROOT, "docs", "data", "kalshi_sports.json")
LOGS_DIR = os.path.join(ROOT, "data", "game_logs")
OUT = os.path.join(ROOT, "docs", "data", "props_board.json")
PREREG = os.path.join(ROOT, "prereg", "S1_nine_of_ten.json")

FEE_RATE = 0.07  # prereg S1 fee model "0.07 x C x p x (1-p)" — itself UNVERIFIED


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_capture(path: str = CAPTURE) -> dict[str, Any]:
    with open(path) as f:
        return json.load(f)


def load_logs(logs_dir: str = LOGS_DIR) -> dict[str, list[dict[str, Any]]]:
    """Observed log rows keyed by lower-case league ('nba' -> NBA logs)."""
    out: dict[str, list[dict[str, Any]]] = {}
    if not os.path.isdir(logs_dir):
        return out
    for league in sorted(os.listdir(logs_dir)):
        d = os.path.join(logs_dir, league)
        if not os.path.isdir(d):
            continue
        rows: list[dict[str, Any]] = []
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(".jsonl"):
                continue
            with open(os.path.join(d, fn)) as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            rows.append(json.loads(line))
                        except json.JSONDecodeError:
                            continue  # a corrupt line is skipped, never repaired by guess
        out[league.lower()] = rows
    return out


def kalshi_prices_block(market: dict[str, Any], model_prob: float | None) -> dict[str, Any]:
    """The secondary (Kalshi-demo) price comparison — explicitly NOT the frozen DK rule."""
    ask = market.get("yes_ask")
    bid = market.get("yes_bid")
    fee_est = round(FEE_RATE * ask * (1 - ask), 4) if isinstance(ask, (int, float)) else None
    breakeven = round(ask + fee_est, 4) if fee_est is not None and isinstance(ask, (int, float)) else None
    edge = round(model_prob - breakeven, 4) if (model_prob is not None and breakeven is not None) else None
    return {
        "yes_bid": bid,
        "yes_ask": ask,
        "mid": market.get("mid"),
        "yes_ask_size": market.get("yes_ask_size"),
        "yes_bid_size": market.get("yes_bid_size"),
        "volume_24h": market.get("volume_24h"),
        "open_interest": market.get("open_interest"),
        "fee_est_per_contract": fee_est,
        "breakeven_at_ask_incl_fee_est": breakeven,
        "edge_vs_kalshi_ask": edge,
        "comparison_note": (
            "secondary reference against the Kalshi demo book only; the frozen S1 rule "
            "prices against DraftKings, which has no verified feed (F-02) — this column "
            "never satisfies the beat-the-price gate"
        ),
    }


NOISE_ALPHA = 0.05
"""Family-wise significance level for the screening diagnostic (not a publication gate)."""


def apply_noise_gate(rows: list[dict[str, Any]], alpha: float = NOISE_ALPHA) -> dict[str, Any]:
    """Bonferroni-correct the per-row selection-noise p across every row that measured one.

    The board screens dozens of player-lines at once, so the smallest raw p-value is a
    maximum over tests, not a pre-registered hypothesis. The correction is printed beside the
    raw value and turned into a per-row gate, but it never changes the frozen S1 candidate
    definition (9 of 10) and never removes a row: a failing gate is a published flag.

    The null being tested is "a league-average player at this exact line", because the base
    rate is league-scoped. A player who is simply good at rebounds can clear 6+ nightly, so a
    passing gate is evidence the *streak* is unusual for the league, not that this player
    beats his own history. That caveat is carried in the board's methodology block.
    """
    measured = [r for r in rows if ((r.get("evidence") or {}).get("selection_noise_p") is not None)]
    m = len(measured)
    for r in rows:
        ev = r.get("evidence") or {}
        p = ev.get("selection_noise_p") if ev else None
        if p is None:
            if ev:
                ev["selection_noise_p_adj"] = None
                ev["noise_gate"] = "unmeasured"
            r.setdefault("flags", []).append(
                "noise gate unmeasured: no league base rate for this line, so the streak cannot be "
                "separated from ordinary player quality"
            ) if ev else None
            continue
        adj = min(1.0, float(p) * m) if m else None
        ev["selection_noise_p_adj"] = None if adj is None else round(adj, 8)
        ev["noise_tests"] = m
        ev["noise_gate"] = "pass" if (adj is not None and adj < alpha) else "fail"
        if ev["noise_gate"] == "fail":
            r.setdefault("flags", []).append(
                f"noise gate FAILS after Bonferroni (raw p={p}, m={m}, adj={ev['selection_noise_p_adj']}): "
                "the streak is not distinguishable from screening many lines"
            )
    return {
        "method": "bonferroni",
        "alpha": alpha,
        "tests": m,
        "passed": sum(1 for r in measured if ((r.get("evidence") or {}).get("noise_gate") == "pass")),
        "failed": sum(1 for r in measured if ((r.get("evidence") or {}).get("noise_gate") == "fail")),
        "unmeasured": sum(1 for r in rows if not (r.get("evidence") or {}).get("selection_noise_p")),
        "null_hypothesis": (
            "league-average player at this exact line (base rate is league-scoped); NOT the "
            "player's own baseline — a pass means the streak is unusual for the league, not that "
            "this player beats his own history"
        ),
        "role": "diagnostic published beside the frozen S1 candidate flag; it does not change the rule",
    }


def build(path_capture: str = CAPTURE, logs_dir: str = LOGS_DIR) -> dict[str, Any]:
    capture = load_capture(path_capture)
    logs = load_logs(logs_dir)
    markets = capture.get("markets") or []
    prop_markets = [m for m in markets if m.get("kind") == "prop"]

    data_class = str(capture.get("data_class") or "")
    prices_allowed = data_class == "LIVE"

    built = streaks.build_rows(prop_markets, logs)

    # attach market prices (only from a LIVE capture) and seal provenance on each row
    by_ticker = {m.get("ticker"): m for m in prop_markets}
    for row in built["rows"]:
        market = by_ticker.get(row["market_ticker"]) or {}
        prob = (row.get("model") or {}).get("a_prob_clear")
        if prices_allowed:
            row["prices"]["kalshi"] = kalshi_prices_block(market, prob)
        else:
            row["prices"]["kalshi"] = None
            row["flags"].append(
                f"capture data_class={data_class or 'unknown'}: market prices refused (only LIVE captures may price rows)"
            )
        if market.get("api_market_url") and not row.get("source_url"):
            row["source_url"] = market["api_market_url"]

    for u in built["unmatched_markets"]:
        u["verified"] = False
        u["surface"] = "projection"

    card = streaks.build_parlay_card(built["rows"], logs)

    # provenance: market API URLs + capture doc provenance + per-game box scores
    prov = {p["url"]: p for p in built["provenance"]}
    for p in (capture.get("provenance") or []):
        url = p.get("url")
        if url and url not in prov:
            prov[url] = {"url": url, "retrieved_at": p.get("retrieved_at"), "sha256": p.get("sha256")}

    try:
        with open(PREREG) as f:
            prereg_doc = json.load(f)
        prereg_ref = {
            "strategy_id": prereg_doc.get("strategy_id"),
            "file": "prereg/S1_nine_of_ten.json",
            "sha256": prereg_doc.get("sha256"),
            "frozen_at": prereg_doc.get("frozen_at"),
        }
    except (OSError, json.JSONDecodeError):
        prereg_ref = {"strategy_id": "S1_nine_of_ten", "file": "prereg/S1_nine_of_ten.json",
                      "sha256": None, "frozen_at": None}

    noise_gate = apply_noise_gate(built["rows"])

    n_candidates = sum(1 for r in built["rows"] if r.get("status") == "candidate_9of10")
    doc = {
        "generated_at": _now(),
        "surface": "projection",
        "publishable_as_bet": False,
        "note": (
            "Projection surface only. The bet surface (docs/data/picks.json) stays gated: "
            "this board never mixes the two."
        ),
        "market_data_class": "LIVE (Kalshi demo public capture)" if prices_allowed
        else f"REFUSED (capture data_class={data_class or 'unknown'})",
        "market_capture": {
            "file": "docs/data/kalshi_sports.json",
            "data_class": capture.get("data_class"),
            "generated_at": capture.get("generated_at"),
            "sha256": _sha256_file(path_capture),
        },
        "log_data_class": "OBSERVED (official league box scores; per-row source_url + sha256)",
        "log_leagues_loaded": {k: len(v) for k, v in sorted(logs.items())},
        "prereg": prereg_ref,
        "columns": [
            "league", "game_date", "player", "line", "status",
            "clears_last10", "hit_rate", "wilson_95", "selection_noise_p", "streak_z_vs_base",
            "model_prob_a", "disagreement_z", "dk_price", "edge_vs_dk",
            "kalshi_yes_ask", "edge_vs_kalshi_ask", "flags", "source",
        ],
        "counts": {
            "prop_markets": len(prop_markets),
            "rows": len(built["rows"]),
            "candidates_9of10": n_candidates,
            "unmatched_markets": len(built["unmatched_markets"]),
            "parlay_cards": len(card.get("cards", [])),
        },
        "noise_gate": noise_gate,
        "rows": built["rows"],
        "unmatched_markets": built["unmatched_markets"],
        "parlay_card": card,
        "flags_legend": {
            "F-02": "no verified DraftKings feed: dk_price/edge_vs_dk stay blank; the beat-the-price gate cannot run",
            "F-06": "model/disagreement/luck cells stay blank when their verified inputs do not exist",
            "selection-noise": "P(>=k of 10 clears | league base rate) — a 9-of-10 streak alone is not an edge",
            "noise-gate": "Bonferroni-corrected selection-noise diagnostic; fail is published, never hidden",
            "estimator-B": "the disagreement headline needs two independent estimators; B has no verified team feed yet",
        },
        "methodology": {
            "rule": "candidate = cleared this exact line in >=9 of the last 10 appeared games (prereg S1, frozen)",
            "window": "last 10 games with the player appearing, strictly before the market's game date (no look-ahead)",
            "dnp": "DNP games are excluded from the window and counted, mirroring the frozen settlement rule (DNP = void)",
            "clear": "strike_type 'greater': cleared iff stat > floor_strike; range strikes are refused, never approximated",
            "selection_noise": (
                "selection_noise_p is the raw probability that a league-average player at this "
                "exact line clears >=k of 10; noise_gate applies a Bonferroni correction across "
                "every row that measured a p-value. Both are diagnostics: the frozen S1 rule "
                "alone decides candidate status (prereg/S1_nine_of_ten.json)."
            ),
            "parlay_pricing": "naive product printed beside the Gaussian-copula price at the shrunk phi rho of the legs' co-clear outcomes (G6)",
        },
        "provenance": [prov[k] for k in sorted(prov)],
    }
    return doc


def validate(doc: dict[str, Any]) -> list[str]:
    problems = []
    if not doc.get("generated_at"):
        problems.append("missing generated_at")
    if doc.get("surface") != "projection" or doc.get("publishable_as_bet") is not False:
        problems.append("board must be projection surface with publishable_as_bet=false")
    for r in doc.get("rows", []):
        if not r.get("source_url") and r.get("verified") is not False:
            problems.append(f"row {r.get('id')} has neither source_url nor a flag marker")
        p = r.get("prices") or {}
        if p.get("dk_price") is not None:
            problems.append(f"row {r.get('id')} fills dk_price — the DK column must stay blank (F-02)")
        if r.get("status") == "candidate_9of10":
            ev = r.get("evidence") or {}
            if not ev.get("sufficient") or (ev.get("clears") or 0) < 9:
                problems.append(f"row {r.get('id')} is a candidate without 9/10 sufficient evidence")
    card = doc.get("parlay_card") or {}
    for c in card.get("cards", []):
        if c.get("naive_prob") is None or c.get("rho_prob") is None:
            problems.append("parlay card entry missing one of the two required prices (G6)")
        if not c.get("rho_source"):
            problems.append("parlay card entry missing rho_source")
    return problems


def validate_committed(doc: dict[str, Any], capture_path: str = CAPTURE) -> list[str]:
    """Validate an already-written board against the exact capture bytes on disk.

    ``--check`` builds a fresh in-memory document.  This separate check is for the
    committed artifact: a board generated from an older capture must never be treated
    as current merely because its rows still pass the structural validator.
    """
    if not isinstance(doc, dict):
        return ["committed props board must be a JSON object"]
    problems = validate(doc)
    try:
        capture = load_capture(capture_path)
        expected_sha = _sha256_file(capture_path)
    except (OSError, json.JSONDecodeError) as exc:
        return problems + [f"cannot read capture for freshness check: {exc}"]
    if not isinstance(capture, dict):
        return problems + ["capture must be a JSON object"]
    market_capture = doc.get("market_capture") or {}
    if market_capture.get("sha256") != expected_sha:
        problems.append(
            "committed board capture SHA-256 does not match the current capture; rebuild required"
        )
    if market_capture.get("generated_at") != capture.get("generated_at"):
        problems.append(
            "committed board capture timestamp does not match the current capture; rebuild required"
        )
    if market_capture.get("data_class") != capture.get("data_class"):
        problems.append("committed board capture data_class does not match the current capture")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="build in memory and validate; do not write")
    mode.add_argument(
        "--check-committed", action="store_true",
        help="validate the existing --out file against the exact current capture; do not rebuild",
    )
    ap.add_argument("--capture", default=CAPTURE)
    ap.add_argument("--logs", default=LOGS_DIR)
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()

    if args.check_committed:
        try:
            with open(args.out) as f:
                committed = json.load(f)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"committed props board validation FAILED: cannot read {args.out}: {exc}")
            return 1
        problems = validate_committed(committed, args.capture)
        if problems:
            print("committed props board validation FAILED:")
            for p in problems:
                print("  -", p)
            return 1
        print(
            f"committed check ok: {committed['counts']['rows']} rows, "
            f"capture {committed['market_capture']['generated_at']} / "
            f"{committed['market_capture']['sha256'][:12]}…"
        )
        return 0

    doc = build(args.capture, args.logs)
    problems = validate(doc)
    if problems:
        print("props board validation FAILED:")
        for p in problems:
            print("  -", p)
        return 1
    if not args.check:
        with open(args.out, "w") as f:
            json.dump(doc, f, indent=1, sort_keys=False)
            f.write("\n")
        print(f"wrote {os.path.relpath(args.out, ROOT)}: "
              f"{doc['counts']['rows']} rows, {doc['counts']['candidates_9of10']} candidate(s), "
              f"{doc['counts']['parlay_cards']} parlay card(s)")
    else:
        print(f"check ok: {doc['counts']['rows']} rows, "
              f"{doc['counts']['candidates_9of10']} candidate(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
