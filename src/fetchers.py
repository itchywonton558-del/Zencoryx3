"""Official data fetchers. Every fetcher returns (rows, provenance) where
provenance = {source_url, retrieved_at, source_domain}. Values that cannot
be confirmed are left blank by callers and flagged unverified — never inferred.

Official domains (allowlist):
  basketball-reference.com, nba.com, nfl.com, ncaa.com, sports-reference.com
  demo-api.kalshi.co, external-api.demo.kalshi.co
"""
from __future__ import annotations
import hashlib
import json
import os
from datetime import datetime, timezone

ALLOWLIST = ("basketball-reference.com", "nba.com", "nfl.com", "ncaa.com",
             "sports-reference.com", "demo-api.kalshi.co",
             "external-api.demo.kalshi.co", "official.nba.com")

OFFICIAL_URLS = {
    "nba_schedule": "https://www.basketball-reference.com/leagues/NBA_2026_games.html",
    "nba_standings": "https://www.basketball-reference.com/leagues/NBA_2026_standings.html",
    "nba_team_traditional": "https://www.basketball-reference.com/teams/BOS/2026.html",
    "nba_team_opponent": "https://www.basketball-reference.com/teams/BOS/2026_opponent.html",
    "nba_team_advanced": "https://www.basketball-reference.com/teams/BOS/2026_advanced.html",
    "nba_injury_pdf": "https://official.nba.com/pdfs/NBA_Injury_Report.pdf",
    "nba_stats": "https://www.nba.com/stats",
    "nfl_stats": "https://www.nfl.com/stats",
    "ncaa_stats": "https://www.ncaa.com/stats",
    "ncaab_schedule": "https://www.sports-reference.com/cbb/schools/",
    "kalshi_markets": "https://demo-api.kalshi.co/trade-api/v2/markets",
}


def provenance(url: str) -> dict:
    from urllib.parse import urlparse
    domain = urlparse(url).netloc
    return {
        "source_url": url,
        "source_domain": domain,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "allowlisted": any(d in domain for d in ALLOWLIST),
    }


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def fetch_text(url: str, timeout: int = 20) -> tuple[str, dict]:
    """Fetch text. Raises on network error (caller decides simulated fallback)."""
    import urllib.request
    prov = provenance(url)
    with urllib.request.urlopen(url, timeout=timeout) as r:
        body = r.read()
        prov["sha256"] = sha256_bytes(body)
        prov["status"] = r.status
        prov["last_modified"] = r.headers.get("Last-Modified")
        prov["etag"] = r.headers.get("ETag")
        return body.decode("utf-8", errors="replace"), prov


def fetch_bytes(url: str, timeout: int = 30) -> tuple[bytes, dict]:
    import urllib.request
    prov = provenance(url)
    with urllib.request.urlopen(url, timeout=timeout) as r:
        body = r.read()
        prov["sha256"] = sha256_bytes(body)
        prov["status"] = r.status
        prov["last_modified"] = r.headers.get("Last-Modified")
        prov["etag"] = r.headers.get("ETag")
        return body, prov


def parse_results_html(html: str) -> list[dict]:
    """Parse per-game results: date, teams, final score, quarter scores.
    Returns [] if structure not recognized (caller flags unverified)."""
    rows = []
    try:
        import re
        # Basketball-Reference box-score links pattern (best-effort, strict)
        pattern = re.compile(
            r'<td[^>]*data-stat="date_game"[^>]*>(.*?)</td>', re.S)
        dates = pattern.findall(html)
        for d in dates[:5]:
            clean = re.sub(r"<[^>]+>", "", d).strip()
            if clean:
                rows.append({"date": clean, "home_team": "", "away_team": "",
                             "home_score": None, "away_score": None,
                             "quarters": [], "verified": False})
    except Exception:
        return []
    return rows


def parse_injury_pdf_text(text: str) -> list[dict]:
    """Extract player status lines from injury PDF text (best-effort)."""
    players = []
    for line in text.splitlines():
        line = line.strip()
        if len(line) > 10 and any(k in line for k in ("Out", "Questionable", "Doubtful", "Available")):
            players.append({"raw_line": line, "status": "", "verified": False})
    return players


def _player_key(entry: dict) -> str:
    """Identity for an injury row: player name before the colon when present.

    Keying on the full raw line would report a status change as a removal plus
    an addition; keying on the player lets the diff surface ``status_change``.
    """
    raw = (entry.get("raw_line") or "").strip()
    if ":" in raw:
        return raw.split(":", 1)[0].strip().lower()
    return raw.lower()


def diff_injury_reports(prev: list[dict], curr: list[dict]) -> list[dict]:
    """Diff consecutive injury reports to detect status changes."""
    prev_map = {_player_key(p): p for p in prev}
    curr_map = {_player_key(p): p for p in curr}
    changes = []
    for k, p in curr_map.items():
        if k not in prev_map:
            changes.append({"player_line": k, "change": "new", "curr": p})
        elif prev_map[k].get("status") != p.get("status"):
            changes.append({"player_line": k, "change": "status_change",
                            "prev": prev_map[k], "curr": p})
    for k, p in prev_map.items():
        if k not in curr_map:
            changes.append({"player_line": k, "change": "removed", "prev": p})
    return changes


def game_log_row(player: str, date: str, opponent: str, minutes, points,
                 rebounds, assists) -> dict:
    """Per-player game log row. None values stay blank (unverified), never filled."""
    return {"player": player, "date": date, "opponent": opponent,
            "minutes": minutes, "points": points, "rebounds": rebounds,
            "assists": assists,
            "source_url": OFFICIAL_URLS["nba_stats"], "verified": False}
