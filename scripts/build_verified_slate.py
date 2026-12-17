#!/usr/bin/env python3
"""Build docs/data/verified_slate.json from line-by-line verified official captures.

Strict zero-hallucination verification rules:
  1. Every row in every input file must carry an HTTPS source_url on an allowlisted
     official host (nba.com, official.nba.com, ak-static.cms.nba.com, nfl.com,
     ncaa.com, docs.kalshi.com, external-api.demo.kalshi.co, pro.kalshi.com).
  2. Unverified values (e.g., arena coordinates / travel_km, quarter line scores,
     DraftKings prop odds, unsubmitted B2B injury reports) remain null and are
     explicitly flagged UNVERIFIED — never inferred or back-filled.
  3. Projection surface (safe to publish: two independent estimators, disagreement
     headline, blend underneath) is strictly separated from the Bet surface, which
     stays fail-closed (0 bets published) until verified odds, player logs, and
     pre-registered validation gates pass.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
IN_DIR = ROOT / "verified_inputs"
OUT_PATH = ROOT / "docs" / "data" / "verified_slate.json"

ALLOWED_HOSTS = frozenset({
    "www.nba.com",
    "official.nba.com",
    "ak-static.cms.nba.com",
    "www.nfl.com",
    "www.ncaa.com",
    "docs.kalshi.com",
    "external-api.demo.kalshi.co",
    "pro.kalshi.com",
})

PYTHAG_EXP_NBA = 13.91
LUCK_Z_BAND = 2.58
HCA_POINTS_SCALE = 3.5
MARGIN_LOGISTIC_SCALE = 6.5


def validate_official_url(url: Any, context: str) -> str:
    if not isinstance(url, str) or not url.startswith("https://"):
        raise ValueError(f"{context}: missing or non-HTTPS source_url: {url!r}")
    host = (urlsplit(url).hostname or "").lower()
    if host not in ALLOWED_HOSTS:
        raise ValueError(f"{context}: host {host!r} not in official allowlist")
    return url


def load_input(name: str) -> tuple[dict[str, Any], str]:
    path = IN_DIR / name
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    return json.loads(raw.decode("utf-8")), digest


def compute_pinned_hca(rows: list[dict[str, Any]], league: str, source_url: str) -> dict[str, Any]:
    """Pin home advantage to the measured season home-win rate (never freely fitted)."""
    home_w = sum(int(r["home_w"]) for r in rows)
    home_l = sum(int(r["home_l"]) for r in rows)
    road_w = sum(int(r["road_w"]) for r in rows)
    road_l = sum(int(r["road_l"]) for r in rows)
    home_games = home_w + home_l
    road_games = road_w + road_l
    if home_games <= 0 or road_games <= 0:
        raise ValueError(f"{league}: zero home/road games")
    p_home = home_w / home_games
    p_road = road_w / road_games
    eps = 1e-6
    lo = math.log((p_home + eps) / (1.0 - p_home + eps))
    la = math.log((p_road + eps) / (1.0 - p_road + eps))
    logit_offset = lo - la
    # Note: home_w == road_l holds exactly when every team's standings row is synced
    # to the same snapshot timestamp; live mid-evening updates can lag by 1-2 games.
    sync_delta_hw_rl = home_w - road_l
    sync_delta_hl_rw = home_l - road_w
    return {
        "league": league,
        "teams_count": len(rows),
        "home_wins": home_w,
        "home_losses": home_l,
        "home_games": home_games,
        "road_wins": road_w,
        "road_losses": road_l,
        "road_games": road_games,
        "home_win_rate": round(p_home, 4),
        "road_win_rate": round(p_road, 4),
        "logit_offset": round(logit_offset, 4),
        "hca_points": round(logit_offset * HCA_POINTS_SCALE, 2),
        "pinned": True,
        "sync_delta_home_w_minus_road_l": sync_delta_hw_rl,
        "sync_delta_home_l_minus_road_w": sync_delta_hl_rw,
        "source_url": source_url,
    }


def pythagorean_luck_z(w: int, l: int, pts: float, opp_pts: float) -> tuple[float, float, bool]:
    gp = w + l
    if gp <= 0 or pts <= 0 or opp_pts <= 0:
        return 0.5, 0.0, False
    p_exp = (pts ** PYTHAG_EXP_NBA) / (pts ** PYTHAG_EXP_NBA + opp_pts ** PYTHAG_EXP_NBA)
    sd = math.sqrt(gp * p_exp * (1.0 - p_exp))
    z = (w - gp * p_exp) / sd if sd > 0 else 0.0
    return round(p_exp, 4), round(z, 2), abs(z) > LUCK_Z_BAND


def logistic(margin: float) -> float:
    return 1.0 / (1.0 + math.exp(-margin / MARGIN_LOGISTIC_SCALE))


def build() -> dict[str, Any]:
    nba_standings, sha_nba_st = load_input("nba_standings_2026_12_17.json")
    nba_stats, sha_nba_ts = load_input("nba_team_stats_2026_12_17.json")
    nba_slate, sha_nba_sl = load_input("nba_slate_and_finals_2026_12_17.json")
    nba_inj, sha_nba_in = load_input("nba_injury_diff_2026_12_16.json")
    nfl_standings, sha_nfl_st = load_input("nfl_standings_2026_12_17.json")
    ncaa_scores, sha_ncaa = load_input("ncaa_slate_and_finals_2026_12_16.json")
    kalshi_v2, sha_kalshi = load_input("kalshi_v2_verification_2026_12_17.json")

    # Validate top-level and per-row source URLs across every capture
    validate_official_url(nba_standings["source_url"], "nba_standings")
    for r in nba_standings["rows"]:
        validate_official_url(r["source_url"], f"nba_standings.{r['abbr']}")

    for k, u in nba_stats["sources"].items():
        validate_official_url(u, f"nba_stats.sources.{k}")
    for r in nba_stats["rows"]:
        validate_official_url(r["source_url"], f"nba_stats.{r['abbr']}")

    validate_official_url(nba_slate["source_url"], "nba_slate")
    for sec in ("verified_finals_2026_12_16", "in_progress_not_settled_2026_12_16",
                "upcoming_slate", "verified_player_gamelogs_sample"):
        for r in nba_slate[sec]:
            validate_official_url(r["source_url"], f"nba_slate.{sec}")

    validate_official_url(nba_inj["hub_url"], "nba_inj.hub_url")
    validate_official_url(nba_inj["resolved_hub_url"], "nba_inj.resolved_hub_url")
    for rep in nba_inj["reports"]:
        validate_official_url(rep["pdf_url"], f"nba_inj.report.{rep['revision_et']}")
    for ch in nba_inj["diff_0500pm_to_1015pm"]["changes"]:
        validate_official_url(ch["source_url"], f"nba_inj.diff.{ch['player']}")
    for row in nba_inj["slate_2026_12_17_injuries"]:
        validate_official_url(row["source_url"], f"nba_inj.slate17.{row['abbr']}")

    validate_official_url(nfl_standings["source_url"], "nfl_standings")
    for r in nfl_standings["rows"]:
        validate_official_url(r["source_url"], f"nfl_standings.{r['abbr']}")

    for k, u in ncaa_scores["sources"].items():
        validate_official_url(u, f"ncaa.sources.{k}")
    for sec in ("ncaab_men_finals_2026_12_16", "ncaab_women_finals_2026_12_16",
                "ncaaf_postseason_slate"):
        for r in ncaa_scores[sec]:
            validate_official_url(r["source_url"], f"ncaa.{sec}")

    for v in kalshi_v2["doc_verifications"]:
        validate_official_url(v["source_url"], f"kalshi.doc.{v['id']}")
    for m in kalshi_v2["live_demo_nba_markets"]:
        validate_official_url(m["source_url"], f"kalshi.market.{m['ticker']}")

    # 1. Pinned Home-Court / Home-Field Advantage
    nba_hca = compute_pinned_hca(nba_standings["rows"], "NBA", nba_standings["source_url"])
    nfl_hca = compute_pinned_hca(nfl_standings["rows"], "NFL", nfl_standings["source_url"])

    # 2. Merge standings + three official team-stat pages & detect cross-page irregularities
    standings_by_abbr = {r["abbr"]: r for r in nba_standings["rows"]}
    stats_by_abbr = {r["abbr"]: r for r in nba_stats["rows"]}
    irregularities: list[dict[str, Any]] = []
    team_inputs: list[dict[str, Any]] = []

    for abbr, st in sorted(standings_by_abbr.items()):
        ts = stats_by_abbr[abbr]
        st_gp = st["w"] + st["l"]
        ts_gp = ts["gp"]
        gp_lag = st_gp - ts_gp
        if gp_lag != 0:
            irregularities.append({
                "id": f"IRR-GP-{abbr}",
                "severity": "medium",
                "area": "nba_provenance",
                "issue": f"{st['team']} GP mismatch between Standings ({st_gp} GP, {st['w']}-{st['l']}) and Team Stats ({ts_gp} GP, {ts['w']}-{ts['l']})",
                "detail": "nba.com/standings updated immediately after Dec 16 Final while nba.com/stats/teams/{traditional,opponent,advanced} lagged by 1 game.",
                "source_url": st["source_url"],
            })
        pyth_p, luck_z, luck_outlier = pythagorean_luck_z(ts["w"], ts["l"], ts["pts"], ts["opp_pts"])
        team_inputs.append({
            "abbr": abbr,
            "team": st["team"],
            "conf": st["conf"],
            "standings_record": f"{st['w']}-{st['l']}",
            "home_split": f"{st['home_w']}-{st['home_l']}",
            "road_split": f"{st['road_w']}-{st['road_l']}",
            "stats_gp": ts_gp,
            "gp_lag_vs_standings": gp_lag,
            "pts": ts["pts"],
            "opp_pts": ts["opp_pts"],
            "off_rtg": ts["off_rtg"],
            "def_rtg": ts["def_rtg"],
            "net_rtg": ts["net_rtg"],
            "pace": ts["pace"],
            "poss": ts["poss"],
            "efg_pct": ts["efg_pct"],
            "ts_pct": ts["ts_pct"],
            "pythag_win_pct": pyth_p,
            "luck_z": luck_z,
            "luck_outlier": luck_outlier,
            "source_url": ts["source_url"],
        })
        if luck_outlier:
            irregularities.append({
                "id": f"IRR-LUCK-{abbr}",
                "severity": "medium",
                "area": "luck_gate",
                "issue": f"{st['team']} outside Pythagorean luck noise band (z = {luck_z:+.2f}, |z| > {LUCK_Z_BAND})",
                "detail": "Per strategy rules, no publishable bet may lean on a team outside the ±2.58 luck noise band.",
                "source_url": ts["source_url"],
            })

    if nba_hca["sync_delta_home_w_minus_road_l"] != 0 or nba_hca["sync_delta_home_l_minus_road_w"] != 0:
        irregularities.append({
            "id": "IRR-HCA-SYNC",
            "severity": "low",
            "area": "nba_standings",
            "issue": (f"NBA live-evening standings snapshot mid-update: sum(home_w)={nba_hca['home_wins']} vs "
                      f"sum(road_l)={nba_hca['road_losses']} (delta {nba_hca['sync_delta_home_w_minus_road_l']:+d})"),
            "detail": "Captured while late Dec 16 games were finishing/ingesting on nba.com/standings; home win rate still reflects 380+ completed home decisions.",
            "source_url": nba_standings["source_url"],
        })

    # 3. Played Dec 16 set (for exact official B2B detection on Dec 17)
    played_dec16 = set()
    for g in nba_slate["verified_finals_2026_12_16"] + nba_slate["in_progress_not_settled_2026_12_16"]:
        played_dec16.add(g["away"])
        played_dec16.add(g["home"])

    # Injury availability summary per team for Dec 17
    inj_by_abbr: dict[str, dict[str, Any]] = {}
    for row in nba_inj["slate_2026_12_17_injuries"]:
        ab = row["abbr"]
        slot = inj_by_abbr.setdefault(ab, {
            "submitted": True, "out": 0, "doubtful": 0, "questionable": 0, "players": []
        })
        if row["status"] == "NOT YET SUBMITTED":
            slot["submitted"] = False
            irregularities.append({
                "id": f"IRR-INJ-{ab}",
                "severity": "medium",
                "area": "nba_injuries",
                "issue": f"{row['team']} ({row['matchup']}) Dec 17 injury report NOT YET SUBMITTED as of 10:15 PM ET Dec 16",
                "detail": row["reason"],
                "source_url": row["source_url"],
            })
        else:
            st_l = row["status"].lower()
            if st_l == "out":
                slot["out"] += 1
            elif st_l == "doubtful":
                slot["doubtful"] += 1
            elif st_l == "questionable":
                slot["questionable"] += 1
            slot["players"].append(f"{row['player']} ({row['status']})")

    # Map live Kalshi demo NBA markets for comparison note (Projection vs Market only, NO bet)
    kalshi_by_ticker = {m["ticker"]: m for m in kalshi_v2["live_demo_nba_markets"]}
    luck_by_abbr = {t["abbr"]: t for t in team_inputs}

    # 4. Two independent estimators for upcoming NBA slate (Projection surface ONLY)
    projections: list[dict[str, Any]] = []
    for g in nba_slate["upcoming_slate"]:
        aw, hm = g["away"], g["home"]
        ts_a, ts_h = stats_by_abbr[aw], stats_by_abbr[hm]

        # Estimator A — Possessions x Points-Per-Possession (Advanced stats page ONLY)
        est_poss = (ts_a["pace"] + ts_h["pace"]) / 2.0
        ppp_h = (ts_h["off_rtg"] + ts_a["def_rtg"]) / 200.0
        ppp_a = (ts_a["off_rtg"] + ts_h["def_rtg"]) / 200.0
        total_a = est_poss * (ppp_h + ppp_a)
        margin_a = est_poss * (ppp_h - ppp_a) + nba_hca["hca_points"]
        p_home_a = logistic(margin_a)

        # Estimator B — Traditional PTS & Opponent OppPTS Differential (separate official pages)
        margin_b = ((ts_h["pts"] - ts_h["opp_pts"]) - (ts_a["pts"] - ts_a["opp_pts"])) / 2.0 + nba_hca["hca_points"]
        total_b = (ts_h["pts"] + ts_a["opp_pts"] + ts_a["pts"] + ts_h["opp_pts"]) / 2.0
        p_home_b = logistic(margin_b)

        # Headline = Disagreement |A - B|; blend underneath
        disagreement_p = abs(p_home_a - p_home_b)
        disagreement_margin = abs(margin_a - margin_b)
        blend_p = 0.5 * (p_home_a + p_home_b)
        blend_margin = 0.5 * (margin_a + margin_b)

        is_dec17 = g["date"] == "2026-12-17"
        away_b2b = (aw in played_dec16) if is_dec17 else None
        home_b2b = (hm in played_dec16) if is_dec17 else None

        inj_a = inj_by_abbr.get(aw)
        inj_h = inj_by_abbr.get(hm)

        def fmt_avail(slot: dict[str, Any] | None, abbr: str) -> str:
            if not is_dec17:
                return "UNVERIFIED (future date — report not yet published)"
            if slot is None:
                return f"{abbr}: 0 listed"
            if not slot["submitted"]:
                return f"{abbr}: NOT YET SUBMITTED (B2B)"
            return f"{abbr}: {slot['out']} Out, {slot['doubtful']} D, {slot['questionable']} Q"

        km = kalshi_by_ticker.get(g.get("kalshi_ticker") or "")
        projections.append({
            "date": g["date"],
            "tip_et": g["tip_et"],
            "game_id": g["game_id"],
            "matchup": f"{aw} @ {hm}",
            "away": aw,
            "home": hm,
            "venue": g["venue"],
            "surface": "PROJECTION_ONLY",
            "bet_publishable": False,
            "disagreement_p_headline": round(disagreement_p, 4),
            "disagreement_margin_pts": round(disagreement_margin, 2),
            "est_a_name": "Possessions x PPP (Advanced)",
            "est_a_possessions": round(est_poss, 2),
            "est_a_ppp_home": round(ppp_h, 4),
            "est_a_ppp_away": round(ppp_a, 4),
            "est_a_total_pts": round(total_a, 1),
            "est_a_home_margin": round(margin_a, 2),
            "est_a_home_win_p": round(p_home_a, 4),
            "est_b_name": "Trad PTS vs Opp PTS Differential",
            "est_b_total_pts": round(total_b, 1),
            "est_b_home_margin": round(margin_b, 2),
            "est_b_home_win_p": round(p_home_b, 4),
            "blend_home_win_p_underneath": round(blend_p, 4),
            "blend_home_margin_underneath": round(blend_margin, 2),
            "away_b2b": away_b2b,
            "home_b2b": home_b2b,
            "travel_km": None,
            "travel_note": "UNVERIFIED — official arena coordinate table not yet sourced",
            "rotation_availability": f"{fmt_avail(inj_a, aw)} | {fmt_avail(inj_h, hm)}",
            "away_luck_z": luck_by_abbr[aw]["luck_z"],
            "home_luck_z": luck_by_abbr[hm]["luck_z"],
            "luck_gate_blocked": bool(luck_by_abbr[aw]["luck_outlier"] or luck_by_abbr[hm]["luck_outlier"]),
            "draftkings_price": None,
            "draftkings_note": "UNVERIFIED — DraftKings odds not verified; Bet surface remains gated (0 bets)",
            "kalshi_demo_ticker": g.get("kalshi_ticker"),
            "kalshi_demo_yes_bid": km["yes_bid_dollars"] if km else None,
            "kalshi_demo_yes_ask": km["yes_ask_dollars"] if km else None,
            "source_url": g["source_url"],
        })

    # Always log structural unverified items so nothing is hidden
    irregularities.extend([
        {
            "id": "IRR-DK-ODDS",
            "severity": "high",
            "area": "bet_gate",
            "issue": "DraftKings player-prop & game odds not verified — Bet surface stays gated (0 picks published)",
            "detail": "Official sports stats, standings, schedule, finals, and injury PDFs are verified, but verified DraftKings prop prices and 10-game player logs are still required before any Bet row can clear gates.",
            "source_url": "https://www.nba.com/schedule",
        },
        {
            "id": "IRR-ARENA-COORDS",
            "severity": "low",
            "area": "travel_feature",
            "issue": "Travel distance left blank (UNVERIFIED) — no official arena latitude/longitude source captured",
            "detail": "Rest and back-to-back flags (IND home B2B, DAL road B2B) are computed from nba.com/schedule; travel_km is withheld rather than inferred.",
            "source_url": "https://www.nba.com/schedule",
        },
        {
            "id": "IRR-KALSHI-AUTH",
            "severity": "high",
            "area": "security_and_trading",
            "issue": "Chat-exposed Kalshi Ed25519 private key must be rotated; authenticated demo orders not executed",
            "detail": "Kalshi official docs confirm Ed25519 signing and POST /portfolio/events/orders (V2), and public demo endpoints are live, but no authenticated order was submitted with the chat-exposed key.",
            "source_url": "https://docs.kalshi.com/getting_started/api_keys",
        },
    ])

    # Count verified rows with official source links
    total_verified_rows = (
        len(nba_standings["rows"])
        + len(nba_stats["rows"])
        + len(nba_slate["verified_finals_2026_12_16"])
        + len(nba_slate["upcoming_slate"])
        + len(nba_slate["verified_player_gamelogs_sample"])
        + len(nba_inj["diff_0500pm_to_1015pm"]["changes"])
        + len(nba_inj["slate_2026_12_17_injuries"])
        + len(nfl_standings["rows"])
        + len(ncaa_scores["ncaab_men_finals_2026_12_16"])
        + len(ncaa_scores["ncaab_women_finals_2026_12_16"])
        + len(ncaa_scores["ncaaf_postseason_slate"])
        + len(kalshi_v2["doc_verifications"])
        + len(kalshi_v2["live_demo_nba_markets"])
    )

    payload = {
        "schema_version": "1.0",
        "session_id": "arena-5411bc76",
        "captured_at": "2026-12-17T03:33:00Z",
        "data_class": "OBSERVED",
        "surface_policy": {
            "projection_surface_publishable": True,
            "bet_surface_publishable": False,
            "bets_published": 0,
            "reason_bets_blocked": "DraftKings prop prices, 10-game player logs for 9-of-10 filter, and rotated Kalshi authenticated execution remain unverified.",
        },
        "summary": {
            "total_verified_rows": total_verified_rows,
            "nba_teams_verified": len(team_inputs),
            "nfl_teams_verified": len(nfl_standings["rows"]),
            "nba_finals_dec16": len(nba_slate["verified_finals_2026_12_16"]),
            "nba_in_progress_excluded": len(nba_slate["in_progress_not_settled_2026_12_16"]),
            "ncaab_m_finals_dec16": len(ncaa_scores["ncaab_men_finals_2026_12_16"]),
            "ncaab_w_finals_dec16": len(ncaa_scores["ncaab_women_finals_2026_12_16"]),
            "ncaaf_upcoming": len([x for x in ncaa_scores["ncaaf_postseason_slate"] if x["status"].startswith("SCHEDULED")]),
            "injury_transitions_5pm_to_1015pm": len(nba_inj["diff_0500pm_to_1015pm"]["changes"]),
            "injury_transitions_10pm_to_1015pm": nba_inj["diff_1000pm_to_1015pm"]["changes_count"],
            "upcoming_nba_projections": len(projections),
            "bets_published": 0,
            "irregularities_flagged": len(irregularities),
        },
        "input_checksums": {
            "nba_standings_2026_12_17.json": sha_nba_st,
            "nba_team_stats_2026_12_17.json": sha_nba_ts,
            "nba_slate_and_finals_2026_12_17.json": sha_nba_sl,
            "nba_injury_diff_2026_12_16.json": sha_nba_in,
            "nfl_standings_2026_12_17.json": sha_nfl_st,
            "ncaa_slate_and_finals_2026_12_16.json": sha_ncaa,
            "kalshi_v2_verification_2026_12_17.json": sha_kalshi,
        },
        "pinned_hca": [nba_hca, nfl_hca],
        "projections": projections,
        "nba_team_inputs": team_inputs,
        "injury_banner": {
            "hub_url": nba_inj["hub_url"],
            "resolved_hub_url": nba_inj["resolved_hub_url"],
            "latest_revision_et": nba_inj["reports"][-1]["revision_et"],
            "previous_revision_et": nba_inj["reports"][-2]["revision_et"],
            "earlier_baseline_et": nba_inj["reports"][0]["revision_et"],
            "retrieved_at": nba_inj["retrieved_at"],
            "reports": nba_inj["reports"],
            "diff_10pm_to_1015pm_count": nba_inj["diff_1000pm_to_1015pm"]["changes_count"],
            "diff_5pm_to_1015pm_count": len(nba_inj["diff_0500pm_to_1015pm"]["changes"]),
        },
        "injury_changes_5pm_to_1015pm": nba_inj["diff_0500pm_to_1015pm"]["changes"],
        "injury_slate_dec17": nba_inj["slate_2026_12_17_injuries"],
        "verified_finals": {
            "nba_dec16": nba_slate["verified_finals_2026_12_16"],
            "nba_in_progress_excluded": nba_slate["in_progress_not_settled_2026_12_16"],
            "ncaab_men_dec16": ncaa_scores["ncaab_men_finals_2026_12_16"],
            "ncaab_women_dec16": ncaa_scores["ncaab_women_finals_2026_12_16"],
            "ncaaf_postseason_slate": ncaa_scores["ncaaf_postseason_slate"],
        },
        "verified_player_gamelogs_sample": nba_slate["verified_player_gamelogs_sample"],
        "kalshi_v2": {
            "doc_verifications": kalshi_v2["doc_verifications"],
            "live_demo_nba_markets": kalshi_v2["live_demo_nba_markets"],
        },
        "irregularities": irregularities,
    }
    return payload


def main() -> int:
    payload = build()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    s = payload["summary"]
    print(f"Wrote {OUT_PATH.relative_to(ROOT)}: {s['total_verified_rows']} verified rows, "
          f"{s['upcoming_nba_projections']} projections, {s['bets_published']} bets (gated), "
          f"{s['irregularities_flagged']} irregularities flagged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
