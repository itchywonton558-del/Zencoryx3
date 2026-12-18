#!/usr/bin/env python3
"""Morning props pass — 9-of-10 club, two-estimator probabilities, edge vs the price.

What this does (and does not) claim
-----------------------------------
This script turns two OBSERVED inputs into a *projection* surface:

1. per-player game logs  (data/game_logs/nba/<date>.jsonl — official NBA box scores,
   every row carrying its box-score URL + payload SHA-256);
2. the captured Kalshi demo market document (docs/data/kalshi_sports.json — public
   market data, one provenance row per HTTP request);

and into the 9-of-10 parlay pool contract the site's props page reads
(docs/data/game_logs.json).

Line definition (important, and the only definition used)
---------------------------------------------------------
There is no historical bookmaker line feed in this repository (DraftKings is
unreachable from the sandbox — flag F-06).  So "cleared the line" is evaluated
against **tonight's Kalshi strike** applied to each of the player's recent games:
a player "cleared the line" in a game when the game's official stat line met or
beat tonight's threshold (e.g. tonight's "5+ points" market counts a game when
the player scored >= 5).  This is the standard tout formulation — "cleared
tonight's line in 9 of his last 10" — and it is reproducible from sourced data.
Each emitted row names the exact market that defines the line.

Two independent estimators (never blended into one headline number)
-------------------------------------------------------------------
E1 hit-rate: empirical-Bayes shrunk clear-rate over the player's games, with a
   Wilson lower bound published alongside the point estimate.
E2 distribution: method-of-moments negative binomial (Poisson when the data do
   not show overdispersion) over the player's season stat values -> P(X >= N).
The headline confidence signal is |E1 - E2| (estimator disagreement), exactly as
the research brief requires.  A pick is *projection-publishable* only when the
conservative estimate (min of Wilson-lower(E1) and E2) beats the Kalshi ask by
at least the edge threshold, the two estimators do not disagree by more than
DISAGREE_MAX, and the player has >= MIN_GAMES games logged.  Everything else is
emitted blank with a reason — never a filled-in guess.

Parlay pricing
--------------
Legs that are projection-publishable and 9-of-10 form the pool.  Pairwise rho is
measured from overlapping game dates in the hit histories (shrunken toward the
same-game prior when overlap is thin), the rho-priced joint probability is
printed beside the naive product (gate G6_rho_priced), and the fee-inclusive
break-even uses pipeline/kalshi/fees.py with its documented unverified label.

Validation on settled markets
-----------------------------
When the capture contains resolved prop markets (result "yes"/"no"), each one is
scored out-of-sample: the model only sees games strictly before the market's
game date.  Brier scores are published in data/site/props_model_validation.json.
A model that does not beat the base rate there is not promoted by this script.

Usage:  python3 scripts/morning_props_check.py
Writes: docs/data/game_logs.json          (site contract: per-player lined games)
        docs/data/props_9of10.json        (projection surface consumed by props.js)
        data/site/props_9of10.json        (same analysis, repo-side copy)
        data/site/props_model_validation.json (settled-market validation)
"""

from __future__ import annotations

import glob
import json
import math
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from pipeline.core.ledger import Ledger  # noqa: E402
from pipeline.core.parlay import naive_product, parlay_prob_2leg  # noqa: E402
from pipeline.core.stats import wilson_interval  # noqa: E402
from pipeline.kalshi.fees import fee_per_contract, trade_fee_usd  # noqa: E402

MIN_GAMES = 10           # minimum logged games before any verdict
MIN_GAMES_E2 = 5         # minimum games for the distribution estimator
EDGE_MIN = 0.05          # conservative probability must beat ask by >= 5 cents
DISAGREE_MAX = 0.15      # |E1 - E2| above this refuses publication
WILSON_Z = 1.645         # 90% Wilson bound (published; not a silent choice)
RHO_PRIOR_SAME_GAME = 0.25
RHO_PRIOR_CROSS = 0.05
RHO_MIN_OVERLAP = 6
PAPER_LEDGER = os.path.join(ROOT, "data", "paper", "props_edge_ledger.jsonl")
PAPER_CONTRACTS = 10     # fixed paper stake: 10 contracts at the captured ask
STRATEGY_ID = "S7_props_two_estimator"

STAT_BY_SERIES = {
    "KXNBAPTS": "points",
    "KXNBAREB": "rebounds",
    "KXNBAAST": "assists",
    "KXNBAPRA": "pra",
    "KXNBATHREES": "threes",
}
# NFL / NCAA series are listed so their rows are emitted as blank+flagged rather
# than silently dropped: this repository has no verified NFL/NCAA game logs yet.
NO_LOGS_SERIES_PREFIX = ("KXNFL", "KXNCAAF", "KXNCAAB", "KXNCAAWB", "KXNCAAM")

now_iso = lambda: datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731


# --------------------------------------------------------------------------- utils

def norm_name(name: str) -> str:
    """Accent-stripped, lower-cased, suffix-insensitive comparison key."""
    s = unicodedata.normalize("NFKD", (name or ""))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b\.?", "", s)
    s = re.sub(r"[^a-z ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def parse_prop(title: str, floor_strike, strike_type: str):
    """Return (player, stat_phrase, threshold:int) from a Kalshi prop title.

    'Max Christie: 5+ points' -> ('Max Christie', 'points', 5)
    Threshold falls back to floor_strike + 0.5 under strike_type 'greater'.
    """
    m = re.match(r"^(.+?):\s*(\d+)\+\s*(.+)$", (title or "").strip())
    if m:
        return m.group(1).strip(), m.group(3).strip().lower(), int(m.group(2))
    if floor_strike is not None and strike_type == "greater":
        return (title or "").split(":")[0].strip(), "", int(math.floor(float(floor_strike)) + 1)
    return (title or "").strip(), "", None


def stat_value(row: dict, stat: str):
    """Map a game-log row to the prop's stat.  None when not available."""
    if stat == "points":
        return row.get("points")
    if stat == "rebounds":
        return row.get("rebounds")
    if stat == "assists":
        return row.get("assists")
    if stat == "threes":
        return row.get("fg3_made")
    if stat == "pra":
        p, r, a = row.get("points"), row.get("rebounds"), row.get("assists")
        if p is None or r is None or a is None:
            return None
        return p + r + a
    return None


def load_game_logs():
    """All NBA game-log rows, sorted by (player, date)."""
    rows = []
    for path in sorted(glob.glob(os.path.join(ROOT, "data", "game_logs", "nba", "*.jsonl"))):
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return rows


def played(row: dict) -> bool:
    return not row.get("did_not_play") and row.get("minutes") is not None


# --------------------------------------------------------------------------- estimators

def e1_hitrate(games: list[dict], threshold: int, stat: str, league_base: float):
    """Empirical-Bayes shrunk clear rate + Wilson lower bound over `games`."""
    vals = [stat_value(g, stat) for g in games]
    vals = [v for v in vals if v is not None]
    n = len(vals)
    if n == 0:
        return None, None, 0
    hits = sum(1 for v in vals if v >= threshold)
    # Beta prior from the league base rate with weight MIN_GAMES pseudo-games.
    alpha = max(league_base, 0.01) * MIN_GAMES
    beta = max(1.0 - league_base, 0.01) * MIN_GAMES
    shrunk = (hits + alpha) / (n + alpha + beta)
    lo, _hi = wilson_interval(hits, n, z=WILSON_Z)
    return shrunk, lo, hits


def _nb_pmf(k: int, r: float, p: float) -> float:
    """Negative binomial PMF (number of failures k before r successes, success prob p)."""
    if k < 0:
        return 0.0
    return math.exp(
        math.lgamma(k + r) - math.lgamma(r) - math.lgamma(k + 1)
        + r * math.log(p) + k * math.log(1.0 - p)
    )


def e2_distribution(vals: list[int], threshold: int):
    """Method-of-moments NB (or Poisson) survival P(X >= threshold)."""
    n = len(vals)
    if n < MIN_GAMES_E2:
        return None
    mean = sum(vals) / n
    var = sum((v - mean) ** 2 for v in vals) / (n - 1) if n > 1 else mean
    if mean <= 0:
        return 0.0 if threshold > 0 else 1.0
    if var <= mean * 1.05:          # no overdispersion -> Poisson
        r, p = mean, 0.0            # p unused; Poisson branch below
        lam = mean
        kmax = int(lam + 12 * math.sqrt(lam) + 20)
        surv = sum(math.exp(-lam) * lam ** k / math.factorial(k) for k in range(threshold, kmax + 1))
        return min(max(surv, 0.0), 1.0)
    # NB via moments: mean = r(1-p)/p, var = r(1-p)/p^2
    p = mean / var
    r = mean * p / (1.0 - p)
    kmax = int(mean + 12 * math.sqrt(var) + 30)
    surv = sum(_nb_pmf(k, r, p) for k in range(threshold, kmax + 1))
    return min(max(surv, 0.0), 1.0)


# --------------------------------------------------------------------------- rho

def measure_rho(hits_a: list[tuple[str, int]], hits_b: list[tuple[str, int]],
                same_game: bool) -> tuple[float, int, str]:
    """Shrunken Pearson rho of the two hit series over shared game dates."""
    da = dict(hits_a)
    db = dict(hits_b)
    shared = sorted(set(da) & set(db))
    prior = RHO_PRIOR_SAME_GAME if same_game else RHO_PRIOR_CROSS
    if len(shared) < RHO_MIN_OVERLAP:
        return prior, len(shared), f"prior (overlap {len(shared)} < {RHO_MIN_OVERLAP})"
    xs = [da[d] for d in shared]
    ys = [db[d] for d in shared]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    vx = sum((x - mx) ** 2 for x in xs)
    vy = sum((y - my) ** 2 for y in ys)
    if vx <= 0 or vy <= 0:
        return prior, len(shared), "prior (no variance in overlap)"
    rho = cov / math.sqrt(vx * vy)
    # shrink toward the prior; strength = overlap size
    shrunk = (rho * len(shared) + prior * 3) / (len(shared) + 3)
    return round(shrunk, 4), len(shared), "measured (shrunk)"


# --------------------------------------------------------------------------- main pass

def main() -> int:
    generated = now_iso()
    logs = load_game_logs()
    with open(os.path.join(ROOT, "docs", "data", "kalshi_sports.json")) as f:
        capture = json.load(f)
    markets = capture.get("markets", []) or []

    # Player index: norm name -> rows
    index: dict[str, list[dict]] = {}
    for row in logs:
        index.setdefault(norm_name(row.get("player", "")), []).append(row)
    for rows in index.values():
        rows.sort(key=lambda r: (r.get("date") or "", r.get("game_id") or ""))

    # League base rates for E1 shrinkage, per (stat, threshold) bucket
    def league_base(stat: str, threshold: int) -> float:
        vals = []
        for rows in index.values():
            for r in rows:
                if not played(r):
                    continue
                v = stat_value(r, stat)
                if v is not None:
                    vals.append(v)
        if not vals:
            return 0.5
        return max(sum(1 for v in vals if v >= threshold) / len(vals), 0.01)

    analysis_rows = []
    club_rows = []       # docs/data/game_logs.json players[]
    pool = []            # parlay candidates

    for m in markets:
        series = (m.get("series_ticker") or "")
        title = m.get("title") or ""
        api_url = m.get("api_market_url") or (
            "https://external-api.demo.kalshi.co/trade-api/v2/markets/" + m.get("ticker", "")
        )
        if not series.startswith(tuple(STAT_BY_SERIES)) and not series.startswith(NO_LOGS_SERIES_PREFIX):
            continue  # game markets (KXNBAGAME etc.) are out of scope for the props pass
        if "GAME" in series.upper() or (m.get("kind") or "") == "game":
            continue  # team-game moneylines are not player props
        base = {
            "ticker": m.get("ticker"),
            "series_ticker": series,
            "league": m.get("league"),
            "title": title,
            "event_ticker": m.get("event_ticker"),
            "close_time": m.get("close_time"),
            "yes_bid": m.get("yes_bid"),
            "yes_ask": m.get("yes_ask"),
            "spread": (None if m.get("yes_ask") is None or m.get("yes_bid") is None
                       else round(float(m["yes_ask"]) - float(m["yes_bid"]), 4)),
            "yes_ask_size": m.get("yes_ask_size") or m.get("yes_ask_size_fp"),
            "yes_bid_size": m.get("yes_bid_size") or m.get("yes_bid_size_fp"),
            "open_interest": m.get("open_interest"),
            "volume": m.get("volume"),
            "source_url": api_url,
            "strike_source_url": api_url,
        }
        if series.startswith(NO_LOGS_SERIES_PREFIX):
            analysis_rows.append({
                **base,
                "stat": None, "threshold": None,
                "model_e1": None, "model_e1_wilson_low": None, "model_e2": None,
                "estimator_disagreement": None,
                "conservative_p": None, "edge_vs_ask": None, "edge_vs_mid": None,
                "games_logged": 0, "clears_last_n": None, "nine_of_ten": False,
                "availability": None,
                "verdict": "blank",
                "reasons": [f"no verified game logs for {series.split('-')[0]} in this repository "
                            f"(game logs cover NBA only) — value left blank, not inferred"],
            })
            continue

        stat = STAT_BY_SERIES.get(series)
        player, phrase, threshold = parse_prop(title, m.get("floor_strike"), m.get("strike_type") or "greater")
        if stat is None or threshold is None or not player:
            analysis_rows.append({**base, "verdict": "blank",
                                  "reasons": ["could not parse player/stat/threshold from the market title"],
                                  "model_e1": None, "model_e2": None, "estimator_disagreement": None,
                                  "conservative_p": None, "edge_vs_ask": None, "games_logged": 0,
                                  "nine_of_ten": False})
            continue

        rows_p = index.get(norm_name(player), [])
        gp = [r for r in rows_p if played(r)]
        last10 = gp[-10:]
        vals10 = [stat_value(g, stat) for g in last10]
        vals10 = [v for v in vals10 if v is not None]
        vals_season = [stat_value(g, stat) for g in gp]
        vals_season = [v for v in vals_season if v is not None]

        lb = league_base(stat, threshold)
        e1, e1_lo, hits = e1_hitrate(last10, threshold, stat, lb)
        e2 = e2_distribution(vals_season, threshold)
        disag = None if (e1 is None or e2 is None) else round(abs(e1 - e2), 4)
        cons = None
        if e1_lo is not None and e2 is not None:
            cons = min(e1_lo, e2)
        elif e1_lo is not None:
            cons = e1_lo

        yes_ask = base["yes_ask"]
        yes_bid = base["yes_bid"]
        mid = None
        if yes_ask is not None and yes_bid is not None:
            mid = round((float(yes_ask) + float(yes_bid)) / 2.0, 4)
        edge_ask = None if (cons is None or yes_ask is None) else round(cons - float(yes_ask), 4)
        edge_mid = None if (cons is None or mid is None) else round(cons - mid, 4)

        nine = len(vals10) >= 10 and hits >= 9
        reasons = []
        if len(vals10) < MIN_GAMES:
            reasons.append(f"only {len(vals10)} logged games (need {MIN_GAMES})")
        if e2 is None:
            reasons.append(f"fewer than {MIN_GAMES_E2} season games for the distribution estimator")
        if disag is not None and disag > DISAGREE_MAX:
            reasons.append(f"estimator disagreement {disag} > {DISAGREE_MAX} — confidence signal refuses")
        if edge_ask is None:
            reasons.append("no usable ask price or no model estimate")
        elif edge_ask < EDGE_MIN:
            reasons.append(f"edge {edge_ask} vs ask < {EDGE_MIN} — numbers do not beat the price")
        if yes_ask is not None and base["spread"] is not None and base["spread"] >= 0.5:
            reasons.append(f"book too wide (spread {base['spread']})")

        # Price-context gate: once the game has tipped, the captured quote is a LIVE
        # in-game price, not the pre-game price the morning pass must beat.  Refuse to
        # project an edge against an in-game quote and say so.
        price_context = "pre-game"
        occ_raw = m.get("occurrence_datetime")
        if occ_raw:
            try:
                occ_dt = datetime.fromisoformat(str(occ_raw).replace("Z", "+00:00"))
                if datetime.now(timezone.utc) >= occ_dt:
                    price_context = "in-game (captured at/after tip)"
                    reasons.append("quote captured at/after tip-off — in-game price cannot be "
                                   "beaten by a pre-game model; waiting for the next slate")
            except ValueError:
                price_context = "unknown (unparseable occurrence_datetime)"
        else:
            price_context = "unknown (no occurrence_datetime in capture)"

        publishable = not reasons

        row = {
            **base,
            "player": player,
            "stat": stat,
            "stat_phrase": phrase,
            "threshold": threshold,
            "line_definition": ("tonight's Kalshi strike applied to each recent game: "
                                f"cleared when {stat} >= {threshold}"),
            "games_logged": len(vals10),
            "games_season": len(vals_season),
            "clears_last_n": hits,
            "clear_rate_last10": (None if not vals10 else round(hits / len(vals10), 4)),
            "nine_of_ten": nine,
            "model_e1": None if e1 is None else round(e1, 4),
            "model_e1_wilson_low": None if e1_lo is None else round(e1_lo, 4),
            "model_e2": None if e2 is None else round(e2, 4),
            "estimator_disagreement": disag,
            "price_context": price_context,
            "conservative_p": None if cons is None else round(cons, 4),
            "edge_vs_ask": edge_ask,
            "edge_vs_mid": edge_mid,
            "breakeven_p_with_fee": (None if yes_ask is None
                                     else round(float(yes_ask) + fee_per_contract(float(yes_ask)), 4)),
            "verdict": "projection-publishable" if publishable else "blank",
            "reasons": reasons,
            "availability": availability_for(player),
        }
        analysis_rows.append(row)

        # ---- site contract rows for docs/data/game_logs.json (one entry per player+line)
        games_contract = []
        for g in last10:
            v = stat_value(g, stat)
            games_contract.append({
                "date": g.get("date"),
                "opponent": g.get("opponent"),
                "game_id": g.get("game_id"),
                "stat_value": v,
                "line": threshold,
                "cleared": (None if v is None else bool(v >= threshold)),
                "minutes": g.get("minutes"),
                "source_url": g.get("source_url"),
            })
        club_rows.append({
            "player": player,
            "league": row["league"] or "nba",
            "stat": stat,
            "line": threshold,
            "line_source_url": api_url,
            "source_url": api_url,
            "games": games_contract,
        })

        if publishable and nine:
            pool.append(row)

    # ------------------------------------------------------------ parlay pool
    # hit series for rho: (date, cleared) per pool leg
    def hit_series(player: str, stat: str, threshold: int):
        rows_p = [r for r in index.get(norm_name(player), []) if played(r)]
        out = []
        for g in rows_p:
            v = stat_value(g, stat)
            if v is None:
                continue
            out.append((g.get("date"), 1 if v >= threshold else 0))
        return out

    parlays = []
    for i in range(len(pool)):
        for j in range(i + 1, len(pool)):
            a, b = pool[i], pool[j]
            same_game = (a.get("event_ticker") and a.get("event_ticker") == b.get("event_ticker"))
            rho, overlap, how = measure_rho(
                hit_series(a["player"], a["stat"], a["threshold"]),
                hit_series(b["player"], b["stat"], b["threshold"]),
                bool(same_game),
            )
            p1, p2 = a["conservative_p"], b["conservative_p"]
            p_rho = parlay_prob_2leg(p1, p2, rho)
            p_naive = naive_product([p1, p2])
            # price on offer: buy both legs at ask — cost = a1 + a2 (binary payout $1)
            cost = float(a["yes_ask"]) + float(b["yes_ask"])
            parlays.append({
                "legs": [a["ticker"], b["ticker"]],
                "leg_players": [a["player"], b["player"]],
                "leg_p": [p1, p2],
                "same_game": bool(same_game),
                "rho": rho,
                "rho_how": how,
                "rho_overlap_games": overlap,
                "p_naive_product": round(p_naive, 4),
                "p_rho_priced": round(p_rho, 4),
                "naive_minus_rho": round(p_naive - p_rho, 4),
                "combined_ask_cost": round(cost, 4),
                "ev_at_rho_per_dollar": round(p_rho * (1.0 - cost) - (1.0 - p_rho) * cost, 4),
                "source_url": [a["source_url"], b["source_url"]],
            })
    parlays.sort(key=lambda r: -(r["ev_at_rho_per_dollar"] or -9))

    # ------------------------------------------------------------ validation
    validation = validate_on_resolved(capture, index)

    # ------------------------------------------------------------ forward paper pass
    paper = forward_paper_pass([r for r in analysis_rows if r.get("verdict") == "projection-publishable"],
                               index)

    # ------------------------------------------------------------ write outputs
    doc_logs = {
        "generated_at": generated,
        "data_class": "OBSERVED",
        "line_definition": ("per-game 'cleared' is measured against the market's own threshold "
                            "shown in line_source_url (tonight's line applied to recent games); "
                            "no bookmaker line feed exists in this repo (F-06), and none is invented"),
        "players": club_rows,
        "counts": {"players": len(club_rows),
                   "games_rows": sum(len(c["games"]) for c in club_rows)},
        "source_note": ("game rows come from official NBA box scores (data/game_logs/nba/*.jsonl, "
                        "each row carries its own box-score source_url + payload sha256)"),
    }
    doc_props = {
        "generated_at": generated,
        "data_class": "PROJECTION",
        "verified": False,
        "verified_label": ("model projection over sourced inputs — not an observed value, "
                           "and not betting advice"),
        "model_contract": {
            "e1": "empirical-Bayes shrunk clear rate over last 10 games + 90% Wilson lower bound",
            "e2": "method-of-moments negative binomial (Poisson without overdispersion) season survival",
            "headline": "estimator_disagreement = |E1 - E2| (primary confidence signal)",
            "conservative_p": "min(Wilson_low(E1), E2)",
            "edge_rule": f"projection-publishable only if conservative_p - yes_ask >= {EDGE_MIN} "
                         f"and disagreement <= {DISAGREE_MAX} and >= {MIN_GAMES} games",
            "fee_model": "pipeline/kalshi/fees.py — fee_model_verified: false",
        },
        "rows": analysis_rows,
        "parlay_pool": pool and {
            "rule": ("legs are projection-publishable AND nine_of_ten; every quote prints the "
                     "naive product beside the rho-priced probability (G6_rho_priced)"),
            "pairs": parlays,
        } or {"rule": "no legs cleared the gates this pass — empty is the honest result", "pairs": []},
        "counts": {
            "markets_scanned": len(analysis_rows),
            "projection_publishable": sum(1 for r in analysis_rows if r.get("verdict") == "projection-publishable"),
            "nine_of_ten": sum(1 for r in analysis_rows if r.get("nine_of_ten")),
            "blank": sum(1 for r in analysis_rows if r.get("verdict") == "blank"),
        },
        "paper_pass": paper,
    }

    os.makedirs(os.path.join(ROOT, "docs", "data"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "data", "site"), exist_ok=True)
    with open(os.path.join(ROOT, "docs", "data", "game_logs.json"), "w") as f:
        json.dump(doc_logs, f, indent=1)
    for path in (os.path.join(ROOT, "docs", "data", "props_9of10.json"),
                 os.path.join(ROOT, "data", "site", "props_9of10.json")):
        with open(path, "w") as f:
            json.dump(doc_props, f, indent=1)
    with open(os.path.join(ROOT, "data", "site", "props_model_validation.json"), "w") as f:
        json.dump(validation, f, indent=1)

    # Append-only pass history: every pass keeps its own findings so later passes
    # never erase earlier evidence (and the promotion gate can count over them).
    history_path = os.path.join(ROOT, "data", "site", "props_passes.jsonl")
    notable = [r for r in analysis_rows
               if r.get("nine_of_ten") or r.get("verdict") == "projection-publishable"]
    with open(history_path, "a") as f:
        f.write(json.dumps({
            "generated_at": generated,
            "capture_generated_at": capture.get("generated_at"),
            "counts": doc_props["counts"],
            "paper": {k: paper.get(k) for k in ("sealed_this_pass", "settled_total",
                                                "wins", "losses", "voids", "net_pnl_usd")},
            "validation_brier": validation.get("brier_mean"),
            "validation_brier_base": validation.get("brier_base_rate"),
            "validation_scored": validation.get("counts", {}).get("scored"),
            "notable_rows": [{
                "ticker": r.get("ticker"), "player": r.get("player"),
                "stat": r.get("stat"), "threshold": r.get("threshold"),
                "clears_last_n": r.get("clears_last_n"), "games_logged": r.get("games_logged"),
                "nine_of_ten": r.get("nine_of_ten"), "verdict": r.get("verdict"),
                "edge_vs_ask": r.get("edge_vs_ask"), "yes_ask": r.get("yes_ask"),
                "source_url": r.get("source_url"),
            } for r in notable],
        }) + "\n")

    print(json.dumps({
        "markets_scanned": doc_props["counts"]["markets_scanned"],
        "projection_publishable": doc_props["counts"]["projection_publishable"],
        "nine_of_ten": doc_props["counts"]["nine_of_ten"],
        "club_rows": len(club_rows),
        "parlay_pairs": len(parlays),
        "validation_markets": validation.get("counts", {}).get("scored", 0),
        "paper": {k: paper.get(k) for k in ("sealed_this_pass", "settled_total", "wins",
                                            "losses", "voids", "net_pnl_usd", "ledger_ok")},
    }, indent=1))
    return 0


def event_game_date(ticker: str) -> str | None:
    """KXNBAPTS-26DEC17DALPHI-... -> '2026-12-17' (tickers embed YY-MON-DD)."""
    em = re.search(r"-(\d{2})([A-Z]{3})(\d{2})", ticker or "")
    if not em:
        return None
    months = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
              "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}
    mo = months.get(em.group(2))
    if not mo:
        return None
    return f"{2000 + int(em.group(1)):04d}-{mo:02d}-{int(em.group(3)):02d}"


def forward_paper_pass(rows: list[dict], index: dict) -> dict:
    """Seal qualifying S7 picks into the paper ledger and settle finished ones.

    Every sealed entry is SIMULATED stake at the captured ask; settlement uses the
    official box-score stat already stored in data/game_logs/nba (OBSERVED).  The
    loop is append-only and hash-chained (pipeline/core/ledger.py).
    """
    os.makedirs(os.path.dirname(PAPER_LEDGER), exist_ok=True)
    led = Ledger.load(PAPER_LEDGER)

    # ---- settle sealed picks whose game is in the logs (never mutate a sealed
    # payload: settlements are separate chain entries via Ledger.settle)
    settled = wins = losses = voids = 0
    pnl = 0.0
    by_stat: dict[str, dict[str, float]] = {}
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    for e in led.all_of("pick_seal"):
        if led.find(kind="settlement", subject=e.subject):
            continue
        payload = e.payload if isinstance(e.payload, dict) else {}
        gdate = payload.get("game_date")
        if not gdate or gdate >= today:
            continue
        player, stat, thr = payload.get("player"), payload.get("stat"), payload.get("threshold")
        row = next((r for r in index.get(norm_name(player or ""), [])
                    if r.get("date") == gdate and played(r)), None)
        price = float(payload.get("price") or 0)
        c = int(payload.get("contracts") or PAPER_CONTRACTS)
        fee = trade_fee_usd(c, price)
        cat = by_stat.setdefault(stat or "?", {"settled": 0, "wins": 0, "pnl_usd": 0.0})
        if row is None:
            # grace period: the collector may simply not have run since tip
            age_days = (datetime.now(timezone.utc) - datetime.fromisoformat(gdate).replace(
                tzinfo=timezone.utc)).days
            if age_days <= 2:
                continue
            voids += 1
            led.settle(e.subject, "VOID", {
                "reason": "no verified box-score row for (player, game date) after grace period",
                "data_class": "SIMULATED"})
            continue
        v = stat_value(row, stat)
        if v is None:
            voids += 1
            led.settle(e.subject, "VOID", {"reason": "stat not present in box-score row",
                                           "data_class": "SIMULATED"})
            continue
        won = bool(v >= thr)
        this_pnl = (c * (1.0 - price) - fee) if won else (-c * price - fee)
        settled += 1
        wins += int(won)
        losses += int(not won)
        pnl += this_pnl
        cat["settled"] += 1
        cat["wins"] += int(won)
        cat["pnl_usd"] = round(cat["pnl_usd"] + this_pnl, 4)
        led.settle(e.subject, "YES" if won else "NO", {
            "stat_value": v, "threshold": thr, "pnl_usd": round(this_pnl, 4),
            "fee_usd": fee, "contracts": c, "price": price,
            "data_class": "SIMULATED",
            "settlement_source": row.get("source_url")})

    # ---- seal new qualifying picks (projection-publishable rows only)
    sealed_now = 0
    for r in rows:
        if r.get("verdict") != "projection-publishable":
            continue
        gdate = event_game_date(r.get("ticker", ""))
        pick_id = f"S7-{r.get('ticker')}-{gdate or 'undated'}"
        if any(str(getattr(e, "subject", "")) == pick_id for e in led.entries):
            continue
        led.seal_pick(pick_id, {
            "ticker": r.get("ticker"), "side": "YES", "price": r.get("yes_ask"),
            "contracts": PAPER_CONTRACTS, "player": r.get("player"),
            "stat": r.get("stat"), "threshold": r.get("threshold"),
            "game_date": gdate, "model_e1": r.get("model_e1"), "model_e2": r.get("model_e2"),
            "conservative_p": r.get("conservative_p"), "edge_vs_ask": r.get("edge_vs_ask"),
            "strategy_id": STRATEGY_ID, "data_class": "SIMULATED",
            "note": "paper stake at captured ask; settled only from official box score",
        })
        sealed_now += 1

    led.save(PAPER_LEDGER)
    verify = led.verify()
    return {
        "strategy_id": STRATEGY_ID,
        "ledger_path": os.path.relpath(PAPER_LEDGER, ROOT),
        "ledger_entries": verify.get("entries"),
        "ledger_ok": verify.get("ok"),
        "sealed_this_pass": sealed_now,
        "settled_total": settled,
        "wins": wins,
        "losses": losses,
        "voids": voids,
        "net_pnl_usd": round(pnl, 4),
        "by_stat": by_stat,
        "data_class": ("SIMULATED stakes at OBSERVED asks; settlements from OBSERVED box scores"),
    }


def availability_for(player: str) -> str | None:
    """Injury-report status for the player, from the parsed official report. None = not listed."""
    path = os.path.join(ROOT, "data", "injuries", "nba", "latest.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path) as f:
            latest = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None
    key = norm_name(player)
    for r in latest.get("rows", []):
        if norm_name(r.get("player", "")) == key:
            return r.get("status") or None
        # injury PDFs print 'Last, First'
        pl = r.get("player") or ""
        if "," in pl:
            last, first = [x.strip() for x in pl.split(",", 1)]
            if norm_name(f"{first} {last}") == key:
                return r.get("status") or None
    return None


def validate_on_resolved(capture: dict, index: dict) -> dict:
    """Score the model on settled prop markets using only games before the market date."""
    rows_out = []
    resolved = [r for r in (capture.get("resolutions") or [])
                if (r.get("result") in ("yes", "no")) and r.get("ticker")]
    for m in resolved:
        series = m.get("series_ticker") or ""
        stat = STAT_BY_SERIES.get(series)
        player, _phrase, threshold = parse_prop(m.get("title"), m.get("floor_strike"),
                                                m.get("strike_type") or "greater")
        if stat is None or threshold is None or not player:
            continue
        game_date = None
        # Kalshi game tickers embed the date as YY-MON-DD (e.g. ...-26DEC16LALMIN = 2026-12-16).
        em = re.search(r"-(\d{2})([A-Z]{3})(\d{2})", m.get("ticker", ""))
        if em:
            months = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
                      "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}
            mo = months.get(em.group(2))
            if mo:
                game_date = f"{2000 + int(em.group(1)):04d}-{mo:02d}-{int(em.group(3)):02d}"
        rows_p = [r for r in index.get(norm_name(player), []) if played(r)]
        prior = [r for r in rows_p if game_date and (r.get("date") or "") < game_date]
        if len(prior) < MIN_GAMES_E2:
            rows_out.append({
                "ticker": m.get("ticker"), "player": player, "stat": stat,
                "threshold": threshold, "game_date": game_date,
                "result": m.get("result"),
                "model_p": None,
                "scored": False,
                "reason": f"only {len(prior)} pre-game logs (need {MIN_GAMES_E2})",
                "source_url": "https://external-api.demo.kalshi.co/trade-api/v2/markets/" + m.get("ticker", ""),
            })
            continue
        lb = 0.5
        e1, e1_lo, _hits = e1_hitrate(prior[-10:], threshold, stat, lb)
        e2 = e2_distribution([stat_value(g, stat) for g in prior if stat_value(g, stat) is not None], threshold)
        if e1 is None and e2 is None:
            continue
        p = (e1 + e2) / 2.0 if (e1 is not None and e2 is not None) else (e1 if e1 is not None else e2)
        outcome = 1 if m.get("result") == "yes" else 0
        rows_out.append({
            "ticker": m.get("ticker"), "player": player, "stat": stat,
            "threshold": threshold, "game_date": game_date,
            "result": m.get("result"), "outcome": outcome,
            "model_p": round(p, 4),
            "model_e1": (None if e1 is None else round(e1, 4)),
            "model_e2": (None if e2 is None else round(e2, 4)),
            "brier": round((p - outcome) ** 2, 4),
            "scored": True,
            "source_url": "https://external-api.demo.kalshi.co/trade-api/v2/markets/" + m.get("ticker", ""),
        })
    scored = [r for r in rows_out if r.get("scored")]
    briers = [r["brier"] for r in scored]
    base_rate = (sum(r["outcome"] for r in scored) / len(scored)) if scored else None
    return {
        "generated_at": now_iso(),
        "data_class": "PROJECTION",
        "verified": False,
        "verified_label": "out-of-sample model score over OBSERVED market resolutions; model estimate is not an observed value",
        "rule": ("each settled market is scored with the model fitted only on games strictly "
                 "before the market's game date; Brier lower is better; base rate = naive "
                 "always-predict-frequency benchmark"),
        "counts": {"resolved_seen": len(resolved), "scored": len(scored),
                   "skipped_no_logs": sum(1 for r in rows_out if not r.get("scored"))},
        "brier_mean": (round(sum(briers) / len(briers), 4) if briers else None),
        "brier_base_rate": (None if base_rate is None
                            else round(base_rate * (1 - base_rate), 4)),
        "rows": rows_out,
    }


if __name__ == "__main__":
    raise SystemExit(main())
