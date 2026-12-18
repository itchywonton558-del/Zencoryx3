#!/usr/bin/env python3
"""Offline evidence-drift audit for session arena-ea948123.

The audit reads committed files and, when possible, runs the existing legacy
time/price builder with its output redirected to a temporary directory.  It
never fetches a URL, reads a credential, or writes a repository data artifact.
A ``needs_review`` result is deliberately fail-closed: it is not permission to
publish or trade the affected values.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
REPOSITORY = "itchywonton558-del/Zencoryx3"
BRANCH = "arena/ea948123-zencoryx3"
RAW_TICKS = Path("data/site/kalshi/ticks.jsonl")
RESOLUTIONS = Path("data/marketlab/resolutions.json")
CANDLES = Path("data/marketlab/candles")
LEGACY_STATS = Path("data/marketlab/time_price_stats.json")
LEGACY_REPORT = Path("reports/time-price/2026-12-18.md")
TIME_PRICE_DOC = Path("docs/data/time_price.json")
ROBUSTNESS_DOC = Path("docs/data/time_price_robustness.json")
LEGACY_BUILDER = Path("scripts/time_price_analysis.py")

OFFICIAL_REFERENCES_NOT_FETCHED = [
    "https://external-api.demo.kalshi.co/trade-api/v2/markets",
    "https://demo-api.kalshi.co/trade-api/v2/markets",
    "https://docs.kalshi.com/api-reference/market/get-market",
]


def github_link(path: str | Path) -> str:
    """Link to the exact branch file for manual review, not a fetch assertion."""
    return (
        f"https://github.com/{REPOSITORY}/blob/{quote(BRANCH, safe='/')}/"
        f"{quote(str(path), safe='/')}"
    )


def _read_json(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"{path}: {type(exc).__name__}: {exc}"
    if not isinstance(value, dict):
        return None, f"{path}: expected a JSON object"
    return value, None


def _read_ticks(path: Path) -> tuple[list[dict[str, Any]], bytes | None, str | None]:
    try:
        raw = path.read_bytes()
        rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    except (OSError, json.JSONDecodeError) as exc:
        return [], None, f"{path}: {type(exc).__name__}: {exc}"
    if any(not isinstance(row, dict) for row in rows):
        return [], None, f"{path}: every JSONL row must be an object"
    return rows, raw, None


def _check(
    check_id: str,
    status: str,
    observation: str,
    evidence: dict[str, Any],
    links: list[str],
    action: str,
) -> dict[str, Any]:
    return {
        "id": check_id,
        "status": status,
        "observation": observation,
        "evidence": evidence,
        "manual_review_links": links,
        "required_action": action,
    }


def compare_legacy_documents(committed: dict[str, Any], fresh: dict[str, Any]) -> dict[str, Any]:
    """Compare two builder outputs without treating timestamps as evidence."""
    left = dict(committed)
    right = dict(fresh)
    left.pop("generated_at", None)
    right.pop("generated_at", None)
    changed = sorted(
        key for key in set(left) | set(right) if left.get(key) != right.get(key)
    )
    return {
        "matches_excluding_generated_at": not changed,
        "changed_top_level_keys": changed,
        "committed_counts": (committed.get("counts") or {}),
        "fresh_counts": (fresh.get("counts") or {}),
    }


def recompute_legacy_stats(root: Path) -> tuple[dict[str, Any] | None, str | None]:
    """Run the existing builder with temporary output and read-only input links.

    The builder's only write is ``data/marketlab/time_price_stats.json`` under
    its ``ROOT`` global.  Redirecting that global to a temporary tree prevents
    it from touching the checkout.  Input directories are copied, not linked,
    so even an unexpected input write cannot modify the repository.
    """
    builder = root / LEGACY_BUILDER
    try:
        spec = importlib.util.spec_from_file_location("ea948123_legacy_builder", builder)
        if spec is None or spec.loader is None:
            return None, f"{builder}: could not create an import spec"
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory(prefix="ea948123-time-price-") as temp:
            temporary = Path(temp)
            (temporary / "data/site").mkdir(parents=True)
            (temporary / "data/marketlab").mkdir(parents=True)
            shutil.copytree(root / RAW_TICKS.parent, temporary / "data/site/kalshi")
            shutil.copytree(root / "data/marketlab/candles", temporary / "data/marketlab/candles")
            module.ROOT = str(temporary)
            with contextlib.redirect_stdout(io.StringIO()):
                result = module.main()
            if result != 0:
                return None, f"legacy builder exited {result}"
            fresh, error = _read_json(temporary / LEGACY_STATS)
            if error:
                return None, error
            return fresh, None
    except (OSError, ImportError, AttributeError, ValueError) as exc:
        return None, f"temporary legacy rebuild failed: {type(exc).__name__}: {exc}"


def check_tick_fingerprint(
    root: Path,
    document_path: Path,
    rows: list[dict[str, Any]],
    raw: bytes,
) -> dict[str, Any]:
    """Check the two current study documents' declared tick fingerprint."""
    document, error = _read_json(root / document_path)
    links = [github_link(document_path), github_link(RAW_TICKS)]
    if error:
        return _check(
            f"fingerprint:{document_path}", "needs_review", error,
            {"document": str(document_path)}, links,
            "Restore a valid generated document or regenerate it from the recorded input.",
        )
    assert document is not None
    inputs = document.get("inputs") or {}
    if document_path == TIME_PRICE_DOC:
        recorded_hash = inputs.get("ticks_sha256")
        recorded_rows = inputs.get("ticks_lines")
    else:
        tick_input = inputs.get("ticks") or {}
        recorded_hash = tick_input.get("sha256")
        recorded_rows = tick_input.get("rows")
    actual_hash = hashlib.sha256(raw).hexdigest()
    actual_rows = len(rows)
    matches = recorded_hash == actual_hash and recorded_rows == actual_rows
    return _check(
        f"fingerprint:{document_path}",
        "pass" if matches else "needs_review",
        "Declared tick fingerprint matches the committed raw input."
        if matches else
        "Declared tick fingerprint does not match the committed raw input.",
        {
            "recorded_sha256": recorded_hash,
            "actual_sha256": actual_hash,
            "recorded_rows": recorded_rows,
            "actual_rows": actual_rows,
        },
        links,
        "Keep this descriptive artifact only after its input hash and row count are regenerated atomically.",
    )


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _candle_fingerprint(root: Path) -> tuple[str, int]:
    """Match ``build_time_price.input_fingerprints`` byte for byte."""
    directory = root / CANDLES
    files = sorted(directory.glob("*.jsonl"), key=lambda path: path.name)
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest(), len(files)


def _resolution_count(root: Path) -> int | None:
    try:
        document = json.loads((root / RESOLUTIONS).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    markets = document.get("markets") if isinstance(document, dict) else None
    if isinstance(markets, list):
        return len(markets)
    if isinstance(markets, dict):
        return len(markets)
    return None


def check_auxiliary_fingerprints(root: Path, document_path: Path) -> list[dict[str, Any]]:
    """Check resolutions and, for the primary study, candle input fingerprints."""
    document, error = _read_json(root / document_path)
    links = [github_link(document_path), github_link(RESOLUTIONS)]
    if error or document is None:
        return [_check(
            f"fingerprint:{document_path}:auxiliary", "needs_review", error or "missing document",
            {"document": str(document_path)}, links,
            "Restore the study document before using its recorded inputs.",
        )]
    inputs = document.get("inputs") or {}
    if document_path == TIME_PRICE_DOC:
        recorded_resolution_hash = inputs.get("resolutions_sha256")
        recorded_resolution_count = None
    else:
        resolution_input = inputs.get("resolutions") or {}
        recorded_resolution_hash = resolution_input.get("sha256")
        recorded_resolution_count = resolution_input.get("markets")
    try:
        actual_resolution_hash = _file_sha256(root / RESOLUTIONS)
        resolution_error = None
    except OSError as exc:
        actual_resolution_hash = None
        resolution_error = f"{RESOLUTIONS}: {type(exc).__name__}: {exc}"
    actual_resolution_count = _resolution_count(root)
    resolution_matches = (
        actual_resolution_hash is not None
        and recorded_resolution_hash == actual_resolution_hash
        and (
            recorded_resolution_count is None
            or recorded_resolution_count == actual_resolution_count
        )
    )
    checks = [_check(
        f"fingerprint:{document_path}:resolutions",
        "pass" if resolution_matches else "needs_review",
        "Declared resolutions fingerprint matches the committed input."
        if resolution_matches else
        "Declared resolutions fingerprint does not match the committed input.",
        {
            "recorded_sha256": recorded_resolution_hash,
            "actual_sha256": actual_resolution_hash,
            "recorded_markets": recorded_resolution_count,
            "actual_markets": actual_resolution_count,
            "error": resolution_error,
        },
        links,
        "REQ-EA-03: the owning/integration session must regenerate every affected study artifact atomically after the resolutions input changes; do not edit only a hash or infer a result.",
    )]
    if document_path != TIME_PRICE_DOC:
        return checks
    try:
        actual_candle_hash, actual_candle_files = _candle_fingerprint(root)
        candle_error = None
    except OSError as exc:
        actual_candle_hash, actual_candle_files = None, None
        candle_error = f"{CANDLES}: {type(exc).__name__}: {exc}"
    recorded_candle_hash = inputs.get("candles_sha256")
    recorded_candle_files = inputs.get("candle_files")
    candle_matches = (
        actual_candle_hash is not None
        and recorded_candle_hash == actual_candle_hash
        and recorded_candle_files == actual_candle_files
    )
    checks.append(_check(
        f"fingerprint:{document_path}:candles",
        "pass" if candle_matches else "needs_review",
        "Declared candle fingerprint and file count match the committed input."
        if candle_matches else
        "Declared candle fingerprint or file count does not match the committed input.",
        {
            "recorded_sha256": recorded_candle_hash,
            "actual_sha256": actual_candle_hash,
            "recorded_files": recorded_candle_files,
            "actual_files": actual_candle_files,
            "error": candle_error,
        },
        links + [github_link(CANDLES)],
        "REQ-EA-03: regenerate the primary study and its candle fingerprint atomically; leave missing values blank rather than imputing them.",
    ))
    return checks


def check_raw_provenance(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Report missing row-level provenance without inventing a source."""
    missing_source = sum(not row.get("source_url") for row in rows)
    missing_class = sum(not row.get("data_class") for row in rows)
    ok = missing_source == 0 and missing_class == 0
    return _check(
        "raw_tick_row_provenance",
        "pass" if ok else "needs_review",
        "Every raw tick row carries explicit provenance fields."
        if ok else
        "Raw tick rows lack per-row source/data-class fields; endpoint-level links are not row-level verification.",
        {
            "rows": len(rows),
            "rows_missing_source_url": missing_source,
            "rows_missing_data_class": missing_class,
            "external_source_fetched_by_this_audit": False,
        },
        [github_link(RAW_TICKS), OFFICIAL_REFERENCES_NOT_FETCHED[0]],
        "The capture owner must add row-level provenance or label the dataset endpoint-level/unverified; do not infer missing sources.",
    )


def check_legacy_narrative(root: Path) -> dict[str, Any]:
    """Flag an exact unqualified causal phrase for owner review.

    This is a text/provenance check, not a semantic judgment by a model.  The
    newer robustness document supplies the countervailing recorded caveat.
    """
    links = [github_link(LEGACY_REPORT), github_link(ROBUSTNESS_DOC)]
    try:
        legacy_text = (root / LEGACY_REPORT).read_text(encoding="utf-8")
        legacy_error = None
    except OSError as exc:
        legacy_text = ""
        legacy_error = f"{LEGACY_REPORT}: {type(exc).__name__}: {exc}"
    robust, robust_error = _read_json(root / ROBUSTNESS_DOC)
    phrase = "Time-to-close is the dominant"
    phrase_present = phrase in legacy_text
    if legacy_error or (phrase_present and robust_error) or robust is None:
        return _check(
            "legacy_narrative_causal_wording", "needs_review",
            "The legacy narrative could not be reconciled with the robustness caveat.",
            {"legacy_error": legacy_error, "robustness_error": robust_error,
             "exact_phrase_present": phrase_present},
            links,
            "The owning/integration session must qualify or remove the causal wording and link the current robustness caveat.",
        )
    if not phrase_present:
        return _check(
            "legacy_narrative_causal_wording", "pass",
            "The exact unqualified 'dominant covariate' phrase is not present.",
            {"exact_phrase_present": False}, links,
            "Keep future narrative claims descriptive and linked to the recorded robustness caveats.",
        )
    confounds = (robust.get("confounds_and_robustness") or {})
    return _check(
        "legacy_narrative_causal_wording", "needs_review",
        "The legacy report contains an unqualified causal phrase while the current robustness study records a composition confound.",
        {
            "exact_phrase_present": True,
            "robustness_why": confounds.get("why"),
            "robustness_reading": confounds.get("reading") or [],
            "robustness_note": robust.get("note"),
        },
        links,
        "REQ-EA-02: qualify or remove 'Time-to-close is the dominant covariate'; do not present an all-topic association as a clean causal time effect.",
    )


def check_legacy_artifact(
    root: Path, rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Check both the machine output and its narrative against a fresh rebuild."""
    committed, committed_error = _read_json(root / LEGACY_STATS)
    fresh, fresh_error = recompute_legacy_stats(root)
    links = [github_link(LEGACY_STATS), github_link(LEGACY_REPORT), github_link(LEGACY_BUILDER)]
    if committed_error or fresh_error or committed is None or fresh is None:
        return [_check(
            "legacy_time_price_rebuild", "needs_review",
            "The legacy time/price artifact could not be reproduced offline.",
            {"committed_error": committed_error, "fresh_error": fresh_error},
            links,
            "Restore the inputs/builder or regenerate the artifact atomically; do not publish stale values.",
        )]
    comparison = compare_legacy_documents(committed, fresh)
    current_rows = len(rows)
    committed_rows = (committed.get("counts") or {}).get("tick_rows")
    try:
        report_text = (root / LEGACY_REPORT).read_text(encoding="utf-8")
        report_error = None
    except OSError as exc:
        report_text = ""
        report_error = f"{LEGACY_REPORT}: {type(exc).__name__}: {exc}"
    current_label = f"{current_rows:,}"
    committed_label = f"{committed_rows:,}" if isinstance(committed_rows, int) else None
    report_has_current = current_label in report_text
    report_has_committed = bool(committed_label and committed_label in report_text)
    counts_match = comparison["committed_counts"] == comparison["fresh_counts"]
    report_matches = report_has_current and not report_error
    ok = comparison["matches_excluding_generated_at"] and counts_match and report_matches
    return [
        _check(
            "legacy_time_price_rebuild",
            "pass" if ok else "needs_review",
            "Legacy machine output and narrative match a fresh offline rebuild."
            if ok else
            "Legacy time/price output is stale relative to the current raw input and fresh rebuild.",
            {
                **comparison,
                "raw_tick_rows": current_rows,
                "report_error": report_error,
                "report_contains_current_row_count": report_has_current,
                "report_contains_committed_row_count": report_has_committed,
                "note": "Fresh values are computed from committed inputs; no external value is inferred.",
            },
            links,
            "REQ-EA-01: the owning/integration session must regenerate the legacy JSON and Markdown atomically, then re-check the narrative's causal wording. Do not silently mix a test-run snapshot into a branch.",
        )
    ]


def build_audit(root: Path = ROOT, *, now: datetime | None = None) -> dict[str, Any]:
    """Build a no-network report from the checkout at ``root``."""
    root = root.resolve()
    now = now or datetime.now(timezone.utc)
    rows, raw, raw_error = _read_ticks(root / RAW_TICKS)
    checks: list[dict[str, Any]] = []
    if raw_error:
        checks.append(_check(
            "raw_tick_input", "needs_review", raw_error, {"path": str(RAW_TICKS)},
            [github_link(RAW_TICKS)],
            "Restore a valid JSONL input before using any time/price result.",
        ))
    else:
        checks.append(check_raw_provenance(rows))
        assert raw is not None
        checks.append(check_tick_fingerprint(root, TIME_PRICE_DOC, rows, raw))
        checks.extend(check_auxiliary_fingerprints(root, TIME_PRICE_DOC))
        checks.append(check_tick_fingerprint(root, ROBUSTNESS_DOC, rows, raw))
        checks.extend(check_auxiliary_fingerprints(root, ROBUSTNESS_DOC))
        checks.extend(check_legacy_artifact(root, rows))
        checks.append(check_legacy_narrative(root))
    return {
        "audit": "arena-ea948123 offline evidence-drift audit",
        "generated_at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ok": all(row["status"] == "pass" for row in checks),
        "network_calls": 0,
        "credential_values_read": False,
        "orders_placed": False,
        "external_sources_fetched": False,
        "official_references_not_fetched": OFFICIAL_REFERENCES_NOT_FETCHED,
        "raw_input": {
            "path": str(RAW_TICKS),
            "rows": len(rows) if not raw_error else None,
            "error": raw_error,
        },
        "checks": checks,
        "scope_limit": (
            "This is an offline repository/artifact audit, not fresh official-source verification, "
            "account reconciliation, profitability evidence, or trade authorization."
        ),
    }


def render_markdown(report: dict[str, Any]) -> str:
    """Render a concise manual-review record from the JSON report."""
    lines = [
        "# Evidence drift verification — arena-ea948123",
        "",
        f"Audit timestamp: `{report['generated_at']}`",
        f"Overall artifact health: **{'PASS' if report['ok'] else 'NEEDS REVIEW'}**",
        f"Raw tick rows observed: **{report['raw_input']['rows']}**",
        "",
        "## Scope and limits",
        "",
        report["scope_limit"],
        "",
        "No network request, credential read, workflow dispatch, or order was performed. "
        "Official endpoints below are manual-review references, not freshly fetched sources.",
        "",
        "## Checks",
        "",
        "| Check | Status | Observation |",
        "|---|---|---|",
    ]
    for row in report["checks"]:
        observation = row["observation"].replace("|", "\\|")
        lines.append(f"| `{row['id']}` | **{row['status']}** | {observation} |")
    lines.extend(["", "## Required follow-up", ""])
    for row in report["checks"]:
        if row["status"] != "pass":
            lines.append(f"- **{row['id']}:** {row['required_action']}")
            for link in row["manual_review_links"]:
                lines.append(f"  - [manual review]({link})")
    lines.extend([
        "",
        "## Manual official-source references (not fetched)",
        "",
    ])
    lines.extend(f"- {url}" for url in report["official_references_not_fetched"])
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, help="write the JSON report here")
    parser.add_argument("--markdown-output", type=Path, help="write the Markdown report here")
    args = parser.parse_args(argv)
    report = build_audit(args.root)
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    if args.markdown_output:
        args.markdown_output.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_output.write_text(render_markdown(report), encoding="utf-8")
    print(rendered, end="")
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
