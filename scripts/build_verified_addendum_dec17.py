#!/usr/bin/env python3
"""Build docs/data/verified_addendum_2026_12_17.json from verified_inputs/dec17_slate_addendum_2026_12_17.json.
Validates every row carries an allowlisted HTTPS official source_url; computes pinned NBA HCA from the evening standings; never infers scores/lines for upcoming NCAA games."""
from __future__ import annotations
import hashlib, json, math
from pathlib import Path
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parent.parent
IN=ROOT/"verified_inputs/dec17_slate_addendum_2026_12_17.json"
OUT=ROOT/"docs/data/verified_addendum_2026_12_17.json"
ALLOWED=frozenset({"www.nba.com","official.nba.com","ak-static.cms.nba.com","www.nfl.com","www.ncaa.com","docs.kalshi.com","external-api.demo.kalshi.co","pro.kalshi.com"})
def ok(url,ctx):
    if not isinstance(url,str) or not url.startswith("https://"): raise ValueError(f"{ctx}: non-HTTPS {url!r}")
    if (urlsplit(url).hostname or "").lower() not in ALLOWED: raise ValueError(f"{ctx}: host not allowlisted {url}")
    return url
def main():
    raw=IN.read_bytes(); sha=hashlib.sha256(raw).hexdigest(); d=json.loads(raw.decode())
    for k,u in d["sources"].items(): ok(u,f"sources.{k}")
    rows=d["nba_standings_2026_12_17_evening"]["rows"]; ok(d["nba_standings_2026_12_17_evening"]["source_url"],"standings")
    for r in rows: ok(r["source_url"],f"standings.{r['abbr']}")
    for sec in ("nba_games_2026_12_17","ncaab_men_slate_2026_12_17","ncaab_women_slate_2026_12_17"):
        for r in d[sec]: ok(r["source_url"],f"{sec}")
    assert len(rows)==30 and len(d["ncaab_men_slate_2026_12_17"])==18 and len(d["ncaab_women_slate_2026_12_17"])==35
    hw=sum(r["home_w"] for r in rows); hl=sum(r["home_l"] for r in rows); rw=sum(r["road_w"] for r in rows); rl=sum(r["road_l"] for r in rows)
    nw=sum(r.get("neutral_w",0) for r in rows); nl=sum(r.get("neutral_l",0) for r in rows)
    p_home=hw/(hw+hl)
    logit=math.log((p_home+1e-6)/(1-p_home+1e-6))
    out={"schema":"verified_addendum/1","session_id":"arena-f9fdb0c7","captured_at":d["retrieved_at"],"data_class":"OBSERVED",
      "input_sha256":sha,"surface_policy":"PROJECTION only for NBA games (see verified_slate.json estimators); NCAA rows are scheduled pairings with null scores; BET surface remains fail-closed (0 bets). DraftKings prices UNVERIFIED.",
      "summary":{"nba_teams":len(rows),"nba_games_dec17":len(d["nba_games_2026_12_17"]),"ncaab_men_games_dec17":len(d["ncaab_men_slate_2026_12_17"]),"ncaab_women_games_dec17":len(d["ncaab_women_slate_2026_12_17"]),"bets_published":0},
      "nba_hca_pinned":{"home_wins":hw,"home_losses":hl,"road_wins":rw,"road_losses":rl,"neutral_wins":nw,"neutral_losses":nl,"home_win_rate":round(p_home,4),"logit_home":round(logit,4),"sync_home_w_minus_road_l":hw-rl,"note":"delta equals neutral-site wins (DEN 1-0 neutral per nba.com/standings); HCA pinned to measured rate, never fitted","source_url":d["sources"]["nba_standings"]},
      "nba_standings_rows":rows,"nba_games_2026_12_17":d["nba_games_2026_12_17"],
      "ncaab_men_slate_2026_12_17":d["ncaab_men_slate_2026_12_17"],"ncaab_women_slate_2026_12_17":d["ncaab_women_slate_2026_12_17"],
      "unverified":d["unverified"],
      "irregularities":[{"id":"IRR-NEUTRAL-DEN","severity":"low","issue":"DEN neutral 1-0 and IND neutral 0-1 in evening standings; home_w - road_l = +1 explained by neutral win, not a sync error.","source_url":"https://www.nba.com/standings"},{"id":"IRR-DK-ODDS-DEC17","severity":"high","issue":"DraftKings Dec 17 player-prop prices still UNVERIFIED (no sourced snapshot); Bet surface stays empty.","source_url":d["sources"]["nba_schedule"]}]}
    OUT.write_text(json.dumps(out,indent=1)+"\n"); print(f"wrote {OUT} sha_input={sha} home_win_rate={p_home:.4f}")
if __name__=="__main__": main()
