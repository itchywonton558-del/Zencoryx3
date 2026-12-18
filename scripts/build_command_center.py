#!/usr/bin/env python3
"""Build docs/data/command_center.json from committed repo artifacts.

Strictly read-only over source files and zero inference:
- Missing files or fields stay ``None`` with an explicit reason.
- Observed Kalshi demo data (data/demo/) is kept strictly separate from
  simulated paper data (docs/data/paper.json, data/site/paper_summary.json)
  and recorded-replay studies (docs/data/market_lab.json, time_price*.json).
- Discovers every docs/*.html page from disk and extracts its real <title>.
- Deterministic given ``--now``; never reads environment variables or secrets.
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

PAGE_CATEGORIES: dict[str, tuple[str, str]] = {
    # Overview
    "index.html": ("Overview", "Live command center, freshness badges, and full directory"),
    "executive-summary.html": ("Overview", "One-page current state across data, demo trading, and research"),
    "methodology.html": ("Overview", "Hypothesis, statistical gates, estimators, and settlement rules"),
    # Surfaces
    "projections.html": ("Surfaces", "Safe model projections with no prices mixed in"),
    "picks.html": ("Surfaces", "Gated bet surface with rotation availability column"),
    "props.html": ("Surfaces", "Daily player props & ρ-adjusted parlays"),
    "props-board.html": ("Surfaces", "9-of-10 evidence board with game-log backing"),
    "morning-props.html": ("Surfaces", "Morning props workflow (9-of-10 + DK comparison)"),
    "flagged.html": ("Surfaces", "All irregularities, unverified claims, and open risks"),
    # Sports Data
    "slate.html": ("Sports Data", "Pipeline slate gates and official result feed status"),
    "verified-slate.html": ("Sports Data", "Live verified slate across scheduled games"),
    "injuries.html": ("Sports Data", "Official injury report PDFs with revision + retrieval times"),
    "rotations.html": ("Sports Data", "Top-8 + replacement minutes redistribution"),
    "collected-feeds.html": ("Sports Data", "Raw collected official feeds archive and parity checks"),
    # Markets & Trading
    "live-sports.html": ("Markets & Trading", "Captured Kalshi demo sports board by league"),
    "live-console.html": ("Markets & Trading", "Interactive live console over captured Kalshi feeds"),
    "cross-venue.html": ("Markets & Trading", "DraftKings vs Kalshi cross-venue check"),
    "edge-board.html": ("Markets & Trading", "Daily edge board and league market coverage"),
    "kalshi.html": ("Markets & Trading", "Live price-vs-time chart, order-book ladder & ≥$0.10 jumps"),
    "events.html": ("Markets & Trading", "Market lifecycle and official settlement tracking"),
    "paper.html": ("Markets & Trading", "Simulated paper portfolio (separate from demo orders)"),
    "trade-analytics.html": ("Markets & Trading", "Breakdown of 84 demo-runner rows by type & evidence"),
    "ledger.html": ("Markets & Trading", "Tamper-evident hash-chained ledger verification"),
    # Research & Audits
    "strategies.html": ("Research & Audits", "Pre-registered strategy leaderboard and gate checks"),
    "market-lab.html": ("Research & Audits", "Recorded-replay strategy lab (after fees)"),
    "time-price.html": ("Research & Audits", "Time × price dynamics and calibration study"),
    "time-price-robustness.html": ("Research & Audits", "Out-of-sample robustness cuts and liquidity limits"),
    "temporal-research.html": ("Research & Audits", "Temporal research study on Kalshi contract behavior"),
    "validation.html": ("Research & Audits", "Estimator disagreement, ρ-parlays, and attack review"),
    "falsification.html": ("Research & Audits", "Gate calibration against null and planted-edge worlds"),
    "verification.html": ("Research & Audits", "Source-URL & allowlist audit across data tables"),
    "performance-audit-5978f553.html": ("Research & Audits", "Independent performance evidence audit (5978f553)"),
    "review-2f6d5539.html": ("Research & Audits", "Next-quote evidence review (2f6d5539)"),
    "review-432106bb.html": ("Research & Audits", "Time↔price pre-registered study (432106bb)"),
    "session-83f3916d.html": ("Research & Audits", "Session 83f3916d verification & live snapshot"),
    # Project & Governance
    "sources.html": ("Project & Governance", "Official source registry and reachability probe"),
    "questions.html": ("Project & Governance", "Open questions required before decisions"),
    "suggestions.html": ("Project & Governance", "Site, modeling, and process suggestions with status"),
    "limitations.html": ("Project & Governance", "Connected-tools limitations & maintain log"),
    "coordination.html": ("Project & Governance", "Parallel-session task board and handoffs"),
}

CATEGORY_ORDER = [
    "Overview",
    "Surfaces",
    "Sports Data",
    "Markets & Trading",
    "Research & Audits",
    "Project & Governance",
    "Other",
]


def _parse_ts(val: Any) -> datetime | None:
    if not isinstance(val, str) or not val.strip():
        return None
    s = val.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _load_json(root: Path, rel: str) -> tuple[Any | None, str | None]:
    p = root / rel
    if not p.is_file():
        return None, f"missing: {rel}"
    try:
        return json.loads(p.read_text(encoding="utf-8")), None
    except Exception as exc:
        return None, f"invalid_json: {rel} ({exc})"


def _get_ts(doc: Any, *keys: str) -> str | None:
    if not isinstance(doc, dict):
        return None
    for k in keys:
        v = doc.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return None


def _cadence_row(
    now: datetime,
    row_id: str,
    label: str,
    rel_path: str,
    ts: str | None,
    max_age_min: int,
    data_class: str,
    page: str | None,
    root: Path,
    err: str | None = None,
) -> dict[str, Any]:
    exists = (root / rel_path).is_file()
    dt = _parse_ts(ts)
    age_min: float | None = None
    if dt is not None:
        age_min = round(max(0.0, (now - dt).total_seconds() / 60.0), 1)
    if err or not exists:
        freshness = "missing"
    elif age_min is None:
        freshness = "unknown"
    elif age_min <= max_age_min:
        freshness = "fresh"
    elif age_min <= max_age_min * 2:
        freshness = "aging"
    else:
        freshness = "stale"
    return {
        "id": row_id,
        "label": label,
        "path": rel_path,
        "timestamp": ts,
        "age_minutes": age_min,
        "max_age_minutes": max_age_min,
        "freshness": freshness,
        "data_class": data_class,
        "page": page,
        "error": err,
    }


def _collect_directory(root: Path) -> list[dict[str, Any]]:
    docs_dir = root / "docs"
    if not docs_dir.is_dir():
        return []
    nav_pages: set[str] = set()
    site_js = docs_dir / "assets" / "js" / "site.js"
    if site_js.is_file():
        nav_pages = set(re.findall(r'"([a-z0-9_-]+\.html)"', site_js.read_text(encoding="utf-8", errors="replace")))

    items: list[dict[str, Any]] = []
    for path in sorted(docs_dir.glob("*.html")):
        raw = path.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"<title>(.*?)</title>", raw, re.S | re.I)
        title = html_lib.unescape(m.group(1).strip()) if m else path.stem
        title = re.sub(r"\s*[·|]\s*Zencoryx3\s*$", "", title).strip()
        cat, desc = PAGE_CATEGORIES.get(path.name, ("Other", ""))
        items.append({
            "file": path.name,
            "title": title,
            "category": cat,
            "description": desc,
            "in_shared_nav": path.name in nav_pages,
            "bytes": path.stat().st_size,
        })
    cat_rank = {c: i for i, c in enumerate(CATEGORY_ORDER)}
    items.sort(key=lambda r: (cat_rank.get(r["category"], 99), r["file"]))
    return items


def build(root: Path = ROOT, now: datetime | None = None) -> dict[str, Any]:
    now_dt = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    now_iso = now_dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")

    def load(rel: str) -> tuple[Any | None, str | None]:
        return _load_json(root, rel)

    demo_probe, e_probe = load("data/demo/probe.json")
    demo_portfolio, e_port = load("data/demo/portfolio.json")
    demo_summary, e_sum = load("data/demo/summary.json")
    paper_sum, e_psum = load("data/site/paper_summary.json")
    paper, e_paper = load("docs/data/paper.json")
    ledger, e_led = load("docs/data/ledger.json")
    status, e_status = load("docs/data/status.json")
    sources, e_src = load("docs/data/sources.json")
    flagged, e_flag = load("docs/data/flagged.json")
    picks, e_picks = load("docs/data/picks.json")
    slate, e_slate = load("docs/data/slate.json")
    injuries, e_inj = load("docs/data/injuries.json")
    game_logs, e_gl = load("docs/data/game_logs.json")
    props9, e_p9 = load("docs/data/props_9of10.json")
    morning, e_mp = load("docs/data/morning_props.json")
    edge_board, e_eb = load("docs/data/edge_board.json")
    trade_an, e_ta = load("docs/data/trade_analytics.json")
    kalshi_sp, e_ks = load("docs/data/kalshi_sports.json")
    live_con, e_lc = load("docs/data/live_console.json")
    tp, e_tp = load("docs/data/time_price.json")
    tpr, e_tpr = load("docs/data/time_price_robustness.json")
    mlab, e_ml = load("docs/data/market_lab.json")
    fal, e_fal = load("docs/data/falsification.json")
    strats, e_st = load("docs/data/strategies.json")
    val, e_val = load("docs/data/validation.json")
    ver, e_ver = load("docs/data/verification.json")
    col, e_col = load("docs/data/collected_feeds.json")

    # Observed Kalshi demo positions (only fields present in data/demo/portfolio.json)
    positions_out: list[dict[str, Any]] = []
    if isinstance(demo_portfolio, dict) and isinstance(demo_portfolio.get("positions"), list):
        for p in demo_portfolio["positions"]:
            if not isinstance(p, dict):
                continue
            positions_out.append({
                "ticker": p.get("ticker"),
                "position_fp": p.get("position_fp"),
                "market_exposure_dollars": p.get("market_exposure_dollars"),
                "fees_paid_dollars": p.get("fees_paid_dollars"),
                "realized_pnl_dollars": p.get("realized_pnl_dollars"),
                "total_traded_dollars": p.get("total_traded_dollars"),
                "last_updated_ts": p.get("last_updated_ts"),
            })

    # Five-league matrix combining game_logs.json + edge_board.json
    gl_counts = ((game_logs or {}).get("counts") or {}).get("log_rows_by_league") or {}
    eb_by_league: dict[str, dict[str, Any]] = {}
    if isinstance(edge_board, dict):
        for row in edge_board.get("league_coverage") or []:
            if isinstance(row, dict) and row.get("league"):
                eb_by_league[str(row["league"])] = row
    league_map = [
        ("nba", "nba", "NBA"),
        ("nfl", "nfl", "NFL"),
        ("ncaaf", "ncaaf", "NCAAF"),
        ("ncaab_m", "ncaab", "NCAAB (Men)"),
        ("ncaab_w", "ncaawb", "NCAAB (Women)"),
    ]
    leagues_out: list[dict[str, Any]] = []
    total_log_rows = 0
    for gl_key, eb_key, label in league_map:
        log_rows = gl_counts.get(gl_key)
        if isinstance(log_rows, int):
            total_log_rows += log_rows
        eb = eb_by_league.get(eb_key) or {}
        series_list = eb.get("series") if isinstance(eb.get("series"), list) else []
        series_ok = sum(1 for s in series_list if isinstance(s, dict) and s.get("exists") is True)
        row = {
            "key": gl_key,
            "label": label,
            "game_log_rows": log_rows if isinstance(log_rows, int) else None,
            "kalshi_capture_markets": eb.get("capture_markets"),
            "edge_selected_markets": eb.get("selected_markets"),
            "edge_status": eb.get("status"),
            "series_live": f"{series_ok}/{len(series_list)}" if series_list else None,
            "edge_flag": eb.get("flag"),
            "source_url": eb.get("source_url"),
        }
        if not eb.get("source_url"):
            row["verified_label"] = "UNVERIFIED"
        leagues_out.append(row)

    # Cadence strip (SUGGESTIONS D16)
    cadence = [
        _cadence_row(now_dt, "demo_probe", "Kalshi demo auth probe", "data/demo/probe.json",
                     _get_ts(demo_probe, "ts"), 180, "OBSERVED", "trade-analytics.html", root, e_probe),
        _cadence_row(now_dt, "demo_summary", "Kalshi demo portfolio & ledger", "data/demo/summary.json",
                     _get_ts(demo_summary, "generated_at"), 180, "OBSERVED", "trade-analytics.html", root, e_sum),
        _cadence_row(now_dt, "paper_summary", "Continuous paper tracker summary", "data/site/paper_summary.json",
                     _get_ts(paper_sum, "generated_at"), 180, "SIMULATED", "paper.html", root, e_psum),
        _cadence_row(now_dt, "trade_analytics", "Demo-runner trade analytics", "docs/data/trade_analytics.json",
                     _get_ts(trade_an, "generated_at"), 180, "OBSERVED", "trade-analytics.html", root, e_ta),
        _cadence_row(now_dt, "kalshi_sports", "Kalshi sports live capture", "docs/data/kalshi_sports.json",
                     _get_ts(kalshi_sp, "generated_at"), 240, "LIVE", "live-sports.html", root, e_ks),
        _cadence_row(now_dt, "live_console", "Live console snapshot", "docs/data/live_console.json",
                     _get_ts(live_con, "generated_at"), 240, "LIVE", "live-console.html", root, e_lc),
        _cadence_row(now_dt, "game_logs", "5-league player game logs", "docs/data/game_logs.json",
                     _get_ts(game_logs, "generated_at"), 1440, "OBSERVED", "props-board.html", root, e_gl),
        _cadence_row(now_dt, "props_9of10", "9-of-10 props board", "docs/data/props_9of10.json",
                     _get_ts(props9, "generated_at"), 1440, "PROJECTION", "props-board.html", root, e_p9),
        _cadence_row(now_dt, "morning_props", "Morning props workflow", "docs/data/morning_props.json",
                     _get_ts(morning, "generated_at"), 1440, "PROJECTION", "morning-props.html", root, e_mp),
        _cadence_row(now_dt, "edge_board", "Daily edge board", "docs/data/edge_board.json",
                     _get_ts(edge_board, "generated_at"), 720, "OBSERVED-LIVE", "edge-board.html", root, e_eb),
        _cadence_row(now_dt, "time_price", "Time × price replay study", "docs/data/time_price.json",
                     _get_ts(tp, "generated_at"), 1440, "RECORDED-REPLAY", "time-price.html", root, e_tp),
        _cadence_row(now_dt, "time_price_robustness", "Time–price robustness study", "docs/data/time_price_robustness.json",
                     _get_ts(tpr, "generated_at"), 1440, "RECORDED-OBSERVATION", "time-price-robustness.html", root, e_tpr),
        _cadence_row(now_dt, "market_lab", "Market lab replays", "docs/data/market_lab.json",
                     _get_ts(mlab, "generated_at"), 1440, "RECORDED-REPLAY", "market-lab.html", root, e_ml),
        _cadence_row(now_dt, "sources", "Official source registry", "docs/data/sources.json",
                     _get_ts(sources, "generated_at"), 720, "VERIFIED", "sources.html", root, e_src),
        _cadence_row(now_dt, "flagged", "Flagged for review queue", "docs/data/flagged.json",
                     _get_ts(flagged, "generated_at"), 720, "FLAGGED", "flagged.html", root, e_flag),
        _cadence_row(now_dt, "collected_feeds", "Collected official feeds", "docs/data/collected_feeds.json",
                     _get_ts(col, "generated_at"), 1440, "OBSERVED", "collected-feeds.html", root, e_col),
        _cadence_row(now_dt, "injuries", "NBA injury report bundle", "docs/data/injuries.json",
                     _get_ts(injuries, "generated_at"), 720, "OBSERVED", "injuries.html", root, e_inj),
        _cadence_row(now_dt, "status", "Legacy pipeline status.json", "docs/data/status.json",
                     _get_ts(status, "generated_at"), 720, "MIXED", "index.html", root, e_status),
        _cadence_row(now_dt, "verification", "Row-level source verification", "docs/data/verification.json",
                     _get_ts(ver, "generated_at"), 1440, "AUDIT", "verification.html", root, e_ver),
    ]

    freshness_counts = {"fresh": 0, "aging": 0, "stale": 0, "missing": 0, "unknown": 0}
    for row in cadence:
        freshness_counts[row["freshness"]] = freshness_counts.get(row["freshness"], 0) + 1

    directory = _collect_directory(root)
    missing_from_nav = [d["file"] for d in directory if not d["in_shared_nav"]]

    s0 = None
    if isinstance(strats, dict):
        for r in strats.get("leaderboard") or []:
            if isinstance(r, dict) and r.get("strategy_id") == "S0_null_control":
                g2 = next((g for g in (r.get("gates") or []) if isinstance(g, dict) and g.get("name") == "G2_wilson_edge"), None)
                s0 = {"rejected_by_g2": (not g2.get("passed")) if isinstance(g2, dict) and "passed" in g2 else None}
                break

    mp_sources = (morning or {}).get("sources") if isinstance(morning, dict) else {}
    inj_banner = (injuries or {}).get("banner") if isinstance(injuries, dict) else {}
    slate_gates = (slate or {}).get("gates") if isinstance(slate, dict) and isinstance(slate.get("gates"), list) else []

    out: dict[str, Any] = {
        "schema": "zencoryx3.command_center.v1",
        "generated_at": now_iso,
        "policy": "Zero inference: every value is read verbatim from committed repo artifacts. Observed demo data, simulated paper data, and recorded-replay data are strictly separated.",
        "errors": [e for e in (
            e_probe, e_port, e_sum, e_psum, e_paper, e_led, e_status, e_src, e_flag,
            e_picks, e_slate, e_inj, e_gl, e_p9, e_mp, e_eb, e_ta, e_ks, e_lc, e_tp,
            e_tpr, e_ml, e_fal, e_st, e_val, e_ver, e_col,
        ) if e],
        "freshness_counts": freshness_counts,
        "cadence": cadence,
        "demo": {
            "data_class": (demo_summary or {}).get("data_class") if isinstance(demo_summary, dict) else None,
            "disclaimer": (demo_summary or {}).get("disclaimer") if isinstance(demo_summary, dict) else None,
            "probe_ts": _get_ts(demo_probe, "ts"),
            "base": (demo_probe or {}).get("base") if isinstance(demo_probe, dict) else None,
            "reachable": (demo_probe or {}).get("reachable") if isinstance(demo_probe, dict) else None,
            "auth_ok": (demo_probe or {}).get("auth_ok") if isinstance(demo_probe, dict) else None,
            "auth_status": (demo_probe or {}).get("auth_status") if isinstance(demo_probe, dict) else None,
            "balance_cents": (demo_probe or {}).get("balance_cents") if isinstance(demo_probe, dict) else None,
            "balance_dollars": (demo_portfolio or {}).get("balance_dollars") if isinstance(demo_portfolio, dict) else None,
            "portfolio_value_cents": (demo_portfolio or {}).get("portfolio_value_cents") if isinstance(demo_portfolio, dict) else None,
            "positions_count": len(positions_out),
            "positions_error": (demo_portfolio or {}).get("positions_error") if isinstance(demo_portfolio, dict) else None,
            "positions": positions_out,
            "summary_generated_at": _get_ts(demo_summary, "generated_at"),
            "filled_or_open": (demo_summary or {}).get("filled_or_open") if isinstance(demo_summary, dict) else None,
            "open_total": (demo_summary or {}).get("open_total") if isinstance(demo_summary, dict) else None,
            "rejected": (demo_summary or {}).get("rejected") if isinstance(demo_summary, dict) else None,
            "fees_usd": (demo_summary or {}).get("fees_usd") if isinstance(demo_summary, dict) else None,
            "net_pnl_usd_settled": (demo_summary or {}).get("net_pnl_usd_settled") if isinstance(demo_summary, dict) else None,
            "gate_status": (demo_summary or {}).get("gate_status") if isinstance(demo_summary, dict) else None,
            "gate_min_settled": (demo_summary or {}).get("gate_min_settled") if isinstance(demo_summary, dict) else None,
            "by_topic": (demo_summary or {}).get("by_topic") if isinstance(demo_summary, dict) else None,
            "ledger": (demo_summary or {}).get("ledger") if isinstance(demo_summary, dict) else None,
            "analytics_rows": (trade_an or {}).get("source_rows") if isinstance(trade_an, dict) else None,
            "analytics_evidence": (trade_an or {}).get("evidence_classes") if isinstance(trade_an, dict) else None,
        },
        "paper": {
            "continuous": {
                "data_class": "SIMULATED",
                "generated_at": _get_ts(paper_sum, "generated_at"),
                "strategy_id": (paper_sum or {}).get("strategy_id") if isinstance(paper_sum, dict) else None,
                "markets_seen": (paper_sum or {}).get("markets_seen") if isinstance(paper_sum, dict) else None,
                "entries_total": (paper_sum or {}).get("entries_total") if isinstance(paper_sum, dict) else None,
                "settled_total": (paper_sum or {}).get("settled_total") if isinstance(paper_sum, dict) else None,
                "open_total": (paper_sum or {}).get("open_total") if isinstance(paper_sum, dict) else None,
                "net_pnl_cents_settled": (paper_sum or {}).get("net_pnl_cents_settled") if isinstance(paper_sum, dict) else None,
                "open_mtm_cents_vs_bid": (paper_sum or {}).get("open_mtm_cents_vs_bid") if isinstance(paper_sum, dict) else None,
                "gates": (paper_sum or {}).get("gates") if isinstance(paper_sum, dict) else None,
                "disclaimer": (paper_sum or {}).get("disclaimer") if isinstance(paper_sum, dict) else None,
            },
            "baseline_fixture": {
                "data_class": (paper or {}).get("data_class") if isinstance(paper, dict) else None,
                "generated_at": _get_ts(paper, "generated_at"),
                "report": (paper or {}).get("report") if isinstance(paper, dict) else None,
            },
            "pipeline_ledger": {
                "data_class": (ledger or {}).get("data_class") if isinstance(ledger, dict) else None,
                "entry_count": (ledger or {}).get("entry_count") if isinstance(ledger, dict) else None,
                "verification": (ledger or {}).get("verification") if isinstance(ledger, dict) else None,
            },
        },
        "surfaces": {
            "picks_published": len((picks or {}).get("picks") or []) if isinstance(picks, dict) else None,
            "picks_publishable": (picks or {}).get("publishable") if isinstance(picks, dict) else None,
            "picks_blockers": (picks or {}).get("blockers") if isinstance(picks, dict) else [],
            "slate_generated_at": _get_ts(slate, "generated_at"),
            "slate_gates_total": len(slate_gates),
            "slate_gates_pass": sum(1 for g in slate_gates if isinstance(g, dict) and g.get("publishable") is True),
            "sources_registered": (sources or {}).get("count") if isinstance(sources, dict) else None,
            "sources_validated": (sources or {}).get("validated") if isinstance(sources, dict) else None,
            "sources_probe_checked_at": ((sources or {}).get("probe") or {}).get("checked_at") if isinstance(sources, dict) else None,
            "sources_probe_reachable": ((sources or {}).get("probe") or {}).get("reachable") if isinstance(sources, dict) else None,
            "sources_probe_probed": ((sources or {}).get("probe") or {}).get("probed") if isinstance(sources, dict) else None,
            "flagged_count": (flagged or {}).get("count") if isinstance(flagged, dict) else None,
            "flagged_by_severity": (flagged or {}).get("by_severity") if isinstance(flagged, dict) else None,
            "verification_generated_at": _get_ts(ver, "generated_at"),
            "verification_summary": (ver or {}).get("summary") if isinstance(ver, dict) else None,
            "legacy_status_generated_at": _get_ts(status, "generated_at"),
            "legacy_status_build_hash": (status or {}).get("build_hash") if isinstance(status, dict) else None,
        },
        "sports": {
            "total_game_log_rows": total_log_rows if gl_counts else None,
            "matched_prop_players": ((game_logs or {}).get("counts") or {}).get("players") if isinstance(game_logs, dict) else None,
            "leagues_with_logs": (game_logs or {}).get("leagues_with_logs") if isinstance(game_logs, dict) else [],
            "leagues": leagues_out,
            "props_9of10": {
                "generated_at": _get_ts(props9, "generated_at"),
                "verified": (props9 or {}).get("verified") if isinstance(props9, dict) else None,
                "counts": (props9 or {}).get("counts") if isinstance(props9, dict) else None,
                "parlay_pool_count": len((props9 or {}).get("parlay_pool") or []) if isinstance(props9, dict) else None,
            },
            "morning_props": {
                "generated_at": _get_ts(morning, "generated_at"),
                "date": (morning or {}).get("date") if isinstance(morning, dict) else None,
                "counts": (morning or {}).get("counts") if isinstance(morning, dict) else None,
                "dk_odds_captured": (mp_sources or {}).get("dk_odds_captured") if isinstance(mp_sources, dict) else None,
                "dk_odds_flag": (mp_sources or {}).get("dk_odds_flag") if isinstance(mp_sources, dict) else None,
                "injury_revision_time_et": (mp_sources or {}).get("injury_revision_time_et") if isinstance(mp_sources, dict) else None,
                "injury_retrieved_at_utc": (mp_sources or {}).get("injury_retrieved_at_utc") if isinstance(mp_sources, dict) else None,
            },
            "injuries": {
                "generated_at": _get_ts(injuries, "generated_at"),
                "status": (inj_banner or {}).get("status"),
                "report_revision_time": (inj_banner or {}).get("report_revision_time"),
                "retrieval_time": (inj_banner or {}).get("retrieval_time"),
                "pdf_url": (inj_banner or {}).get("pdf_url"),
                "hub_url": (inj_banner or {}).get("hub_url"),
                "reports_archived": len((injuries or {}).get("reports") or []) if isinstance(injuries, dict) else None,
                "latest_rows": len((injuries or {}).get("latest_rows") or []) if isinstance(injuries, dict) else None,
                "status_changes": len((injuries or {}).get("status_changes") or []) if isinstance(injuries, dict) else None,
            },
            "collected_feeds": {
                "generated_at": _get_ts(col, "generated_at"),
                "rows_total": (col or {}).get("rows_total") if isinstance(col, dict) else None,
                "flag_count": (col or {}).get("flag_count") if isinstance(col, dict) else None,
                "dropped_incomplete": (col or {}).get("dropped_incomplete") if isinstance(col, dict) else None,
            },
            "kalshi_capture": {
                "generated_at": _get_ts(kalshi_sp, "generated_at"),
                "data_class": (kalshi_sp or {}).get("data_class") if isinstance(kalshi_sp, dict) else None,
                "environment": (kalshi_sp or {}).get("environment") if isinstance(kalshi_sp, dict) else None,
                "exchange_http": ((kalshi_sp or {}).get("exchange") or {}).get("http_status") if isinstance(kalshi_sp, dict) else None,
                "trading_active": ((kalshi_sp or {}).get("exchange") or {}).get("trading_active") if isinstance(kalshi_sp, dict) else None,
                "leagues_count": len((kalshi_sp or {}).get("leagues") or []) if isinstance(kalshi_sp, dict) else None,
                "markets_count": len((kalshi_sp or {}).get("markets") or []) if isinstance(kalshi_sp, dict) else None,
                "jumps_count": len((kalshi_sp or {}).get("jumps") or []) if isinstance(kalshi_sp, dict) else None,
                "live_console_counts": (live_con or {}).get("counts") if isinstance(live_con, dict) else None,
            },
        },
        "research": {
            "time_price": {
                "generated_at": _get_ts(tp, "generated_at"),
                "data_class": (tp or {}).get("data_class") if isinstance(tp, dict) else None,
                "window": (tp or {}).get("window") if isinstance(tp, dict) else None,
                "inventory": (tp or {}).get("inventory") if isinstance(tp, dict) else None,
            },
            "time_price_robustness": {
                "generated_at": _get_ts(tpr, "generated_at"),
                "data_class": (tpr or {}).get("data_class") if isinstance(tpr, dict) else None,
                "coverage": (tpr or {}).get("coverage") if isinstance(tpr, dict) else None,
            },
            "market_lab": {
                "generated_at": _get_ts(mlab, "generated_at"),
                "data_class": (mlab or {}).get("data_class") if isinstance(mlab, dict) else None,
                "totals": (mlab or {}).get("totals") if isinstance(mlab, dict) else None,
            },
            "strategies": {
                "leaderboard_count": len((strats or {}).get("leaderboard") or []) if isinstance(strats, dict) else None,
                "prereg_verified": (strats or {}).get("prereg_verified") if isinstance(strats, dict) else None,
                "s0_null_control": s0,
            },
            "validation": {
                "robustness_attacks_count": len((val or {}).get("robustness_attacks") or []) if isinstance(val, dict) else None,
                "gate_calibration": (val or {}).get("gate_calibration") if isinstance(val, dict) else None,
            },
            "falsification": {
                "status": (fal or {}).get("status") if isinstance(fal, dict) else None,
                "headline": (fal or {}).get("headline") if isinstance(fal, dict) else None,
            },
        },
        "directory": {
            "page_count": len(directory),
            "missing_from_shared_nav": missing_from_nav,
            "categories": CATEGORY_ORDER,
            "pages": directory,
        },
    }
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "data" / "command_center.json")
    ap.add_argument("--now", type=str, default=None, help="ISO-8601 UTC timestamp for deterministic builds")
    args = ap.parse_args()

    now_dt = _parse_ts(args.now) if args.now else None
    if args.now and now_dt is None:
        raise SystemExit(f"Invalid --now timestamp: {args.now}")
    doc = build(root=args.root.resolve(), now=now_dt)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(doc, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    print(f"wrote {args.out} ({doc['directory']['page_count']} pages, {len(doc['cadence'])} cadence rows, {len(doc['errors'])} errors)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
