"""Publish the standalone arena-775dff50 audit as flagged, source-linked evidence.

This reads only committed offline audit/report JSON. It does not fetch URLs, place
orders, authorize trading, or edit the shared site navigation/flagged generator.

Usage:
  python scripts/build_cluster_audit_page_775dff50.py
  python scripts/build_cluster_audit_page_775dff50.py --check
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "data" / "review"
OUT = ROOT / "docs" / "data"
BEFORE = REVIEW / "cluster_audit_775dff50_before.json"
AFTER = REVIEW / "cluster_audit_775dff50_after.json"
REPORT = ROOT / "data" / "marketlab" / "report.json"
NAMES = ("cluster_audit_775dff50_before.json",
         "cluster_audit_775dff50_after.json",
         "cluster_audit_775dff50_summary.json")
OFFICIAL_MARKETS = "https://demo-api.kalshi.co/trade-api/v2/markets"
FEE_SCHEDULE = "https://kalshi.com/docs/kalshi-fee-schedule.pdf"


def load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def canonical_sha(value: dict[str, Any]) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"),
                     ensure_ascii=False, allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def _comparison(before: dict, after: dict) -> list[dict]:
    b, a = before["coverage"], after["coverage"]
    rows = [
        ("Recorded trades", b["trades"], a["trades"], "rows",
         "Complete replay rows, not the truncated published sample."),
        ("Graded rows", b["graded"], a["graded"], "rows",
         "Recorded yes/no results; validity gates are separate."),
        ("Open rows", b["open"], a["open"], "rows",
         "Open rows carry no PnL; missing close evidence remains flagged."),
        ("Close-time violations", before["close_time_audit"]["count"],
         after["close_time_audit"]["count"], "rows",
         "Entries at/after recorded close or with invalid close evidence."),
        ("Recorded net PnL", before["totals"]["net_pnl_cents"],
         after["totals"]["net_pnl_cents"], "cents",
         "Recorded replay arithmetic after fees; not realized profitability."),
        ("Research passes", before["totals"]["research_pass_only"],
         after["totals"]["research_pass_only"], "strategies",
         "Independent diagnostic only; never trading authorization."),
        ("Trading authorizations", before["totals"]["trading_authorized"],
         after["totals"]["trading_authorized"], "strategies",
         "Must remain zero for this offline audit."),
    ]
    return [{"metric": metric, "before": old, "after": new, "unit": unit,
             "meaning": meaning, "before_evidence": f"data/{NAMES[0]}",
             "after_evidence": f"data/{NAMES[1]}", "official_source": OFFICIAL_MARKETS,
             "source_url": OFFICIAL_MARKETS}
            for metric, old, new, unit, meaning in rows]


def _strategies(after: dict) -> list[dict]:
    rows = []
    for strategy in after["strategies"]:
        counts = strategy["counts"]
        checks = strategy["independent_checks_not_frozen_gates"]
        rows.append({
            "strategy_id": strategy["strategy_id"], "status": strategy["status"],
            "trades": counts["all_trades"], "graded": counts["graded"],
            "open": counts["open"],
            "liquidity_checked_graded": counts["liquidity_checked_graded"],
            "liquidity_unverified_graded": counts["liquidity_unverified_graded"],
            "observation_unverified_graded": counts["observation_unverified_graded"],
            "fully_verified_graded": counts["fully_verified_graded"],
            "net_pnl_cents": strategy["all_recorded_graded"]["net_pnl_cents"],
            "verified_subset_net_pnl_cents": strategy["liquidity_checked_only"]["net_pnl_cents"],
            "preclose_evidence": checks["preclose_evidence"],
            "settlement_observation": checks["settlement_observation"],
            "provenance": checks["provenance"],
            "verified_sample": checks["verified_sample"],
            "cluster_ci": checks["verified_cluster_ci"],
            "bonferroni_ci": checks["verified_bonferroni_ci"],
            "trading_authorized": strategy["trading_authorized"],
            "publishable_as_bet": strategy["publishable_as_bet"],
            "official_source": strategy["source_url"],
            "source_url": strategy["source_url"],
            "fee_schedule": strategy["fee_schedule_url"],
            "evidence": f"data/{NAMES[1]}",
        })
    return rows


def build_summary(before: dict, after: dict, report: dict) -> dict:
    fingerprint = before["source"].get("inputs_fingerprint")
    if fingerprint != after["source"].get("inputs_fingerprint"):
        raise ValueError("before/after audits do not share an inputs fingerprint")
    if not isinstance(fingerprint, str) or not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
        raise ValueError("inputs fingerprint must be 64 lowercase hexadecimal characters")
    if fingerprint != report.get("inputs_fingerprint"):
        raise ValueError("after audit and current report do not share an inputs fingerprint")
    for label, audit in (("before", before), ("after", after)):
        code_hash = audit["source"].get("replay_code_sha256")
        if not isinstance(code_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", code_hash):
            raise ValueError(f"{label} replay code SHA-256 must be 64 lowercase hexadecimal characters")
    for key in ("trades", "graded", "open"):
        if after["coverage"].get(key) != report["totals"].get(key):
            raise ValueError(f"after audit and current report disagree on {key}")
    if after["trading_authorized"] or after["publishable_as_bet"]:
        raise ValueError("audit must not authorize trading or publishing bets")
    irregularities = [dict(item, evidence=f"data/{NAMES[1]}")
                      for item in after.get("irregularities", [])]
    total_trades = report["totals"]["trades"]
    published_trades = len(report.get("trades", []))
    if report.get("trades_truncated"):
        irregularities.append({
            "id": "REPORT-001", "severity": "medium",
            "count": total_trades - published_trades,
            "detail": f"Published report contains {published_trades} of {total_trades} trades; full audit uses the complete replay.",
            "next_step": "Use the complete replay for calculations; do not treat the displayed sample as the population.",
            "source_url": OFFICIAL_MARKETS, "evidence": "data/market_lab.json",
        })
    irregularities.append({
        "id": "REPORT-002", "severity": "medium", "count": 1,
        "detail": "G5 concentration uses positive topic net PnL as its denominator, not gross absolute PnL; read it as positive-PnL concentration only.",
        "next_step": "Pre-register any denominator change before future bets; no frozen gate was changed in this audit.",
        "source_url": OFFICIAL_MARKETS, "evidence": "data/market_lab.json",
    })
    observation = after.get("settlement_observation_audit", {})
    return {
        "schema": "cluster-audit-page/1",
        "generated_at": after["generated_at"],
        "data_class": "FLAGGED",
        "title": "Flagged for Review — independent cluster audit 775dff50",
        "policy": "Recorded demo replay evidence only. No order, fill, profit, or betting authorization is claimed. Blank/unverified values are not zero.",
        "trading_authorized": False,
        "publishable_as_bet": False,
        "inputs_fingerprint": after["source"].get("inputs_fingerprint"),
        "coverage": after["coverage"],
        "totals": after["totals"],
        "official_sources": [OFFICIAL_MARKETS, FEE_SCHEDULE],
        "source_note": "Official URLs identify the recorded evidence; this offline page builder did not re-fetch them. Derived values link to the complete audit JSON.",
        "evidence": [
            {"file": NAMES[0], "url": f"data/{NAMES[0]}",
             "source_url": OFFICIAL_MARKETS, "sha256": canonical_sha(before)},
            {"file": NAMES[1], "url": f"data/{NAMES[1]}",
             "source_url": OFFICIAL_MARKETS, "sha256": canonical_sha(after)},
            {"file": "market_lab.json", "url": "data/market_lab.json",
             "source_url": OFFICIAL_MARKETS, "sha256": canonical_sha(report)},
        ],
        "comparison": _comparison(before, after),
        "strategies": _strategies(after),
        "observation": observation,
        "irregularities": irregularities,
        "methodology_notes": [
            "UTC-entry-day cluster bootstrap resamples whole days; it does not prove event-level independence.",
            "Verified-subset metrics require recorded ask depth >=1 and a result observation strictly after entry; they are not a reweighting of unverified fills.",
            "G5 in the original report uses positive topic net PnL, not gross absolute PnL; the independent audit reports its own diagnostics separately.",
            "Team luck is blank/UNVERIFIED because no verified team mapping is present; no team or causal attribution is inferred.",
        ],
        "questions": [
            {"id": "Q-CLOSE", "question": f"Can the {after['close_time_audit']['missing_close_rows']:,} open rows without close evidence be supplemented with timestamped official market records?",
             "source_url": OFFICIAL_MARKETS, "evidence": f"data/{NAMES[1]}"},
            {"id": "Q-LIQUIDITY", "question": "Can missing ask-depth evidence be recovered before any fill is called executable?",
             "source_url": OFFICIAL_MARKETS, "evidence": f"data/{NAMES[1]}"},
            {"id": "Q-TEAM", "question": "What verified mapping would permit team-level luck and home-court measurements?",
             "source_url": OFFICIAL_MARKETS, "evidence": f"data/{NAMES[1]}"},
            {"id": "Q-CONNECTORS", "question": "How should the GitHub-only instruction be reconciled with the requested Supabase/Vercel/Linear/Notion/Google connector suite?",
             "source_url": "https://github.com/itchywonton558-del/Zencoryx3", "evidence": "data/cluster_audit_775dff50_summary.json"},
            {"id": "Q-KEY", "question": "Has the chat-exposed Kalshi signing key been rotated before any account use?",
             "source_url": "https://github.com/itchywonton558-del/Zencoryx3", "evidence": "data/cluster_audit_775dff50_summary.json"},
        ],
        "limitations": after.get("limitations", []) + [
            "No connected-app writes were made: the user's GitHub-only instruction conflicts with the requested connector suite; this requires explicit reconciliation.",
            "The chat-supplied Kalshi private key was not used or persisted and is treated as exposed; rotation is required before account use.",
            "Shared navigation was not edited; the final integrator must add this standalone page to navigation and recheck all links.",
        ],
    }


def render_documents(before: dict, after: dict, report: dict) -> dict[str, str]:
    summary = build_summary(before, after, report)
    values = (before, after, summary)
    return {name: json.dumps(value, indent=1, ensure_ascii=False, allow_nan=False) + "\n"
            for name, value in zip(NAMES, values)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare without writing")
    args = parser.parse_args(argv)
    documents = render_documents(load(BEFORE), load(AFTER), load(REPORT))
    if args.check:
        stale = [name for name, text in documents.items()
                 if not (OUT / name).exists() or (OUT / name).read_text(encoding="utf-8") != text]
        if stale:
            print(json.dumps({"ok": False, "stale": stale}), file=sys.stderr)
            return 1
        print(json.dumps({"ok": True, "stale": False, "files": list(NAMES)}))
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    for name, text in documents.items():
        (OUT / name).write_text(text, encoding="utf-8")
    print(json.dumps({"ok": True, "files": [str(OUT / name) for name in NAMES]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
