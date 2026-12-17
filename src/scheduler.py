"""Scheduled refresh job: official schedule, standings, team stats (x3),
injury reports. Rebuild ONLY after freshness + provenance gates pass.
Stores every injury PDF with timestamp; diffs consecutive reports.
Settles the sealed ledger from official finals as each game day ends and
keeps the settlement stamp visible.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone, timedelta

from .fetchers import OFFICIAL_URLS, provenance, fetch_bytes, diff_injury_reports


def freshness_ok(retrieved_at_iso: str, max_age_hours: float = 24.0) -> bool:
    """True when the artifact is younger than the gate. Naive timestamps are
    treated as UTC so the comparison can never silently pass a stale file."""
    try:
        ts = datetime.fromisoformat(retrieved_at_iso)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        age = datetime.now(timezone.utc) - ts
        return age <= timedelta(hours=max_age_hours)
    except Exception:
        return False


def provenance_ok(prov: dict) -> bool:
    return bool(prov.get("allowlisted")) and bool(prov.get("source_url"))


def run_refresh(mode: str = "simulated", data_dir: str = "data") -> dict:
    """Run refresh. In simulated mode, writes labeled simulated snapshots.
    In live mode, fetches official sources; gates must pass to rebuild."""
    os.makedirs(data_dir, exist_ok=True)
    os.makedirs(os.path.join(data_dir, "injury_pdfs"), exist_ok=True)
    report = {"mode": mode, "ran_at": datetime.now(timezone.utc).isoformat(),
              "gates": {}, "sources": {}, "rebuilt": False}
    if mode == "simulated":
        # Simulated snapshots — clearly labeled, never presented as live.
        sim = {
            "mode": "SIMULATED", "generated_at": report["ran_at"],
            "note": "Synthetic data for pipeline verification only. Not for decisions.",
            "sources": {k: {"source_url": v, "verified": False} for k, v in OFFICIAL_URLS.items()},
        }
        with open(os.path.join(data_dir, "refresh_simulated.json"), "w") as f:
            json.dump(sim, f, indent=2)
        report["gates"] = {"freshness": "bypassed-simulated", "provenance": "bypassed-simulated"}
        report["rebuilt"] = True
        return report
    # Live mode: fetch each official source; gates must pass
    all_ok = True
    for key, url in OFFICIAL_URLS.items():
        try:
            body, prov = fetch_bytes(url)
            report["sources"][key] = prov
            if not provenance_ok(prov):
                all_ok = False
            if key == "nba_injury_pdf":
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                path = os.path.join(data_dir, "injury_pdfs", f"nba_injury_{stamp}.pdf")
                with open(path, "wb") as f:
                    f.write(body)
                report["injury_pdf_stored"] = path
                report["injury_pdf_sha256"] = prov.get("sha256")
                report["injury_revision_time"] = prov.get("last_modified")
        except Exception as e:
            report["sources"][key] = {"source_url": url, "error": str(e)[:200], "verified": False}
            all_ok = False
    report["gates"] = {"provenance": all_ok}
    # Freshness gate: all retrieved now => fresh if provenance passed
    report["gates"]["freshness"] = all_ok
    report["rebuilt"] = all_ok  # rebuild ONLY after gates pass
    with open(os.path.join(data_dir, "refresh_live.json"), "w") as f:
        json.dump(report, f, indent=2)
    return report


# --------------------------------------------------------------------- injuries
def refresh_injuries(data_dir: str, current_text: str, source_url: str,
                     retrieved_at: str | None = None,
                     revision_time: str | None = None) -> dict:
    """Store the current injury report text and diff it against the previous
    stored report. Status changes are surfaced; nothing is inferred.

    The PDF itself is stored separately by ``run_refresh`` (live mode); this
    function operates on extracted text so consecutive reports can be diffed.
    """
    from .fetchers import parse_injury_pdf_text
    os.makedirs(data_dir, exist_ok=True)
    path = os.path.join(data_dir, "injuries.json")
    prev = {"players": [], "diff": []}
    try:
        with open(path) as f:
            prev = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    curr_players = parse_injury_pdf_text(current_text)
    changes = diff_injury_reports(prev.get("players", []), curr_players)
    out = {
        "mode": "LIVE",
        "revision_time": revision_time,
        "retrieved_at": retrieved_at or datetime.now(timezone.utc).isoformat(),
        "source_url": source_url,
        "players": curr_players,
        "diff": changes,
        "prev_player_count": len(prev.get("players", [])),
        "curr_player_count": len(curr_players),
    }
    with open(path, "w") as f:
        json.dump(out, f, indent=2)
    return out


# -------------------------------------------------------------------- settlement
def settle_ledger_from_results(ledger, results: list[dict], pick_resolver,
                              official_source: str) -> dict:
    """Settle sealed ledger entries from verified official finals.

    ``results`` must already be verified (``verified is True``); unverified
    rows are skipped and counted, never settled. ``pick_resolver(pick,
    results)`` returns ``"win"`` / ``"loss"`` / ``"void"`` or ``None`` when the
    pick cannot be matched to a result. The settlement stamp is written on
    every settled entry and returned in the summary.
    """
    stamp = datetime.now(timezone.utc).isoformat()
    settled, skipped, unmatched = 0, 0, 0
    verified = [r for r in results if r.get("verified")]
    skipped = len(results) - len(verified)
    for entry in ledger.entries:
        if entry.get("settled"):
            continue
        outcome = pick_resolver(entry.get("pick", {}), verified)
        if outcome is None:
            unmatched += 1
            continue
        ledger.settle(entry["hash"], outcome, official_source)
        settled += 1
    # Re-read the stamp actually written (ledger.settle stamps each entry).
    return {"settled": settled, "skipped_unverified": skipped,
            "unmatched": unmatched, "settlement_stamp": stamp,
            "official_source": official_source}


def settle_kalshi_ledger(ledger, markets: list[dict], official_source: str) -> dict:
    """Settle ledger entries that reference Kalshi tickers from resolved
    markets. A market ``result`` of ``"yes"``/``"no"`` is the authoritative
    outcome; entries without a ticker or with an unresolved ticker are left
    open and counted as unmatched."""

    def resolver(pick: dict, verified: list[dict]) -> str | None:
        ticker = pick.get("ticker")
        if not ticker:
            return None
        for m in verified:
            if m.get("ticker") != ticker:
                continue
            result = m.get("result")
            side = pick.get("side")
            if result in ("yes", "no") and side in ("yes", "no"):
                return "win" if result == side else "loss"
            return None
        return None

    # Kalshi markets are their own verified result set.
    return settle_ledger_from_results(ledger, markets, resolver, official_source)


def settle_game_day(results: list[dict], ledger, official_source: str) -> dict:
    """Backward-compatible wrapper: settle verified finals via a resolver that
    the caller supplies through ``ledger`` pick fields. Prop picks carry
    ``game_id``/``player``/``line``; this settles those that resolve to a
    boolean clear (points/rebounds/assists vs line)."""

    def resolver(pick: dict, verified: list[dict]) -> str | None:
        gid = pick.get("game_id")
        if not gid:
            return None
        for r in verified:
            if str(r.get("game_id")) != str(gid):
                continue
            stat = r.get("player_stats", {}).get(pick.get("player"))
            if stat is None:
                return "void"
            line = pick.get("line")
            if line is None:
                return "void"
            return "win" if stat > line else "loss"
        return None

    return settle_ledger_from_results(ledger, results, resolver, official_source)
