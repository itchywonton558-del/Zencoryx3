#!/usr/bin/env python3
"""Offline execution/publication boundary audit for arena-6e528b98.

This program deliberately has no network or credential code.  It reads committed
artifacts and source text, copies observed values, and produces a fail-closed
report.  A ``pass`` means only the named local invariant held; it does not mean
that an external league, sportsbook, or exchange source was fetched or verified.

No order, workflow dispatch, connector call, or secret read is performed.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
SESSION = "arena-6e528b98"
BRANCH = "arena/6e528b98-zencoryx3"
REPOSITORY = "itchywonton558-del/Zencoryx3"

PICKS = Path("docs/data/picks.json")
PROJECTIONS = Path("docs/data/projections.json")
SLATE = Path("docs/data/slate.json")
CAPTURE = Path("docs/data/kalshi_sports.json")
CONSOLE = Path("docs/data/live_console.json")
DEMO = Path("data/demo/summary.json")
REPLAY = Path("data/marketlab/report.json")
DAILY = Path(".github/workflows/daily.yml")
DEMO_LIVE = Path(".github/workflows/demo_live.yml")
LEGACY_RUNNER = Path("scripts/run_pipeline.py")
TRADER = Path("src/paper/trader.py")
NBA_COLLECTOR = Path("pipeline/collectors/nba_cdn.py")
NBA_FIXTURE_TEST = Path("tests/test_nba_cdn.py")

# Match a complete PEM block, not a documentation reference to a PEM header.
PRIVATE_KEY_PEM_RE = re.compile(
    r"-----BEGIN (?P<label>(?:[A-Z0-9]+ )*PRIVATE KEY)-----\r?\n"
    r"(?:[A-Za-z0-9+/]{4,76}={0,2}\r?\n)+"
    r"-----END (?P=label)-----"
)

OFFICIAL_LINKS = {
    "nba_schedule": "https://www.nba.com/schedule",
    "nfl_schedule": "https://www.nfl.com/schedules/",
    "ncaa_football": "https://www.ncaa.com/scoreboard/football/d1",
    "ncaa_basketball_men": "https://www.ncaa.com/scoreboard/basketball-men/d1",
    "ncaa_basketball_women": "https://www.ncaa.com/scoreboard/basketball-women/d1",
    "draftkings": "https://sportsbook.draftkings.com/",
    "kalshi_api_keys": "https://docs.kalshi.com/getting_started/api_keys",
    "kalshi_demo_markets": "https://external-api.demo.kalshi.co/trade-api/v2/markets",
}


def github_link(path: str | Path, *, branch: str = BRANCH) -> str:
    """Return a repository source link for manual review, not a fetch assertion."""
    return f"https://github.com/{REPOSITORY}/blob/{quote(branch, safe='/')}/{quote(str(path), safe='/')}"


def workflow_link(name: str) -> str:
    return f"https://github.com/{REPOSITORY}/actions/workflows/{quote(name)}"


def _read_text(root: Path, relative: Path) -> str:
    return (root / relative).read_text(encoding="utf-8", errors="replace")


def _read_json(root: Path, relative: Path) -> tuple[dict[str, Any], str | None]:
    try:
        value = json.loads(_read_text(root, relative))
    except (OSError, json.JSONDecodeError) as exc:
        return {}, f"{relative}: {type(exc).__name__}"
    if not isinstance(value, dict):
        return {}, f"{relative}: expected a JSON object"
    return value, None


def _tracked_files(root: Path) -> tuple[list[str], str | None]:
    try:
        result = subprocess.run(
            ["git", "ls-files", "-z"], cwd=root, check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        return [], f"git ls-files unavailable: {type(exc).__name__}"
    return [item.decode("utf-8", "surrogateescape") for item in result.stdout.split(b"\0") if item], None


def scan_tracked_private_keys(root: Path) -> dict[str, Any]:
    """Return paths/counts only; never return or print matched key material."""
    files, error = _tracked_files(root)
    hits: list[str] = []
    scanned = 0
    skipped: list[str] = []
    for relative in files:
        path = root / relative
        try:
            if not path.is_file() or path.stat().st_size > 20 * 1024 * 1024:
                skipped.append(relative)
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            skipped.append(relative)
            continue
        scanned += 1
        if PRIVATE_KEY_PEM_RE.search(text):
            hits.append(relative)
    return {
        "files_scanned": scanned,
        "files_skipped": len(skipped),
        "private_key_blocks_found": len(hits),
        "paths": hits,
        "scan_error": error,
        "note": "Only complete PEM blocks are reported; no key contents are returned.",
    }


def scheduled_demo_flags(workflow: str, trader: str) -> dict[str, Any]:
    """Static text observations for the cross-scope demo-live inconsistency."""
    flags = {
        "scheduled_trigger": "schedule:" in workflow,
        "live_demo_argument": "--data-mode LIVE_DEMO" in workflow,
        "synthetic_signal_flag": "--allow-synthetic-signals" in workflow,
        "direct_main_push": "git push origin main" in workflow,
        "write_permission": "contents: write" in workflow,
        "current_trader_refuses_live_demo": (
            'if data_mode != "SIMULATED"' in trader
            and "LIVE_DEMO is disabled" in trader
        ),
    }
    risky_names = (
        "scheduled_trigger", "live_demo_argument", "synthetic_signal_flag",
        "direct_main_push", "write_permission",
    )
    risky = any(flags[name] for name in risky_names)
    observation = (
        "The scheduled workflow still contains an order-entry path and a direct main push; "
        "the current trader source contains an unconditional LIVE_DEMO refusal. This is a "
        "source inconsistency to reconcile, not proof that an order was placed or that the "
        "workflow ran successfully."
        if risky else
        "No scheduled trigger, remote order argument, synthetic-signal flag, direct main push, "
        "or write permission was found. The current trader source retains its LIVE_DEMO refusal; "
        "this is a source-level safety check, not proof of an external run."
    )
    return {
        "flags": flags,
        "present": [name for name, present in flags.items() if present],
        "risky": risky,
        "observation": observation,
    }


def _check(
    checks: list[dict[str, Any]],
    check_id: str,
    status: str,
    title: str,
    observation: str,
    evidence: Iterable[str],
    links: Iterable[str],
    action: str = "",
) -> None:
    checks.append({
        "id": check_id,
        "status": status,
        "title": title,
        "observation": observation,
        "evidence": list(evidence),
        "manual_review_links": list(links),
        "required_action": action,
        "blocking": status != "pass",
    })


def _status_counts(checks: list[dict[str, Any]]) -> dict[str, int]:
    return dict(sorted(Counter(row["status"] for row in checks).items()))


def build_audit(root: Path = ROOT, *, now: datetime | None = None) -> dict[str, Any]:
    """Build a report from local files only.  No network functions are called."""
    root = root.resolve()
    now = now or datetime.now(timezone.utc)
    picks, picks_error = _read_json(root, PICKS)
    projections, projections_error = _read_json(root, PROJECTIONS)
    slate, slate_error = _read_json(root, SLATE)
    capture, capture_error = _read_json(root, CAPTURE)
    console, console_error = _read_json(root, CONSOLE)
    demo, demo_error = _read_json(root, DEMO)
    replay, replay_error = _read_json(root, REPLAY)
    daily, daily_error = (_read_text(root, DAILY), None) if (root / DAILY).is_file() else ("", f"{DAILY}: missing")
    demo_live, demo_live_error = (_read_text(root, DEMO_LIVE), None) if (root / DEMO_LIVE).is_file() else ("", f"{DEMO_LIVE}: missing")
    legacy, legacy_error = (_read_text(root, LEGACY_RUNNER), None) if (root / LEGACY_RUNNER).is_file() else ("", f"{LEGACY_RUNNER}: missing")
    trader, trader_error = (_read_text(root, TRADER), None) if (root / TRADER).is_file() else ("", f"{TRADER}: missing")
    nba_collector, nba_collector_error = (_read_text(root, NBA_COLLECTOR), None) if (root / NBA_COLLECTOR).is_file() else ("", f"{NBA_COLLECTOR}: missing")
    nba_fixture, nba_fixture_error = (_read_text(root, NBA_FIXTURE_TEST), None) if (root / NBA_FIXTURE_TEST).is_file() else ("", f"{NBA_FIXTURE_TEST}: missing")
    # PR #165 keeps the stale-schedule regression beside the NBA fixture tests.
    nba_clock = nba_fixture

    artifact_errors = [error for error in (picks_error, projections_error, slate_error, capture_error, console_error, demo_error, replay_error, daily_error, demo_live_error, legacy_error, trader_error, nba_collector_error, nba_fixture_error) if error]
    capture_generated_at = capture.get("generated_at")
    console_capture_generated_at = console.get("capture_generated_at")
    console_link_matches = bool(capture_generated_at) and console_capture_generated_at == capture_generated_at
    clock_independent_success = (
        (
            any(marker in nba_fixture for marker in ("FixtureClock", "FixedDateTime", "_set_fixed_nba_clock"))
            and 'monkeypatch.setattr(mod, "datetime"' in nba_fixture
        )
        or all("now_fn" in text for text in (nba_collector, nba_fixture))
    )
    stale_regression = (
        "def test_run_rejects_stale_schedule" in nba_clock
        or ("StaleFixtureClock" in nba_clock and 'assert summary["schedule_fresh"] is False' in nba_clock)
    )
    nba_clock_guard = (
        not (nba_collector_error or nba_fixture_error)
        and "MAX_SCHEDULE_AGE_H = 36" in nba_collector
        and clock_independent_success
        and stale_regression
        and 'assert summary["schedule_fresh"] is False' in nba_clock
    )
    checks: list[dict[str, Any]] = []

    pick_rows = picks.get("picks", [])
    pick_rows = pick_rows if isinstance(pick_rows, list) else []
    if picks_error:
        _check(checks, "bet_surface", "needs_review", "BET surface artifact missing or invalid", picks_error, [str(PICKS)], [github_link(PICKS)], "Restore a valid gated artifact before publication.")
    elif picks.get("publishable") is False and not pick_rows:
        _check(checks, "bet_surface", "pass", "BET surface is empty and non-publishable", f"publishable={picks.get('publishable')}; picks={len(pick_rows)}; comparison_note={picks.get('comparison_note')}", [str(PICKS)], [github_link(PICKS)], "Keep the surface empty until every external and model gate is independently satisfied.")
    else:
        _check(checks, "bet_surface", "needs_review", "BET surface requires review", f"publishable={picks.get('publishable')!r}; picks={len(pick_rows)}", [str(PICKS)], [github_link(PICKS)], "Do not treat a non-empty or publishable artifact as verified without fresh external evidence.")

    projection_rows = projections.get("rows", [])
    projection_rows = projection_rows if isinstance(projection_rows, list) else []
    if projections_error:
        _check(checks, "projection_surface", "needs_review", "PROJECTION artifact missing or invalid", projections_error, [str(PROJECTIONS)], [github_link(PROJECTIONS)], "Restore the gated projection artifact.")
    elif projections.get("publishable") is False and not projection_rows:
        _check(checks, "projection_surface", "pass", "PROJECTION and BET surfaces remain separate", f"publishable={projections.get('publishable')}; rows={len(projection_rows)}; separation_note={projections.get('separation_note')}", [str(PROJECTIONS)], [github_link(PROJECTIONS)])
    else:
        _check(checks, "projection_surface", "needs_review", "PROJECTION rows require review", f"publishable={projections.get('publishable')!r}; rows={len(projection_rows)}", [str(PROJECTIONS)], [github_link(PROJECTIONS)], "Verify every row and keep prices out of the projection surface.")

    if legacy_error:
        _check(checks, "legacy_live_guard", "needs_review", "Legacy live-mode guard cannot be checked", legacy_error, [str(LEGACY_RUNNER)], [github_link(LEGACY_RUNNER)], "Restore the fail-closed guard and its regression test.")
    elif "LIVE mode is disabled" in legacy and "ap.error" in legacy:
        _check(checks, "legacy_live_guard", "pass", "Legacy runner refuses LIVE mode", "The source contains an explicit LIVE mode refusal through argparse; this is a source-level check only.", [str(LEGACY_RUNNER), "tests/test_run_pipeline_safety.py"], [github_link(LEGACY_RUNNER), github_link("tests/test_run_pipeline_safety.py")])
    else:
        _check(checks, "legacy_live_guard", "needs_review", "Legacy LIVE mode guard is not explicit", "The expected refusal text or argparse error was not found.", [str(LEGACY_RUNNER)], [github_link(LEGACY_RUNNER)], "Block LIVE mode before data writes, client construction, or orders.")

    daily_markers = {
        "contents_read": "contents: read" in daily,
        "no_contents_write": "contents: write" not in daily,
        "no_secrets": "secrets." not in daily,
        "no_trader": "src.paper.trader" not in daily,
        "no_order_call": "place_demo_order" not in daily,
    }
    if daily_error or not all(daily_markers.values()):
        _check(checks, "daily_read_only", "needs_review", "Daily workflow is not demonstrably read-only", f"markers={daily_markers}; {daily_error or 'one or more safety markers missing'}", [str(DAILY)], [workflow_link(DAILY.name)], "Keep scheduled research credential-free and read-only.")
    else:
        _check(checks, "daily_read_only", "pass", "Daily workflow is read-only by source inspection", f"markers={daily_markers}", [str(DAILY)], [workflow_link(DAILY.name)])

    scheduled_risky = False
    if demo_live_error or trader_error:
        scheduled_risky = True
        _check(checks, "scheduled_demo_live", "needs_review", "Scheduled demo-live boundary cannot be checked", f"{demo_live_error or ''} {trader_error or ''}".strip(), [str(DEMO_LIVE), str(TRADER)], [workflow_link(DEMO_LIVE.name), github_link(TRADER)], "Reconcile the workflow with the current trader refusal.")
    else:
        flags = scheduled_demo_flags(demo_live, trader)
        risky = flags["risky"]
        scheduled_risky = risky
        _check(
            checks,
            "scheduled_demo_live",
            "needs_review" if risky else "pass",
            "Scheduled demo-live workflow/trader inconsistency" if risky else "Scheduled demo-live order path is disabled",
            flags["observation"] + f" flags={flags['flags']}",
            [str(DEMO_LIVE), str(TRADER)],
            [workflow_link(DEMO_LIVE.name), github_link(TRADER)],
            "REQ-6E528-01: remove or disable scheduled synthetic-signal order entry and direct pushes; add a regression test."
            if risky else
            "Keep the workflow dispatch-only and read-only; any future order runner must be separately gated and reviewed.",
        )

    credential_markers = {
        "key_id_secret": "secrets.KALSHI_KEY_ID" in demo_live,
        "private_key_secret": "secrets.KALSHI_PRIVATE_KEY" in demo_live,
        "no_dispatch_key_id": "inputs.key_id" not in demo_live,
        "no_dispatch_private_key": "inputs.private_key" not in demo_live,
    }
    credential_free_read_only = (
        not demo_live_error
        and "contents: read" in demo_live
        and "contents: write" not in demo_live
        and "secrets." not in demo_live
        and "KALSHI_PRIVATE_KEY" not in demo_live
        and "KALSHI_KEY_ID" not in demo_live
    )
    if credential_free_read_only:
        _check(checks, "credential_transport", "pass", "Credential-free read-only workflow", "No credentials are required by the current dispatch-only safety workflow; no secret value was read.", [str(DEMO_LIVE)], [workflow_link(DEMO_LIVE.name)])
    elif demo_live_error or not all(credential_markers.values()):
        _check(checks, "credential_transport", "needs_review", "Credential transport needs review", f"markers={credential_markers}; secret values were not inspected", [str(DEMO_LIVE)], [workflow_link(DEMO_LIVE.name)], "Use approved Actions secrets only; never dispatch or commit key material.")
    else:
        _check(checks, "credential_transport", "pass", "Credential references are secret-only by source inspection", f"markers={credential_markers}; no secret value was read", [str(DEMO_LIVE)], [workflow_link(DEMO_LIVE.name)])

    key_scan = scan_tracked_private_keys(root)
    if key_scan["scan_error"] or key_scan["private_key_blocks_found"]:
        _check(checks, "tracked_key_scan", "needs_review", "Tracked-file private-key scan requires attention", json.dumps(key_scan, sort_keys=True), ["tracked files"], [github_link("tests/test_tracked_credential_scan.py")], "Remove and rotate any exposed key; do not publish its contents.")
    else:
        _check(checks, "tracked_key_scan", "pass", "No complete private-key PEM block found in tracked files", json.dumps({k: v for k, v in key_scan.items() if k != "paths"}, sort_keys=True), ["tracked files"], [github_link("tests/test_tracked_credential_scan.py")])

    probe = demo.get("probe", {}) if isinstance(demo.get("probe"), dict) else {}
    run = demo.get("run", {}) if isinstance(demo.get("run"), dict) else {}
    demo_observation = {
        "generated_at": demo.get("generated_at"),
        "data_class": demo.get("data_class"),
        "auth_ok": probe.get("auth_ok"),
        "reachable": probe.get("reachable"),
        "http_status": probe.get("http_status"),
        "settled_total": demo.get("settled_total"),
        "gate_min_settled": demo.get("gate_min_settled"),
        "gate_status": demo.get("gate_status"),
        "net_pnl_usd_settled": demo.get("net_pnl_usd_settled"),
        "portfolio_recorded": demo.get("portfolio") is not None,
        "reconcile": run.get("reconcile"),
    }
    _check(checks, "demo_account_evidence", "unverified", "Demo account state is not independently verified", json.dumps(demo_observation, sort_keys=True), [str(DEMO)], [github_link(DEMO), OFFICIAL_LINKS["kalshi_api_keys"]], "Treat recorded authentication/reconciliation as historical; independently re-read authenticated balance/positions/orders/fills before claiming current account performance. Key rotation remains an owner action.")

    totals = replay.get("totals", {}) if isinstance(replay.get("totals"), dict) else {}
    replay_observation = {
        "generated_at": replay.get("generated_at"),
        "data_class": replay.get("data_class"),
        "totals": totals,
        "note": replay.get("note"),
    }
    _check(checks, "replay_evidence", "unverified", "Recorded replay is not sports-prop validation", json.dumps(replay_observation, sort_keys=True), [str(REPLAY)], [github_link(REPLAY), OFFICIAL_LINKS["kalshi_demo_markets"]], "Do not promote replay or demo P&L as DraftKings player-prop evidence; require chronological out-of-sample validation.")

    gates = slate.get("gates", []) if isinstance(slate.get("gates"), list) else []
    gate_status = Counter(str(row.get("status", "UNVERIFIED")) for row in gates if isinstance(row, dict))
    unverified_datasets = [row.get("dataset") for row in gates if isinstance(row, dict) and row.get("status") != "VERIFIED"]
    slate_observation = {
        "artifact_error": slate_error,
        "status_counts": dict(sorted(gate_status.items())),
        "not_verified_datasets": unverified_datasets,
        "note": "No external official page was fetched by this audit.",
    }
    _check(checks, "official_slate_freshness", "unverified", "Official slate inputs are not freshly verified", json.dumps(slate_observation, sort_keys=True), [str(SLATE)], [github_link(SLATE), OFFICIAL_LINKS["nba_schedule"], OFFICIAL_LINKS["nfl_schedule"], OFFICIAL_LINKS["ncaa_basketball_men"], OFFICIAL_LINKS["ncaa_basketball_women"]], "Obtain timestamped official payloads with hashes and provenance gates; leave unconfirmed values blank.")

    status_counts = _status_counts(checks)
    blocking_ids = [row["id"] for row in checks if row["blocking"]]
    scheduled_answer = (
        "No source-level reconciliation is visible: the workflow retains scheduled/order-entry markers while the trader contains an unconditional refusal."
        if scheduled_risky else
        "Resolved in this branch: the workflow is dispatch-only and read-only, and the trader retains its unconditional refusal. No external run was verified."
    )
    scheduled_needed = (
        "Owner-reviewed workflow and trader change, plus an offline regression test proving no scheduled order path or direct main push remains."
        if scheduled_risky else
        "Keep the read-only guard in CI; any future order runner needs a separate reviewed provenance, credential, and reconciliation design."
    )
    scheduled_discovery = (
        "Reconcile REQ-6E528-01 in the owning session; this audit did not edit or dispatch that workflow."
        if scheduled_risky else
        "Review the committed guard and its regression test; do not re-enable order entry without fresh verified inputs and an explicit safety review."
    )
    reconcile = demo_observation.get("reconcile")
    reconcile_state = "skipped" if not isinstance(reconcile, dict) or reconcile.get("skipped") else "recorded fetch results"
    demo_answer = (
        f"Recorded artifact reports auth_ok={demo_observation['auth_ok']!r}, "
        f"settled={demo_observation['settled_total']}/{demo_observation['gate_min_settled']}, "
        f"and reconciliation={reconcile_state}; this audit did not independently verify "
        "current account state or profitability."
    )
    questions = [
        {
            "question": "Can an authorized DraftKings feed provide a current, identical player/market/side/line and a complete price pair for every requested league?",
            "answer": "Not established by the committed BET artifact; its comparison note says no DraftKings feed is connected.",
            "needed": "Permitted feed terms, event/market identifiers, timestamp, raw response hash, line, price, and settlement/push rules.",
            "discovery": "Obtain an authorized feed and archive raw quotes; do not infer prices from Kalshi or synthetic rows.",
            "sources": [OFFICIAL_LINKS["draftkings"], github_link(PICKS)],
        },
        {
            "question": "Are schedule, result, team-stat, injury, rotation, and player-log inputs fresh and source-verified for the slate?",
            "answer": f"No fresh verification was performed here; the local slate artifact lists {len(unverified_datasets)} datasets not marked VERIFIED.",
            "needed": "Official payload, retrieval/revision timestamps, SHA-256, freshness gate, and one row per game/player as applicable.",
            "discovery": "Repair official adapters and rerun provenance/freshness gates; keep unconfirmed cells blank.",
            "sources": [OFFICIAL_LINKS["nba_schedule"], OFFICIAL_LINKS["nfl_schedule"], OFFICIAL_LINKS["ncaa_football"], OFFICIAL_LINKS["ncaa_basketball_men"], OFFICIAL_LINKS["ncaa_basketball_women"], github_link(SLATE)],
        },
        {
            "question": "Does the scheduled demo-live workflow agree with the current trader's LIVE_DEMO refusal?",
            "answer": scheduled_answer,
            "needed": scheduled_needed,
            "discovery": scheduled_discovery,
            "sources": [workflow_link(DEMO_LIVE.name), github_link(DEMO_LIVE), github_link(TRADER)],
        },
        {
            "question": "Can demo orders, fills, positions, and settlement be reconciled without exposing credentials?",
            "answer": demo_answer,
            "needed": "Owner-confirmed key rotation, fresh authenticated read-back, client-order idempotency, fill/fee reconciliation, and exposure caps.",
            "discovery": "Confirm rotation of the chat-exposed key and use only approved GitHub secrets; never paste a replacement into chat or Git.",
            "sources": [OFFICIAL_LINKS["kalshi_api_keys"], github_link(DEMO), workflow_link(DEMO_LIVE.name)],
        },
        {
            "question": "Is there a validated, selectively skill-based player-prop strategy with positive fee-inclusive expectancy?",
            "answer": "No. BET is empty, the recorded replay reports no robust strategies, and demo evidence is below its own sample gate.",
            "needed": "Frozen signal/universe/settlement rule, measured correlation, chronological holdout, calibration, fees/slippage, uncertainty, and multiple-testing robustness.",
            "discovery": "Run the preregistered strategy on verified historical props with purged time folds and a market-anchored baseline.",
            "sources": [github_link(REPLAY), github_link(PICKS), "https://pro.kalshi.com/canvas"],
        },
    ]

    suggestions = [
        "Keep BET empty and PROJECTION separate until every row has fresh official provenance and an authorized price comparison.",
        "Keep the dispatch-only demo safety workflow read-only; require a separately reviewed, gated runner for any future order entry.",
        "Confirm revocation/rotation of the chat-exposed private key and store any replacement only in approved GitHub secrets.",
        "Build a verified player-prop dataset across NBA, NFL, NCAA football, and men's/women's NCAA basketball before generating picks.",
        "Publish estimator disagreement, measured rho, fees, confidence intervals, and failed gates alongside every strategy result.",
    ]
    limitations = [
        "This offline static audit performs no network requests. GitHub Actions results are recorded separately in COORDINATION.md and are not sports/account verification.",
        "Source links are manual-review pointers, not proof of reachability or that a linked page matches an artifact.",
        "Workflow findings are text observations, not a YAML parse, runner execution, or proof that an order was placed.",
        "Artifact values are copied from committed JSON and may be stale; they are not independently verified account or sports facts.",
        "A local pass denotes only the stated code/artifact invariant; it does not establish predictive skill or profitability.",
        "The audit script used no credentials or connected apps, placed no orders, and dispatched no workflows; this statement does not describe later manual CI integration.",
        "The chat-exposed private key must be treated as compromised; the owner must confirm its rotation. It was not read, reproduced, stored, or used by this audit.",
    ]

    return {
        "schema_version": "1.0",
        "session": SESSION,
        "branch": BRANCH,
        "generated_at": now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "data_class": "LOCAL_STATIC_AUDIT",
        "decision": "NO_BET",
        "decision_reason": "External sources and authenticated account state were not verified; blocking checks remain.",
        "external_sources_fetched": False,
        "summary": {
            "status_counts": status_counts,
            "blocking_check_ids": blocking_ids,
            "bet_surface_publishable": picks.get("publishable"),
            "bet_picks": len(pick_rows),
            "projection_publishable": projections.get("publishable"),
            "projection_rows": len(projection_rows),
            "demo": demo_observation,
            "replay": replay_observation,
            "private_key_scan": {k: v for k, v in key_scan.items() if k != "paths"},
            "handoff_reconciliation": {
                "capture_generated_at": capture_generated_at,
                "console_capture_generated_at": console_capture_generated_at,
                "console_generated_at": console.get("generated_at"),
                "console_link_matches": console_link_matches,
                "nba_clock_guard_present": nba_clock_guard,
            },
            "artifact_errors": artifact_errors,
        },
        "checks": checks,
        "questions": questions,
        "suggestions": suggestions,
        "limitations": limitations,
        "official_manual_review_links": OFFICIAL_LINKS,
        "coordination_requests": [
            {"id": "REQ-6E528-01", "owner": "demo-live owner", "status": "open" if scheduled_risky else "resolved_in_this_branch", "request": "Reconcile scheduled demo-live order entry with the current LIVE_DEMO refusal; the handoff disabled the scheduled path and added a read-only regression guard."},
            {"id": "REQ-6E528-02", "owner": "operator", "status": "open", "request": "Confirm revocation/rotation of the chat-exposed key and provision any replacement only through approved GitHub secrets; authenticated demo success alone does not establish which key was used."},
            {
                "id": "REQ-6E528-03",
                "owner": "live-console owner",
                "status": "resolved_in_this_branch" if console_link_matches else "open",
                "request": (
                    f"Capture generated_at={capture_generated_at} matches console capture_generated_at={console_capture_generated_at}; console generated_at={console.get('generated_at')} is a separate build timestamp."
                    if console_link_matches else
                    "Rebuild the derived live console so console capture_generated_at equals capture generated_at; do not conflate the separate console generated_at build timestamp."
                ),
            },
            {
                "id": "REQ-6E528-04",
                "owner": "NBA collector/test owner",
                "status": "resolved_in_this_branch" if nba_clock_guard else "open",
                "request": (
                    "A fixed or injected fixture clock and a stale-schedule regression are present; the 36-hour production gate remains in source. This is a source-level check, not a test-run assertion."
                    if nba_clock_guard else
                    "Make the NBA fixture time-independent without weakening the 36-hour gate and retain a stale-schedule refusal regression."
                ),
            },
        ],
    }


def _md(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _links(links: Iterable[str]) -> str:
    return " · ".join(f"[link]({link})" for link in links if link)


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Execution-boundary audit — arena-6e528b98",
        "",
        f"**Decision: {report['decision']}** — no sports player-prop bet is supported by this offline audit.",
        "",
        f"Generated: `{report['generated_at']}` · Data class: `{report['data_class']}` · Branch: `{report['branch']}`",
        "",
        "> **Verification boundary:** the offline audit fetched no external official source, sportsbook, exchange, Actions log, or connected app. GitHub Actions integration results are recorded separately in COORDINATION.md. A local `pass` means only the stated source/artifact invariant held. All external values remain unverified unless a future runner records fresh provenance.",
        "",
        "## Executive readout",
        "",
        "| Check | Status | Observation | Evidence / manual review |",
        "|---|---|---|---|",
    ]
    for row in report["checks"]:
        lines.append(f"| `{row['id']}` | **{row['status']}** | {_md(row['observation'])} | `{_md(', '.join(row['evidence']))}` · {_links(row['manual_review_links'])} |")
    summary = report["summary"]
    lines += [
        "",
        "## Artifact observations",
        "",
        "| Item | Recorded value | Interpretation | Evidence / manual review |",
        "|---|---|---|---|",
        f"| BET surface | publishable={summary['bet_surface_publishable']}; picks={summary['bet_picks']} | Empty/non-publishable is the safe state; no DK comparison is available. | {_links([github_link(PICKS), OFFICIAL_LINKS['draftkings']])} |",
        f"| PROJECTION surface | publishable={summary['projection_publishable']}; rows={summary['projection_rows']} | Separate from prices; no projection is published here. | {_links([github_link(PROJECTIONS)])} |",
        f"| Demo summary | auth_ok={summary['demo']['auth_ok']}; settled={summary['demo']['settled_total']}/{summary['demo']['gate_min_settled']}; gate={summary['demo']['gate_status']} | Recorded artifact only; not a current account statement or profit proof. | {_links([github_link(DEMO), OFFICIAL_LINKS['kalshi_api_keys']])} |",
        f"| Recorded replay | data_class={summary['replay']['data_class']}; totals={json.dumps(summary['replay']['totals'], sort_keys=True)} | Replay is not NBA/NFL/NCAA player-prop validation. | {_links([github_link(REPLAY), OFFICIAL_LINKS['kalshi_demo_markets']])} |",
        "",
        "## Blocking questions, answers, and discovery actions",
        "",
    ]
    for index, item in enumerate(report["questions"], 1):
        lines += [
            f"### {index}. {item['question']}",
            "",
            f"- **Answer from committed evidence:** {item['answer']}",
            f"- **Needed:** {item['needed']}",
            f"- **How to discover:** {item['discovery']}",
            f"- **Manual-review sources:** {_links(item['sources'])}",
            "",
        ]
    lines += ["## Suggestions for review", ""]
    lines.extend(f"- {item}" for item in report["suggestions"])
    lines += ["", "## Coordination requests", ""]
    for item in report["coordination_requests"]:
        lines.append(f"- **{item['id']} ({item['owner']}; {item.get('status', 'open')}):** {item['request']}")
    lines += ["", "## Limitations and security", ""]
    lines.extend(f"- {item}" for item in report["limitations"])
    lines += [
        "",
        "## Reproduce offline",
        "",
        "```bash",
        "python tools/session_6e528b98/execution_boundary_audit.py",
        "python -m pytest tests/test_session_6e528b98_execution_boundary.py -q",
        "```",
        "",
        "The writer creates only the session-scoped JSON and Markdown reports. It does not invoke a workflow or trading client.",
        "",
    ]
    return "\n".join(lines)


def write_report(
    root: Path = ROOT,
    *,
    json_out: Path | None = None,
    markdown_out: Path | None = None,
    now: datetime | None = None,
) -> tuple[Path, Path]:
    root = root.resolve()
    json_out = json_out or root / "data/review/execution_boundary_6e528b98.json"
    markdown_out = markdown_out or root / "reports/verification-2026-12-18-6e528b98.md"
    report = build_audit(root, now=now)
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    markdown_out.write_text(render_markdown(report), encoding="utf-8")
    return json_out, markdown_out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args(argv)
    json_out, markdown_out = write_report(args.root.resolve(), json_out=args.json_out, markdown_out=args.markdown_out)
    report = json.loads(json_out.read_text(encoding="utf-8"))
    print(json.dumps({"decision": report["decision"], "status_counts": report["summary"]["status_counts"], "json": str(json_out), "markdown": str(markdown_out)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
