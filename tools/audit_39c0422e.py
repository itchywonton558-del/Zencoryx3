#!/usr/bin/env python3
"""Offline, redacted audit for the arena-39c0422e changed surfaces.

This tool makes no network calls and prints no credential material. It is a
changed-surface audit, not proof that every historical repository line or external
official source has been independently verified.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.demo_relay_evidence import accepted_order

PEM_BLOCK = re.compile(
    r"^-----BEGIN ([A-Z ]*PRIVATE KEY)-----\r?\n.*?^-----END \1-----\r?$",
    re.MULTILINE | re.DOTALL,
)
# Assembled in tests too, so this source does not itself become a marker hit.
ED25519_PKCS8_PREFIX = "MC4CAQAwBQYDK2Vw" + "BCIEI"
OFFICIAL_REFERENCES_NOT_FETCHED = [
    "https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json",
    "https://docs.kalshi.com/getting_started/api_keys",
    "https://docs.kalshi.com/api-reference/orders/create-order-v2",
    "https://external-api.demo.kalshi.co/trade-api/v2",
]


def secret_markers_in_text(text: str) -> dict[str, int]:
    """Return marker counts only; never return the matched key material."""
    return {
        "literal_pem_blocks": len(PEM_BLOCK.findall(text)),
        "ed25519_pkcs8_prefix_markers": text.count(ED25519_PKCS8_PREFIX),
    }


def scan_tracked_files(root: Path) -> list[dict[str, Any]]:
    tracked = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=root, text=True
    ).splitlines()
    hits: list[dict[str, Any]] = []
    for name in tracked:
        path = root / name
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        counts = secret_markers_in_text(text)
        if any(counts.values()):
            hits.append({"path": name, **counts})
    return hits


def relay_artifact_summary(root: Path) -> dict[str, Any]:
    modes: dict[str, int] = {}
    legacy_candidates = 0
    strict_accepted = 0
    files = 0
    for path in sorted((root / "data/demo_exec").glob("e6a93597_dispatch_*.json")):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        files += 1
        mode = str(document.get("mode") or "missing")
        modes[mode] = modes.get(mode, 0) + 1
        relay = document.get("relay_result") or {}
        ordered = relay.get("ordered") if isinstance(relay, dict) else None
        if isinstance(ordered, dict) and ordered.get("ticker"):
            legacy_candidates += 1
        if accepted_order(document):
            strict_accepted += 1
    return {
        "files": files,
        "modes": modes,
        "legacy_ordered_candidates": legacy_candidates,
        "strict_accepted_orders": strict_accepted,
        "basis": "offline committed artifacts; acceptance is not fill or profitability evidence",
    }


def workflow_checks(root: Path) -> dict[str, Any]:
    text = (root / ".github/workflows/e6a93597-relay.yml").read_text(encoding="utf-8")
    commit_step = text.split("- name: Commit evidence [skip ci]", 1)[-1]
    checks = {
        "guarded_cycle_cli": "python3 tools/demo_relay_evidence.py cycle" in text,
        "relay_token_from_actions_secrets": "RELAY_TOKEN: ${{ secrets.RELAY_TOKEN" in text,
        "legacy_get_execute_removed": 'echo "GET $URL"' not in text and 'URL="${BASE}?action=execute' not in text,
        "strict_order_classifier_used": "accepted_order(doc)" in text,
        "official_settlement_withheld": 'rec["settled"] = False' in text,
        "rebase_conflict_not_masked": 'git pull --rebase origin "${GITHUB_REF_NAME}" || true' not in commit_step,
    }
    return {"ok": all(checks.values()), "checks": checks}


def nba_checks(root: Path) -> dict[str, Any]:
    text = (root / "pipeline/collectors/nba_cdn.py").read_text(encoding="utf-8")
    checks = {
        "clock_injection": "now_fn=None" in text and "now_fn() if now_fn is not None" in text,
        "future_timestamps_rejected": "fresh = 0 <= age_h <= MAX_SCHEDULE_AGE_H" in text,
        "timezone_required": "meta.time must include a timezone" in text,
    }
    return {"ok": all(checks.values()), "checks": checks}


def demo_summary_observation(root: Path) -> dict[str, Any]:
    path = root / "data/demo/summary.json"
    summary = json.loads(path.read_text(encoding="utf-8"))
    minimum = summary.get("gate_min_settled")
    settled = summary.get("settled_total")
    gate_status = summary.get("gate_status")
    gate_consistent = (
        type(minimum) is int
        and type(settled) is int
        and minimum > 0
        and settled >= 0
        and (
            (settled < minimum and str(gate_status).startswith("insufficient sample"))
            or (settled >= minimum and gate_status == "pass")
        )
    )
    probe = summary.get("probe") or {}
    auth_ok = probe.get("auth_ok")
    auth_consistent = type(auth_ok) is bool and (
        not auth_ok
        or (
            probe.get("reachable") is True
            and probe.get("http_status") == 200
            and probe.get("auth_status") == 200
            and probe.get("auth_error") is None
        )
    )
    portfolio_rows = (summary.get("portfolio") or {}).get("positions") or []
    open_total = summary.get("open_total")
    warnings = []
    if isinstance(open_total, int) and len(portfolio_rows) != open_total:
        warnings.append({
            "code": "position_scope_requires_review",
            "detail": "portfolio position rows and strategy open_total differ; scope is not inferred",
            "portfolio_position_rows": len(portfolio_rows),
            "artifact_open_total": open_total,
        })
    return {
        "artifact_generated_at": summary.get("generated_at"),
        "artifact_settled_total": settled,
        "artifact_open_total": open_total,
        "artifact_gate_status": gate_status,
        "artifact_probe_auth_ok": auth_ok,
        "artifact_net_pnl_usd_settled_not_recomputed": summary.get("net_pnl_usd_settled"),
        "gate_consistent": gate_consistent,
        "auth_proof_consistent": auth_consistent,
        "warnings": warnings,
        "verification": "committed artifact observation only; account values and PnL were not independently recomputed",
    }


def run_audit(root: Path = ROOT) -> dict[str, Any]:
    secret_hits = scan_tracked_files(root)
    workflow = workflow_checks(root)
    nba = nba_checks(root)
    demo = demo_summary_observation(root)
    return {
        "audit": "arena-39c0422e changed-surface offline audit",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "network_calls": 0,
        "credential_values_output": False,
        "ok": not secret_hits and workflow["ok"] and nba["ok"] and demo["gate_consistent"] and demo["auth_proof_consistent"],
        "secret_marker_hits_redacted": secret_hits,
        "workflow": workflow,
        "nba": nba,
        "relay_artifacts": relay_artifact_summary(root),
        "demo_summary": demo,
        "official_references_not_fetched": OFFICIAL_REFERENCES_NOT_FETCHED,
        "scope_limit": "No external official page was fetched; no whole-repository or profitability verification is claimed.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    report = run_audit(args.root.resolve())
    rendered = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
