"""Offline tests for the DraftKings sportscontent collector (arena-1242aca9, 1242-2).

Everything here runs against fixtures shaped exactly like the documents observed
from the official endpoint on 2026-12-18 (see pipeline/collectors/dk_sportscontent.py
docstring). No network, no credentials.
"""
from __future__ import annotations

import json
import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from pipeline.collectors import dk_sportscontent as dk  # noqa: E402


def fixture_doc(league_id: str = "42648", league_name: str = "NBA") -> dict:
    """Minimal document with the observed array layout: leagues/events/markets/selections."""
    return {
        "sports": [{"id": "2", "name": "Basketball"}],
        "leagues": [{"id": league_id, "name": league_name, "sportId": "2"}],
        "events": [
            {
                "id": "35206236",
                "name": "OKC Thunder @ CHA Hornets",
                "startEventDate": "2026-12-19T00:10:00.0000000Z",
                "status": "NOT_STARTED",
                "participants": [
                    {"id": "32904", "name": "CHA Hornets", "venueRole": "Home"},
                    {"id": "32942", "name": "OKC Thunder", "venueRole": "Away"},
                ],
            },
            {
                "id": "35206237",
                "name": "GS Warriors @ TOR Raptors",
                "startEventDate": "2026-12-19T00:10:00.0000000Z",
                "status": "NOT_STARTED",
                "participants": [
                    {"id": "32957", "name": "TOR Raptors", "venueRole": "Home"},
                    {"id": "32917", "name": "GS Warriors", "venueRole": "Away"},
                ],
            },
        ],
        "markets": [
            {"id": "1_87712523", "eventId": "35206236", "name": "Moneyline",
             "subcategoryId": 4511, "main": True},
            {"id": "2_87712523", "eventId": "35206236", "name": "Spread",
             "subcategoryId": 4511, "main": True},
            {"id": "1_87712524", "eventId": "35206237", "name": "Moneyline",
             "subcategoryId": 4511, "main": True},
            {"id": "9_87712524", "eventId": "35206237", "name": "First Team To Score",
             "subcategoryId": 4599, "main": False},
        ],
        "selections": [
            {"id": "0ML87712523_3", "marketId": "1_87712523", "label": "OKC Thunder",
             "displayOdds": {"american": "\u2212166", "decimal": "1.60"},
             "trueOdds": 1.60240964, "outcomeType": "Away", "main": True},
            {"id": "0ML87712523_1", "marketId": "1_87712523", "label": "CHA Hornets",
             "displayOdds": {"american": "+139", "decimal": "2.39"},
             "trueOdds": 2.39, "outcomeType": "Home", "main": True},
            {"id": "0HC87712523N350_3", "marketId": "2_87712523", "label": "OKC Thunder",
             "displayOdds": {"american": "\u2212113", "decimal": "1.88"},
             "trueOdds": 1.88495576, "points": -3.5, "outcomeType": "Away", "main": True},
            {"id": "0HC87712523P350_1", "marketId": "2_87712523", "label": "CHA Hornets",
             "displayOdds": {"american": "\u2212107", "decimal": "1.93"},
             "trueOdds": 1.93457944, "points": 3.5, "outcomeType": "Home", "main": True},
            {"id": "0ML87712524_3", "marketId": "1_87712524", "label": "GS Warriors",
             "displayOdds": {"american": "\u2212147", "decimal": "1.68"},
             "trueOdds": 1.68027211, "outcomeType": "Away", "main": True},
            {"id": "0ML87712524_1", "marketId": "1_87712524", "label": "TOR Raptors",
             "displayOdds": {"american": "+124", "decimal": "2.24"},
             "trueOdds": 2.24, "outcomeType": "Home", "main": True},
            # orphan market id: no market with this id exists
            {"id": "0XX_orphan", "marketId": "1_99999999", "label": "Ghost",
             "displayOdds": {"american": "+100", "decimal": "2.00"}, "trueOdds": 2.0},
            # no posted price: must be dropped, never zero-filled
            {"id": "0NOPRICE", "marketId": "1_87712524", "label": "No price",
             "displayOdds": {}},
            # exact duplicate (market, selection) pair
            {"id": "0ML87712524_3", "marketId": "1_87712524", "label": "GS Warriors",
             "displayOdds": {"american": "\u2212147", "decimal": "1.68"},
             "trueOdds": 1.68027211, "outcomeType": "Away", "main": True},
        ],
    }


def parse(doc=None, *, league_key="nba", **kw):
    league = dk.LEAGUES[league_key]
    doc = fixture_doc(league.league_id, league.expected_name) if doc is None else doc
    return dk.parse_league_document(
        doc,
        league=league,
        source=kw.get("source", dk.source_url(league.league_id)),
        retrieved_at=kw.get("retrieved_at", "2026-12-18T22:00:00Z"),
        doc_sha256=kw.get("doc_sha256", "a" * 64),
    )


# --------------------------------------------------------------------------------------
# league registry: every id verified against the official endpoint
# --------------------------------------------------------------------------------------

def test_registry_covers_the_five_requested_leagues():
    assert set(dk.LEAGUES) == {"nba", "nfl", "ncaaf", "ncaab_m", "ncaab_w"}
    assert dk.LEAGUES["nba"].expected_name == "NBA"
    assert dk.LEAGUES["nfl"].expected_name == "NFL"
    assert dk.LEAGUES["ncaaf"].expected_name == "College Football"
    assert dk.LEAGUES["ncaab_m"].expected_name == "College Basketball (M)"
    assert dk.LEAGUES["ncaab_w"].expected_name == "College Basketball (W)"


def test_source_url_is_https_on_the_observed_host():
    for lg in dk.LEAGUES.values():
        url = dk.source_url(lg.league_id)
        assert url.startswith("https://sportsbook-nash.draftkings.com/api/sportscontent/dkusva/v1/leagues/")


# --------------------------------------------------------------------------------------
# parsing
# --------------------------------------------------------------------------------------

def test_rows_join_selection_market_event_and_carry_provenance():
    cap = parse()
    rows = cap["rows"]
    # 6 priced rows join; the orphan market, the price-less selection and the
    # duplicate pair are dropped (see fixture).
    assert len(rows) == 6
    okc = next(r for r in rows if r["selection_id"] == "0ML87712523_3")
    assert okc["event"] == "OKC Thunder @ CHA Hornets"
    assert okc["event_id"] == "35206236"
    assert okc["market"] == "Moneyline"
    assert okc["american"] == -166            # signed int derived from the verbatim string
    assert okc["american_raw"] == "\u2212166"  # verbatim kept next to it
    assert okc["true_odds"] == pytest.approx(1.60240964)
    assert okc["decimal_display"] == "1.60"
    assert okc["home"] == "CHA Hornets" and okc["away"] == "OKC Thunder"
    assert okc["start"] == "2026-12-19T00:10:00Z"
    assert okc["source_url"].endswith("/leagues/42648")
    assert okc["retrieved_at"] == "2026-12-18T22:00:00Z"
    assert okc["doc_sha256"] == "a" * 64


def test_spread_row_keeps_the_line_and_outcome():
    cap = parse()
    spread = next(r for r in cap["rows"] if r["selection_id"] == "0HC87712523N350_3")
    assert spread["points"] == -3.5
    assert spread["outcome"] == "Away"
    assert spread["market"] == "Spread"


def test_drops_are_counted_not_invented():
    cap = parse()
    dropped = cap["counts"]["dropped"]
    assert dropped["orphan_market"] == 1
    assert dropped["missing_price"] == 1
    assert dropped["duplicate_pair"] == 1
    assert cap["counts"]["selections"] == 9
    assert cap["counts"]["rows"] == 6


def test_wrong_league_name_fails_closed():
    doc = fixture_doc("42648", "Something Else")
    with pytest.raises(dk.DkCaptureError, match="named"):
        parse(doc)


def test_missing_league_entry_fails_closed():
    doc = fixture_doc()
    doc["leagues"] = [{"id": "999999", "name": "NBA"}]
    with pytest.raises(dk.DkCaptureError, match="does not name league"):
        parse(doc)


def test_non_object_document_fails_closed():
    with pytest.raises(dk.DkCaptureError, match="not a JSON object"):
        parse([1, 2, 3])


# --------------------------------------------------------------------------------------
# capture / probe with an injected fetcher (never a real socket in tests)
# --------------------------------------------------------------------------------------

def _fetcher(payload: dict, *, status=200, ok=True, error=None):
    body = json.dumps(payload).encode()
    def _f(url):
        return dk.FetchResult(url, ok, status, body if ok else None, error,
                              retrieved_at="2026-12-18T22:00:00Z")
    return _f


def test_capture_leagues_happy_path_records_counts_and_sha():
    cap = dk.capture_leagues(["nba"], fetcher=_fetcher(fixture_doc()), now="2026-12-18T22:00:00Z")
    assert cap["data_class"] == "OBSERVED"
    assert cap["captured_at"] == "2026-12-18T22:00:00Z"
    assert cap["leagues"]["nba"]["league_name"] == "NBA"
    assert cap["leagues"]["nba"]["counts"]["rows"] == 6
    assert len(cap["leagues"]["nba"]["doc_sha256"]) == 64


def test_capture_fails_closed_when_fetch_fails():
    def _fail(url):
        return dk.FetchResult(url, False, 403, None, "HTTP 403: Access Denied")
    with pytest.raises(dk.DkCaptureError, match="fetch failed"):
        dk.capture_leagues(["nba"], fetcher=_fail)


def test_capture_fails_closed_on_unknown_league_key():
    with pytest.raises(dk.DkCaptureError, match="unknown league key"):
        dk.capture_leagues(["nba", "wnba"], fetcher=_fetcher(fixture_doc()))


def test_probe_records_status_bytes_and_sha_without_parsing():
    payload = fixture_doc()
    res = dk.probe(["nba"], fetcher=_fetcher(payload))
    assert res["kind"] == "reachability_probe"
    assert res["all_ok"] is True
    r = res["results"][0]
    assert r["http_status"] == 200
    assert r["bytes"] == len(json.dumps(payload).encode())
    assert len(r["sha256"]) == 64
    assert "rows" not in r  # probe never turns a reachability check into prices


def test_probe_failure_is_recorded_as_evidence_not_raised():
    def _fail(url):
        return dk.FetchResult(url, False, 403, None, "HTTP 403: Access Denied")
    res = dk.probe(["nba"], fetcher=_fail)
    assert res["all_ok"] is False
    assert res["results"][0]["http_status"] == 403
    assert "403" in res["results"][0]["error"]


# --------------------------------------------------------------------------------------
# history: change-only, append-only price/time series
# --------------------------------------------------------------------------------------

def _capture_with(rows):
    return {
        "schema": dk.SCHEMA, "data_class": "OBSERVED", "site": dk.SITE, "host": dk.HOST,
        "captured_at": "2026-12-18T22:00:00Z",
        "leagues": {"nba": {"rows": rows}},
    }


def _row(sel_id="0ML87712523_3", true_odds=1.60240964, american=-166, points=None):
    return {
        "league": "nba", "league_id": "42648", "league_name": "NBA",
        "event_id": "35206236", "event": "OKC Thunder @ CHA Hornets",
        "start": "2026-12-19T00:10:00Z", "status": "NOT_STARTED",
        "market_id": "1_87712523", "market": "Moneyline",
        "selection_id": sel_id, "selection": "OKC Thunder",
        "outcome": "Away", "points": points,
        "american_raw": "−166", "american": american,
        "decimal_display": "1.60", "true_odds": true_odds,
        "main_market": True, "main_selection": True,
        "source_url": dk.source_url("42648"), "retrieved_at": "2026-12-18T22:00:00Z",
        "doc_sha256": "a" * 64,
    }


def test_history_writes_initial_then_only_changes(tmp_path):
    hdir = str(tmp_path)
    cap1 = _capture_with([_row()])
    s1 = dk.append_history(cap1, hdir)
    assert s1["nba"]["new"] == 1 and s1["nba"]["appended"] == 0
    # same price again: nothing is appended
    cap2 = _capture_with([_row()])
    cap2["captured_at"] = "2026-12-18T23:00:00Z"
    s2 = dk.append_history(cap2, hdir)
    assert s2["nba"]["appended"] == 0 and s2["nba"]["unchanged"] == 1
    # price moves: one change line with the previous price and the delta
    cap3 = _capture_with([_row(true_odds=1.75, american=-140)])
    cap3["captured_at"] = "2026-12-19T00:00:00Z"
    s3 = dk.append_history(cap3, hdir)
    assert s3["nba"]["appended"] == 1
    lines = [json.loads(l) for l in open(os.path.join(hdir, "nba.jsonl"), encoding="utf-8")]
    assert len(lines) == 2
    change = lines[-1]
    assert change["change"] == "price"
    assert change["prev_true_odds"] == pytest.approx(1.60240964)
    assert change["delta_true_odds"] == pytest.approx(1.75 - 1.60240964)
    assert change["captured_at"] == "2026-12-19T00:00:00Z"
    assert change["source_url"].startswith("https://")


def test_history_skips_non_main_markets(tmp_path):
    row = _row()
    row["main_market"] = False
    stats = dk.append_history(_capture_with([row]), str(tmp_path))
    assert stats["nba"] == {"appended": 0, "new": 0, "unchanged": 0,
                            "file": os.path.join("nba.jsonl")}


def test_read_history_state_tolerates_blank_and_bad_lines(tmp_path):
    path = tmp_path / "nba.jsonl"
    path.write_text("\nnot-json\n" + json.dumps({
        "event_id": "e", "market_id": "m", "selection_id": "s", "true_odds": 1.5}) + "\n",
        encoding="utf-8")
    state = dk.read_history_state(str(path))
    assert state[("e", "m", "s")]["true_odds"] == 1.5


# --------------------------------------------------------------------------------------
# daily snapshot + CLI plumbing
# --------------------------------------------------------------------------------------

def test_write_daily_keeps_metadata_and_latest_rows(tmp_path):
    cap = _capture_with([_row()])
    cap["leagues"]["nba"]["source_url"] = dk.source_url("42648")
    cap["leagues"]["nba"]["retrieved_at"] = "2026-12-18T22:00:00Z"
    cap["leagues"]["nba"]["doc_sha256"] = "a" * 64
    cap["leagues"]["nba"]["http_status"] = 200
    cap["leagues"]["nba"]["counts"] = {"rows": 1}
    path = dk.write_daily(cap, str(tmp_path))
    doc = json.load(open(path, encoding="utf-8"))
    assert doc["date"] == "2026-12-18"
    assert len(doc["captures"]) == 1
    assert doc["captures"][0]["leagues"]["nba"]["doc_sha256"] == "a" * 64
    assert len(doc["latest"]["rows"]) == 1
    # appending a second capture of the same day keeps both, latest replaced
    cap["captured_at"] = "2026-12-18T23:00:00Z"
    dk.write_daily(cap, str(tmp_path))
    doc2 = json.load(open(path, encoding="utf-8"))
    assert len(doc2["captures"]) == 2
    assert doc2["latest"]["captured_at"] == "2026-12-18T23:00:00Z"


def test_write_verification_round_trips(tmp_path):
    path = str(tmp_path / "v.json")
    dk.write_verification({"kind": "probe", "all_ok": False}, path)
    assert json.load(open(path, encoding="utf-8"))["all_ok"] is False


def test_cli_probe_writes_evidence_and_exits_zero(tmp_path, monkeypatch):
    monkeypatch.setattr(dk, "fetch_url", lambda url, **kw: dk.FetchResult(
        url, True, 200, json.dumps(fixture_doc()).encode(), None,
        retrieved_at="2026-12-18T22:00:00Z"))
    ver = str(tmp_path / "probe.json")
    rc = dk.main(["--mode", "probe", "--leagues", "nba", "--verification", ver])
    assert rc == 0
    payload = json.load(open(ver, encoding="utf-8"))
    assert payload["all_ok"] is True
    assert payload["results"][0]["http_status"] == 200


def test_cli_capture_writes_daily_history_and_record(tmp_path, monkeypatch):
    # The CLI defaults to `--channel auto`, which walks CHANNEL_PRIORITY and can
    # hit the real network on a machine with egress (this test once captured live
    # NBA rows on a runner). Patch the auto fetcher itself so the walk never runs.
    def _auto(url):
        return dk.FetchResult(url, True, 200, json.dumps(fixture_doc()).encode(), None,
                              retrieved_at="2026-12-18T22:00:00Z",
                              channel="python-urllib-chrome131")
    monkeypatch.setattr(dk, "auto_fetcher", _auto)
    out = str(tmp_path / "dk")
    hist = str(tmp_path / "history")
    ver = str(tmp_path / "record.json")
    rc = dk.main(["--mode", "capture", "--leagues", "nba", "--out", out,
                  "--history-dir", hist, "--verification", ver])
    assert rc == 0
    assert os.path.exists(os.path.join(out, "dk_2026-12-18.json")) or \
        any(f.startswith("dk_") for f in os.listdir(out))
    assert os.path.exists(os.path.join(hist, "nba.jsonl"))
    rec = json.load(open(ver, encoding="utf-8"))
    assert rec["kind"] == "capture_record"
    assert rec["leagues"]["nba"]["counts"]["rows"] == 6
    assert rec["channels_used"] == ["python-urllib-chrome131"]


def test_cli_capture_failure_records_evidence_and_exits_one(tmp_path, monkeypatch):
    def _auto(url):
        return dk.FetchResult(url, False, 403, None, "HTTP 403: Access Denied")
    monkeypatch.setattr(dk, "auto_fetcher", _auto)
    ver = str(tmp_path / "fail.json")
    rc = dk.main(["--mode", "capture", "--leagues", "nba", "--verification", ver,
                  "--out", str(tmp_path / "dk"),
                  "--history-dir", str(tmp_path / "history")])
    assert rc == 1
    payload = json.load(open(ver, encoding="utf-8"))
    assert payload["kind"] == "capture_failure"
    assert "403" in payload["error"]
    # fail-closed: no daily/history files were written for the failed league
    assert not os.path.exists(os.path.join(str(tmp_path / "dk"), "dk_2026-12-18.json"))


# --------------------------------------------------------------------------------------
# channel probe: which HTTP client survives the edge (injected, no sockets)
# --------------------------------------------------------------------------------------

def test_channel_probe_records_every_attempt_and_names_working_ones(monkeypatch):
    calls = []

    def ok(url, ua):
        calls.append(("ok", ua))
        return dk.FetchResult(url, True, 200, b'{"ok":1}', None, retrieved_at="2026-12-18T23:00:00Z")

    def blocked(url, ua):
        calls.append(("blocked", ua))
        return dk.FetchResult(url, False, 403, None, "HTTP 403: Access Denied")

    monkeypatch.setattr(dk, "CHANNELS", {"good": ok, "bad": blocked})
    monkeypatch.setattr(dk, "CHANNEL_UA", {"good": "ua-good", "bad": "ua-bad"})
    res = dk.probe_channels("nba", channels=["good", "bad"])
    assert res["kind"] == "channel_probe"
    assert res["working_channels"] == ["good"]
    assert res["all_blocked"] is False
    by_name = {a["channel"]: a for a in res["attempts"]}
    assert by_name["good"]["bytes"] == len(b'{"ok":1}')
    assert len(by_name["good"]["sha256"]) == 64
    assert by_name["bad"]["http_status"] == 403


def test_channel_probe_all_blocked_is_reported_not_raised(monkeypatch):
    monkeypatch.setattr(dk, "CHANNELS", {
        "a": lambda url, ua: dk.FetchResult(url, False, 403, None, "HTTP 403: Access Denied"),
    })
    monkeypatch.setattr(dk, "CHANNEL_UA", {"a": "ua"})
    res = dk.probe_channels("nba", channels=["a"])
    assert res["all_blocked"] is True
    assert res["working_channels"] == []


def test_channel_probe_unknown_channel_recorded_as_error(monkeypatch):
    monkeypatch.setattr(dk, "CHANNELS", {})
    res = dk.probe_channels("nba", channels=["nope"])
    assert res["attempts"][0]["error"] == "unknown channel"
    assert res["all_blocked"] is True


def test_cli_channels_mode_writes_evidence_and_exits_zero(tmp_path, monkeypatch):
    monkeypatch.setattr(dk, "CHANNELS", {
        "x": lambda url, ua: dk.FetchResult(url, True, 200, b"{}", None,
                                            retrieved_at="2026-12-18T23:00:00Z"),
    })
    monkeypatch.setattr(dk, "CHANNEL_UA", {"x": "ua"})
    ver = str(tmp_path / "channels.json")
    rc = dk.main(["--mode", "channels", "--leagues", "nba", "--verification", ver])
    assert rc == 0
    payload = json.load(open(ver, encoding="utf-8"))
    assert payload["kind"] == "channel_probe"
    assert payload["working_channels"] == ["x"]


def test_cli_capture_with_channel_uses_it(tmp_path, monkeypatch):
    seen = {}

    def fake(url, ua):
        seen["ua"] = ua
        return dk.FetchResult(url, True, 200, json.dumps(fixture_doc()).encode(), None,
                              retrieved_at="2026-12-18T22:00:00Z")

    monkeypatch.setattr(dk, "CHANNELS", {"ch": fake})
    monkeypatch.setattr(dk, "CHANNEL_UA", {"ch": "my-ua"})
    ver = str(tmp_path / "record.json")
    rc = dk.main(["--mode", "capture", "--leagues", "nba", "--channel", "ch",
                  "--no-history", "--out", str(tmp_path / "dk"),
                  "--verification", ver])
    assert rc == 0
    assert seen["ua"] == "my-ua"


# --------------------------------------------------------------------------------------
# from-file mode: an out-of-band channel (agent page-fetch) saved the document
# --------------------------------------------------------------------------------------

def test_from_file_mode_parses_saved_document(tmp_path, monkeypatch):
    doc_path = tmp_path / "ncaab_w.json"
    doc_path.write_text(json.dumps(fixture_doc("36647", "College Basketball (W)")),
                        encoding="utf-8")
    ver = str(tmp_path / "record.json")
    out = str(tmp_path / "dk")
    rc = dk.main(["--mode", "from-file", "--file", str(doc_path), "--league", "ncaab_w",
                  "--source-url", dk.source_url("36647"),
                  "--retrieved-at", "2026-12-18T23:00:00Z",
                  "--out", out, "--history-dir", str(tmp_path / "history"),
                  "--verification", ver])
    assert rc == 0
    payload = json.load(open(ver, encoding="utf-8"))
    assert payload["mode"] == "from-file"
    assert payload["leagues"]["ncaab_w"]["counts"]["rows"] == 6
    # doc sha256 is computed from the saved bytes
    expect = dk.sha256_hex(json.dumps(fixture_doc("36647", "College Basketball (W)")).encode())
    assert payload["leagues"]["ncaab_w"]["doc_sha256"] == expect


def test_from_file_mode_fails_closed_on_wrong_league(tmp_path):
    doc_path = tmp_path / "doc.json"
    doc_path.write_text(json.dumps(fixture_doc("42648", "NBA")), encoding="utf-8")
    ver = str(tmp_path / "fail.json")
    rc = dk.main(["--mode", "from-file", "--file", str(doc_path), "--league", "ncaab_w",
                  "--verification", ver])
    assert rc == 1
    payload = json.load(open(ver, encoding="utf-8"))
    assert payload["kind"] == "capture_failure"


def test_from_file_mode_requires_file_and_league(tmp_path):
    ver = str(tmp_path / "v.json")
    assert dk.main(["--mode", "from-file", "--verification", ver]) == 2
    assert dk.main(["--mode", "from-file", "--file", "x", "--league", "nope",
                    "--verification", ver]) == 2


# --------------------------------------------------------------------------------------
# auto channel: measured priority order, first success wins
# --------------------------------------------------------------------------------------

def test_auto_fetcher_prefers_the_channel_that_works(monkeypatch):
    order = []

    def node_ok(url, ua):
        order.append("node")
        return dk.FetchResult(url, True, 200, b"{}", None, channel="node-fetch-chrome156")

    def curl_ok(url, ua):
        order.append("curl")
        return dk.FetchResult(url, True, 200, b"{}", None, channel="curl-chrome156")

    monkeypatch.setattr(dk, "CHANNELS", {
        "python-urllib-chrome131": lambda url, ua: dk.FetchResult(url, False, 403, None, "HTTP 403"),
        "python-urllib-chrome156": lambda url, ua: dk.FetchResult(url, False, 403, None, "HTTP 403"),
        "curl-chrome156": curl_ok,
        "node-fetch-chrome156": node_ok,
    })
    res = dk.auto_fetcher("https://example.invalid/x")
    assert res.ok is True
    assert res.channel == "node-fetch-chrome156"
    assert order == ["node"]  # nothing after the first success was called


def test_auto_fetcher_walks_the_priority_order_and_reports_every_failure(monkeypatch):
    monkeypatch.setattr(dk, "CHANNELS", {
        "python-urllib-chrome131": lambda url, ua: dk.FetchResult(url, False, 403, None, "HTTP 403: Access Denied"),
        "python-urllib-chrome156": lambda url, ua: dk.FetchResult(url, False, 403, None, "HTTP 403: Access Denied"),
        "curl-chrome156": lambda url, ua: dk.FetchResult(url, False, 403, None, "HTTP 403: Access Denied"),
        "node-fetch-chrome156": lambda url, ua: dk.FetchResult(url, False, 403, None, "HTTP 403: Access Denied"),
    })
    res = dk.auto_fetcher("https://example.invalid/x")
    assert res.ok is False
    assert "all channels blocked" in res.error
    assert len(res.channel_errors) == len(dk.CHANNEL_PRIORITY)
    # measured order: node first (it is the one that answered 200 on the runner)
    assert dk.CHANNEL_PRIORITY[0] == "node-fetch-chrome156"


def test_capture_without_explicit_fetcher_records_the_channel_used(monkeypatch):
    def node_ok(url, ua):
        return dk.FetchResult(url, True, 200, json.dumps(fixture_doc()).encode(), None,
                              channel="node-fetch-chrome156",
                              retrieved_at="2026-12-18T23:00:00Z")
    monkeypatch.setattr(dk, "CHANNELS", {"node-fetch-chrome156": node_ok})
    cap = dk.capture_leagues(["nba"], now="2026-12-18T23:00:00Z")
    assert cap["channels_used"] == ["node-fetch-chrome156"]
    assert cap["leagues"]["nba"]["channel"] == "node-fetch-chrome156"
    assert "node-fetch-chrome156" in cap["capture_channel"]
