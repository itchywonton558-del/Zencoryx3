"""Registry of official sources, and the reachability probe.

Every URL below is a *candidate* source. It is not evidence until a run with internet egress
fetches it, records HTTP status + SHA-256 of the payload, and a human confirms the URL landed
on the promised content (``url_validated``). Until then:

* the value in every table stays blank,
* the site says ``UNVERIFIED``,
* ``docs/flagged.html`` lists what is missing.

Why it is built this way: a plausible-looking number with no source is worse than a blank cell,
because the blank cell tells you to go get the data and the number tells you to go bet.

Season-specific slugs are deliberately *not* guessed. ``nba_injury_report`` points at the
official injury-report hub and the collector must discover the season's exact PDF slug from
that page, recording it per season, instead of hard-coding a slug that will 404 next year.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any

OFFICIAL_PUBLISHERS = {"NBA", "NFL", "NCAA", "Kalshi"}


@dataclass(frozen=True)
class CandidateSource:
    id: str
    name: str
    url: str
    publisher: str
    dataset: str
    leagues: tuple[str, ...]
    what_it_provides: str
    verification_note: str

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["leagues"] = list(self.leagues)
        # provenance fields: filled only by a real fetch
        d.update({
            "retrieved_at": None, "http_status": None, "sha256": None,
            "content_length": None, "url_validated": False,
            "note": self.verification_note,
        })
        return d


CANDIDATES: tuple[CandidateSource, ...] = (
    # ---------------- NBA ----------------
    CandidateSource(
        "nba_schedule", "NBA official schedule", "https://www.nba.com/schedule", "NBA",
        "schedule", ("NBA",), "Game dates, opponents, home/away for the rolling slate",
        "Fetch, hash, and confirm the page lists the current season's games before use."),
    CandidateSource(
        "nba_standings", "NBA official standings", "https://www.nba.com/standings", "NBA",
        "standings", ("NBA",), "W-L records incl. home/away splits used to pin HCA",
        "Home/away splits drive the pinned home-court advantage; confirm the split table "
        "is present, not just the overall record."),
    CandidateSource(
        "nba_stats_traditional", "NBA team stats — traditional",
        "https://www.nba.com/stats/teams/traditional", "NBA",
        "team_stats_traditional", ("NBA",), "Team scoring, pace-adjacent volume stats",
        "Dynamic page: the collector must call the underlying JSON endpoint and hash it."),
    CandidateSource(
        "nba_stats_opponent", "NBA team stats — opponent",
        "https://www.nba.com/stats/teams/opponent", "NBA",
        "team_stats_opponent", ("NBA",), "Opponent scoring allowed (defensive context)",
        "Required for estimator B's defensive feature."),
    CandidateSource(
        "nba_stats_advanced", "NBA team stats — advanced",
        "https://www.nba.com/stats/teams/advanced", "NBA",
        "team_stats_advanced", ("NBA",), "Off/Def rating, pace",
        "Pace multiplies the per-minute rate in estimator A."),
    CandidateSource(
        "nba_injury_report", "NBA official injury report (PDFs)",
        "https://official.nba.com/", "NBA", "injury_report", ("NBA",),
        "Timestamped injury/availability PDFs per game day",
        "Season slug must be discovered from the hub each season; store the PDF and its "
        "retrieval time, then diff consecutive reports to detect status changes."),
    CandidateSource(
        "nba_player_gamelogs", "NBA player game logs (box scores)",
        "https://www.nba.com/stats/players/boxscores", "NBA",
        "player_game_log", ("NBA",),
        "Per-player minutes/points/rebounds/assists with opponent",
        "Needed for at least every player who appears on an injury report."),
    # ---------------- NFL ----------------
    CandidateSource(
        "nfl_schedule", "NFL official schedules", "https://www.nfl.com/schedules/", "NFL",
        "schedule", ("NFL",), "Weekly slate, dates, venues",
        "Confirm the week/slate that is actually upcoming before use."),
    CandidateSource(
        "nfl_standings", "NFL official standings", "https://www.nfl.com/standings/", "NFL",
        "standings", ("NFL",), "Records incl. home/away splits",
        "Home/away splits feed the pinned HCA."),
    CandidateSource(
        "nfl_injuries", "NFL official injury reports", "https://www.nfl.com/injuries/", "NFL",
        "injury_report", ("NFL",), "Practice/status designations by team",
        "Designations change on Wed/Thu/Fri; capture timestamp + diff each revision."),
    CandidateSource(
        "nfl_player_stats", "NFL official player stats", "https://www.nfl.com/stats/player-stats/",
        "NFL", "player_game_log", ("NFL",), "Per-player game logs",
        "Season scoping must be explicit; do not mix seasons."),
    # ---------------- NCAA football ----------------
    CandidateSource(
        "ncaa_fbs_scores", "NCAA official FBS scoreboard",
        "https://www.ncaa.com/scoreboard/football/fbs", "NCAA", "game_results", ("NCAAF",),
        "Final scores by week", "Final-score verification source for NCAAF settlement."),
    CandidateSource(
        "ncaa_fbs_stats", "NCAA official FBS team stats",
        "https://www.ncaa.com/stats/football/fbs/current/team/28", "NCAA",
        "team_stats_traditional", ("NCAAF",), "Team offensive/defensive stat categories",
        "Stat-category id must be confirmed on the page; ids change between seasons."),
    # ---------------- NCAA men's basketball ----------------
    CandidateSource(
        "ncaa_mbb_scores", "NCAA official men's basketball scoreboard",
        "https://www.ncaa.com/scoreboard/basketball-men/d1", "NCAA", "game_results",
        ("NCAAB-M",), "Final scores with half/quarter lines",
        "Settlement source for NCAAB men's markets."),
    CandidateSource(
        "ncaa_mbb_standings", "NCAA official men's basketball standings",
        "https://www.ncaa.com/standings/basketball-men/d1", "NCAA", "standings",
        ("NCAAB-M",), "Records by conference", "Home/away splits if published."),
    CandidateSource(
        "ncaa_mbb_stats", "NCAA official men's basketball team stats",
        "https://www.ncaa.com/stats/basketball-men/d1/current", "NCAA",
        "team_stats_traditional", ("NCAAB-M",), "Team stat categories",
        "Category ids differ per stat; capture the id used in the run."),
    # ---------------- NCAA women's basketball ----------------
    CandidateSource(
        "ncaa_wbb_scores", "NCAA official women's basketball scoreboard",
        "https://www.ncaa.com/scoreboard/basketball-women/d1", "NCAA", "game_results",
        ("NCAAB-W",), "Final scores", "Settlement source for NCAAB women's markets."),
    CandidateSource(
        "ncaa_wbb_standings", "NCAA official women's basketball standings",
        "https://www.ncaa.com/standings/basketball-women/d1", "NCAA", "standings",
        ("NCAAB-W",), "Records", "Home/away splits if published."),
    CandidateSource(
        "ncaa_wbb_stats", "NCAA official women's basketball team stats",
        "https://www.ncaa.com/stats/basketball-women/d1/current", "NCAA",
        "team_stats_traditional", ("NCAAB-W",), "Team stat categories",
        "Men's and women's pages are separate; never substitute one for the other."),
    # ---------------- Kalshi ----------------
    CandidateSource(
        "kalshi_demo_status", "Kalshi demo API — exchange status",
        "https://demo-api.kalshi.co/trade-api/v2/exchange/status", "Kalshi",
        "kalshi_market", ("NBA", "NFL", "NCAAF", "NCAAB-M", "NCAAB-W"),
        "Liveness check for the demo trade API",
        "Operator-supplied host. Unreachable from this sandbox (curl 000)."),
    CandidateSource(
        "kalshi_demo_markets", "Kalshi demo API — markets",
        "https://demo-api.kalshi.co/trade-api/v2/markets", "Kalshi",
        "kalshi_market", ("NBA", "NFL", "NCAAF", "NCAAB-M", "NCAAB-W"),
        "Market list, prices, liquidity",
        "Prices expire in minutes; freshness window is 3 minutes by design."),
    CandidateSource(
        "kalshi_docs", "Kalshi API documentation", "https://docs.kalshi.com/", "Kalshi",
        "kalshi_docs", ("NBA", "NFL", "NCAAF", "NCAAB-M", "NCAAB-W"),
        "Authoritative signing + endpoint schema",
        "Signing convention implemented but never accepted/rejected by the API here."),
    CandidateSource(
        "kalshi_canvas", "Kalshi Pro Canvas (trending events)",
        "https://pro.kalshi.com/canvas", "Kalshi", "kalshi_canvas",
        ("NBA", "NFL", "NCAAF", "NCAAB-M", "NCAAB-W"),
        "Trending-event discovery surface",
        "Operator-supplied link; scraping it is not attempted — it is a manual review aid."),
)


def registry() -> dict[str, Any]:
    rows = [c.to_dict() for c in CANDIDATES]
    return {
        "generated_at": None,          # set by the caller that writes the file
        "count": len(rows),
        "validated": sum(1 for r in rows if r["url_validated"]),
        "datasets": sorted({r["dataset"] for r in rows}),
        "leagues": sorted({lg for r in rows for lg in r["leagues"]}),
        "note": ("URLs are candidates supplied by the operator or taken from each publisher's "
                 "public site. None were fetched in this environment, so none is validated."),
        "sources": rows,
    }


def missing_datasets(required: list[str]) -> list[str]:
    have = {c.dataset for c in CANDIDATES}
    return [d for d in required if d not in have]
