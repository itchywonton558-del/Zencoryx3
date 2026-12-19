"""Build every JSON file the dashboard reads, and never publish an ungated number.

The builder is the only writer of ``docs/data/*.json``. It runs the real gate stack, then
writes whatever survived. In this environment nothing official survives, so the files carry
empty value cells plus the precise reason each one is empty — which is exactly what the UI
needs to render an honest page instead of a plausible one.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from datetime import datetime, timezone
from typing import Any

from ..collectors.sports_refs import registry
from ..core.canonical import sha256_obj
from ..core.estimators import (MinutesRateModel, RidgeContextModel, disagreement, prob_over)
from ..core.gates import StrategyResult, evaluate, leaderboard
from ..core.ledger import Ledger
from ..core.minutes import Player, Rotation
from ..core.parlay import estimate_rho, price_parlay
from ..core.provenance import (FRESHNESS_HOURS, UNVERIFIED, VERIFIED, Cell, Source,
                               freshness_gate, iso, load_sources, provenance_gate,
                               publishability, utcnow)
from ..core.rest import build_contexts, home_court_advantage
from ..core.stats import binom_sf, binned_calibration
from ..kalshi.events import Event, EventBook, PricePoint
from ..kalshi.fees import fee_curve, fee_sensitivity
from ..kalshi.paper import PaperAccount
from ..sim import market_sim
from ..sim.strategy_lab import THRESHOLDS, STRATEGIES, run_lab

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(ROOT, "docs", "data")
ART_DIR = os.path.join(ROOT, "artifacts")


def _now() -> str:
    return iso(utcnow()) or ""


def _write(name: str, obj: Any) -> str:
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1, sort_keys=False)
        fh.write("\n")
    return path


def _load_artifact(name: str) -> Any | None:
    path = os.path.join(ART_DIR, name)
    if not os.path.exists(path):
        return None
    return json.load(open(path, encoding="utf-8"))


def _load_data(relpath: str) -> Any | None:
    """Load a committed repo data file (relative to the repo root), or None if absent."""
    path = os.path.join(ROOT, relpath)
    if not os.path.exists(path):
        return None
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def _load_jsonl(relpath: str) -> list[dict[str, Any]]:
    path = os.path.join(ROOT, relpath)
    if not os.path.exists(path):
        return []
    out: list[dict[str, Any]] = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except Exception:  # noqa: BLE001
                continue
    return out


# --------------------------------------------------------------------------------------
# 1. sources + probe evidence
# --------------------------------------------------------------------------------------

def build_sources() -> dict[str, Any]:
    reg = registry()
    reg["generated_at"] = _now()
    probe = _load_artifact("probe_latest.json")
    reg["probe"] = probe or {
        "checked_at": None, "probed": 0, "reachable": 0, "results": [],
        "note": "no probe artifact: run `python -m pipeline.cli probe`",
    }
    by_url = {r["url"]: r for r in (probe or {}).get("results", [])}
    for s in reg["sources"]:
        p = by_url.get(s["url"])
        s["probe"] = p
        if p is not None:
            s["retrieved_at"] = probe["checked_at"] if p.get("reachable") else None
            s["http_status"] = p.get("http_status")
            s["sha256"] = p.get("sha256")
            s["url_validated"] = bool(p.get("reachable") and p.get("http_status") == 200)
    # Collector evidence upgrades candidates to validated when a real fetch succeeded.
    # NBA CDN schedule (two-source verified results feed)
    nba = _load_artifact("nba_results.json")
    if nba and nba.get("schedule_http_status") == 200 and nba.get("schedule_sha256"):
        for s in reg["sources"]:
            if s["id"] in ("nba_schedule", "nba_player_gamelogs"):
                s["retrieved_at"] = nba.get("schedule_retrieved_at") or nba.get("generated_at")
                s["http_status"] = nba.get("schedule_http_status")
                s["sha256"] = nba.get("schedule_sha256")
                s["url_validated"] = True
                s["collector"] = "pipeline/collectors/nba_cdn.py"
    # Runner-egress probe: evidence captured on a GitHub runner (the build sandbox has no
    # egress allowlist for these hosts). One row per (url, profile); a row is only a 200 with
    # a non-empty body. Matched to the registry by exact URL, so the registry is unchanged.
    rp = _load_data("data/verification/runner_sources_probe.json") or {}
    rp_rows = rp.get("rows", []) if isinstance(rp, dict) else []
    rp_ok: dict[str, dict[str, Any]] = {}
    for row in rp_rows:
        if row.get("ok") and row.get("http_status") == 200:
            rp_ok.setdefault(row.get("url"), row)
    for s in reg["sources"]:
        hit = rp_ok.get(s["url"])
        if hit:
            s["retrieved_at"] = rp.get("probed_at")
            s["http_status"] = hit.get("http_status")
            s["sha256"] = hit.get("sha256_of_read_bytes") or hit.get("sha256")
            s["url_validated"] = True
            s["collector"] = "github-runner probe (data/verification/runner_sources_probe.json)"
    # Kalshi demo live markets (public snapshot)
    kl = _load_artifact("kalshi_live.json")
    if kl and kl.get("fetch", {}).get("ok") and kl.get("fetch", {}).get("http_status") == 200:
        for s in reg["sources"]:
            if s["id"] in ("kalshi_demo_markets", "kalshi_demo_status"):
                s["retrieved_at"] = kl.get("fetch", {}).get("retrieved_at") or kl.get("generated_at")
                s["http_status"] = kl.get("fetch", {}).get("http_status")
                s["sha256"] = kl.get("fetch", {}).get("sha256")
                s["url_validated"] = True
                s["collector"] = "pipeline/collectors/kalshi_live.py"
    reg["runner_probe"] = {
        "probed_at": rp.get("probed_at") if isinstance(rp, dict) else None,
        "rows": rp_rows,
        "note": rp.get("note") if isinstance(rp, dict) else None,
        "profiles": rp.get("profiles") if isinstance(rp, dict) else None,
        "source": "data/verification/runner_sources_probe.json",
    }
    reg["validated"] = sum(1 for s in reg["sources"] if s["url_validated"])
    _write("sources.json", reg)
    return reg


# --------------------------------------------------------------------------------------
# 2. slate: freshness + provenance gates per dataset, and the (blank) result feed
# --------------------------------------------------------------------------------------

DATASETS = [
    ("schedule", "Game dates, opponents, home/away", "nba_schedule"),
    ("standings", "Records + home/away splits (pins HCA)", "nba_standings"),
    ("team_stats_traditional", "Scoring volume", "nba_stats_traditional"),
    ("team_stats_opponent", "Defensive context", "nba_stats_opponent"),
    ("team_stats_advanced", "Off/Def rating + pace", "nba_stats_advanced"),
    ("injury_report", "Availability, revision-timestamped", "nba_injury_report"),
    ("player_game_log", "Per-player minutes/points/rebounds/assists", "nba_player_gamelogs"),
    ("game_results", "Final score + quarter lines", "ncaa_mbb_scores"),
]

RESULT_FEED_COLUMNS = ["date", "league", "away_team", "home_team", "away_final",
                       "home_final", "q1", "q2", "q3", "q4", "ot", "verified_source"]


def build_slate(sources_reg: dict[str, Any]) -> dict[str, Any]:
    srcs = load_sources(sources_reg["sources"])
    # NBA results feed from the official web collector (two-source verified). Only rows that
    # passed games-card + box-score agreement and period-sum checks are in the artifact.
    nba = _load_data("data/results/nba_results_web.json") or {}
    nba_rows = nba.get("rows", []) if isinstance(nba, dict) else []
    feed_rows = []
    for r in nba_rows:
        ap = r.get("away_periods") or []
        hp = r.get("home_periods") or []
        def _q(parts, i):
            try:
                return int(parts[i]) if len(parts) > i and parts[i] is not None else None
            except (ValueError, IndexError, TypeError):
                return None
        feed_rows.append({
            "date": r.get("date"),
            "league": "NBA",
            "away_team": r.get("away_team"),
            "home_team": r.get("home_team"),
            "away_final": r.get("away_final"),
            "home_final": r.get("home_final"),
            "q1": r.get("q1", _q(ap, 0)), "q2": r.get("q2", _q(ap, 1)),
            "q3": r.get("q3", _q(ap, 2)), "q4": r.get("q4", _q(ap, 3)),
            "ot": r.get("ot"),
            "verified_source": r.get("verified_source") or r.get("schedule_source"),
            "game_id": r.get("game_id"),
            "schedule_source": r.get("schedule_source"),
            "games_page_sha256": r.get("games_page_sha256"),
            "boxscore_sha256": r.get("boxscore_sha256"),
            "retrieved_at": r.get("retrieved_at") or r.get("boxscore_retrieved_at"),
            "verification": r.get("verification"),
        })
    feed_rows.sort(key=lambda x: (x.get("date") or "", x.get("away_team") or ""), reverse=True)
    has_feed = len(feed_rows) > 0
    rows = []
    for dataset, purpose, sid in DATASETS:
        src = srcs.get(sid)
        g = freshness_gate(dataset, src)
        # game_results is publishable when the NBA feed has verified rows and the
        # schedule source is live (collector evidence). Other datasets stay gated
        # until their own collectors land — never infer them from the results feed.
        if dataset == "game_results" and has_feed and src is not None and src.is_live:
            cell = Cell(value=len(feed_rows), status=VERIFIED, source_id=sid,
                        reason="two-source verified NBA finals from collector")
            prov = provenance_gate({dataset: cell}, srcs)
            rows.append({
                "dataset": dataset,
                "purpose": purpose,
                "window_hours": FRESHNESS_HOURS.get(dataset),
                "source_id": sid,
                "source_url": src.url if src else None,
                "freshness_gate": g.to_dict(),
                "provenance_gate": prov.to_dict(),
                "publishable": g.passed and prov.passed,
                "value": len(feed_rows),
                "status": VERIFIED if (g.passed and prov.passed) else UNVERIFIED,
                "reason": "" if (g.passed and prov.passed) else "; ".join(g.reasons + prov.reasons),
            })
            continue
        cell = Cell(value=None, status=UNVERIFIED, source_id=sid,
                    reason="; ".join(g.reasons) or "no payload parsed")
        prov = provenance_gate({dataset: cell}, srcs)
        rows.append({
            "dataset": dataset,
            "purpose": purpose,
            "window_hours": FRESHNESS_HOURS.get(dataset),
            "source_id": sid,
            "source_url": src.url if src else None,
            "freshness_gate": g.to_dict(),
            "provenance_gate": prov.to_dict(),
            "publishable": g.passed and prov.passed,
            "value": None,
            "status": UNVERIFIED,
            "reason": cell.reason,
        })
    pub = publishability([freshness_gate(d, srcs.get(s)) for d, _, s in DATASETS]
                         + [provenance_gate({"slate": Cell(reason="no verified payloads")}, srcs)])
    out = {
        "generated_at": _now(),
        "data_class": "GATED",
        "gates": rows,
        "publishability": pub,
        "result_feed": {
            "columns": RESULT_FEED_COLUMNS,
            "rows": feed_rows,
            "row_contract": ("one row per game: date, teams, final score, quarter scores; "
                             "a row is written only after the final score is VERIFIED"),
            "rows_verified": len(feed_rows),
            "status": VERIFIED if has_feed else UNVERIFIED,
            "reason": (f"{len(feed_rows)} two-source verified NBA finals from nba.com games card "
                       f"+ box score" if has_feed
                       else "no official final-score payload was fetched in this environment"),
            "collector": "pipeline/collectors/nba_web.py" if has_feed else None,
            "upcoming": nba.get("upcoming", []) if isinstance(nba, dict) else [],
            "source_urls": nba.get("source_urls", []) if isinstance(nba, dict) else [],
            "counts": nba.get("counts", {}) if isinstance(nba, dict) else {},
            "rule": nba.get("rule") if isinstance(nba, dict) else None,
        },
        "hca": home_court_advantage(0, 0, 0, 0),
        "note": (f"{len(feed_rows)} verified result rows from the NBA official web collector; "
                 "all other gates still fail until their own collectors land. "
                 "The gate engine is exercised, the values stay blank where unverified."
                 if has_feed else
                 "Every gate above fails for the same reason: no official payload was fetched. "
                 "The gate engine is exercised, the values stay blank."),
    }
    _write("slate.json", out)
    return out


# --------------------------------------------------------------------------------------
# 3. injuries: report timeline + revision diff contract
# --------------------------------------------------------------------------------------

def build_injuries() -> dict[str, Any]:
    """Publish stored official revisions and only a verified consecutive-revision diff.

    The manifest is ordered by the official ET revision, not append order or filename
    lexicography. If latest.json does not identify the newest manifest row and its immediate
    predecessor (including URLs, hashes and retrieval times), or the cached rows/diff do not
    recompute exactly from the stored official texts, the latest table and diff are withheld as
    UNVERIFIED. The report timeline remains available for manual review.
    """
    latest = _load_data("data/injuries/nba/latest.json") or {}
    if not isinstance(latest, dict):
        latest = {}
    manifest = _load_jsonl("data/injuries/nba/reports.jsonl")
    from ..collectors.nba_web import diff_injury_rows, injury_revision_key, parse_injury_text

    manifest_order_error = None
    try:
        ordered_manifest = sorted(manifest, key=injury_revision_key)
    except ValueError as exc:
        ordered_manifest = list(manifest)
        manifest_order_error = str(exc)

    import glob as _glob
    log_names: set[str] = set()
    log_rows = 0
    for _f in sorted(_glob.glob(os.path.join(ROOT, "data", "game_logs", "nba", "*.jsonl"))):
        for _g in _load_jsonl(os.path.relpath(_f, ROOT)):
            log_rows += 1
            _n = (_g.get("player") or "").strip()
            if _n:
                log_names.add(_n.lower())

    reports = [{
        "report_id": m.get("filename"),
        "report_revision_time": m.get("revision_label"),
        "retrieved_at": m.get("retrieved_at"),
        "sha256": m.get("sha256"),
        "url": m.get("url"),
        "rows_parsed": m.get("rows_parsed"),
        "text_path": m.get("text_path"),
    } for m in ordered_manifest]

    has_reports = bool(manifest)
    current = ordered_manifest[-1] if ordered_manifest and not manifest_order_error else None
    previous = ordered_manifest[-2] if len(ordered_manifest) > 1 and not manifest_order_error else None
    current_ok = bool(current and (
        latest.get("revision_label") == current.get("revision_label")
        and latest.get("pdf_url") == current.get("url")
        and latest.get("pdf_sha256") == current.get("sha256")
        and latest.get("retrieved_at") == current.get("retrieved_at")
    ))
    if not current_ok:
        previous_ok = False
    elif previous is None:
        previous_ok = not latest.get("previous_revision_label")
    else:
        # Missing new-style fields may be backed by the official manifest; wrong values may not.
        previous_ok = bool(
            latest.get("previous_revision_label") == previous.get("revision_label")
            and (latest.get("previous_pdf_url") or previous.get("url")) == previous.get("url")
            and (latest.get("previous_pdf_sha256") or previous.get("sha256")) == previous.get("sha256")
            and (latest.get("previous_retrieved_at") or previous.get("retrieved_at"))
            == previous.get("retrieved_at")
        )

    def _rows_from_stored_text(entry: dict[str, Any]) -> list[dict[str, Any]]:
        text_path = entry.get("text_path")
        if not isinstance(text_path, str) or not text_path:
            raise ValueError(f"manifest row {entry.get('url') or '<unknown>'} has no text_path")
        path = text_path if os.path.isabs(text_path) else os.path.join(ROOT, text_path)
        with open(path, encoding="utf-8") as fh:
            return parse_injury_text(fh.read())

    cached_rows = latest.get("rows", [])
    cached_changes = latest.get("changes_vs_previous", [])
    if not isinstance(cached_rows, list):
        cached_rows = []
    if not isinstance(cached_changes, list):
        cached_changes = []
    recomputed_rows: list[dict[str, Any]] = []
    recomputed_changes: list[dict[str, Any]] = []
    recompute_error = None
    rows_recomputed = False
    diff_recomputed = False
    if current_ok and previous_ok:
        try:
            recomputed_rows = _rows_from_stored_text(current)
            previous_rows = _rows_from_stored_text(previous) if previous else []
            recomputed_changes = diff_injury_rows(previous_rows, recomputed_rows) if previous else []
            rows_recomputed = cached_rows == recomputed_rows
            diff_recomputed = cached_changes == recomputed_changes
        except (OSError, ValueError) as exc:
            recompute_error = str(exc)

    publishable = bool(has_reports and current_ok and previous_ok and not recompute_error
                       and rows_recomputed and diff_recomputed and recomputed_rows)
    latest_rows = []
    if publishable:
        for row in recomputed_rows:
            enriched = dict(row)
            enriched["source_url"] = current.get("url")
            latest_rows.append(enriched)

    # players named on the published latest report that still need a game log
    def _flip(name: str) -> str:
        """Injury PDFs print 'Last, First'; game logs print 'First Last'."""
        if "," in name:
            last, first = [x.strip() for x in name.split(",", 1)]
            return f"{first} {last}".lower()
        return name.strip().lower()

    named = sorted({(r.get("player") or "").strip() for r in latest_rows if r.get("player")})
    missing_logs = [p for p in named if _flip(p) not in log_names and p.strip().lower() not in log_names]

    changes = recomputed_changes if publishable else []
    status_changes = []
    for c in changes:
        status_changes.append({
            "player": c.get("player"),
            "team": c.get("team"),
            "matchup": c.get("matchup"),
            "previous_status": c.get("prev_status"),
            "current_status": c.get("new_status"),
            "change": c.get("change"),
            "previous_revision_time": previous.get("revision_label") if previous else None,
            "previous_retrieval_time": previous.get("retrieved_at") if previous else None,
            "previous_report_sha256": previous.get("sha256") if previous else None,
            "previous_source_url": previous.get("url") if previous else None,
            "changed_at": current.get("revision_label"),
            "retrieval_time": current.get("retrieved_at"),
            "report_sha256": current.get("sha256"),
            # Keep the legacy alias used by tests/test_injury_provenance.py; both name one URL.
            "source": current.get("url"),
            "source_url": current.get("url"),
        })

    if not has_reports:
        reason = "no injury PDF retrieved in this environment"
    elif manifest_order_error:
        reason = f"official revision ordering is invalid: {manifest_order_error}"
    elif not current_ok:
        reason = "latest.json does not match the chronologically newest manifest PDF and its retrieval metadata"
    elif not previous_ok:
        reason = "latest.json does not match the immediate predecessor's revision, URL, hash and retrieval metadata"
    elif recompute_error:
        reason = f"stored official text could not be reparsed: {recompute_error}"
    elif not rows_recomputed:
        reason = "cached latest rows do not recompute exactly from the newest stored official text"
    elif not diff_recomputed:
        reason = "cached status changes do not recompute exactly from the two consecutive stored official texts"
    elif not recomputed_rows:
        reason = "the newest official report has no parsed rows; nothing is inferred"
    else:
        reason = ("official NBA injury report retrieved and parsed; both the report's own "
                  "revision time and our retrieval time are shown; the diff uses the immediate "
                  "predecessor in the stored manifest; completeness against the current official hub is not asserted")

    out = {
        "generated_at": _now(),
        "data_class": "OBSERVED" if publishable else "GATED",
        "banner": {
            "report_revision_time": latest.get("revision_label") if current_ok else None,
            "retrieval_time": latest.get("retrieved_at") if current_ok else None,
            "report_sha256": latest.get("pdf_sha256") if current_ok else None,
            "pdf_url": latest.get("pdf_url") if current_ok else None,
            "hub_url": latest.get("hub_url") if current_ok else None,
            "status": VERIFIED if publishable else UNVERIFIED,
            "reason": reason,
            "display_rule": "show BOTH the report's own revision time and our retrieval time",
        },
        "provenance": {
            "latest_manifest_revision": current.get("revision_label") if current else None,
            "previous_manifest_revision": previous.get("revision_label") if previous else None,
            "latest_matches_manifest": current_ok,
            "consecutive_predecessor_matches": previous_ok,
            "latest_rows_recompute_from_stored_text": rows_recomputed,
            "diff_recomputes_from_stored_texts": diff_recomputed,
            "recompute_error": recompute_error,
            "latest_and_diff_publishable": publishable,
            "adjacency_scope": ("consecutive stored manifest revisions; completeness against the "
                                "current official hub is not asserted"),
            "error": manifest_order_error,
        },
        "reports": reports,
        "latest_rows": latest_rows,
        "latest_columns": ["game_date", "game_time", "matchup", "team", "player", "status", "reason",
                           "source_url"],
        "status_changes": status_changes,
        "diff_contract": {
            "key": "(matchup, team, player)",
            "compared_fields": ["status", "reason"],
            "emits": "rows with previous/current status, both revision and retrieval timestamps, "
                     "both report hashes and both official source URLs",
            "storage": "every official PDF URL and extracted text stored with retrieval timestamp + "
                       "sha256; consecutive reports diffed; binary PDFs are not committed to git",
            "publication_status": VERIFIED if publishable else UNVERIFIED,
            "adjacency_scope": ("consecutive stored manifest revisions; the current official hub "
                                "may contain additional unfetched revisions"),
        },
        "coverage_requirement": ("player game logs are captured for at least every player who "
                                 "appears on an injury report"),
        "players_needing_logs": len(named),
        "players_with_logs": len(named) - len(missing_logs),
        "players_missing_logs": missing_logs,
        "game_log_rows": log_rows,
        "distinct_players_with_logs": len(log_names),
        "note": (("Latest official revision parsed: %d rows (%d named players, %d team "
                  "placeholders). %d stored revisions, each with retrieval time + sha256. "
                  "Game logs: %d rows across %d players (name-matched injury 'Last, First' to "
                  "box-score 'First Last'). Immediate predecessor: %s."
                  % (len(latest_rows), len(named), len(latest_rows) - len(named), len(manifest),
                     log_rows, len(log_names),
                     previous.get("revision_label") if previous else "none"))
                if publishable else
                "Latest table and status diffs withheld as UNVERIFIED: " + reason),
    }
    _write("injuries.json", out)
    return out


# --------------------------------------------------------------------------------------
# 4. rotations: the redistribution model, demonstrated on a clearly synthetic roster
# --------------------------------------------------------------------------------------

def build_rotations() -> dict[str, Any]:
    roster = [
        Player("p1", "SIM Player 1", 0.145), Player("p2", "SIM Player 2", 0.132),
        Player("p3", "SIM Player 3", 0.121), Player("p4", "SIM Player 4", 0.112),
        Player("p5", "SIM Player 5", 0.104), Player("p6", "SIM Player 6", 0.098),
        Player("p7", "SIM Player 7", 0.091), Player("p8", "SIM Player 8", 0.084),
        Player("p9", "SIM Player 9", 0.055), Player("p10", "SIM Player 10", 0.032),
        Player("p11", "SIM Player 11", 0.026),
    ]
    healthy = Rotation("SIM Team", players=[Player(**{**p.__dict__}) for p in roster])
    injured_roster = [Player(**{**p.__dict__}) for p in roster]
    injured_roster[0].available = False
    injured_roster[0].status = "Out"
    injured = Rotation("SIM Team", players=injured_roster)
    hp, ip = healthy.projected_minutes(), injured.projected_minutes()
    rows = []
    for r in healthy.availability_column():
        rows.append({
            "player_id": r["player_id"], "name": r["name"],
            "rotation_role": r["rotation_role"],
            "season_minutes_share": r["season_minutes_share"],
            "minutes_healthy": hp["minutes"][r["player_id"]],
            "minutes_with_p1_out": ip["minutes"][r["player_id"]],
            "delta": round(ip["minutes"][r["player_id"]] - hp["minutes"][r["player_id"]], 2),
            "status": r["status"],
            "available": r["available"],
        })
    out = {
        "generated_at": _now(),
        "data_class": "SIMULATED",
        "note": ("Synthetic roster with plausible minute shares. Demonstrates the model; it is "
                 "not a real team and no real player's minutes are shown."),
        "parameters": {"core_absorb": healthy.core_absorb,
                       "minutes_elasticity": healthy.elasticity,
                       "team_minutes": healthy.team_minutes, "core_size": 8},
        "healthy": hp,
        "with_p1_out": ip,
        "rows": rows,
        "invariant_checks": {
            "sum_equals_team_minutes_healthy": round(sum(hp["minutes"].values()), 3),
            "sum_equals_team_minutes_injured": round(sum(ip["minutes"].values()), 3),
            "within_tolerance": abs(sum(ip["minutes"].values()) - 240.0) < 0.01,
            "out_player_zero_minutes": ip["minutes"]["p1"] == 0.0,
        },
    }
    _write("rotations.json", out)
    return out


# --------------------------------------------------------------------------------------
# 5. validation: two estimators, rho, fee curve, gate calibration, the 9-of-10 critique
# --------------------------------------------------------------------------------------

def _estimator_demo() -> dict[str, Any]:
    """Two estimators on synthetic logs, in three scenarios, to show the disagreement metric."""
    games = [(28, 34), (31, 36), (22, 29), (26, 33), (30, 35), (19, 27), (33, 38),
             (24, 31), (29, 34), (21, 28), (27, 33), (25, 32), (32, 37), (23, 30),
             (28, 35), (20, 26), (30, 36), (26, 32), (24, 30), (29, 35)]
    a = MinutesRateModel.fit(games, stat="points")

    X = [[1, 0, 0], [0, 1, 0], [1, 0, 1], [0, 0, 0], [1, 1, 0], [0, 1, 1],
         [1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 0, 0], [0, 1, 1], [1, 0, 0],
         [0, 0, 0], [1, 1, 1], [0, 1, 0], [1, 0, 1], [0, 0, 0], [1, 1, 0],
         [0, 1, 0], [1, 0, 0]]
    y = [x for x, _ in games]
    b = RidgeContextModel.fit(X, y, ["home", "opp_def_strong", "rest_short"], lam=2.0)

    baseline_minutes = sum(m for _, m in games) / len(games)
    scenarios = [
        {"name": "as projected (33 min)",
         "a": a.project(projected_minutes=33.0, games=games, pace_multiplier=1.02,
                        defense_multiplier=1.04),
         "b": b.project(x={"home": 1.0, "opp_def_strong": 0.0, "rest_short": 0.0})},
        {"name": "role cut after a teammate returns (26 min)",
         "a": a.project(projected_minutes=26.0, games=games, pace_multiplier=1.0,
                        defense_multiplier=1.0),
         "b": b.project(x={"home": 1.0, "opp_def_strong": 0.0, "rest_short": 0.0})},
        {"name": "starter out, replacement absorbs minutes (38 min)",
         "a": a.project(projected_minutes=38.0, games=games, pace_multiplier=1.05,
                        defense_multiplier=1.0),
         "b": b.project(x={"home": 0.0, "opp_def_strong": 1.0, "rest_short": 1.0})},
    ]
    rows = []
    for sc in scenarios:
        d = disagreement(sc["a"], sc["b"])
        rows.append({
            "scenario": sc["name"],
            "baseline_minutes": round(baseline_minutes, 2),
            "a_mean": round(sc["a"].mean, 3), "a_sd": round(sc["a"].sd, 3),
            "b_mean": round(sc["b"].mean, 3), "b_sd": round(sc["b"].sd, 3),
            "abs_diff": d.abs_diff, "z_gap": d.z_gap, "overlap": d.overlap,
            "headline": d.headline, "blend": d.blend, "blend_sd": d.blend_sd,
            "publishable": d.publishable,
        })
    line = 24.5
    return {
        "data_class": "SIMULATED",
        "note": ("Both estimators fitted on a synthetic 20-game log to exercise the pipeline "
                 "and the disagreement metric. No real player data is involved."),
        "estimator_a": rows[0] | {"name": "MinutesRate (bottom-up: minutes x shrunk rate)"},
        "estimator_b": {"name": "RidgeContext (top-down: context only)",
                        "features": b.features,
                        "coefs": [round(c, 4) for c in b.coefs],
                        "intercept": round(b.intercept, 4),
                        "resid_sd": round(b.resid_sd, 4)},
        "scenarios": rows,
        "prob_over_line": {
            "line": line,
            "rows": [{
                "scenario": sc["name"],
                "from_a": round(prob_over(sc["a"].mean, sc["a"].sd, line), 4),
                "from_b": round(prob_over(sc["b"].mean, sc["b"].sd, line), 4),
            } for sc in scenarios],
        },
        "blend_display_rule": ("the blend is printed underneath the disagreement, never as the "
                               "headline rating"),
        "why_b_is_context_only": ("B never sees the player's per-minute rate, so its errors are "
                                  "not A's errors; when they disagree, the disagreement is the "
                                  "signal that at least one mechanism is mis-specified"),
    }


def _rho_demo() -> dict[str, Any]:
    # synthetic co-outcome rows: positively correlated legs
    rows = []
    for i in range(120):
        a = 1 if (i % 10) < 6 else 0
        b = a if (i % 7) < 5 else (1 - a)
        rows.append((a, b))
    est = estimate_rho(rows)
    p = 0.62
    two = price_parlay([p, p], corr=est["rho"], price=0.42, rho_source=f"synthetic n={est['n']}")
    return {
        "data_class": "SIMULATED",
        "rho_estimate": est,
        "two_leg_pricing": two,
        "reading": ("naive product understates a positively correlated parlay; the correlated "
                    "price is the one that decides whether the bet exists"),
    }


def _nine_of_ten_critique() -> dict[str, Any]:
    """The arithmetic that kills the naive 'cleared 9 of 10, so bet it' rule."""
    rows = []
    for p in (0.5, 0.55, 0.6, 0.65, 0.7):
        p9 = binom_sf(9, 10, p)                      # P(>=9 of 10) when the true rate is p
        rows.append({
            "true_rate": p,
            "p_clear_9_of_10": round(p9, 5),
            "expected_players_at_400": round(400 * p9, 1),
        })
    from ..core.stats import wilson_lower
    wl = wilson_lower(9, 10)
    return {
        "claim_under_test": "'cleared the line in 9 of 10 games' is evidence of an edge",
        "wilson_lower_9_of_10": round(wl, 4),
        "wilson_upper_9_of_10": round(1.0, 4),
        "base_rate_table": rows,
        "critique": [
            f"A 9-of-10 run has a Wilson 95% lower bound of only {wl:.3f}. If the market price "
            "is 0.60 plus fees, the interval straddles break-even: the run is compatible with "
            "no edge at all.",
            "Selection: at a true 60% rate, roughly 4.6% of players clear 9 of 10 by chance, "
            "so a 400-player slate produces ~18 such players with no skill involved.",
            "Survivorship: the same rule applied after the fact always finds hits; it must be "
            "applied to the *next* 10 games, sealed in advance, to mean anything.",
            "Fix used here: the 9-of-10 filter is only a *candidate generator*. Publication "
            "requires the Wilson lower bound to clear the fee-inclusive break-even on a "
            "held-out sample, plus |luck z| inside the noise band.",
        ],
        "status": "CRITIQUE RECORDED — signal retained only as a candidate generator",
    }


def _robustness_attacks() -> list[dict[str, str]]:
    return [
        {"attack": "Look-ahead in the 9-of-10 window",
         "why_it_inflates_results": "Using games that had not happened when the price was taken.",
         "mitigation": "Every pick is sealed in the hash-chained ledger before tip-off; gate G8."},
        {"attack": "Survivorship / cherry-picked start date",
         "why_it_inflates_results": "Choosing the window after seeing the wins.",
         "mitigation": "Pre-registration freezes universe + start date + thresholds; any change "
                       "creates a new strategy id with a fresh record."},
        {"attack": "Fee blindness",
         "why_it_inflates_results": "A 2-cent edge disappears under a 3-cent fee.",
         "mitigation": "Break-even includes fees; fee-sensitivity table published; coefficient "
                       "flagged unverified."},
        {"attack": "Independence assumption in parlays",
         "why_it_inflates_results": "Naive product overstates the price of a positively "
                                    "correlated parlay's cost and understates its hit rate.",
         "mitigation": "Every parlay quote carries a measured-ρ price next to the naive "
                       "product; gate G6 refuses quotes without it."},
        {"attack": "Small-sample hot streaks",
         "why_it_inflates_results": "A 9-of-10 run is compatible with a 55% true rate.",
         "mitigation": "Wilson lower bound must beat break-even; min_bets gate; luck band."},
        {"attack": "Multiple comparisons across hundreds of props",
         "why_it_inflates_results": "Something always looks significant.",
         "mitigation": "The 9-of-10 base-rate table is published; candidate generation is "
                       "explicitly separated from evidence."},
        {"attack": "Market impact / stale quotes",
         "why_it_inflates_results": "Paper fills at prices that never traded in size.",
         "mitigation": "Fills are capped at the quoted resting size; partial fills recorded; "
                       "liquidity and contracts-available are shown on the dashboard."},
        {"attack": "Model risk dressed as edge",
         "why_it_inflates_results": "One model's bias looks like a market mistake.",
         "mitigation": "Two independent estimators; disagreement is the headline; blend is "
                       "subordinate; market-anchored prior weight set by measured log-loss."},
        {"attack": "Backtest overfitting across strategy variants",
         "why_it_inflates_results": "Trying 200 parameter sets and keeping the best.",
         "mitigation": "Pre-registered thresholds per strategy, no in-run tuning; the lab "
                       "includes a null control that must be rejected."},
        {"attack": "Injury-report revision lag",
         "why_it_inflates_results": "Acting on a designation that changed an hour ago.",
         "mitigation": "Report revision time and retrieval time are both displayed; the "
                       "freshness window for injury data is 6 hours."},
    ]


def build_validation(lab: dict[str, Any]) -> dict[str, Any]:
    est = _estimator_demo()
    rho = _rho_demo()
    out = {
        "generated_at": _now(),
        "data_class": "MIXED",
        "headline_rule": ("confidence headline = disagreement between estimator A and B; "
                          "the precision-weighted blend is printed underneath"),
        "estimators": est,
        "rho": rho,
        "fees": {
            "fee_model_verified": False,
            "curve": fee_curve(),
            "sensitivity": fee_sensitivity(0.55),
            "note": "coefficient unverified against Kalshi's published schedule",
        },
        "nine_of_ten": _nine_of_ten_critique(),
        "robustness_attacks": _robustness_attacks(),
        "gate_calibration": lab.get("calibration"),
        "lab_thresholds": THRESHOLDS,
        "reliability_demo": _reliability_demo(),
    }
    _write("validation.json", out)
    return out


def _reliability_demo() -> dict[str, Any]:
    # deterministic synthetic calibration table so the UI has something to draw
    probs = [0.90] * 40 + [0.80] * 40 + [0.70] * 40 + [0.60] * 40 + [0.50] * 40
    outcomes = ([1] * 35 + [0] * 5 + [1] * 31 + [0] * 9 + [1] * 28 + [0] * 12
                + [1] * 25 + [0] * 15 + [1] * 21 + [0] * 19)
    return {"data_class": "SIMULATED", "bins": binned_calibration(probs, outcomes, bins=5)}


# --------------------------------------------------------------------------------------
# 6. events + markets (SIMULATED feed) and the event lifecycle
# --------------------------------------------------------------------------------------

def build_events() -> dict[str, Any]:
    slate = market_sim.simulate_slate(seed=20261217, per_category=1, ticks=180)
    book = EventBook()
    resolutions = ["YES", "NO", "YES", "NO", "YES", "NO"]
    for i, m in enumerate(slate["markets"]):
        ev = Event(
            event_ticker=m["event_ticker"], title=m["title"], category=m["category"],
            market_ticker=m["market_ticker"], open_time=m["window"]["from"],
        )
        for p in m["prices"]:
            ev.add_price(PricePoint(ts=p["ts"], yes_price=p["yes_price"],
                                    yes_ask=p["yes_ask"], yes_bid=p["yes_bid"],
                                    contracts_available=p["contracts_available"],
                                    source="SIMULATED"))
        if i < 4:                                  # closed + resolved
            ev.close(ts=m["window"]["to"])
            ev.resolve(resolutions[i], ts=m["window"]["to"])
            if i < 2:                              # a subset is fully settled
                ev.state = "resolved"
        book.upsert(ev)
    # settle the first two using simulated (not VERIFIED) evidence, and record the refusal
    refusals = []
    for ticker in [m["market_ticker"] for m in slate["markets"][:2]]:
        ev = next(e for e in book.events.values() if e.market_ticker == ticker)
        r = ev.settle({"home_final": Cell(reason="simulated, not verified")})
        refusals.append({"market_ticker": ticker, **r})
    out = {
        "generated_at": _now(),
        "data_class": "SIMULATED",
        "book": book.summary(),
        "events": [e.to_dict() for e in book.events.values()],
        "settlement_refusals": refusals,
        "resolution_rule": ("an event resolves YES/NO exactly once; settlement additionally "
                            "requires a VERIFIED final score, and the refusal above is the gate "
                            "doing its job on simulated evidence"),
        "jump_threshold": 0.10,
        "market_feed": slate,
    }
    _write("events.json", out)
    _write("markets.json", {
        "generated_at": _now(),
        "data_class": "SIMULATED",
        "step_seconds": slate["markets"][0]["step_seconds"] if slate["markets"] else None,
        "markets": [{
            "event_ticker": m["event_ticker"], "market_ticker": m["market_ticker"],
            "title": m["title"], "category": m["category"],
            "window": m["window"], "last": m["last"], "book": m["book"],
            "prices": m["prices"][-240:],
            "jumps": m["jumps"],
        } for m in slate["markets"]],
        "note": ("SIMULATED series. The dashboard animates live ticks from this seed; the "
                 "watermark stays on. Swap in docs/data/live/markets.json from the refresh "
                 "workflow to show the real demo feed."),
    })
    return out


# --------------------------------------------------------------------------------------
# 7. strategies / leaderboard / pre-registrations
# --------------------------------------------------------------------------------------

def build_strategies(lab: dict[str, Any]) -> dict[str, Any]:
    preregs = []
    pdir = os.path.join(ROOT, "prereg")
    if os.path.isdir(pdir):
        for fn in sorted(os.listdir(pdir)):
            if fn.endswith(".json") and fn != "LOCKFILE.json":
                from ..core.prereg import summary, verify
                path = os.path.join(pdir, fn)
                s = summary(path)
                v = verify(path)
                preregs.append({**s, "verify": v})
    out = {
        "generated_at": _now(),
        "data_class": "SIMULATED",
        "leaderboard": lab["ranked"],
        "preregistrations": preregs,
        "prereg_count": len(preregs),
        "prereg_verified": sum(1 for p in preregs if p["verify"].get("ok")),
        "thresholds": THRESHOLDS,
        "definitions": [{k: v for k, v in s.items() if k != "true_edge"} for s in STRATEGIES],
        "ranking_rule": ("gated quality first (publishable, then gates passed), size only "
                         "breaks ties — never raw ROI"),
        "note": ("Leaderboard rows come from the simulated lab. Gate G0 keeps every one of them "
                 "out of the publication surface."),
    }
    _write("strategies.json", out)
    return out


# --------------------------------------------------------------------------------------
# 8. picks (BET surface — gated) and projections (safe surface)
# --------------------------------------------------------------------------------------

def build_picks(lab: dict[str, Any]) -> dict[str, Any]:
    blocked = []
    for r in lab["ranked"]:
        blocked.append({
            "strategy_id": r["strategy_id"],
            "gates_passed": f"{r['passed']}/{r['total']}",
            "publishable": r["publishable"],
            "blocking": [b["gate"] for b in r["blocking"]],
            "reasons": [b["reasons"] for b in r["blocking"]],
        })
    out = {
        "generated_at": _now(),
        "surface": "BET",
        "data_class": "GATED",
        "publishable": False,
        "picks": [],
        "columns": ["league", "event_start", "player", "market", "line", "side",
                    "dk_price_or_quote", "model_prob", "breakeven_prob", "edge",
                    "disagreement_z", "rotation_availability", "rho_source", "seal_hash",
                    "source"],
        "rotation_availability_column": "required on every row; see rotations.json",
        "blockers": blocked,
        "refusal_reason": (
            "No verified player, injury, schedule or market data was available, so no pick "
            "cleared the gates. The Bet surface stays empty rather than inventing edges."),
        "publication_rule": ("a pick is published only when: inputs VERIFIED, pre-registration "
                            "hash verified, Wilson lower bound > fee-inclusive break-even, "
                            "|luck z| <= 2, out-of-sample share >= 30%, and the parlay (if any) "
                            "is priced with a measured rho"),
        "comparison_note": ("the request compares model numbers against DraftKings prices. No "
                            "DraftKings feed is connected, so that comparison cannot be made "
                            "here; Kalshi demo prices are the executable reference."),
    }
    _write("picks.json", out)
    return out


def build_projections() -> dict[str, Any]:
    out = {
        "generated_at": _now(),
        "surface": "PROJECTION",
        "data_class": "GATED",
        "publishable": False,
        "columns": ["league", "game", "player", "stat", "est_a_mean", "est_a_sd",
                    "est_b_mean", "est_b_sd", "disagreement_z", "headline", "blend",
                    "blend_sd", "minutes_projected", "status"],
        "rows": [],
        "reason": ("projections need verified game logs and rotations; neither was fetched, so "
                   "there is nothing to project and nothing to publish"),
        "separation_note": ("this page never shows a price. Prices live on the Bet surface, "
                            "which is gated. Mixing them is how a projection becomes a tout."),
    }
    _write("projections.json", out)
    return out


# --------------------------------------------------------------------------------------
# 9. ledger + paper + status
# --------------------------------------------------------------------------------------

def build_ledger() -> dict[str, Any]:
    path = os.path.join(ART_DIR, "ledger.jsonl")
    led = Ledger.load(path)
    v = led.verify()
    out = {
        "generated_at": _now(),
        "data_class": "SIMULATED",
        "verification": v,
        "entries": [e.to_dict() for e in led.entries][-200:],
        "entry_count": len(led.entries),
        "seal_before_tip_rule": ("the head hash of the ledger is published (site + commit) "
                                 "before the first event start; settlement references the "
                                 "seal entry hash"),
        "note": "Entries below come from the simulated paper run, not from real picks.",
    }
    _write("ledger.json", out)
    return out


def build_paper() -> dict[str, Any]:
    acct = PaperAccount.load(os.path.join(ART_DIR, "paper_state.json"))
    events = _load_artifact("events_demo.json") or {}
    marks = {}
    for e in events.get("events", []):
        if e.get("prices"):
            marks[e["market_ticker"]] = e["prices"][-1]["yes_price"]
    rep = acct.report(marks)
    # Live paper account (simulated fills on live demo quotes), if present
    live = _load_artifact("paper_live.json")
    out = {
        "generated_at": _now(),
        "data_class": "SIMULATED",
        "environment": "paper",
        "kalshi_env": "demo",
        "report": rep,
        "trades": [t.to_dict() for t in acct.trades],
        "trade_columns": ["ts", "league", "market_type", "category", "ticker", "side", "price",
                          "contracts", "fee", "model_prob", "state", "pnl", "strategy_id",
                          "partial", "seal_hash"],
        "note": ("Paper account, simulated fills, simulated resolutions. No demo order was sent: "
                 "the demo API host is unreachable from the build environment."),
        "live": live,
        "live_note": ("Live-quote paper account (simulated fills at displayed ask on real demo "
                      "quotes). See paper_live.json for equity, by-topic P&L and trades."
                      if live else "No live-quote paper run yet: run `collect-kalshi` then `paper-live` on a host with egress."),
    }
    _write("paper.json", out)
    return out


def build_status(sources_reg, slate, injuries, lab, paper_json, ledger_json) -> dict[str, Any]:
    data_files = {}
    for fn in sorted(os.listdir(DATA_DIR)):
        if fn.endswith(".json"):
            p = os.path.join(DATA_DIR, fn)
            data_files[fn] = os.path.getsize(p)
    out = {
        "generated_at": _now(),
        "site": "Zencoryx3 research dashboard",
        "data_classes_present": ["VERIFIED", "UNVERIFIED", "SIMULATED"],
        "counts": {
            "sources_registered": sources_reg["count"],
            "sources_validated": sources_reg["validated"],
            "datasets_gated": len(slate["gates"]),
            "datasets_publishable": sum(1 for g in slate["gates"] if g["publishable"]),
            "injury_reports_stored": len(injuries["reports"]),
            "picks_published": 0,
            "projections_published": 0,
            "strategies_preregistered": None,
            "lab_rows_simulated": len(lab["ranked"]),
            "ledger_entries": ledger_json["entry_count"],
            "paper_trades": paper_json["report"]["trades"],
        },
        "surfaces": {
            "projection": {"publishable": False,
                           "reason": "no verified inputs"},
            "bet": {"publishable": False,
                    "reason": "no verified inputs, no measured rho, no priced edge"},
        },
        "kalshi": (lambda kl: {
            "reachable": bool(kl and kl.get("fetch", {}).get("ok")),
            "markets_quoted": kl.get("markets_quoted") if kl else None,
            "jumps_detected": kl.get("jumps_detected") if kl else None,
            "note": "see sources.json probe block + artifacts/kalshi_live.json",
        })(_load_artifact("kalshi_live.json")),
        "paper_headline": {
            "equity": paper_json["report"]["equity"],
            "roi": paper_json["report"]["roi"],
            "trades": paper_json["report"]["trades"],
            "data_class": "SIMULATED",
        },
        "integrity": {"ledger_ok": ledger_json["verification"]["ok"],
                      "ledger_head": ledger_json["verification"]["head"]},
        "data_files": data_files,
        "build_hash": None,
    }
    out["build_hash"] = sha256_obj({k: v for k, v in out.items() if k != "build_hash"})
    _write("status.json", out)
    return out


# --------------------------------------------------------------------------------------
# 9b. falsification harness — can the gates fail?
# --------------------------------------------------------------------------------------

FALSIFY_PATH = os.path.join(ROOT, "data", "falsification.json")


def _falsify_control_rows(control: dict[str, Any]) -> list[dict[str, Any]]:
    summary = control.get("summary") or {}
    rows = []
    for sid, row in (summary.get("strategies") or {}).items():
        rows.append({
            "strategy_id": sid,
            "seeds_passed": row.get("seeds_passed_all_gates"),
            "seeds": row.get("seeds"),
            "roi_mean": row.get("roi_mean"),
            "roi_min": row.get("roi_min"),
            "roi_max": row.get("roi_max"),
            "n_bets_median": row.get("n_bets_median"),
            "gate_failures": [{"gate": g, "seeds": n}
                              for g, n in (row.get("gate_failures") or {}).items()],
        })
    rows.sort(key=lambda r: (r["roi_mean"] is None, -(r["roi_mean"] or 0)))
    return rows


def build_falsification() -> dict[str, Any]:
    """Copy the falsification harness output into the site, with the derived
    verdicts computed here rather than typed into the page."""
    raw = None
    if os.path.exists(FALSIFY_PATH):
        with open(FALSIFY_PATH, encoding="utf-8") as fh:
            raw = json.load(fh)

    base = {
        "generated_at": _now(),
        "data_class": "SIMULATED",
        "surface": "research",
        "source_tool": "tools/falsify.py",
        "command": "python3 tools/falsify.py --days 60 --seeds 8",
    }

    if not raw:
        out = {**base, "status": "not_run",
               "note": ("data/falsification.json is missing, so this page shows nothing. "
                        "Run the harness; it is deliberately not summarised from memory."),
               "controls": [], "headline": None, "power": None}
        _write("falsification.json", out)
        return out

    controls = []
    for key, block in (raw.get("controls") or {}).items():
        summary = block.get("summary") or {}
        controls.append({
            "key": key,
            "label": block.get("label"),
            "expected": block.get("expected"),
            "accepted_per_seed": summary.get("accepted_per_seed"),
            "acceptance_rate": summary.get("acceptance_rate"),
            "false_positive_rate": summary.get("false_positive_rate"),
            "rows": _falsify_control_rows(block),
        })

    by_key = {c["key"]: c for c in controls}
    null_c = by_key.get("null_calibrated") or {}
    plant_c = by_key.get("planted_model") or {}
    gen_c = by_key.get("generator_edge") or {}
    seeds = (raw.get("params") or {}).get("seeds")

    gate_totals: dict[str, int] = {}
    for c in controls:
        for row in c["rows"]:
            for gf in row["gate_failures"]:
                gate_totals[gf["gate"]] = gate_totals.get(gf["gate"], 0) + gf["seeds"]
    gate_totals = dict(sorted(gate_totals.items(), key=lambda kv: -kv[1]))

    null_fp = null_c.get("false_positive_rate") or 0.0
    plant_rate = plant_c.get("acceptance_rate")
    gen_rate = gen_c.get("acceptance_rate")
    if plant_rate is None:
        verdict = "not_run"
    elif null_fp == 0 and plant_rate < 0.5:
        verdict = ("fails_closed_underpowered: the gates invented nothing on a calibrated null, "
                   "but they detect a real planted edge less than half the time")
    elif null_fp == 0 and plant_rate >= 0.5:
        verdict = "fails_closed, adequate power"
    elif null_fp > 0:
        verdict = "false_positives_observed"
    else:
        verdict = "inconclusive"

    out = {
        **base,
        "status": "run",
        "params": raw.get("params"),
        "controls": controls,
        "headline": {
            "verdict": verdict,
            "null_false_positive_rate": null_fp,
            "null_accepted_per_seed": null_c.get("accepted_per_seed"),
            "planted_detection_rate": plant_rate,
            "planted_accepted_per_seed": plant_c.get("accepted_per_seed"),
            "generator_acceptance_rate": gen_rate,
            "generator_accepted_per_seed": gen_c.get("accepted_per_seed"),
            "seeds": seeds,
        },
        "gate_failure_totals": [{"gate": g, "seeds": n} for g, n in gate_totals.items()],
        "power": raw.get("power"),
        "note": raw.get("note"),
        "interpretation": {
            "generator": ("src/data/fixtures.py hands the model the latent probability "
                          "(raw_p = p_true + noise) and makes the market blind to the minutes "
                          "component. A positive ROI in that world is guaranteed by the "
                          "generator, so the published +$2,965.28 / 6-of-7-gates headline is a "
                          "plumbing test, not evidence of an edge."),
            "null": ("Redrawing the outcome from the price makes the price perfectly calibrated "
                     "and the model uninformative. Expected ROI is then exactly zero for every "
                     "rule, so any acceptance would be a false positive. Permuting outcomes "
                     "instead would NOT be a valid null here: it destroys calibration and makes "
                     "every cheap contract free money."),
            "planted": ("Redrawing the outcome `delta` away from the price in the model's own "
                        "direction creates a real edge that a rule following the model can "
                        "harvest. Rejections here are power failures, not prudence."),
        },
    }
    _write("falsification.json", out)
    return out


# --------------------------------------------------------------------------------------
# 10. flagged for review
# --------------------------------------------------------------------------------------

def build_flagged(sources_reg: dict[str, Any]) -> dict[str, Any]:
    unvalidated = [s for s in sources_reg["sources"] if not s["url_validated"]]
    items = [
        {"id": "F-01", "severity": "high", "area": "data",
         "item": "Zero official sports values verified",
         "detail": "Every table cell that needs an official source is blank. No number was "
                   "inferred to fill a gap.",
         "next_step": "Run `python -m pipeline.cli probe` then the collectors on a host with "
                      "internet egress; validate one URL per dataset before trusting any cell.",
         "link": "docs/limitations.html", "blocks_merge": False},
        {"id": "F-02", "severity": "high", "area": "kalshi",
         "item": "Kalshi demo API unreachable from the build environment",
         "detail": "curl to demo-api.kalshi.co returns 000; no order was placed and no "
                   "portfolio was fetched. Paper trades use simulated fills.",
         "next_step": "Run with egress and KALSHI_KEY_ID/KALSHI_PRIVATE_KEY_PATH set; "
                      "`python -m pipeline.cli probe` records the result.",
         "link": "docs/limitations.html", "blocks_merge": False},
        {"id": "F-03", "severity": "high", "area": "security",
         "item": "Ed25519 private key was pasted in chat",
         "detail": "The key is not in this repository, but it is exposed in the conversation "
                  "log. Treat it as compromised.",
         "next_step": "Rotate the key in the Kalshi demo account; store the new one only as a "
                      "secret (GitHub Actions secret or env var).",
         "link": "docs/limitations.html", "blocks_merge": False},
        {"id": "F-04", "severity": "medium", "area": "kalshi",
         "item": "Signing convention not accepted-or-rejected by the API",
         "detail": "Signature is verified locally against the derived public key only.",
         "next_step": "Confirm header names and message format against docs.kalshi.com, then "
                      "call /exchange/status signed and unsigned.",
         "link": "https://docs.kalshi.com/", "blocks_merge": False},
        {"id": "F-05", "severity": "medium", "area": "fees",
         "item": "Fee schedule unverified",
         "detail": "0.07 × C × p × (1-p) implemented with a coefficient parameter; paper P&L "
                   "shows 0, 0.035 and 0.07 sensitivity.",
         "next_step": "Check Kalshi's published fee table; update the constant and mark "
                      "fee_model_verified = true.",
         "link": "docs/validation.html", "blocks_merge": False},
        {"id": "F-06", "severity": "medium", "area": "spec",
         "item": "Request compares model numbers to DraftKings prices; no DraftKings feed exists",
         "detail": "The project compares against the price a book is offering. Only a Kalshi "
                   "demo connection was supplied, and it is unreachable here.",
         "next_step": "Either supply a licensed odds feed or restate the bet surface as "
                      "Kalshi-relative.",
         "link": "docs/questions.html", "blocks_merge": False},
        {"id": "F-07", "severity": "low", "area": "data",
         "item": "Season-specific slugs deliberately not guessed",
         "detail": "Injury-report and NCAA stat-category URLs change per season; the registry "
                   "stores hubs, not guessed slugs.",
         "next_step": "Discover the slug from the hub page during the first live run and store "
                      "it with the payload hash.",
         "link": "docs/slate.html", "blocks_merge": False},
        {"id": "F-08", "severity": "low", "area": "model",
         "item": "Two model parameters are assumptions, not estimates",
         "detail": "core_absorb = 0.75 and minutes_elasticity = 0.90 are pre-registered "
                   "constants with no fitted value yet.",
         "next_step": "Fit them on verified game logs once available; any change is a new "
                      "pre-registration.",
         "link": "docs/validation.html", "blocks_merge": False},
        {"id": "F-09", "severity": "low", "area": "data",
         "item": "Arena coordinates blank, so travel distance is withheld",
         "detail": "Haversine is implemented and unit-tested, but no coordinate row is verified.",
         "next_step": "Source arena coordinates per official team/venue pages and re-run.",
         "link": "docs/validation.html", "blocks_merge": False},
        {"id": "F-10", "severity": "medium", "area": "kalshi",
         "item": "Order schema rests on a third-party reference, not Kalshi's own docs",
         "detail": "The client posts to /portfolio/events/orders (unified book: side bid/ask, "
                   "price = YES-leg dollars, count string) because the legacy "
                   "/portfolio/orders is documented as HTTP 410. That mapping is taken from "
                   "ryanfrigo/kalshi-ai-trading-bot @ 2026-12-13 and has not been accepted by "
                   "the demo host.",
         "next_step": "Place one demo order in --mode live and record the HTTP status; if the "
                      "schema is rejected, update _event_order_body and re-run "
                      "tests/test_kalshi_order_schema.py.",
         "link": "https://github.com/ryanfrigo/kalshi-ai-trading-bot", "blocks_merge": False},
        {"id": "F-11", "severity": "medium", "area": "repo",
         "item": "Three parallel implementations of the same subsystems",
         "detail": "pipeline/ is the engine the scheduled job runs; src/ and python/ are older "
                   "trees still imported by scripts/run_pipeline.py and legacy-validate.yml. "
                   "Fixes landed in one tree do not automatically reach the others.",
         "next_step": "Pick one tree per subsystem before any live run; until then, treat "
                      "pipeline/ as authoritative and the others as reference only.",
         "link": "docs/legacy/index.html", "blocks_merge": False},
        {"id": "F-12", "severity": "low", "area": "site",
         "item": "GitHub Pages serves the repository root, not docs/",
         "detail": "The current site is docs/*.html; the root still carries the older scaffold "
                   "pages, so the landing page can lag the dashboard.",
         "next_step": "Point the root index.html at docs/index.html or consolidate the trees.",
         "link": "index.html", "blocks_merge": False},
        {"id": "F-14", "severity": "high", "area": "research",
         "item": "The published +$2,965.28 and 6-of-7-gates result is manufactured by the "
                 "fixture generator",
         "detail": "src/data/fixtures.py sets the model's input to the latent probability "
                   "(raw_p = p_true + noise) and makes the market blind to the minutes/rotation "
                   "component. A positive ROI is therefore guaranteed by construction, so the "
                   "figure measures the generator, not skill. Re-running the same strategy and "
                   "gate code against a calibrated null and a planted-edge control is on "
                   "docs/falsification.html.",
         "next_step": "Read falsification.html before quoting any figure from reports/ or "
                      "site/. Replace the fixture with verified official data and re-run; do not "
                      "stake on a number produced by a generator with the edge built in.",
         "link": "docs/falsification.html", "blocks_merge": False},
        {"id": "F-15", "severity": "medium", "area": "research",
         "item": "The research site's executive summary stated a ROI that contradicts its own "
                 "performance report (29.8% vs 16.21%)",
         "detail": "reports/performance.md computes 2,965.28 / 18,291.01 = 16.21% on staked "
                   "contracts; site/content/executive_summary.json said 29.8% (which is "
                   "2,965.28 / 10,000, i.e. PnL over bankroll, not over amount staked). Both "
                   "are SIMULATED. The wording is corrected in this session and the arithmetic "
                   "is stated explicitly.",
         "next_step": "Quote ROI only with its denominator. The site now prints 'staked' and "
                      "'bankroll' separately.",
         "link": "site/performance.html", "blocks_merge": False},
        {"id": "F-16", "severity": "medium", "area": "gates",
         "item": "G3 compares model and market log-loss only on the bets the model selected",
         "detail": "On the selected subset the model is more extreme than the market by "
                   "construction, so G3 systematically penalises exactly the bets a strategy "
                   "chose. In the falsification harness a rule with a real planted edge and a "
                   "positive, significant ROI was still rejected by G3 in every seed. G3 is "
                   "neither necessary nor sufficient for profitability.",
         "next_step": "Score calibration over the whole out-of-sample universe, not the "
                      "selected subset, and keep G2 (ROI confidence interval) as the primary "
                      "profitability gate. Any change is a new pre-registration.",
         "link": "docs/falsification.html", "blocks_merge": False},
        {"id": "F-17", "severity": "medium", "area": "research",
         "item": "A 2-cent edge needs ~3,858 settled bets to detect at 80% power",
         "detail": "n = (z_{1-a} + z_power)^2 p(1-p) / delta^2, cross-checked by Monte Carlo on "
                   "docs/falsification.html. At 2 cents and 50 cents that is about 3.9k settled "
                   "bets; the brief's 'a few strong picks a day' cadence cannot confirm an edge "
                   "that small inside a season.",
         "next_step": "Pre-commit to a sample size per strategy before judging it, or focus on "
                      "the subset of markets where the modelled edge is large enough (>8c) to be "
                      "detectable in months.",
         "link": "docs/falsification.html", "blocks_merge": False},
        {"id": "F-18", "severity": "low", "area": "site",
         "item": "Flagged rows linked to docs/docs/... (404) on the live site — fixed",
         "detail": "flagged.html renders its Link column in the browser from flagged.json, so a bad "
                   "target is invisible to the static href scan and still renders as a link. The "
                   "builder wrote repository-root paths ('docs/limitations.html') while the page "
                   "resolves them relative to docs/. Every flagged row 404'd. The builder now "
                   "normalises the prefix, check-site validates JSON-rendered links, and "
                   "tests/test_flagged_links.py pins it.",
         "next_step": "Watch for the same pattern in any new page that builds links from data; the "
                      "check-site 'data_links' counter covers flagged.json today.",
         "link": "falsification.html", "blocks_merge": False},
        {"id": "F-13", "severity": "medium", "area": "ci",
         "item": "Scheduled refresh writes data straight to main",
         "detail": "refresh.yml commits and pushes refreshed docs/data on a cron, bypassing pull "
                   "request review. A failed gate leaves data untouched, but a passing gate is "
                   "not reviewed.",
         "next_step": "Route the scheduled commit through a pull request, or restrict the "
                      "workflow to artifact uploads.",
         "link": "https://github.com/itchywonton558-del/Zencoryx3/blob/main/.github/workflows/refresh.yml",
         "blocks_merge": False},
        # F-DB44294E-1..4 (session arena/db44294e, 2026-12-18): time-price
        # study irregularities — published here so `pipeline.cli build` keeps
        # them (hand-edits to docs/data/flagged.json are dropped on rebuild).
        {"id": "F-DB44294E-1", "severity": "medium", "area": "data",
         "item": "data/demo/trades.jsonl marks 53 no_fill rows settled:true with pnl 0",
         "detail": "Reading the `settled` flag alone overstates fills 14x (10 rejected rows "
                   "also carry pnl 0). The time-price study reports the full status taxonomy "
                   "(53 no_fill / 10 rejected / 5 resting / 4 settled) instead. No file was "
                   "edited — the demo runner is owned by another session.",
         "next_step": "Fix the runner's settled flag for non-settled statuses, or make every "
                      "consumer branch on status rather than settled; then re-run the study "
                      "taxonomy check.",
         "link": "timeprice.html", "blocks_merge": False},
        {"id": "F-DB44294E-2", "severity": "low", "area": "data",
         "item": "Time-price report F6 by-hour jump rates were never re-verified against the final JSON",
         "detail": "The by-hour table in reports/timeprice-2026-12-18-db44294e.md (17Z 21.9%, "
                   "18Z 10.3%, 05Z 8.6%, 04Z 7.0%) was computed before the final artifact "
                   "regeneration and is marked suspect in the report itself. The headline "
                   "time-to-close findings were all re-verified against docs/data/timeprice.json.",
         "next_step": "Recompute the by-hour table from the committed JSON and amend the report, "
                      "or drop F6 until recomputed.",
         "link": "timeprice.html", "blocks_merge": False},
        {"id": "F-DB44294E-3", "severity": "medium", "area": "ci",
         "item": "demo_cycle jumpfade-dry dispatch fails closed at 'Commit outputs' under push contention",
         "detail": "Run 50410002878 (2026-12-18T23:24Z): the dry computation completed but the "
                   "commit step hit a rebase conflict against main (~1 commit/min across parallel "
                   "sessions) and pushed nothing — 'local outputs preserved, nothing pushed'. "
                   "Infrastructure failure, not a strategy signal; the failure record is kept at "
                   "data/demo_exec/db44294e_demo_cycle_jumpfade_dry.json.",
         "next_step": "Retry the dispatch when contention is lower; longer-term, give the workflow "
                      "a rebase-with-retry loop (workflow edit is out of this session's scope — "
                      "request logged in COORDINATION.md).",
         "link": "coordination.html", "blocks_merge": False},
        {"id": "F-DB44294E-4", "severity": "low", "area": "infra",
         "item": "Supabase realtime service reports db_connected=false",
         "detail": "Health check 2026-12-18 (project zencoryx-kalshi-demo): db/rest/auth/storage "
                   "ACTIVE_HEALTHY, realtime healthy but db_connected=false and "
                   "replication_connected=false — no replication slot is active. Informational "
                   "today; any future feature that relies on realtime change events would fail "
                   "silently.",
         "next_step": "Confirm no realtime feature is pending; if one lands, enable replication "
                      "and re-run get_project_health.",
         "link": "limitations.html", "blocks_merge": False},
        # F-XV3-1..4 (session arena-561458a0, 2026-12-17): these rows were
        # hand-added to docs/data/flagged.json but missing from this generator,
        # so every `pipeline.cli build` silently dropped them (34 -> 30 items,
        # reproduced by arena-ec1f7a32). They live here now; REQ-M3 closed.
        {"id": "F-XV3-1", "severity": "medium", "area": "market-data",
         "item": "DraftKings odds channel is flaky: NFL event pages render with no odds (systematic) and NBA event-page odds hydrate only intermittently",
         "detail": "Verified 2026-12-17: SEA@PHI game-lines render contained Spread/Total/Moneyline headings but zero price tokens (both parser paths correctly returned null); the DAL@PHI page that had produced +229/-280 in the morning fixture returned an empty odds widget later. The relay refuses to trade on a render it cannot parse - no prices are ever invented.",
         "next_step": "Add a second reader or DK-side source, and retry with backoff; keep fail-closed refusal until an official price is read twice.",
         "link": "https://sportsbook.draftkings.com/", "blocks_merge": False},
        {"id": "F-XV3-2", "severity": "medium", "area": "infra",
         "item": "Vercel relay deployment is quota-blocked (402 api-deployments-free-per-day) and git auto-deploy is disabled for the API-created project",
         "detail": "Two Vercel deploys were attempted 2026-12-17: project prj_wCLziPNrRCTC3Jxx71lknPbzAhDj exists with env vars but create_deployment returns 402, and git push produces no deployment (createDeployments disabled). The signed demo relay therefore runs on Supabase Edge (project zencoryx-kalshi-demo, function zencoryx3-demo) instead; Vercel remains configured for a later retry.",
         "next_step": "After the daily quota resets, redeploy root_directory=relay or enable git deployments; until then cite Supabase Edge as the live host.",
         "link": "coordination.html", "blocks_merge": False},
        {"id": "F-XV3-3", "severity": "medium", "area": "demo-trading",
         "item": "First gated demo order not yet placed: no both-sides pair exists right now (Kalshi has no Dec 17 NBA events; DraftKings has not posted Dec 18 NBA lines)",
         "detail": "Verified 2026-12-17 ~05:45Z: Kalshi KXNBAGAME open events start at Dec 18 (GSW@TOR, NYK@WAS) while DK league/event pages show no posted prices for those games (third-party line trackers also show zero book prices); Dec 16 games have started and are excluded by the pre-game gate. Live execute runs completed with all gates HTTP 200 and the correct refusal no_qualifying_signal.",
         "next_step": "When DK posts Dec 18 lines (or an NFL render carries odds), re-run GET ?action=execute&max=1; the engine places at most one idempotent xv1:* order per event per day after the same gates pass.",
         "link": "coordination.html", "blocks_merge": False},
        # arena/cbc0651e-zencoryx3 (2026-12-18): perps x time study + deep-window pass.
        {"id": "F-PP-1", "severity": "medium", "area": "market-data",
         "item": "Tick corpus records result=null on all 19,728 rows: perp convergence-to-outcome is NOT measured",
         "detail": "docs/perps-time-price.html reports quote behavior by time-to-close only (depth 3,022->10 lots, |dprice| 0.004->0.26/hr). How prices converge to the actual outcome cannot be computed until the settlement pipeline writes results back into captured snapshots.",
         "next_step": "Have the settle engine stamp result into ticks/candles as each perp expires, then re-run scripts/perps_time_price.py.",
         "link": "perps-time-price.html", "blocks_merge": False},
        {"id": "F-PP-2", "severity": "low", "area": "market-data",
         "item": "Perp-family data coverage is uneven: FX at-hour rows 74/3,259 usable, crypto-15m 0/212",
         "detail": "Extreme-strike dust rows carry no trade and no two-sided mid; they are counted per family and excluded from every statistic, never filled (F-PP-3 on the page).",
         "next_step": "Extend candle fetches to FX/weather families; capture full order-book depth, not just top-of-book.",
         "link": "perps-time-price.html", "blocks_merge": False},
        {"id": "F-XREF-1", "severity": "low", "area": "data",
         "item": "Manual nba.com capture and game_logs archive disagree on 2 of 141 shared rows (REB only)",
         "detail": "Okoro 2026-11-18 REB 3 (archive) vs 0 (manual); Claxton 2026-11-28 REB 2 (archive) vs 1 (manual). Both values retained with status=unverified; points/assists agree everywhere and PTS-parity passes 141/141.",
         "next_step": "Re-fetch both box scores from the NBA official source and stamp a winner with sha256.",
         "link": "morning-props.html", "blocks_merge": False},
        {"id": "F-XV3-4", "severity": "low", "area": "demo-trading",
         "item": "The Kalshi demo account is shared across sessions - other sessions' orders and fills interleave with this relay's reads",
         "detail": "Orders read-back on 2026-12-17 showed zen-* and DB8-* client_order_ids from other sessions (and a moving balance, 4988.62 -> 4992.62 dollars) alongside this relay's xv1:* namespace. Balance/positions gates therefore measure the combined account, and one session's fill can change another's available balance.",
         "next_step": "Keep client_order_id namespaces disjoint (xv1:*) and treat account-level caps as shared; document the sharing in any PnL attribution.",
         "link": "coordination.html", "blocks_merge": False},
    ]
    # Links are rendered from docs/*.html, so a "docs/" prefix would resolve to
    # docs/docs/... (a 404). Normalise here, where the link is written, rather
    # than in each page that renders it.
    for item in items:
        link = item.get("link") or ""
        if link.startswith("docs/"):
            item["link"] = link[len("docs/"):]
        elif link.startswith("site/"):
            item["link"] = "../" + link
    for s in unvalidated[:12]:
        items.append({
            "id": f"F-URL-{s['id']}", "severity": "medium", "area": "source-url",
            "item": f"Unvalidated source URL: {s['name']}", "detail": s["url"],
            "next_step": "Fetch, confirm content, record sha256 + timestamp.",
            "link": s["url"], "blocks_merge": False,
        })
    out = {
        "generated_at": _now(),
        "data_class": "FLAGGED",
        "items": items,
        "count": len(items),
        "by_severity": {
            "high": sum(1 for i in items if i["severity"] == "high"),
            "medium": sum(1 for i in items if i["severity"] == "medium"),
            "low": sum(1 for i in items if i["severity"] == "low"),
        },
        "policy": ("nothing on this page blocks publication of the site. It blocks only the "
                   "claim that a number is real."),
    }
    _write("flagged.json", out)
    return out


# --------------------------------------------------------------------------------------
# orchestrator
# --------------------------------------------------------------------------------------

def build_all() -> dict[str, Any]:
    t0 = time.time()
    lab_path = os.path.join(ART_DIR, "lab.json")
    if os.path.exists(lab_path):
        lab = json.load(open(lab_path, encoding="utf-8"))
    else:
        lab = run_lab()
        os.makedirs(ART_DIR, exist_ok=True)
        json.dump(lab, open(lab_path, "w", encoding="utf-8"), indent=2)

    sources_reg = build_sources()
    slate = build_slate(sources_reg)
    injuries = build_injuries()
    rotations = build_rotations()
    validation = build_validation(lab)
    events = build_events()
    json.dump(events, open(os.path.join(ART_DIR, "events_demo.json"), "w", encoding="utf-8"),
              indent=1)
    strategies = build_strategies(lab)
    picks = build_picks(lab)
    projections = build_projections()
    ledger_json = build_ledger()
    paper_json = build_paper()
    status = build_status(sources_reg, slate, injuries, lab, paper_json, ledger_json)
    status["counts"]["strategies_preregistered"] = strategies["prereg_count"]
    _write("status.json", status)
    falsification = build_falsification()
    flagged = build_flagged(sources_reg)

    report = {
        "built_at": _now(),
        "duration_ms": int((time.time() - t0) * 1000),
        "files": sorted(fn for fn in os.listdir(DATA_DIR) if fn.endswith(".json")),
        "gate_summary": {
            "sources_validated": sources_reg["validated"],
            "datasets_publishable": sum(1 for g in slate["gates"] if g["publishable"]),
            "picks_published": len(picks["picks"]),
            "projections_published": len(projections["rows"]),
            "ledger_ok": ledger_json["verification"]["ok"],
            "flagged_items": flagged["count"],
            "lab_rows": len(lab["ranked"]),
            "rotations_rows": len(rotations["rows"]),
            "validation_sections": len(validation),
            "falsification_verdict": (falsification.get("headline") or {}).get("verdict"),
        },
    }
    json.dump(report, open(os.path.join(ART_DIR, "build_report.json"), "w", encoding="utf-8"),
              indent=2)
    return report
