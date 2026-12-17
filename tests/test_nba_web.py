"""Offline tests for the runner-reachable NBA collector (pipeline/collectors/nba_web.py).

Fixtures reproduce the payload shapes observed on www.nba.com in
data/verification/nba_web_shapes.json (run 50092549093): games cards under
__NEXT_DATA__.props.pageProps.gameCardFeed.modules[].cards[].cardData, and a
box-score page under __NEXT_DATA__.props.pageProps.game. No network is used.
"""

from __future__ import annotations

import json
import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from pipeline.collectors import nba_web  # noqa: E402


def _next_data_html(obj: dict) -> str:
    return (
        "<html><head></head><body>"
        f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(obj)}</script>'
        "</body></html>"
    )


def games_html(games: list[dict]) -> str:
    cards = [{"cardType": "game", "cardId": f"c{i}", "cardData": g} for i, g in enumerate(games)]
    return _next_data_html({
        "props": {"pageProps": {"gameCardFeed": {"modules": [{"cards": cards}]},
                                "selectedDate": "2026-12-16"}},
    })


def card(game_id="0022600368", away="WAS", home="BOS", a=114, h=119,
         ap=(32, 30, 28, 24), hp=(35, 33, 23, 28), state=3, text="Final") -> dict:
    return {
        "gameId": game_id,
        "gameState": state,
        "gameStatus": state,
        "gameStatusText": text,
        "gameTimeUtc": "2026-12-17T00:00:00Z",
        "gameTimeEastern": "2026-12-16T19:00:00Z",
        "seasonYear": "2026-27",
        "shareUrl": f"https://www.nba.com/game/{away.lower()}-vs-{home.lower()}-{game_id}",
        "awayTeam": {"teamTricode": away, "score": a,
                     "periods": [{"period": i + 1, "periodType": "REGULAR", "score": s}
                                 for i, s in enumerate(ap)]},
        "homeTeam": {"teamTricode": home, "score": h,
                     "periods": [{"period": i + 1, "periodType": "REGULAR", "score": s}
                                 for i, s in enumerate(hp)]},
    }


def box_html(game_id="0022600368", away="WAS", home="BOS", a=114, h=119,
             ap=(32, 30, 28, 24), hp=(35, 33, 23, 28), state=3, text="Final") -> str:
    def team(tri, score, periods, players):
        return {
            "teamTricode": tri, "teamId": 1, "teamCity": "X", "teamName": tri,
            "score": score,
            "periods": [{"period": i + 1, "periodType": "REGULAR", "score": s}
                        for i, s in enumerate(periods)],
            "players": players,
        }
    p_away = [{
        "personId": 203076, "name": "Anthony Davis", "position": "F-C", "comment": "",
        "statistics": {"minutes": "35:41", "points": 31, "reboundsTotal": 19, "assists": 3,
                       "steals": 1, "blocks": 2, "turnovers": 1, "fieldGoalsMade": 12,
                       "fieldGoalsAttempted": 20, "threePointersMade": 0,
                       "threePointersAttempted": 1, "freeThrowsMade": 7, "freeThrowsAttempted": 8},
    }, {
        "personId": 999, "name": "Bench Guy", "position": "G", "comment": "DNP - Coach's Decision",
        "statistics": {"minutes": "", "points": 0, "reboundsTotal": 0, "assists": 0},
    }]
    p_home = [{
        "personId": 1628369, "name": "Jayson Tatum", "position": "F-G", "comment": "",
        "statistics": {"minutes": "40:04", "points": 36, "reboundsTotal": 7, "assists": 6,
                       "steals": 2, "blocks": 0, "turnovers": 6, "fieldGoalsMade": 12,
                       "fieldGoalsAttempted": 27, "threePointersMade": 4,
                       "threePointersAttempted": 13, "freeThrowsMade": 8, "freeThrowsAttempted": 10},
    }]
    return _next_data_html({
        "props": {"pageProps": {"game": {
            "gameId": game_id, "gameState": state, "gameStatusText": text,
            "gameTimeUTC": "2026-12-17T00:00:00Z", "period": 4,
            "awayTeam": team(away, a, ap, p_away),
            "homeTeam": team(home, h, hp, p_home),
        }}},
    })


class FakeFetch:
    """URL-routed fake transport that records every call."""

    def __init__(self, routes: dict):
        self.routes = routes
        self.calls: list[str] = []

    def __call__(self, url, **kw):
        self.calls.append(url)
        if url in self.routes:
            body = self.routes[url]
            if isinstance(body, str):
                body = body.encode()
            return {"url": url, "ok": True, "status": 200, "body": body,
                    "sha256": "a" * 64, "bytes": len(body), "retrieved_at": "2026-12-17T16:00:00Z",
                    "elapsed_ms": 1, "error": ""}
        return {"url": url, "ok": False, "status": 404, "body": b"", "sha256": None,
                "bytes": 0, "retrieved_at": "2026-12-17T16:00:00Z", "elapsed_ms": 1,
                "error": "HTTP 404"}


# ------------------------------------------------------------------ pure parsers

def test_extract_game_cards_reads_observed_shape():
    html = games_html([card(), card(game_id="0022600369", away="LAC", home="CHA", a=86, h=109,
                                    ap=(27, 20, 16, 23), hp=(35, 13, 32, 29), state=2,
                                    text="Q4 0:25")])
    cards = nba_web.extract_game_cards(html)
    assert len(cards) == 2
    first = cards[0]
    assert first["game_id"] == "0022600368"
    assert first["away_team"] == "WAS" and first["home_team"] == "BOS"
    assert first["away_score"] == 114 and first["home_score"] == 119
    assert first["away_periods"] == [32, 30, 28, 24]
    assert first["status_text"] == "Final"
    assert first["share_url"].endswith("/game/was-vs-bos-0022600368")


def _norm(c: dict) -> dict:
    return nba_web.extract_game_cards(games_html([c]))[0]


def test_verify_card_final_requires_final_and_period_sum():
    ok, reason = nba_web.verify_card_final(_norm(card()))
    assert ok, reason
    # period scores that do not sum to the final are rejected, never repaired
    bad = card()
    bad["awayTeam"]["periods"][0]["score"] = 40
    ok, reason = nba_web.verify_card_final(_norm(bad))
    assert not ok and "sum" in reason
    # an in-progress game is not a final
    ok, reason = nba_web.verify_card_final(_norm(card(state=2, text="Q4 0:25")))
    assert not ok
    # missing periods rejected
    bad2 = card()
    bad2["awayTeam"]["periods"] = []
    ok, reason = nba_web.verify_card_final(_norm(bad2))
    assert not ok


def test_parse_boxscore_players_and_minutes():
    box = nba_web.parse_boxscore(box_html())
    assert box["game_id"] == "0022600368"
    assert box["teams"]["awayTeam"]["tricode"] == "WAS"
    assert box["teams"]["homeTeam"]["score"] == 119
    by_name = {p["name"]: p for p in box["players"]}
    assert by_name["Anthony Davis"]["points"] == 31
    assert by_name["Anthony Davis"]["rebounds"] == 19
    assert abs(by_name["Anthony Davis"]["minutes"] - (35 + 41 / 60)) < 0.01
    assert by_name["Anthony Davis"]["opponent"] == "BOS"
    assert by_name["Jayson Tatum"]["opponent"] == "WAS"
    assert by_name["Bench Guy"]["minutes"] is None
    assert by_name["Bench Guy"]["comment"].startswith("DNP")


def test_verify_two_source_rejects_disagreement():
    c = nba_web.extract_game_cards(games_html([card()]))[0]
    box = nba_web.parse_boxscore(box_html())
    ok, reason = nba_web.verify_two_source(c, box)
    assert ok, reason
    # score disagreement between the two pages must fail closed
    box_bad = nba_web.parse_boxscore(box_html(h=120))
    ok, reason = nba_web.verify_two_source(c, box_bad)
    assert not ok and "score mismatch" in reason
    # team mismatch
    box_bad2 = nba_web.parse_boxscore(box_html(away="NYK"))
    ok, reason = nba_web.verify_two_source(c, box_bad2)
    assert not ok
    # period disagreement (same total, different quarters)
    box_bad3 = nba_web.parse_boxscore(box_html(ap=(30, 32, 28, 24)))
    ok, reason = nba_web.verify_two_source(c, box_bad3)
    assert not ok and "period" in reason


def test_normalize_minutes_formats():
    assert nba_web.normalize_minutes("29:28") == pytest.approx(29 + 28 / 60, abs=1e-3)
    assert nba_web.normalize_minutes("PT34M07.00S") == pytest.approx(34 + 7 / 60, abs=1e-3)
    assert nba_web.normalize_minutes("") is None
    assert nba_web.normalize_minutes(None) is None
    assert nba_web.normalize_minutes("0:00") == 0.0


# ------------------------------------------------------------------ injury parsing

INJ_TEXT = """Injury Report: 12/17/26 10:30 AM
12/17/2026 07:00 (ET) DAL@PHI Philadelphia 76ers Brown, Jaylen Questionable Injury/Illness - Left Hamstring Injury Management
12/17/2026 07:00 (ET) DAL@PHI Dallas Mavericks NOT YET SUBMITTED
12/17/2026 07:00 (ET) POR@IND Portland Trail Blazers Holiday, Jrue Doubtful Injury/Illness - Left Shoulder Strain
12/17/2026 07:00 (ET) POR@IND Portland Trail Blazers Krejci, Vit Out Injury/Illness - Left Ankle Fracture
"""


def test_parse_injury_text_extracts_status_and_player():
    rows = nba_web.parse_injury_text(INJ_TEXT)
    assert len(rows) == 4
    r = {row["player"]: row for row in rows if row["player"]}
    assert r["Brown, Jaylen"]["status"] == "Questionable"
    assert r["Brown, Jaylen"]["team"] == "Philadelphia 76ers"
    assert r["Holiday, Jrue"]["status"] == "Doubtful"
    assert r["Krejci, Vit"]["status"] == "Out"
    assert r["Krejci, Vit"]["reason"].endswith("Left Ankle Fracture")
    # a NOT YET SUBMITTED row carries no player — it is kept, not guessed
    blank = [row for row in rows if not row["player"]]
    assert len(blank) == 1 and blank[0]["status"] == "NOT YET SUBMITTED"


def test_diff_injury_rows_detects_status_change_added_and_removed():
    prev = nba_web.parse_injury_text(INJ_TEXT)
    nxt_text = INJ_TEXT.replace("Holiday, Jrue Doubtful", "Holiday, Jrue Out")
    nxt_text = nxt_text.replace(
        "12/17/2026 07:00 (ET) POR@IND Portland Trail Blazers Krejci, Vit Out Injury/Illness - Left Ankle Fracture\n", "")
    nxt_text += "12/17/2026 07:00 (ET) POR@IND Portland Trail Blazers Yang, Hansen Out Injury/Illness - Left Ankle Sprain\n"
    nxt = nba_web.parse_injury_text(nxt_text)
    changes = nba_web.diff_injury_rows(prev, nxt)
    by = {(c["player"], c["change"]): c for c in changes}
    assert by[("Holiday, Jrue", "status_change")]["prev_status"] == "Doubtful"
    assert by[("Holiday, Jrue", "status_change")]["new_status"] == "Out"
    assert by[("Krejci, Vit", "removed")]["prev_status"] == "Out"
    assert by[("Yang, Hansen", "added")]["new_status"] == "Out"


def test_extract_injury_pdf_links_parses_revision_from_official_filename():
    html = (
        '<a href="https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-12-17_10_30AM.pdf">x</a>'
        '<a href="https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-12-17_12_15AM.pdf">y</a>'
        '<a href="https://example.com/not-official.pdf">z</a>'
    )
    links = nba_web.extract_injury_pdf_links(html)
    assert [l["filename"] for l in links] == [
        "Injury-Report_2026-12-17_10_30AM.pdf", "Injury-Report_2026-12-17_12_15AM.pdf"]
    assert links[0]["revision_label"] == "2026-12-17 10:30 AM ET"
    assert links[0]["game_date"] == "2026-12-17"
    assert all(l["url"].startswith("https://ak-static.cms.nba.com/") for l in links)


# ------------------------------------------------------------------ end-to-end (isolated paths)

def test_collect_results_and_injuries_write_only_verified_rows(tmp_path, monkeypatch):
    """End-to-end with isolated output paths: one verified final, one in-progress game,
    one box score that disagrees with the games page (must be flagged, not stored)."""
    monkeypatch.setattr(nba_web, "RESULTS_PATH", str(tmp_path / "results.json"))
    monkeypatch.setattr(nba_web, "FLAGS_PATH", str(tmp_path / "flags.jsonl"))
    monkeypatch.setattr(nba_web, "LOGS_DIR", str(tmp_path / "logs"))
    monkeypatch.setattr(nba_web, "INJ_MANIFEST", str(tmp_path / "inj" / "reports.jsonl"))
    monkeypatch.setattr(nba_web, "INJ_LATEST", str(tmp_path / "inj" / "latest.json"))
    monkeypatch.setattr(nba_web, "INJ_PDF_TEXT_DIR", str(tmp_path / "inj" / "pdfs"))
    monkeypatch.setattr(nba_web, "STATUS_PATH", str(tmp_path / "collect_status.json"))

    good = card()
    in_progress = card(game_id="0022600369", away="LAC", home="CHA", a=86, h=109,
                       ap=(27, 20, 16, 23), hp=(35, 13, 32, 29), state=2, text="Q4 0:25")
    mismatch = card(game_id="0022600370", away="PHX", home="DET", a=120, h=108,
                    ap=(30, 30, 30, 30), hp=(27, 27, 27, 27))
    pdf_url = "https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-12-17_10_30AM.pdf"
    routes = {
        nba_web.GAMES_URL: games_html([good, in_progress, mismatch]),
        "https://www.nba.com/game/was-vs-bos-0022600368/box-score": box_html(),
        "https://www.nba.com/game/phx-vs-det-0022600370/box-score": box_html(
            game_id="0022600370", away="PHX", home="DET", a=120, h=110,
            ap=(30, 30, 30, 30), hp=(27, 27, 27, 29)),
        nba_web.INJURY_HUB_URL: f'<a href="{pdf_url}">r</a>',
        pdf_url: "fake-pdf-bytes",
    }
    ff = FakeFetch(routes)
    res = nba_web.collect_results(fetch_fn=ff, dates=[])

    doc = json.load(open(tmp_path / "results.json"))
    assert [r["game_id"] for r in doc["rows"]] == ["0022600368"]
    row = doc["rows"][0]
    assert row["away_final"] == 114 and row["home_final"] == 119
    assert (row["q1"], row["q2"], row["q3"], row["q4"], row["ot"]) == (32, 30, 28, 24, 0)
    assert row["verified_source"].endswith("/box-score")
    assert row["games_page_sha256"] and row["boxscore_sha256"]
    assert res["new_verified_this_run"] == 1
    assert res["upcoming"] == 1
    # the mismatching box score was flagged, not stored or repaired
    assert res["flags_this_run"] >= 1
    flags = [json.loads(l) for l in open(tmp_path / "flags.jsonl")]
    assert any(f.get("game_id") == "0022600370" and "score mismatch" in f.get("reason", "")
               for f in flags)
    # player logs written for the verified game only
    log_files = os.listdir(tmp_path / "logs")
    assert log_files == ["2026-12-16.jsonl"]
    logs = [json.loads(l) for l in open(tmp_path / "logs" / log_files[0])]
    names = {l["player"] for l in logs}
    assert {"Anthony Davis", "Jayson Tatum"} <= names
    davis = next(l for l in logs if l["player"] == "Anthony Davis")
    assert davis["points"] == 31 and davis["rebounds"] == 19 and davis["opponent"] == "BOS"
    assert davis["source_url"].endswith("/box-score")

    inj = nba_web.collect_injuries(fetch_fn=ff, text_fn=lambda b: INJ_TEXT)
    assert inj["hub_ok"] is True and inj["stored_this_run"] == 1
    assert inj["rows_latest"] == 4
    latest = json.load(open(tmp_path / "inj" / "latest.json"))
    assert latest["revision_label"] == "2026-12-17 10:30 AM ET"
    assert latest["pdf_url"] == pdf_url
    manifest = [json.loads(l) for l in open(tmp_path / "inj" / "reports.jsonl")]
    assert len(manifest) == 1 and manifest[0]["rows_parsed"] == 4 and manifest[0]["sha256"]
    # second pass with the same revision stores nothing new (idempotent)
    inj2 = nba_web.collect_injuries(fetch_fn=ff, text_fn=lambda b: INJ_TEXT)
    assert inj2["stored_this_run"] == 0


def test_collect_results_survives_games_page_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(nba_web, "RESULTS_PATH", str(tmp_path / "results.json"))
    monkeypatch.setattr(nba_web, "FLAGS_PATH", str(tmp_path / "flags.jsonl"))
    ff = FakeFetch({})  # everything 404
    res = nba_web.collect_results(fetch_fn=ff, dates=[])
    assert res["rows_total"] == 0 and res["new_verified_this_run"] == 0
    assert res["flags_this_run"] == 1
    doc = json.load(open(tmp_path / "results.json"))
    assert doc["rows"] == []


# --- token-stream parsing (pypdf emits one token per line, words split mid-token, columns interleaved)

TOKEN_STREAM = (
    "Injury Report: 12/17/26 12:45 AM Page 1 of 3 Game Date Game Time Matchup Team Player Name "
    "Current Status Reason 12/17/2026 07:00 (ET) DAL@PHI Dallas Mavericks NOT YET SUBMITTED "
    "Philadelphia 76ers Brown, Jaylen Questionable Injury/Illness - Left Hamstring Injury Management "
    "Hukporti, Ariel Out Injury/Illness - Right Achilles Tendon Rupture / Tear "
    "Philon Jr., Labaron Questionable Injury/Illness - Illness "
    "09:00 (ET) ATL@DEN Atlanta Hawks Castro, Rafael Doubtful G League - Two- Way "
    "Gueye, Mouhamed Out Injury/Illness - Left Foot Fracture Johnson, Jalen Out Injury/Illness - Left Ankle Sprain "
    "Injury Report: 12/17/26 12:45 AM Page 2 of 3 McCollum, CJ Out Injury/Illness - Left Calf Strain "
    "Denver Nuggets Holmes II, DaRon Out G League - On Assignment "
    "12/18/2026 07:00 (ET) GSW@TOR Golden State Warriors NOT YET SUBMITTED Toronto Raptors NOT YET SUBMITTED"
)


def test_parse_injury_text_token_stream_multi_player_team_and_page_break():
    rows = nba_web.parse_injury_text(TOKEN_STREAM)
    players = [r for r in rows if r["player"]]
    # every player keeps its own status/reason; the team/date/time/matchup carry forward
    by = {r["player"]: r for r in players}
    assert by["Brown, Jaylen"]["status"] == "Questionable"
    assert by["Brown, Jaylen"]["team"] == "Philadelphia 76ers"
    assert by["Brown, Jaylen"]["reason"] == "Injury/Illness - Left Hamstring Injury Management"
    assert by["Hukporti, Ariel"]["reason"] == "Injury/Illness - Right Achilles Tendon Rupture / Tear"
    assert by["Philon Jr., Labaron"]["status"] == "Questionable"
    assert by["Gueye, Mouhamed"]["team"] == "Atlanta Hawks"
    assert by["Gueye, Mouhamed"]["game_date"] == "12/17/2026"
    # McCollum follows a page break inside the same team block: context carries forward
    assert by["McCollum, CJ"]["team"] == "Atlanta Hawks"
    assert by["McCollum, CJ"]["reason"] == "Injury/Illness - Left Calf Strain"
    assert by["Holmes II, DaRon"]["team"] == "Denver Nuggets"
    assert by["Holmes II, DaRon"]["matchup"] == "ATL@DEN"
    # the G League hyphen split ("Two- Way") is preserved as a reason, not read as a word break
    assert by["Castro, Rafael"]["reason"] == "G League - Two- Way"
    # placeholder rows keep no player, and the next game block advances the context
    blanks = [r for r in rows if r["status"] == "NOT YET SUBMITTED"]
    assert len(blanks) == 3 and all(r["player"] is None for r in blanks)
    gsw = [r for r in rows if r["team"] == "Golden State Warriors"][0]
    assert gsw["game_date"] == "12/18/2026" and gsw["matchup"] == "GSW@TOR"
    # nothing is left unplaced
    assert not [r for r in rows if r.get("unparsed_leftover")]


def test_parse_injury_text_real_stored_revision_matches_layout_counts():
    import os
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "data", "injuries", "nba", "pdfs", "Injury-Report_2026-12-17_12_45AM.txt")
    if not os.path.exists(path):
        pytest.skip("stored revision text not in checkout")
    rows = nba_web.parse_injury_text(open(path, encoding="utf-8").read())
    from collections import Counter
    c = Counter(r["status"] for r in rows)
    # counts cross-checked against pypdf layout-mode extraction of the same PDF
    assert c["NOT YET SUBMITTED"] == 26
    assert c["Questionable"] == 3 and c["Doubtful"] == 2 and c["Out"] == 14
    assert sum(1 for r in rows if r["player"]) == 19
    assert len({r["team"] for r in rows}) == 30
    assert not [r for r in rows if r.get("unparsed_leftover")]
