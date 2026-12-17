import json, subprocess, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
def test_addendum_builds_and_validates():
    subprocess.run([sys.executable,"scripts/build_verified_addendum_dec17.py"],cwd=ROOT,check=True,capture_output=True,text=True)
    d=json.loads((ROOT/"docs/data/verified_addendum_2026_12_17.json").read_text())
    assert d["summary"]=={"nba_teams":30,"nba_games_dec17":3,"ncaab_men_games_dec17":18,"ncaab_women_games_dec17":35,"bets_published":0}
    assert d["nba_hca_pinned"]["home_wins"]==203 and d["nba_hca_pinned"]["home_losses"]==191
    assert abs(d["nba_hca_pinned"]["home_win_rate"]-203/394)<1e-4
    for sec in ("ncaab_men_slate_2026_12_17","ncaab_women_slate_2026_12_17"):
        for r in d[sec]:
            assert r["score"] is None and r["source_url"].startswith("https://www.ncaa.com/game/")
    b2b={g["away"]:g["played_dec16_away"] for g in d["nba_games_2026_12_17"]}|{g["home"]:g["played_dec16_home"] for g in d["nba_games_2026_12_17"]}
    assert b2b=={"POR":False,"IND":True,"DAL":True,"PHI":False,"ATL":False,"DEN":False}
