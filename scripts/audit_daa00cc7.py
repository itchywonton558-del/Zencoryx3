#!/usr/bin/env python3
"""Offline decision-readiness and publication-integrity audit for arena-daa00cc7.

Stdlib only; no network, credentials, connected apps, order endpoints, or writes to
inputs. Every reported value comes from bytes read in this run or reproducible
arithmetic over those bytes. Missing/malformed evidence stays null and flagged.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote
import zipfile

SCHEMA = "zencoryx.daa00cc7.audit/v1"
SNAPSHOT_FORMAT = "zencoryx.daa00cc7.input-snapshot/v1"
SNAPSHOT_PATH = "data/review/daa00cc7/input_snapshot.zip"
SNAPSHOT_MANIFEST = "snapshot-manifest.json"
MAX_SNAPSHOT_UNCOMPRESSED = 64 * 1024 * 1024
SESSION = "arena-daa00cc7"
BRANCH = "arena/daa00cc7-zencoryx3"
REPO = "https://github.com/itchywonton558-del/Zencoryx3"
ROOT = Path(__file__).resolve().parents[1]
HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
SECRET_RE = re.compile(r"secrets\.([A-Za-z_][A-Za-z0-9_]*)")
ORDER_RE = re.compile(
    r"portfolio/(?:events/)?orders|place_order|demo_live\s+place|"
    r"--allow-demo-orders|runExecute|relay/execute\.js|demo_trade_run\.py|"
    r"demo_cycle|src\.paper\.trader",
    re.I,
)
MAIN_GUARD_RE = re.compile(
    r"github\.ref(?:_name)?\s*==\s*['\"](?:refs/heads/)?main['\"]"
)
MUTABLE_REF_RE = re.compile(r"ref\s*:\s*\$\{\{\s*github\.ref_name\s*\}\}")
TRIGGER_RE = re.compile(r"^\s*(schedule|workflow_dispatch|pull_request_target|pull_request|push)\s*:", re.M)
INPUT_PATHS = (
    "README.md",
    "artifacts/site_check.json",
    "data/demo/summary.json",
    "data/demo/trades.jsonl",
    "data/marketlab/report.json",
    "data/review/decision_readiness_2026-12-18.json",
    "data/review/daa00cc7/auth_result.json",
    "data/review/daa00cc7/baseline_tests.json",
    "docs/data/picks.json",
    "docs/data/projections.json",
    "docs/data/morning_props.json",
    "docs/data/kalshi_sports.json",
    "docs/data/live_console.json",
    "docs/data/time_price_robustness.json",
    "scripts/kalshi_readonly_auth_check.py",
    "scripts/kalshi_auth_check.py",
    ".github/workflows/kalshi_readonly_auth.yml",
    ".github/workflows/kalshi_auth_check.yml",
    "scripts/audit_daa00cc7.py",
)
OFFICIAL_REFERENCES = (
    {
        "name": "Kalshi API keys and signing",
        "url": "https://docs.kalshi.com/getting_started/api_keys",
        "use": "Manual review of Ed25519 authentication and signing boundaries; not fetched by this offline auditor.",
    },
    {
        "name": "Kalshi demo REST API",
        "url": "https://external-api.demo.kalshi.co/trade-api/v2",
        "use": "Official demo endpoint referenced by committed artifacts; not fetched by this auditor.",
    },
    {
        "name": "GitHub Actions workflow syntax",
        "url": "https://docs.github.com/actions/writing-workflows/workflow-syntax-for-github-actions",
        "use": "Manual review of triggers, permissions, refs and secrets; not fetched by this auditor.",
    },
    {
        "name": "GitHub Actions security hardening",
        "url": "https://docs.github.com/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions",
        "use": "Manual review of secret exposure and untrusted-input risks; not fetched by this auditor.",
    },
    {
        "name": "DraftKings sportsbook",
        "url": "https://sportsbook.draftkings.com/",
        "use": "Manual-review pointer only; no DraftKings price was retrieved or inferred.",
    },
)


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def decimal_value(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def decimal_string(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def git_head(root: Path) -> str | None:
    try:
        value = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True,
            capture_output=True, check=True, timeout=10,
        ).stdout.strip()
        return value if HEX40.fullmatch(value) else None
    except (OSError, subprocess.SubprocessError):
        return None


def repo_url(path: str, commit: str | None) -> str:
    """Return a safe GitHub manual-review URL; never accept traversal or controls."""
    if (not isinstance(path, str) or not path or path.startswith("/") or
            any(ord(c) < 32 for c in path) or ".." in path.split("/")):
        return REPO
    encoded = "/".join(quote(part, safe="") for part in path.split("/"))
    if commit and HEX40.fullmatch(commit):
        kind = "tree" if path.endswith("/") else "blob"
        return f"{REPO}/{kind}/{commit}/{encoded}"
    return f"{REPO}/blob/{quote(BRANCH, safe='/')}/{encoded}"


def documentation_counts(root: Path) -> dict[str, Any]:
    """Count the complete published universe used by the shared site checker.

    The DAA page and payload already exist when a report is regenerated, so including
    them is deterministic. The exact-rebuild test rejects a report pinned before those
    files existed. Like-for-like counts also avoid a permanent mismatch with the shared
    site-check artifact, which includes every standalone session page and data file.
    """
    root = root.resolve()
    pages = [path.relative_to(root).as_posix() for path in (root / "docs").glob("*.html")]
    data_files = [
        path.relative_to(root).as_posix() for path in (root / "docs" / "data").glob("*.json")
    ]
    return {
        "pages": len(pages), "data_files": len(data_files),
        "scope": "all top-level docs/*.html and docs/data/*.json, including every session output",
    }


def http_calls(text: str) -> tuple[list[dict[str, Any]], str | None]:
    """Statically inventory requests.<method> calls and redirect keywords."""
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        return [], f"SyntaxError:{exc.msg}"
    calls: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if not isinstance(node.func.value, ast.Name) or node.func.value.id != "requests":
            continue
        keywords: dict[str, Any] = {}
        for keyword in node.keywords:
            if keyword.arg and isinstance(keyword.value, ast.Constant):
                keywords[keyword.arg] = keyword.value.value
        calls.append({
            "method": node.func.attr.lower(),
            "line": node.lineno,
            "allow_redirects": keywords.get("allow_redirects"),
            "timeout_present": "timeout" in keywords,
        })
    return sorted(calls, key=lambda row: row["line"]), None


class Audit:
    def __init__(self, root: Path, commit: str | None, generated_at: str):
        self.root = root
        self.commit = commit
        self.generated_at = generated_at
        self.checks: list[dict[str, Any]] = []
        self.workflow_findings: list[dict[str, Any]] = []
        self.errors: list[dict[str, str]] = []
        self._bytes: dict[str, bytes | None] = {}
        self._json: dict[str, Any] = {}
        self._json_loaded: set[str] = set()
        self._text: dict[str, str | None] = {}

    def path(self, relative: str) -> Path:
        candidate = (self.root / relative).resolve()
        try:
            candidate.relative_to(self.root.resolve())
        except ValueError:
            raise ValueError(f"unsafe input path: {relative}")
        return candidate

    def bytes(self, relative: str) -> bytes | None:
        if relative not in self._bytes:
            try:
                self._bytes[relative] = self.path(relative).read_bytes()
            except (OSError, ValueError) as exc:
                self._bytes[relative] = None
                self.errors.append({"path": relative, "error": type(exc).__name__})
        return self._bytes[relative]

    def text(self, relative: str) -> str | None:
        if relative not in self._text:
            data = self.bytes(relative)
            if data is None:
                self._text[relative] = None
            else:
                try:
                    self._text[relative] = data.decode("utf-8")
                except UnicodeDecodeError:
                    self._text[relative] = None
                    self.errors.append({"path": relative, "error": "UnicodeDecodeError"})
        return self._text[relative]

    def json(self, relative: str) -> Any:
        if relative not in self._json_loaded:
            self._json_loaded.add(relative)
            data = self.bytes(relative)
            if data is None:
                self._json[relative] = None
            else:
                try:
                    self._json[relative] = json.loads(data)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    self._json[relative] = None
                    self.errors.append({"path": relative, "error": "InvalidJSON"})
        return self._json[relative]

    def url(self, path: str) -> str:
        return repo_url(path, self.commit)

    def add(self, check_id: str, title: str, status: str, severity: str,
            observed: Any, expected: str, recommendation: str,
            paths: list[str] | tuple[str, ...] = (), official_url: str | None = None) -> None:
        urls = [self.url(path) for path in paths]
        if official_url:
            urls.append(official_url)
        urls = list(dict.fromkeys(urls))
        self.checks.append({
            "id": check_id,
            "title": title,
            "status": status,
            "severity": severity,
            "observed": observed,
            "expected": expected,
            "recommendation": recommendation,
            "source_url": urls[0] if urls else REPO,
            "source_urls": urls,
            "value_origin": "committed bytes + reproducible local arithmetic",
        })

    def manifest(self, paths: set[str]) -> list[dict[str, Any]]:
        rows = []
        for relative in sorted(paths):
            data = self.bytes(relative)
            rows.append({
                "path": relative,
                "sha256": sha256_bytes(data) if data is not None else None,
                "bytes": len(data) if data is not None else None,
                "available": data is not None,
                "source_url": self.url(relative),
            })
        return rows


def audit_readme(a: Audit, manifest_paths: set[str]) -> None:
    text = a.text("README.md")
    summary = a.json("data/demo/summary.json")
    trades_text = a.text("data/demo/trades.jsonl")
    rows = []
    if trades_text is not None:
        for line in trades_text.splitlines():
            if not line.strip():
                continue
            try:
                value = json.loads(line)
                if isinstance(value, dict):
                    rows.append(value)
            except json.JSONDecodeError:
                a.errors.append({"path": "data/demo/trades.jsonl", "error": "InvalidJSONL"})
                break
    order_id_rows = sum(
        bool(isinstance(row.get("order"), dict) and row["order"].get("order_id"))
        for row in rows
    )
    claim_found = bool(text and re.search(r"\bno demo orders\b", text, re.I))
    observed = {
        "unqualified_no_demo_orders_claim_found": claim_found,
        "committed_trade_rows": len(rows) if trades_text is not None else None,
        "committed_rows_with_order_id": order_id_rows if trades_text is not None else None,
        "summary_trades_total": summary.get("trades_total") if isinstance(summary, dict) else None,
        "summary_generated_at": summary.get("generated_at") if isinstance(summary, dict) else None,
        "summary_data_class": summary.get("data_class") if isinstance(summary, dict) else None,
    }
    contradicted = claim_found and order_id_rows > 0
    a.add(
        "DAA-README-DEMO", "README demo-order statement vs committed evidence",
        "fail" if contradicted else ("pass" if text is not None and trades_text is not None else "unverified"),
        "high" if contradicted else "info", observed,
        "Operational documentation must be scoped by tree/date and must not deny recorded order IDs.",
        "Update or qualify the README through its owner; preserve the historical artifact and do not infer current account state.",
        ("README.md", "data/demo/summary.json", "data/demo/trades.jsonl"),
    )

    try:
        counts = documentation_counts(a.root)
        actual_pages = counts["pages"]
    except OSError:
        counts = {"scope": "unavailable"}
        actual_pages = None
    match = re.search(r"\b(twenty|\d+)\s+pages\s+under\s+`docs/`", text or "", re.I)
    stated = None
    if match:
        stated = 20 if match.group(1).lower() == "twenty" else int(match.group(1))
    mismatch = stated is not None and actual_pages is not None and stated != actual_pages
    a.add(
        "DAA-README-PAGES", "README published-page count",
        "fail" if mismatch else ("pass" if match and actual_pages is not None else "review"),
        "medium" if mismatch else "info",
        {"stated_pages": stated, "actual_top_level_docs_html": actual_pages, "claim_found": bool(match),
         "count_scope": counts.get("scope")},
        "A current count claim must equal the number of top-level docs/*.html files or be explicitly historical/scoped.",
        "Replace hard-coded counts with generated status or label the count as a historical scaffold.",
        ("README.md", "docs/"),
    )
    manifest_paths.update(("README.md", "data/demo/summary.json", "data/demo/trades.jsonl"))


def audit_site_check(a: Audit, manifest_paths: set[str]) -> None:
    report = a.json("artifacts/site_check.json")
    try:
        counts = documentation_counts(a.root)
        pages = counts["pages"]
        data_files = counts["data_files"]
    except OSError:
        counts = {"scope": "unavailable"}
        pages = data_files = None
    checks = report.get("checks", {}) if isinstance(report, dict) else {}
    if not isinstance(checks, dict):
        checks = {}
    observed = {
        "artifact_checked_at": report.get("checked_at") if isinstance(report, dict) else None,
        "artifact_ok": report.get("ok") if isinstance(report, dict) else None,
        "artifact_pages": report.get("pages") if isinstance(report, dict) else None,
        "actual_pages": pages,
        "artifact_data_files": checks.get("data_files") if isinstance(checks, dict) else None,
        "actual_data_files": data_files,
        "count_scope": counts.get("scope"),
    }
    comparable = isinstance(report, dict) and pages is not None and data_files is not None
    mismatch = comparable and (
        report.get("pages") != pages or checks.get("data_files") != data_files
    )
    a.add(
        "DAA-SITE-CHECK-DRIFT", "Saved site-check coverage vs current files",
        "fail" if mismatch else ("pass" if comparable else "unverified"),
        "high" if mismatch else "info", observed,
        "A saved ok artifact must describe the same page/data universe or be labeled as an older snapshot.",
        "Regenerate and atomically commit the site-check artifact after integrating new pages/data; historical ok is not current proof.",
        ("artifacts/site_check.json", "docs/", "docs/data/"),
    )
    manifest_paths.add("artifacts/site_check.json")


def audit_replay_drift(a: Audit, manifest_paths: set[str]) -> None:
    prior = a.json("data/review/decision_readiness_2026-12-18.json")
    current = a.json("data/marketlab/report.json")
    prior_summary = prior.get("summary", {}) if isinstance(prior, dict) else {}
    totals = current.get("totals", {}) if isinstance(current, dict) else {}
    if not isinstance(prior_summary, dict):
        prior_summary = {}
    if not isinstance(totals, dict):
        totals = {}
    mapping = {
        "replay_trades": "trades",
        "replay_graded": "graded",
        "replay_open": "open",
        "replay_net_pnl_cents": "net_pnl_cents",
        "replay_roi": "roi",
        "promising_strategies": "promising",
        "robust_strategies": "robust",
    }
    differences = []
    for old_key, new_key in mapping.items():
        old = prior_summary.get(old_key)
        new = totals.get(new_key)
        if old != new:
            differences.append({"field": old_key, "prior": old, "current": new})
    observed = {
        "prior_snapshot": prior_summary.get("latest_replay_snapshot") if isinstance(prior_summary, dict) else None,
        "current_generated_at": current.get("generated_at") if isinstance(current, dict) else None,
        "differences": differences,
        "current_promising": totals.get("promising") if isinstance(totals, dict) else None,
        "current_robust": totals.get("robust") if isinstance(totals, dict) else None,
        "prior_decision": prior.get("decision") if isinstance(prior, dict) else None,
    }
    available = isinstance(prior, dict) and isinstance(current, dict)
    a.add(
        "DAA-REPLAY-SNAPSHOT", "Earlier decision-readiness replay vs latest committed replay",
        "review" if available and differences else ("pass" if available else "unverified"),
        "high" if differences else "info", observed,
        "Historical snapshots must be labeled; current decisions must use the latest pinned input fingerprint.",
        "Keep the earlier report as history and regenerate decision-readiness from current pinned inputs before reuse; do not rewrite frozen strategies after seeing outcomes.",
        ("data/review/decision_readiness_2026-12-18.json", "data/marketlab/report.json"),
    )
    manifest_paths.update(("data/review/decision_readiness_2026-12-18.json", "data/marketlab/report.json"))


def audit_console(a: Audit, manifest_paths: set[str]) -> None:
    capture = a.json("docs/data/kalshi_sports.json")
    console = a.json("docs/data/live_console.json")
    capture_counts = capture.get("counts", {}) if isinstance(capture, dict) else {}
    console_counts = console.get("counts", {}) if isinstance(console, dict) else {}
    mapping = {
        "markets": "markets_published",
        "history_points": "history_points",
        "jumps": "jumps",
        "resolutions": "resolutions",
    }
    count_rows = []
    for console_key, capture_key in mapping.items():
        left = console_counts.get(console_key) if isinstance(console_counts, dict) else None
        right = capture_counts.get(capture_key) if isinstance(capture_counts, dict) else None
        count_rows.append({"field": console_key, "console": left, "capture": right, "match": left == right})
    capture_ts = capture.get("generated_at") if isinstance(capture, dict) else None
    console_capture_ts = console.get("capture_generated_at") if isinstance(console, dict) else None
    matches = console_capture_ts == capture_ts and all(row["match"] for row in count_rows)
    available = isinstance(capture, dict) and isinstance(console, dict)
    a.add(
        "DAA-CONSOLE-LINEAGE", "Live console capture timestamp and count lineage",
        "pass" if available and matches else ("fail" if available else "unverified"),
        "info" if matches else "high",
        {"capture_generated_at": capture_ts, "console_capture_generated_at": console_capture_ts,
         "console_generated_at": console.get("generated_at") if isinstance(console, dict) else None,
         "counts": count_rows},
        "Derived console must identify the exact capture and preserve its published counts.",
        "Rebuild the console atomically from the current capture; do not mix captures or silently carry forward derived demo fields.",
        ("docs/data/kalshi_sports.json", "docs/data/live_console.json"),
    )
    manifest_paths.update(("docs/data/kalshi_sports.json", "docs/data/live_console.json"))


def audit_time_price(a: Audit, manifest_paths: set[str]) -> list[dict[str, Any]]:
    doc = a.json("docs/data/time_price_robustness.json")
    inputs = doc.get("inputs", {}) if isinstance(doc, dict) else {}
    rows = []
    if isinstance(inputs, dict):
        for name, meta in sorted(inputs.items()):
            if not isinstance(meta, dict) or not isinstance(meta.get("path"), str):
                rows.append({"name": name, "path": None, "expected_sha256": None,
                             "actual_sha256": None, "match": False, "error": "invalid metadata"})
                continue
            path = meta["path"]
            data = a.bytes(path)
            actual = sha256_bytes(data) if data is not None else None
            expected = meta.get("sha256")
            rows.append({
                "name": name, "path": path, "expected_sha256": expected,
                "actual_sha256": actual,
                "match": bool(actual and isinstance(expected, str) and actual == expected),
                "source_url": a.url(path),
            })
            manifest_paths.add(path)
    available = isinstance(doc, dict) and bool(rows)
    matches = available and all(row["match"] for row in rows)
    a.add(
        "DAA-TIME-PRICE-HASHES", "Time–price robustness document input fingerprints",
        "pass" if matches else ("fail" if available else "unverified"),
        "info" if matches else "high",
        {"generated_at": doc.get("generated_at") if isinstance(doc, dict) else None,
         "data_class": doc.get("data_class") if isinstance(doc, dict) else None,
         "inputs": rows},
        "Every declared input SHA-256 must match the bytes used for the published document.",
        "Preserve the original raw inputs or regenerate through the owning study with a new frozen preflight; never rewrite thresholds after outcomes.",
        ("docs/data/time_price_robustness.json",),
    )
    manifest_paths.add("docs/data/time_price_robustness.json")
    return rows


def load_jsonl(a: Audit, path: str) -> list[dict[str, Any]] | None:
    text = a.text(path)
    if text is None:
        return None
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            a.errors.append({"path": path, "error": "InvalidJSONL"})
            return None
        if not isinstance(value, dict):
            a.errors.append({"path": path, "error": "NonObjectJSONL"})
            return None
        rows.append(value)
    return rows


def audit_demo(a: Audit, manifest_paths: set[str]) -> dict[str, Any]:
    summary = a.json("data/demo/summary.json")
    rows = load_jsonl(a, "data/demo/trades.jsonl")
    if not isinstance(summary, dict) or rows is None:
        a.add("DAA-DEMO-ARITHMETIC", "Committed demo artifact arithmetic", "unverified", "high",
              {"summary_available": isinstance(summary, dict), "trade_rows_available": rows is not None},
              "Summary and row-level artifact must both parse before reconciliation.",
              "Supply parseable committed evidence; leave account verification and PnL blank meanwhile.",
              ("data/demo/summary.json", "data/demo/trades.jsonl"))
        return {}
    statuses = Counter(str(row.get("status")) for row in rows)
    settled = [row for row in rows if row.get("status") == "settled"]
    pnl_values = [decimal_value(row.get("pnl_usd")) for row in settled]
    net = sum((value for value in pnl_values if value is not None), Decimal("0"))
    net_complete = all(value is not None for value in pnl_values)
    summary_net = decimal_value(summary.get("net_pnl_usd_settled"))
    positive = sum(value is not None and value > 0 for value in pnl_values)
    arithmetic_match = (
        net_complete and summary_net == net and summary.get("won") == positive
        and summary.get("trades_total") == len(rows)
        and summary.get("settled_total") == len(settled)
    )
    a.add(
        "DAA-DEMO-ARITHMETIC", "Committed demo settled-row arithmetic",
        "pass" if arithmetic_match else "fail", "info" if arithmetic_match else "high",
        {"row_count": len(rows), "summary_trades_total": summary.get("trades_total"),
         "status_counts": dict(sorted(statuses.items())),
         "settled_rows": len(settled), "summary_settled_total": summary.get("settled_total"),
         "computed_settled_pnl_usd": decimal_string(net) if net_complete else None,
         "summary_net_pnl_usd_settled": decimal_string(summary_net),
         "computed_positive_pnl_rows": positive, "summary_won": summary.get("won"),
         "account_verified": False,
         "note": "Local arithmetic over a committed historical artifact only; not a current account statement or profitability proof."},
        "Row count, settled count, net and win count must reconcile exactly; account verification remains separate.",
        "Reconcile order/fill/settlement IDs to fresh read-only account endpoints before using performance for promotion.",
        ("data/demo/summary.json", "data/demo/trades.jsonl"),
        "https://external-api.demo.kalshi.co/trade-api/v2",
    )
    resting = statuses.get("resting", 0)
    filled = statuses.get("filled", 0)
    open_total = summary.get("open_total")
    definition_gap = isinstance(open_total, int) and open_total != filled + resting
    open_status = ("unverified" if not isinstance(open_total, int) else
                   "review" if definition_gap else "pass")
    a.add(
        "DAA-DEMO-OPEN-DEFINITION", "Demo open-order definition and resting orders",
        open_status,
        "high" if definition_gap else "info",
        {"summary_open_total": open_total, "filled_rows": filled, "resting_rows": resting,
         "filled_plus_resting": filled + resting, "summary_filled_or_open": summary.get("filled_or_open")},
        "The canonical open-order definition must state whether resting orders are included and reconcile to the account.",
        "Document the field semantics and reconcile resting orders independently; do not silently treat requested/resting size as filled size.",
        ("data/demo/summary.json", "data/demo/trades.jsonl"),
    )
    minimum = summary.get("gate_min_settled")
    settled_total = summary.get("settled_total")
    gate_status = summary.get("gate_status")
    insufficient = (isinstance(minimum, int) and isinstance(settled_total, int) and
                    settled_total < minimum and isinstance(gate_status, str) and
                    "insufficient" in gate_status.lower())
    a.add(
        "DAA-DEMO-PROMOTION-GATE", "Demo sample gate remains a promotion barrier",
        "pass" if insufficient else "review", "info" if insufficient else "high",
        {"settled_total": settled_total, "gate_min_settled": minimum,
         "gate_status": gate_status, "strategy_id": summary.get("strategy_id"),
         "generated_at": summary.get("generated_at"), "data_class": summary.get("data_class")},
        "A small or unreconciled sample must not be promoted as a robust profitable strategy.",
        "Place no new order from this audit; require the frozen sample, robustness, cost, fill and reconciliation gates first.",
        ("data/demo/summary.json",),
    )
    manifest_paths.update(("data/demo/summary.json", "data/demo/trades.jsonl"))
    return {
        "generated_at": summary.get("generated_at"), "data_class": summary.get("data_class"),
        "trades_total": summary.get("trades_total"), "settled_total": settled_total,
        "gate_min_settled": minimum, "gate_status": gate_status,
        "open_total": open_total, "resting_rows": resting,
        "account_verified": False, "source_url": a.url("data/demo/summary.json"),
        "note": "Committed historical artifact; not refreshed account state and not profitability evidence.",
    }


def workflow_findings(a: Audit, relative: str, text: str) -> list[dict[str, Any]]:
    secret_names = sorted(set(SECRET_RE.findall(text)) - {"GITHUB_TOKEN"})
    if not secret_names:
        return []
    triggers = sorted(set(TRIGGER_RE.findall(text)))
    main_guard = bool(MAIN_GUARD_RE.search(text))
    mutable_ref = bool(MUTABLE_REF_RE.search(text))
    order_capable = bool(ORDER_RE.search(text))
    steps_at = text.find("steps:")
    job_level_secret = steps_at >= 0 and bool(SECRET_RE.search(text[:steps_at]))
    write_permissions = bool(re.search(r"^\s*contents\s*:\s*write\s*$", text, re.M))
    base_observed = {
        "workflow": relative, "triggers": triggers, "secret_names": secret_names,
        "main_ref_guard_detected": main_guard, "mutable_github_ref_name_checkout": mutable_ref,
        "order_path_pattern_detected": order_capable, "job_level_secret_env_detected": job_level_secret,
        "contents_write_detected": write_permissions,
        "note": "Static pattern evidence only; branch protection and runtime behavior were not inspected.",
    }
    findings = []

    def add(category: str, status: str, severity: str, expected: str, recommendation: str) -> None:
        findings.append({
            "id": f"DAA-WF-{category}",
            "workflow": relative, "category": category, "status": status, "severity": severity,
            "observed": base_observed, "expected": expected, "recommendation": recommendation,
            "source_url": a.url(relative), "source_urls": [a.url(relative)],
        })

    if "pull_request_target" in triggers:
        add("UNTRUSTED-TRIGGER", "fail", "critical",
            "Secrets must never be exposed to pull_request_target code from untrusted refs.",
            "Remove the trigger/secret combination or isolate a strictly validated, non-mutating workflow.")
    if "workflow_dispatch" in triggers and not main_guard:
        add("DISPATCH-REF", "review", "high",
            "Credentialed manual dispatch must be restricted to a protected ref or environment.",
            "Add an explicit protected-main/environment guard and pin checkout to the reviewed commit; verify branch protection externally.")
    if mutable_ref:
        add("MUTABLE-CHECKOUT", "fail", "high",
            "Credentialed execution must check out the reviewed immutable SHA, not a movable branch name.",
            "Pin actions/checkout to github.sha or a reviewed full commit SHA and prevent branch-tip substitution before secret use.")
    if job_level_secret:
        add("JOB-SCOPE", "review", "medium",
            "Secrets should be scoped only to steps that require them.",
            "Move secret env blocks from job level to the minimal authenticated step; keep tests/builds credential-free.")
    if order_capable and ({"schedule", "push"} & set(triggers)):
        add("AUTOMATED-ORDERS", "review", "high",
            "Automated order-capable credentialed workflows need explicit frozen gates, kill switch, idempotency and fill reconciliation.",
            "Keep demo-only scope; prove strategy gates and account reconciliation before automation and retain a credential-free kill switch.")
    for finding in findings:
        finding["id"] += "-" + hashlib.sha256(
            (relative + finding["category"]).encode("utf-8")).hexdigest()[:10].upper()
    return findings


def audit_workflows(a: Audit, manifest_paths: set[str]) -> None:
    directory = a.root / ".github" / "workflows"
    try:
        paths = sorted([*directory.glob("*.yml"), *directory.glob("*.yaml")])
    except OSError:
        paths = []
    for path in paths:
        relative = path.relative_to(a.root).as_posix()
        text = a.text(relative)
        if text is not None:
            a.workflow_findings.extend(workflow_findings(a, relative, text))
            manifest_paths.add(relative)
    counts = Counter(row["status"] for row in a.workflow_findings)
    categories = Counter(row["category"] for row in a.workflow_findings)
    status = "fail" if counts.get("fail") else ("review" if a.workflow_findings else "pass")
    a.add(
        "DAA-WORKFLOW-BOUNDARIES", "Static workflow credential and order-boundary review",
        status if paths else "unverified", "high" if status != "pass" else "info",
        {"workflows_scanned": len(paths), "findings": len(a.workflow_findings),
         "by_status": dict(sorted(counts.items())), "by_category": dict(sorted(categories.items())),
         "external_branch_protection_verified": False,
         "note": "Patterns are review triggers, not proof of exploitability or safety; runtime and branch protection require separate verification."},
        "Credentialed workflows must use protected refs, immutable checkouts, minimal secret scope and explicit order gates.",
        "Route each finding to its workflow owner; verify GitHub branch/environment protection and deployed runtime before changing execution.",
        (".github/workflows/",),
        "https://docs.github.com/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions",
    )


def audit_auth(a: Audit, manifest_paths: set[str]) -> None:
    safe_workflow = a.text(".github/workflows/kalshi_readonly_auth.yml") or ""
    safe_script = a.text("scripts/kalshi_readonly_auth_check.py") or ""
    calls, error = http_calls(safe_script)
    methods = [row["method"] for row in calls]
    observed = {
        "http_methods": methods, "parse_error": error,
        "all_get_calls_disable_redirects": bool(calls) and all(row["allow_redirects"] is False for row in calls if row["method"] == "get"),
        "all_calls_have_timeout": bool(calls) and all(row["timeout_present"] for row in calls),
        "main_ref_guard_detected": bool(MAIN_GUARD_RE.search(safe_workflow)),
        "contents_read_detected": bool(re.search(r"^\s*contents\s*:\s*read\s*$", safe_workflow, re.M)),
        "order_path_pattern_detected": bool(ORDER_RE.search(safe_workflow + "\n" + safe_script)),
    }
    ok = (not error and methods == ["get"] and observed["all_get_calls_disable_redirects"] and
          observed["all_calls_have_timeout"] and observed["main_ref_guard_detected"] and
          observed["contents_read_detected"] and not observed["order_path_pattern_detected"])
    a.add(
        "DAA-READONLY-AUTH-BOUNDARY", "Protected read-only authentication implementation",
        "pass" if ok else "fail", "info" if ok else "critical", observed,
        "Main-only, contents:read, one signed GET, timeout, redirects disabled, and no order path.",
        "Preserve this boundary; consolidate duplicate auth workflows only after equivalent tests and protected-ref review.",
        (".github/workflows/kalshi_readonly_auth.yml", "scripts/kalshi_readonly_auth_check.py"),
        "https://docs.kalshi.com/getting_started/api_keys",
    )

    legacy_script = a.text("scripts/kalshi_auth_check.py") or ""
    legacy_calls, legacy_error = http_calls(legacy_script)
    unsigned_redirects = [row for row in legacy_calls if row["method"] == "get" and row["allow_redirects"] is not False]
    a.add(
        "DAA-LEGACY-AUTH-REDIRECT", "Legacy auth client redirect refusal",
        "fail" if unsigned_redirects or legacy_error else "pass",
        "high" if unsigned_redirects or legacy_error else "info",
        {"http_calls": legacy_calls, "parse_error": legacy_error,
         "get_calls_without_redirect_refusal": unsigned_redirects,
         "note": "Finding is the absent allow_redirects=False guard; no redirect or credential replay was attempted."},
        "Signed demo requests must refuse redirects so custom authentication headers cannot be replayed by client redirect handling.",
        "Set allow_redirects=False on every signed request, reject 3xx explicitly, and consolidate duplicate auth clients through the owning session.",
        ("scripts/kalshi_auth_check.py", ".github/workflows/kalshi_auth_check.yml"),
        "https://docs.kalshi.com/getting_started/api_keys",
    )
    manifest_paths.update((
        ".github/workflows/kalshi_readonly_auth.yml", "scripts/kalshi_readonly_auth_check.py",
        "scripts/kalshi_auth_check.py", ".github/workflows/kalshi_auth_check.yml",
    ))


def audit_auth_result(a: Audit, manifest_paths: set[str]) -> dict[str, Any] | None:
    path = "data/review/daa00cc7/auth_result.json"
    doc = a.json(path)
    if not isinstance(doc, dict):
        a.add("DAA-AUTH-RESULT", "Read-only demo authentication result", "unverified", "high",
              {"authentication_succeeded": None}, "A exact run-linked result must be present; no result is inferred.",
              "Run the protected GET-only workflow and record only success/failure.", (path,))
        return None
    succeeded = doc.get("authentication_succeeded")
    run_id = doc.get("run_id")
    source_url = doc.get("source_url")
    valid_link = (isinstance(run_id, int) and isinstance(source_url, str) and
                  source_url == f"{REPO}/actions/runs/{run_id}")
    safe_flags = doc.get("secret_values_included") is False and doc.get("account_fields_included") is False
    ok = succeeded is True and valid_link and safe_flags and doc.get("schema") == "daa00cc7/auth-result/v1"
    result = {
        "authentication_succeeded": succeeded if isinstance(succeeded, bool) else None,
        "run_id": run_id if isinstance(run_id, int) else None,
        "workflow": doc.get("workflow") if doc.get("workflow") == "kalshi_readonly_auth.yml" else None,
        "ref": doc.get("ref") if doc.get("ref") == "main" else None,
        "observed_at": doc.get("observed_at"),
        "source_url": source_url if valid_link else None,
        "evidence_type": "GitHub Actions GET-only workflow exit status",
        "secret_values_included": False,
        "account_fields_included": False,
    }
    a.add(
        "DAA-AUTH-RESULT", "Read-only demo authentication result",
        "pass" if ok else "fail", "info" if ok else "high", result,
        "Report only whether authentication succeeded, linked to the exact run; never include secret or account values.",
        "Preserve the run link and success/failure only; authentication does not establish key rotation, strategy edge or profitability.",
        (path, ".github/workflows/kalshi_readonly_auth.yml"),
    )
    manifest_paths.add(path)
    return result if ok else None


def audit_surfaces(a: Audit, manifest_paths: set[str]) -> dict[str, Any]:
    picks = a.json("docs/data/picks.json")
    projections = a.json("docs/data/projections.json")
    morning = a.json("docs/data/morning_props.json")
    picks_rows = picks.get("picks") if isinstance(picks, dict) else None
    projection_rows = projections.get("rows") if isinstance(projections, dict) else None
    morning_counts = morning.get("counts", {}) if isinstance(morning, dict) else {}
    closed = (isinstance(picks, dict) and picks.get("publishable") is False and
              isinstance(picks_rows, list) and not picks_rows)
    observed = {
        "projection": {
            "publishable": projections.get("publishable") if isinstance(projections, dict) else None,
            "rows": len(projection_rows) if isinstance(projection_rows, list) else None,
            "generated_at": projections.get("generated_at") if isinstance(projections, dict) else None,
            "source_url": a.url("docs/data/projections.json"),
        },
        "morning_research": {
            "bets": morning_counts.get("bets") if isinstance(morning_counts, dict) else None,
            "conditional": morning_counts.get("conditional") if isinstance(morning_counts, dict) else None,
            "parlays": morning_counts.get("parlays") if isinstance(morning_counts, dict) else None,
            "generated_at": morning.get("generated_at") if isinstance(morning, dict) else None,
            "source_url": a.url("docs/data/morning_props.json"),
        },
        "bet": {
            "publishable": picks.get("publishable") if isinstance(picks, dict) else None,
            "rows": len(picks_rows) if isinstance(picks_rows, list) else None,
            "generated_at": picks.get("generated_at") if isinstance(picks, dict) else None,
            "source_url": a.url("docs/data/picks.json"),
        },
    }
    a.add(
        "DAA-SURFACE-SEPARATION", "Projection and gated bet surfaces",
        "pass" if closed else "review", "info" if closed else "high", observed,
        "Projection/research output and bet output stay separate; this audit publishes no bet.",
        "Keep the bet surface gated until fresh official inputs, verified prices, frozen validation and settlement evidence all pass.",
        ("docs/data/projections.json", "docs/data/morning_props.json", "docs/data/picks.json"),
    )
    manifest_paths.update(("docs/data/projections.json", "docs/data/morning_props.json", "docs/data/picks.json"))
    return observed


def sanitized_test_evidence(a: Audit, manifest_paths: set[str]) -> dict[str, Any] | None:
    path = "data/review/daa00cc7/baseline_tests.json"
    doc = a.json(path)
    if not isinstance(doc, dict):
        return None
    expected_command = ".venv/bin/python -m pytest tests/ python/tests -q"
    failures = []
    for row in doc.get("failures", []) if isinstance(doc.get("failures"), list) else []:
        if not isinstance(row, dict):
            continue
        failures.append({key: row.get(key) for key in (
            "test", "path", "document_sha256", "actual_sha256") if key in row})
    result = {
        "source_commit": doc.get("source_commit"), "observed_at": doc.get("observed_at"),
        "command": doc.get("command") if doc.get("command") == expected_command else None,
        "exit_code": doc.get("exit_code"), "passed": doc.get("passed"),
        "failed": doc.get("failed"), "skipped": doc.get("skipped"),
        "subtests_passed": doc.get("subtests_passed"), "failures": failures,
        "source_url": a.url("tests/test_time_price_robustness.py"),
        "note": "Executed local baseline on the recorded commit; generated side effects were restored. Not a GitHub Actions result.",
    }
    manifest_paths.add(path)
    return result


def questions(a: Audit) -> list[dict[str, Any]]:
    rows = [
        (
            "Is the root README a current operational statement or a historical scaffold?",
            "The auditor found hard-coded page/demo claims that require scope or regeneration.",
            "An owner-approved current-status contract with generated counts and timestamps.",
            "Update shared documentation only during integration after combined-data verification.",
            "README.md", REPO + "/blob/main/README.md",
        ),
        (
            "Which refs and environments are trusted to receive Kalshi or relay secrets?",
            "Static review found mutable or unguarded credential patterns; branch protection was not readable offline.",
            "Protected-main/environment rules, immutable checkout SHAs and minimal step-level secret scope.",
            "Inspect GitHub branch/environment protection and Actions permissions, then add regression tests before dispatch.",
            ".github/workflows/", "https://docs.github.com/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions",
        ),
        (
            "Does demo open_total include resting orders?",
            "Committed summary and row statuses expose different possible open-order counts.",
            "A canonical field definition plus fresh read-only open-order reconciliation.",
            "Reconcile order IDs, remaining_count and fill_count; never substitute requested size for filled size.",
            "data/demo/summary.json", "https://external-api.demo.kalshi.co/trade-api/v2",
        ),
        (
            "Has the conversation-exposed Kalshi key actually been revoked and rotated?",
            "Authentication success alone does not prove which key was used or that rotation occurred.",
            "Owner-controlled revocation/rotation evidence and a non-secret public-key fingerprint comparison.",
            "Rotate in Kalshi, replace only the GitHub Actions secret, and prove the old public key is refused without printing private material.",
            "LIMITATIONS.md", "https://docs.kalshi.com/getting_started/api_keys",
        ),
        (
            "Where will authorized, timestamped DraftKings player-prop prices come from?",
            "The committed bet artifact says the DraftKings comparison is unavailable; no price is inferred here.",
            "Permitted feed/access terms, stable market identifiers, quote timestamps and settlement rules for all five leagues.",
            "Confirm authorized access and archive raw quotes with hashes before computing any price edge.",
            "docs/data/picks.json", "https://sportsbook.draftkings.com/",
        ),
        (
            "Are current slate inputs fresh enough for a new projection?",
            "Several published artifacts predate the latest captures; this offline audit did not fetch official sports pages.",
            "Fresh official schedule, standings, three team-stat views, injuries, game logs and verified finals with provenance.",
            "Run the owning collectors on GitHub Actions and rebuild only after freshness/provenance gates pass.",
            "docs/data/slate.json", "https://www.nba.com/",
        ),
    ]
    return [{
        "id": f"DAA-Q-{index:02d}", "question": q, "known": known, "needed": needed,
        "discovery": discovery, "artifact": artifact, "source_url": source,
    } for index, (q, known, needed, discovery, artifact, source) in enumerate(rows, 1)]


def build_report(root: Path, commit: str | None, generated_at: str,
                 input_snapshot: dict[str, Any] | None = None) -> dict[str, Any]:
    a = Audit(root, commit, generated_at)
    manifest_paths = set(INPUT_PATHS)
    audit_readme(a, manifest_paths)
    audit_site_check(a, manifest_paths)
    audit_replay_drift(a, manifest_paths)
    audit_console(a, manifest_paths)
    audit_time_price(a, manifest_paths)
    demo = audit_demo(a, manifest_paths)
    audit_workflows(a, manifest_paths)
    audit_auth(a, manifest_paths)
    auth_result = audit_auth_result(a, manifest_paths)
    surfaces = audit_surfaces(a, manifest_paths)
    test_evidence = sanitized_test_evidence(a, manifest_paths)

    inputs = a.manifest(manifest_paths)
    missing = [row["path"] for row in inputs if not row["available"]]
    a.add(
        "DAA-INPUT-MANIFEST", "Input availability and parse integrity",
        "fail" if missing or a.errors else "pass", "high" if missing or a.errors else "info",
        {"required_inputs": len(inputs), "missing": missing, "errors": a.errors,
         "all_hashes_sha256": all(row["sha256"] is None or bool(HEX64.fullmatch(row["sha256"])) for row in inputs)},
        "Every required input must be available, parseable and hashed from the same bytes used by the audit.",
        "Leave affected values blank and flagged; restore or recapture the exact input rather than inferring it.",
        tuple(sorted(manifest_paths)),
    )
    if not commit or not HEX40.fullmatch(commit):
        a.add("DAA-SOURCE-COMMIT", "Immutable source commit lineage", "unverified", "high",
              {"source_commit": commit}, "A full 40-character Git commit SHA is required for immutable source links.",
              "Run from a clean Git checkout or pass --commit with the reviewed full SHA.", ())

    counts = Counter(row["status"] for row in a.checks)
    summary = {
        "checks": len(a.checks), "pass": counts.get("pass", 0), "fail": counts.get("fail", 0),
        "review": counts.get("review", 0), "unverified": counts.get("unverified", 0),
        "workflow_findings": len(a.workflow_findings),
        "publication_integrity_ok": counts.get("fail", 0) == 0 and counts.get("unverified", 0) == 0,
        "decision": "NO_BET_NO_NEW_ORDER",
    }
    limitations = [
        "This is an offline local-file audit. It made no sports, DraftKings, Kalshi or connector network request; the separate authentication run is linked independently.",
        "Committed demo artifacts are historical evidence, not a fresh account statement. Local arithmetic does not verify fills, current positions, key rotation or profitability.",
        "Static workflow patterns are review triggers, not proof of exploitability or safety. Branch protection, environments, deployed relays and runtime behavior remain externally unverified.",
        "GitHub source links identify the exact code/artifact bytes for manual review. Official external references are pointers and were not fetched by this auditor.",
        "No connected app was called under the GitHub-only session rule. Existing connected-tool limitations remain in the project's Limitations surface.",
        "No order was placed and no strategy was promoted. Authentication success is not strategy validation; projection and bet surfaces remain separate.",
        "A GitHub API rate limit was encountered after the authentication watcher completed; no later API result is inferred. The completed watcher exit status is the auth evidence used here.",
    ]
    return {
        "schema": SCHEMA,
        "session": SESSION,
        "branch": BRANCH,
        "generated_at": generated_at,
        "source_commit": commit,
        "data_class": "OBSERVED",
        "mode": "GATED",
        "publishable": False,
        "decision": "NO_BET_NO_NEW_ORDER",
        "ok": summary["publication_integrity_ok"],
        "note": "LOCAL OFFLINE AUDIT over committed bytes. GATED review only; no current account claim, no pick and no new order. Missing values remain null and flagged.",
        "audit_scope": {
            "documentation_counts": "All top-level docs HTML and docs/data JSON files, including DAA and other sessions' outputs.",
            "lineage_control": "A deterministic hash-verified frozen input snapshot must rebuild the committed report exactly, even when a newer PR merge ref changes live inputs.",
        },
        "input_snapshot": input_snapshot,
        "network_requests_made_by_auditor": 0,
        "orders_placed_by_auditor": 0,
        "summary": summary,
        "authentication": auth_result,
        "surfaces": {"projection": surfaces.get("projection"), "morning_research": surfaces.get("morning_research"), "bet": surfaces.get("bet")},
        "demo_artifact": demo,
        "test_evidence": test_evidence,
        "checks": a.checks,
        "workflow_findings": a.workflow_findings,
        "inputs": inputs,
        "questions": questions(a),
        "limitations": limitations,
        "official_references": list(OFFICIAL_REFERENCES),
    }


def snapshot_relative(value: Any) -> str:
    """Validate a portable, relative ZIP/path name before any filesystem use."""
    if not isinstance(value, str) or not value or "\\" in value or value.startswith("/"):
        raise ValueError("unsafe snapshot path")
    if any(ord(char) < 32 for char in value):
        raise ValueError("control character in snapshot path")
    parts = value.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError("unsafe snapshot path")
    return value


def _snapshot_file_map(root: Path, report: dict[str, Any]) -> dict[str, bytes]:
    """Capture the exact byte closure and filename universe used by build_report."""
    root = root.resolve()
    required: dict[str, dict[str, Any]] = {}
    for row in report.get("inputs", []):
        if not isinstance(row, dict):
            raise RuntimeError("invalid input manifest row")
        relative = snapshot_relative(row.get("path"))
        if relative in required:
            raise RuntimeError("duplicate input manifest path")
        required[relative] = row

    files: dict[str, bytes] = {}

    def add_actual(relative: str) -> bytes:
        relative = snapshot_relative(relative)
        if relative in files:
            return files[relative]
        candidate = (root / relative).resolve()
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            raise RuntimeError("input escapes snapshot root") from exc
        data = candidate.read_bytes()
        row = required.get(relative)
        if row is not None and row.get("available") is True:
            if len(data) != row.get("bytes") or sha256_bytes(data) != row.get("sha256"):
                raise RuntimeError(f"input changed while snapshotting: {relative}")
        files[relative] = data
        return data

    for relative, row in required.items():
        if row.get("available") is True:
            add_actual(relative)

    # Workflow filenames affect scan counts even when their text cannot be decoded.
    # Preserve their actual bytes rather than turning malformed input into an empty file.
    workflow_dir = root / ".github" / "workflows"
    for pattern in ("*.yml", "*.yaml"):
        for path in workflow_dir.glob(pattern):
            add_actual(path.relative_to(root).as_posix())

    # Contents of count-only docs files are not read. Empty placeholders preserve the
    # exact filename universe without duplicating unrelated large public artifacts.
    for pattern in ("docs/*.html", "docs/data/*.json"):
        for path in root.glob(pattern):
            relative = path.relative_to(root).as_posix()
            if relative in files:
                continue
            if relative in required:
                raise RuntimeError(f"required input missing from snapshot: {relative}")
            files[relative] = b""

    missing = [path for path, row in required.items()
               if row.get("available") is True and path not in files]
    if missing:
        raise RuntimeError(f"incomplete snapshot closure: {missing}")
    return files


def _snapshot_zip_info(name: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    return info


def make_input_snapshot(root: Path, report: dict[str, Any],
                        relative_path: str = SNAPSHOT_PATH) -> tuple[bytes, dict[str, Any]]:
    """Return deterministic ZIP bytes and their public lineage metadata."""
    relative_path = snapshot_relative(relative_path)
    files = _snapshot_file_map(root, report)
    entries = [{
        "path": path, "sha256": sha256_bytes(data), "bytes": len(data),
    } for path, data in sorted(files.items())]
    internal = {"format": SNAPSHOT_FORMAT, "files": entries}
    internal_bytes = (json.dumps(internal, indent=2, sort_keys=True, ensure_ascii=False,
                                 allow_nan=False) + "\n").encode("utf-8")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in sorted([*files.items(), (SNAPSHOT_MANIFEST, internal_bytes)]):
            archive.writestr(_snapshot_zip_info(name), data,
                             compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    snapshot = buffer.getvalue()
    metadata = {
        "format": SNAPSHOT_FORMAT,
        "path": relative_path,
        "sha256": sha256_bytes(snapshot),
        "bytes": len(snapshot),
        "files": len(files),
    }
    return snapshot, metadata


def rebuild_from_input_snapshot(snapshot: bytes, metadata: dict[str, Any],
                                commit: str | None, generated_at: str) -> dict[str, Any]:
    """Verify and extract a frozen snapshot, then rebuild the complete report."""
    if not isinstance(metadata, dict) or set(metadata) != {"format", "path", "sha256", "bytes", "files"}:
        raise ValueError("invalid snapshot metadata fields")
    if metadata.get("format") != SNAPSHOT_FORMAT:
        raise ValueError("unsupported snapshot format")
    snapshot_relative(metadata.get("path"))
    if not isinstance(snapshot, bytes) or metadata.get("bytes") != len(snapshot):
        raise ValueError("snapshot byte count mismatch")
    if not isinstance(metadata.get("sha256"), str) or not HEX64.fullmatch(metadata["sha256"]):
        raise ValueError("invalid snapshot SHA-256")
    if sha256_bytes(snapshot) != metadata["sha256"]:
        raise ValueError("snapshot SHA-256 mismatch")
    if type(metadata.get("files")) is not int or metadata["files"] < 0:
        raise ValueError("invalid snapshot file count")

    with tempfile.TemporaryDirectory(prefix="daa00cc7-snapshot-") as temporary:
        root = Path(temporary)
        with zipfile.ZipFile(io.BytesIO(snapshot), "r") as archive:
            infos = archive.infolist()
            names = [info.filename for info in infos]
            if len(names) != len(set(names)):
                raise ValueError("duplicate snapshot entry")
            if any(info.is_dir() for info in infos):
                raise ValueError("directory entries are not accepted")
            if sum(info.file_size for info in infos) > MAX_SNAPSHOT_UNCOMPRESSED:
                raise ValueError("snapshot exceeds uncompressed size cap")
            if names.count(SNAPSHOT_MANIFEST) != 1:
                raise ValueError("snapshot manifest missing or duplicated")
            internal = json.loads(archive.read(SNAPSHOT_MANIFEST))
            if not isinstance(internal, dict) or set(internal) != {"format", "files"}:
                raise ValueError("invalid internal snapshot manifest")
            if internal.get("format") != SNAPSHOT_FORMAT or not isinstance(internal.get("files"), list):
                raise ValueError("invalid internal snapshot format")
            expected: dict[str, dict[str, Any]] = {}
            for row in internal["files"]:
                if not isinstance(row, dict) or set(row) != {"path", "sha256", "bytes"}:
                    raise ValueError("invalid internal file row")
                name = snapshot_relative(row.get("path"))
                if name == SNAPSHOT_MANIFEST or name in expected:
                    raise ValueError("duplicate or reserved internal file path")
                if not isinstance(row.get("sha256"), str) or not HEX64.fullmatch(row["sha256"]):
                    raise ValueError("invalid internal file hash")
                if type(row.get("bytes")) is not int or row["bytes"] < 0:
                    raise ValueError("invalid internal file size")
                expected[name] = row
            if metadata["files"] != len(expected):
                raise ValueError("snapshot file count mismatch")
            actual_names = {name for name in names if name != SNAPSHOT_MANIFEST}
            if actual_names != set(expected):
                raise ValueError("snapshot entries differ from internal manifest")
            for info in infos:
                name = snapshot_relative(info.filename)
                data = archive.read(info)
                if name == SNAPSHOT_MANIFEST:
                    continue
                row = expected[name]
                if len(data) != row["bytes"] or sha256_bytes(data) != row["sha256"]:
                    raise ValueError(f"snapshot content hash mismatch: {name}")
                destination = root.joinpath(*name.split("/"))
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(data)
        return build_report(root, commit, generated_at, metadata)


def generate_report(root: Path, commit: str | None, generated_at: str) -> dict[str, Any]:
    """Build, frozen-rebuild, and only then persist a self-contained audit report."""
    root = root.resolve()
    preliminary = build_report(root, commit, generated_at)
    snapshot, metadata = make_input_snapshot(root, preliminary)
    report = build_report(root, commit, generated_at, metadata)
    if rebuild_from_input_snapshot(snapshot, metadata, commit, generated_at) != report:
        raise RuntimeError("frozen input snapshot did not reproduce the report exactly")
    atomic_write_bytes(root.joinpath(*metadata["path"].split("/")), snapshot)
    return report


def atomic_write_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def atomic_write_json(path: Path, doc: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--page-out", type=Path, default=None)
    parser.add_argument("--commit", default=None, help="Full reviewed Git SHA; defaults to local HEAD")
    parser.add_argument("--generated-at", default=None, help="Fixed UTC timestamp for reproducible tests")
    parser.add_argument("--strict", action="store_true", help="Exit 2 when fail/unverified checks exist")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    commit = args.commit or git_head(root)
    generated_at = args.generated_at or utc_now()
    report = generate_report(root, commit, generated_at)
    # Default output paths follow --root; explicit paths remain exactly where requested.
    out_arg = args.out or Path("data/review/daa00cc7/audit.json")
    page_arg = args.page_out or Path("docs/data/review_daa00cc7.json")
    out = out_arg if out_arg.is_absolute() else root / out_arg
    page_out = page_arg if page_arg.is_absolute() else root / page_arg
    atomic_write_json(out, report)
    atomic_write_json(page_out, report)
    print(json.dumps({"schema": SCHEMA, "ok": report["ok"], "summary": report["summary"],
                      "out": str(out), "page_out": str(page_out)}, sort_keys=True))
    return 2 if args.strict and not report["ok"] else 0


if __name__ == "__main__":
    sys.exit(main())
