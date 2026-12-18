"""9-of-10 streak evidence: the candidate generator behind the daily props board.

This module answers one question, honestly: *for each live player-prop market, did the
player clear this exact line in at least 9 of his last 10 games, and how surprising is
that?*

What it is
----------
A **candidate generator**.  The frozen pre-registration (``prereg/S1_nine_of_ten.json`` +
``PRE_REGISTRATIONS/S1-prop-9of10-edge.md``) makes clear that a 9-of-10 streak is a
*selection filter*, never an edge on its own: at a true 60% clear rate roughly 4.6% of
players clear 9 of 10 by chance (see ``pipeline/build/build_site.py::_nine_of_ten_critique``).
Publication on the bet surface additionally requires a verified market price (the
DraftKings column), a model probability, a disagreement value, and a team luck z-score —
all of which stay blank and flagged when their verified inputs do not exist.  Nothing
here fills a cell to make a table look complete.

Rules implemented (frozen; do not tune after seeing results)
------------------------------------------------------------
* Window  : the player's last 10 games **in which he appeared**, strictly before the
  market's game date.  DNP games are excluded from the window and counted separately,
  mirroring the pre-registration's settlement rule ("DNP = void (no action)").
* Clear   : ``strike_type == "greater"`` -> cleared iff stat > floor_strike.  A market
  with a ``cap_strike`` (a range) is refused, not approximated.
* Fail closed: fewer than 10 appeared games -> ``insufficient_evidence``; a player name
  that matches zero or several log players -> no row; a stat the logs do not carry
  (e.g. receiving yards in NBA logs) -> flagged, never guessed.

Every row this module produces carries the market's own API URL plus the official
box-score URLs of the games behind the streak, so the independent row auditor
(``scripts/verify_session_83f3916d.py``) can classify it as sourced.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Iterable, Sequence

from .parlay import parlay_prob_2leg
from .stats import (
    binom_sf,
    shrinkage_rho,
    wilson_interval,
    z_test_proportion,
)

# --------------------------------------------------------------------------------------
# Market -> stat mapping.  Only stats a verified log source actually carries may appear
# here; the builder passes the log schema in and anything missing is flagged, not guessed.
# --------------------------------------------------------------------------------------

#: series ticker -> tuple of log fields summed to make the prop stat
SERIES_STATS: dict[str, tuple[str, ...]] = {
    "KXNBAPTS": ("points",),
    "KXNBAREB": ("rebounds",),
    "KXNBAAST": ("assists",),
    "KXNBAPTSREB": ("points", "rebounds"),
    "KXNBAPTSAST": ("points", "assists"),
    "KXNBAREBAST": ("rebounds", "assists"),
    "KXNBAPRA": ("points", "rebounds", "assists"),
    "KXNBAMIN": ("minutes",),
    "KXNBASTL": ("steals",),
    "KXNBABLK": ("blocks",),
    "KXNBATO": ("turnovers",),
    # football — present so NFL rows parse, but flagged when the log feed has no such field
    "KXNFLRECYDS": ("receiving_yards",),
    "KXNFLRECC": ("receptions",),
    "KXNFLPASSYDS": ("passing_yards",),
    "KXNFLRUSHYDS": ("rushing_yards",),
}

#: trailing words of a title such as "Player: 2+ rebounds" -> log fields
TITLE_STATS: dict[str, tuple[str, ...]] = {
    "points": ("points",),
    "rebounds": ("rebounds",),
    "assists": ("assists",),
    "points rebounds": ("points", "rebounds"),
    "points assists": ("points", "assists"),
    "rebounds assists": ("rebounds", "assists"),
    "points rebounds assists": ("points", "rebounds", "assists"),
    "minutes": ("minutes",),
    "steals": ("steals",),
    "blocks": ("blocks",),
    "turnovers": ("turnovers",),
    "receiving yards": ("receiving_yards",),
    "receptions": ("receptions",),
    "passing yards": ("passing_yards",),
    "rushing yards": ("rushing_yards",),
}

MIN_WINDOW = 10  # the rule is "9 of their last 10"; a shorter window is not evidence


@dataclass
class PropLine:
    """A parsed player-prop market."""

    market_ticker: str
    event_ticker: str
    league: str
    player: str
    stat_fields: tuple[str, ...]
    stat_label: str
    floor_strike: float
    direction: str  # "greater" (the only supported direction)
    game_date: str | None  # YYYY-MM-DD when parseable from the event ticker
    source_url: str
    title: str
    line_no: str | None = None  # the marketed number ("2" in "2+ rebounds")
    unsupported_reason: str | None = None

    @property
    def line_label(self) -> str:
        if self.line_no:
            return f"{self.line_no}+ {self.stat_label}"
        n = int(self.floor_strike) if float(self.floor_strike).is_integer() else self.floor_strike
        return f"{n}+ {self.stat_label}"


def _norm_name(name: str) -> str:
    """Lowercase, de-accent, collapse punctuation/whitespace: 'L. Dončić' -> 'l doncic'."""
    s = unicodedata.normalize("NFKD", name or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return re.sub(r"\s+", " ", s)


_EVENT_DATE_RE = re.compile(r"-(\d{2})([A-Z]{3})(\d{2})")
_MONTHS = {m: i + 1 for i, m in enumerate(
    ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"))}


def _event_date(event_ticker: str) -> str | None:
    """'KXNBAREB-26DEC17DALPHI' -> '2026-12-17'.  None when unparseable."""
    m = _EVENT_DATE_RE.search(event_ticker or "")
    if not m:
        return None
    yy, mon, dd = m.groups()
    month = _MONTHS.get(mon)
    if not month:
        return None
    try:
        return date(2000 + int(yy), month, int(dd)).isoformat()
    except ValueError:
        return None


def parse_prop_market(market: dict[str, Any]) -> PropLine | None:
    """Parse a Kalshi prop market into a :class:`PropLine`, or return None.

    Refuses (returns None) rather than guessing: unknown stat, range strikes,
    non-'greater' strike types, and titles that do not name a player.
    """
    ticker = str(market.get("ticker") or "")
    title = str(market.get("title") or "")
    sub = str(market.get("yes_sub_title") or "")
    series = str(market.get("series_ticker") or "")
    source_url = str(market.get("api_market_url") or "")

    stat_fields = SERIES_STATS.get(series)

    # Title always wins for the human-facing label: "Caleb Martin: 2+ rebounds"
    # -> player "Caleb Martin", marketed line "2", stat phrase "rebounds".
    player = line_no = stat_phrase = None
    m = re.match(r"^\s*(.+?)\s*:\s*([\d.]+)\+\s*(.+?)\s*$", title)
    if m:
        player, line_no, stat_phrase = m.group(1).strip(), m.group(2), m.group(3).lower()
    else:
        m2 = re.match(r"^\s*(.+?)\s*:\s*([\d.]+)\+", sub or "")
        if m2:
            player, line_no = m2.group(1).strip(), m2.group(2)

    if stat_fields is None and stat_phrase:
        stat_fields = TITLE_STATS.get(stat_phrase)

    if not stat_fields or not player:
        return None  # unknown stat or unnamed player: refused, surfaced as an unmatched market

    if stat_phrase:
        phrase_fields = TITLE_STATS.get(stat_phrase)
        if phrase_fields and len(phrase_fields) > 1:
            stat_label = "+".join(stat_phrase.split())
        else:
            stat_label = stat_phrase
    else:
        stat_label = "+".join(stat_fields)

    strike_type = str(market.get("strike_type") or "")
    floor = market.get("floor_strike")
    cap = market.get("cap_strike")
    if strike_type != "greater" or not isinstance(floor, (int, float)) or cap is not None:
        return None  # range/other strikes are refused, not approximated

    league = str(market.get("league") or "").lower() or None
    return PropLine(
        market_ticker=ticker,
        event_ticker=str(market.get("event_ticker") or ""),
        league=league or "",
        player=player,
        stat_fields=tuple(stat_fields),
        stat_label=stat_label or "",
        floor_strike=float(floor),
        direction="greater",
        game_date=_event_date(str(market.get("event_ticker") or "")),
        source_url=source_url,
        title=title,
        line_no=line_no,
    )


# --------------------------------------------------------------------------------------
# Log matching and window construction
# --------------------------------------------------------------------------------------


def match_player(log_rows: Sequence[dict[str, Any]], player: str) -> tuple[list[dict], str | None]:
    """Return the player's log rows and an error string when the match is ambiguous/absent.

    Exact normalized full-name match first; then a unique last-name + first-initial
    match (for logs listing 'J. Embiid' against a market naming 'Joel Embiid').
    Zero matches or more than one candidate -> ((), reason).  Fail closed, always.
    """
    target = _norm_name(player)
    if not target:
        return [], "empty player name"
    rows = [r for r in log_rows if _norm_name(str(r.get("player") or "")) == target]
    if rows:
        return rows, None
    t_parts = target.split()
    if len(t_parts) < 2:
        return [], f"no log rows for '{player}'"
    t_last, t_initial = t_parts[-1], t_parts[0][0]
    candidates = {
        _norm_name(str(r.get("player") or ""))
        for r in log_rows
        if _norm_name(str(r.get("player") or "")).split()[-1:] == [t_last]
        and _norm_name(str(r.get("player") or "")).split()[:1][0][:1] == t_initial
    }
    candidates.discard(target)
    if len(candidates) == 1:
        (only,) = candidates
        return [r for r in log_rows if _norm_name(str(r.get("player") or "")) == only], None
    if not candidates:
        return [], f"no log rows for '{player}'"
    return [], f"ambiguous player match for '{player}': {sorted(candidates)}"


def stat_value(row: dict[str, Any], stat_fields: Sequence[str]) -> float | None:
    """Sum the log fields that make up the prop stat; None when any field is missing."""
    total = 0.0
    for f in stat_fields:
        v = row.get(f)
        if v is None:
            return None
        try:
            total += float(v)
        except (TypeError, ValueError):
            return None
    return total


def build_window(
    rows: Sequence[dict[str, Any]],
    stat_fields: Sequence[str],
    floor_strike: float,
    *,
    game_date: str | None,
) -> dict[str, Any]:
    """The last 10 appeared games strictly before ``game_date``, with per-game clears.

    DNP / no-minutes games are excluded from the window (prereg settlement: DNP = void)
    and counted in ``dnp_excluded`` so the exclusion is visible, never silent.
    """
    if not game_date:
        # Without a market date there is no meaningful "strictly before" boundary.
        # Refuse the window instead of silently training/evaluating on the full log.
        return {
            "games_in_window": 0, "clears": 0, "games": [],
            "dnp_excluded": 0, "missing_stat_excluded": 0,
        }

    dated = []
    dnp = 0
    missing_stat = 0
    for r in rows:
        d = str(r.get("date") or "")[:10]
        if not d:
            continue
        if d >= game_date:
            continue  # never read a game from the slate day or later (no look-ahead)
        if r.get("did_not_play") or r.get("minutes") is None:
            dnp += 1
            continue
        v = stat_value(r, stat_fields)
        if v is None:
            missing_stat += 1
            continue
        dated.append((d, r, v))
    dated.sort(key=lambda t: t[0], reverse=True)
    window = dated[:MIN_WINDOW]
    games = []
    for d, r, v in window:
        games.append({
            "date": d,
            "opponent": r.get("opponent"),
            "stat": round(v, 3),
            "cleared": bool(v > floor_strike),
            "source_url": r.get("source_url"),
            "retrieved_at": r.get("retrieved_at"),
            "source_sha256": r.get("source_sha256"),
        })
    games.reverse()  # chronological on the wire
    clears = sum(1 for g in games if g["cleared"])
    return {
        "games_in_window": len(games),
        "clears": clears,
        "games": games,
        "dnp_excluded": dnp,
        "missing_stat_excluded": missing_stat,
    }


def streak_evidence(
    window: dict[str, Any],
    base_rate: float | None,
    *,
    wilson_z: float = 1.96,
) -> dict[str, Any]:
    """Hit rate, Wilson interval, selection-noise p, and streak z vs the base rate."""
    n = int(window["games_in_window"])
    k = int(window["clears"])
    out: dict[str, Any] = {"games_in_window": n, "clears": k}
    if n < MIN_WINDOW:
        out.update({
            "hit_rate": None, "wilson_95": None, "base_rate": base_rate,
            "selection_noise_p": None, "streak_z_vs_base": None,
            "sufficient": False,
        })
        return out
    hit = k / n
    lo, hi = wilson_interval(k, n, z=wilson_z)
    out.update({
        "hit_rate": round(hit, 4),
        "wilson_95": [round(lo, 4), round(hi, 4)],
        "base_rate": None if base_rate is None else round(base_rate, 4),
        "sufficient": True,
    })
    if base_rate is not None and 0.0 < base_rate < 1.0:
        # P(a 10-game window shows >= k clears) under the base rate — the selection effect
        out["selection_noise_p"] = round(float(binom_sf(k, n, base_rate)), 6)
        out["streak_z_vs_base"] = round(float(z_test_proportion(k, n, base_rate)), 4)
    else:
        out["selection_noise_p"] = None
        out["streak_z_vs_base"] = None
    return out


# --------------------------------------------------------------------------------------
# Board assembly
# --------------------------------------------------------------------------------------


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _base_rate_index(
    log_rows: Sequence[dict[str, Any]],
    lines: Sequence[PropLine],
) -> dict[tuple[str | None, tuple[str, ...], float], dict[str, Any]]:
    """League-wide clear rates measured strictly before each market's date.

    The key includes ``game_date`` because two markets for the same player/stat/line can
    have different slates.  A game on the slate date, a later game, or a row without a
    usable date is never allowed into a market's base rate.  This is a diagnostic null,
    not a fitted strategy parameter; it remains unmeasured when fewer than two players
    have prior appeared games.
    """
    index: dict[tuple[str | None, tuple[str, ...], float], dict[str, Any]] = {}
    wanted = {(ln.game_date, ln.stat_fields, ln.floor_strike) for ln in lines}
    by_player: dict[str, list[dict]] = {}
    for r in log_rows:
        by_player.setdefault(_norm_name(str(r.get("player") or "")), []).append(r)
    for key in wanted:
        game_date, stat_fields, floor = key
        clears = games = players = 0
        for rows in by_player.values():
            if not rows:
                continue
            touched = 0
            for r in rows:
                row_date = str(r.get("date") or "")[:10]
                # No date, no market date, or a non-prior game => no look-ahead.
                if not game_date or not row_date or row_date >= game_date:
                    continue
                if r.get("did_not_play") or r.get("minutes") is None:
                    continue
                v = stat_value(r, stat_fields)
                if v is None:
                    continue
                games += 1
                touched += 1
                if v > floor:
                    clears += 1
            if touched:
                players += 1
        index[key] = {
            "clears": clears, "games": games, "players": players,
            "rate": (clears / games) if games else None,
        }
    return index


def build_rows(
    markets: Sequence[dict[str, Any]],
    logs_by_league: dict[str, list[dict[str, Any]]],
    *,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build the projection-surface rows for every prop market.

    ``logs_by_league`` maps a lower-case league key ("nba", "nfl", ...) to observed log
    rows.  Returns ``{"rows": [...], "unmatched_markets": [...], "provenance": [...]}``.
    """
    props = [p for p in (parse_prop_market(m) for m in markets) if p is not None]
    unmatched = [
        {"ticker": m.get("ticker"), "title": m.get("title"), "reason": "unsupported strike/stat or unparseable player"}
        for m in markets
        if parse_prop_market(m) is None
    ]

    provenance: dict[str, dict[str, Any]] = {}

    def _prov(url: Any, retrieved_at: Any, sha: Any) -> None:
        if not url or not str(url).startswith("http"):
            return
        rec = provenance.setdefault(str(url), {"url": str(url), "retrieved_at": retrieved_at})
        if sha and not rec.get("sha256"):
            rec["sha256"] = sha

    # base rates are league-scoped: compute per league key actually present
    rows: list[dict[str, Any]] = []
    for league in sorted({ln.league for ln in props} | set(logs_by_league)):
        lines = [ln for ln in props if ln.league == league]
        log_rows = logs_by_league.get(league, [])
        base_index = _base_rate_index(log_rows, lines) if log_rows else {}
        for ln in lines:
            row = _row_for_line(ln, log_rows, base_index, _prov)
            rows.append(row)

    return {
        "rows": rows,
        "unmatched_markets": unmatched,
        "provenance": [provenance[k] for k in sorted(provenance)],
    }


def _row_for_line(
    ln: PropLine,
    log_rows: Sequence[dict[str, Any]],
    base_index: dict[Any, Any],
    _prov,
) -> dict[str, Any]:
    flags: list[str] = []
    if not ln.game_date:
        flags.append("market date unparseable: no-look-ahead window, base rate, and estimator A refused")
    row: dict[str, Any] = {
        "id": ln.market_ticker,
        "league": ln.league,
        "event_ticker": ln.event_ticker,
        "market_ticker": ln.market_ticker,
        "player": ln.player,
        "stat": ln.stat_label,
        "stat_fields": list(ln.stat_fields),
        "line": ln.line_label,
        "line_value": ln.floor_strike,
        "game_date": ln.game_date,
        "surface": "projection",
        "verified": False,
        "source_url": ln.source_url or None,
        "title": ln.title,
    }
    _prov(ln.source_url, None, None)

    missing = [f for f in ln.stat_fields if log_rows and not any(f in r for r in log_rows[:50])]
    if not log_rows:
        flags.append(f"no verified {ln.league or 'league'} game-log feed: streak not computable")
        row["evidence"] = None
        row["model"] = None
        row["prices"] = _prices_block(None, flags)
        row["flags"] = flags
        row["status"] = "insufficient_evidence"
        return row
    if missing:
        flags.append(f"game-log feed does not carry {', '.join(missing)}: streak not computable")

    matched, err = match_player(log_rows, ln.player)
    if err:
        flags.append(err)
        row["evidence"] = None
        row["model"] = None
        row["prices"] = _prices_block(None, flags)
        row["flags"] = flags
        row["status"] = "insufficient_evidence"
        return row

    window = build_window(matched, ln.stat_fields, ln.floor_strike, game_date=ln.game_date)
    for g in window["games"]:
        _prov(g.get("source_url"), g.get("retrieved_at"), g.get("source_sha256"))

    base = base_index.get((ln.game_date, ln.stat_fields, ln.floor_strike), {})
    base_rate = base.get("rate") if base.get("players", 0) >= 2 else None
    if base_rate is None:
        flags.append("base clear rate unmeasured (<2 players in logs): selection-noise correction unavailable")

    ev = streak_evidence(window, base_rate)
    ev["dnp_excluded"] = window["dnp_excluded"]
    ev["missing_stat_excluded"] = window["missing_stat_excluded"]
    ev["games"] = window["games"]
    row["evidence"] = ev

    model = _model_block(matched, ln, flags)
    row["model"] = model

    status = "candidate_9of10" if (ev.get("sufficient") and ev["clears"] >= 9) else (
        "streak_below_9of10" if ev.get("sufficient") else "insufficient_evidence")
    row["status"] = status

    prob = model.get("a_prob_clear") if model else None
    row["prices"] = _prices_block(prob, flags)

    row["flags"] = flags
    return row


def _model_block(
    matched: Sequence[dict[str, Any]],
    ln: PropLine,
    flags: list[str],
) -> dict[str, Any] | None:
    """Estimator A (MinutesRate) only.  Estimator B is never faked.

    The multipliers Estimator B would supply (opponent pace/defence) have no verified
    feed in this repository yet, so they are pinned at 1.0 and the row is flagged.
    The disagreement headline — the confidence signal the project actually publishes —
    stays null until Estimator B has verified inputs, because a fake second number
    would be worse than an honest blank.
    """
    # Estimator A is fitted only on appeared games strictly before the market date.
    # Keep the date with each training row so chronological ordering and the cutoff are
    # explicit; never let a slate-day or future result leak into a projection.
    training_rows: list[tuple[str, float, float]] = []
    excluded_not_prior = 0
    if not ln.game_date:
        excluded_not_prior = len(matched)
        flags.append("estimator A refused: market date is unparseable")
    else:
        for r in matched:
            row_date = str(r.get("date") or "")[:10]
            if not row_date or row_date >= ln.game_date:
                excluded_not_prior += 1
                continue
            value = stat_value(r, ln.stat_fields)
            try:
                minutes = float(r.get("minutes"))
            except (TypeError, ValueError):
                continue
            if value is None or minutes <= 0:
                continue
            training_rows.append((row_date, value, minutes))
    training_rows.sort(key=lambda item: item[0])
    rows = [(value, minutes) for _, value, minutes in training_rows]
    training = {
        "a_training_games": len(rows),
        "a_game_date_cutoff": ln.game_date,
        "a_no_lookahead": True,
        "a_excluded_not_prior": excluded_not_prior,
    }
    if excluded_not_prior:
        flags.append(
            f"estimator A excluded {excluded_not_prior} game row(s) not strictly before the market date"
        )
    if len(rows) < 5:
        flags.append("fewer than 5 stat/minutes games: estimator A not fitted")
        return {
            "a_prob_clear": None, "a_mean": None, "a_sd": None,
            "b_prob_clear": None, "b_missing_reason": "estimator B (RidgeContext) requires verified team advanced-stats + context feeds, which this repository does not yet collect",
            "disagreement_z": None,
            "notes": "model not fitted",
            **training,
        }
    from .estimators import MinutesRateModel  # local import: estimators pulls stats

    model = MinutesRateModel.fit(rows, stat=ln.stat_label)
    recent_min = sum(m for _, m in rows[-MIN_WINDOW:]) / max(1, len(rows[-MIN_WINDOW:]))
    est = model.project(projected_minutes=recent_min, games=rows,
                        pace_multiplier=1.0, defense_multiplier=1.0)
    if est.mean is None or (isinstance(est.mean, float) and math.isnan(est.mean)):
        flags.append("estimator A produced no projection")
        return {
            "a_prob_clear": None, "a_mean": None, "a_sd": None,
            "b_prob_clear": None,
            "b_missing_reason": "estimator B (RidgeContext) requires verified team advanced-stats + context feeds, which this repository does not yet collect",
            "disagreement_z": None,
            "notes": "no projection",
            **training,
        }
    sd = est.sd if est.sd and est.sd > 0 and not math.isnan(est.sd) else None
    if sd is None:
        flags.append("estimator A sd unavailable: P(clear) not computable")
        p_clear = None
    else:
        z = (ln.floor_strike - est.mean) / sd
        # P(stat > floor) under the estimator's normal approximation
        from .stats import norm_cdf
        p_clear = max(0.0, min(1.0, 1.0 - norm_cdf(z)))
    flags.append("estimator A pace/defence multipliers pinned at 1.0 (no verified team feed)")
    return {
        "a_prob_clear": None if p_clear is None else round(p_clear, 4),
        "a_mean": round(est.mean, 3),
        "a_sd": None if sd is None else round(sd, 3),
        "b_prob_clear": None,
        "b_missing_reason": "estimator B (RidgeContext) requires verified team advanced-stats + context feeds, which this repository does not yet collect",
        "disagreement_z": None,
        "notes": "MinutesRate on game logs, empirical-Bayes shrinkage; normal approximation for P(clear)",
        **training,
    }


def _prices_block(prob: float | None, flags: list[str]) -> dict[str, Any]:
    """Price cells.  DraftKings stays blank by rule (F-02/F-06): no verified DK feed."""
    flags.append("DraftKings price unavailable (no verified DK feed): the beat-the-DK-price test cannot run")
    return {
        "dk_price": None,
        "dk_implied_prob": None,
        "edge_vs_dk": None,
        "edge_vs_dk_status": "blocked: F-02 no verified DraftKings feed",
        "kalshi": None,  # filled by the builder from the capture
        "edge_vs_kalshi_ask": None,
        "breakeven_at_kalshi_ask": None,
        "fee_note": "fee model 0.07×C×p×(1−p) is itself UNVERIFIED (prereg S1); edges shown exclude fees",
        "model_prob": prob,
    }


# --------------------------------------------------------------------------------------
# Parlay card — the 9-of-10 club, priced both ways (G6)
# --------------------------------------------------------------------------------------


def build_parlay_card(
    rows: Sequence[dict[str, Any]],
    logs_by_league: dict[str, list[dict[str, Any]]],
    *,
    max_cards: int = 8,
) -> dict[str, Any]:
    """Pair up the 9-of-10 candidates and price each parlay both ways.

    ``naive_prob`` is the product of the legs' empirical clear rates.  ``rho_prob``
    prices the same legs under a Gaussian copula whose ρ is the shrunk phi coefficient
    of the legs' co-clear outcomes (``stats.shrinkage_rho``, prior 0, strength 30),
    exactly as the frozen S4 registration states.  Both numbers are printed; a quote
    that carried only the product would be refused by G6.
    """
    cands = [r for r in rows if r.get("status") == "candidate_9of10" and r.get("evidence")]
    card: dict[str, Any] = {
        "rule": (
            "A parlay candidate is a player who cleared this line in >=9 of his last 10 "
            "appeared games (prereg S1). The card is a candidate generator, not a bet: "
            "publication still requires the verified-price, model, disagreement and luck "
            "gates of the bet surface."
        ),
        "pricing_rule": (
            "naive_prob = product of the legs' empirical clear rates; rho_prob prices the "
            "same legs under a Gaussian copula with the shrunk phi coefficient of the legs' "
            "co-clear outcomes (rho_source + n printed with every quote) — G6_rho_priced."
        ),
        "legs_available": [r["market_ticker"] for r in cands],
        "cards": [],
        "no_card_reason": None,
        "surface": "projection",
        "verified": False,
    }
    if len(cands) < 2:
        card["no_card_reason"] = (
            f"{len(cands)} qualifying 9-of-10 candidate(s) on the current slate; a 2-leg "
            "card needs at least 2 (same-league pairs preferred)."
        )
        return card

    # outcome maps date -> 0/1 per candidate, from the same window the streak used
    outcomes: dict[str, dict[str, int]] = {}
    for r in cands:
        m: dict[str, int] = {}
        for g in (r.get("evidence") or {}).get("games", []):
            if g.get("date"):
                m[g["date"]] = 1 if g.get("cleared") else 0
        outcomes[r["market_ticker"]] = m

    def rho_for(a: str, b: str) -> tuple[float | None, int]:
        ma, mb = outcomes[a], outcomes[b]
        common = sorted(set(ma) & set(mb))
        n = len(common)
        if n < 3:
            return None, n
        n11 = sum(1 for d in common if ma[d] == 1 and mb[d] == 1)
        n10 = sum(1 for d in common if ma[d] == 1 and mb[d] == 0)
        n01 = sum(1 for d in common if ma[d] == 0 and mb[d] == 1)
        n00 = n - n11 - n10 - n01
        num = n11 * n00 - n10 * n01
        den = math.sqrt(max((n11 + n10) * (n01 + n00) * (n11 + n01) * (n10 + n00), 1e-12))
        return shrinkage_rho(num / den, n), n

    pairs = []
    for i in range(len(cands)):
        for j in range(i + 1, len(cands)):
            a, b = cands[i], cands[j]
            pa = (a.get("evidence") or {}).get("hit_rate")
            pb = (b.get("evidence") or {}).get("hit_rate")
            if not pa or not pb:
                continue
            rho, n_co = rho_for(a["market_ticker"], b["market_ticker"])
            same_league = a.get("league") == b.get("league")
            pairs.append((0 if same_league else 1, a, b, pa, pb, rho, n_co))
    pairs.sort(key=lambda t: (t[0], -(t[3] * t[4])))

    for _, a, b, pa, pb, rho, n_co in pairs[:max_cards]:
        naive = pa * pb
        rho_used = rho if rho is not None else 0.0
        rho_prob = parlay_prob_2leg(pa, pb, rho_used)
        rho_source = (
            f"phi(co-clear outcomes), shrunk n/(n+30) toward 0, n={n_co}" if rho is not None
            else f"unmeasured (n_co={n_co} < 3): rho pinned at 0, sensitivity shown"
        )
        card["cards"].append({
            "legs": [
                {"market_ticker": a["market_ticker"], "player": a["player"], "line": a["line"],
                 "hit_rate": pa, "source_url": a.get("source_url")},
                {"market_ticker": b["market_ticker"], "player": b["player"], "line": b["line"],
                 "hit_rate": pb, "source_url": b.get("source_url")},
            ],
            "same_league": a.get("league") == b.get("league"),
            "naive_prob": round(naive, 4),
            "rho": round(rho_used, 4),
            "rho_n": n_co,
            "rho_source": rho_source,
            "rho_prob": round(rho_prob, 4),
            "sensitivity": [
                {"rho": r, "prob": round(parlay_prob_2leg(pa, pb, r), 4)}
                for r in (-0.2, 0.0, 0.2)
            ],
            "surface": "projection",
            "verified": False,
        })
    return card
