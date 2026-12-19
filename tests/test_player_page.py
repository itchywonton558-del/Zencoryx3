"""Tests for the player-level receipts page (suggestion S14, session arena/0e3b3842).

Two layers:

* code — scripts/build_player_pages.py against small synthetic fixtures (a league fixture
  that carries the same schema as the committed logs) so every honesty rule is proven on
  data this repo did not collect;
* committed document — docs/data/players.json is reproducible from the inputs it names,
  every row carries an official source URL, no DraftKings cell exists, and the page
  renders headlessly (jsdom, when installed).

Nothing here is a bet, a pick, or a DraftKings quote.  The fixtures are labelled
SYNTHETIC on purpose: they test the code, not the world.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SCRIPT = ROOT / "scripts" / "build_player_pages.py"
DOC_PATH = ROOT / "docs" / "data" / "players.json"
PAGE = ROOT / "docs" / "player.html"
JS = ROOT / "docs" / "assets" / "js" / "player.js"
SITE_JS = ROOT / "docs" / "assets" / "js" / "site.js"


def _load():
    spec = importlib.util.spec_from_file_location("build_player_pages", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


B = _load()


# --------------------------------------------------------------------- fixtures

def _nba_log(tmp_path: Path, player: str, games: list[dict]) -> Path:
    """Write one league fixture with the committed NBA log schema (SYNTHETIC)."""
    d = tmp_path / "game_logs" / "nba"
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "fixture.jsonl", "w", encoding="utf-8") as fh:
        for g in games:
            row = {
                "player": player, "league": "NBA", "team": "SYN", "opponent": "OPP",
                "game_id": g.get("game_id", "g1"), "date": g["date"],
                "minutes": g.get("minutes"), "points": g.get("points", 10),
                "rebounds": 4, "assists": 2, "steals": 1, "blocks": 0,
                "fg3_made": 1, "fg3_attempted": 3, "fg_made": 4, "fg_attempted": 9,
                "ft_made": 1, "ft_attempted": 2, "turnovers": 1,
                "did_not_play": g.get("dnp", False),
                "person_id": 1001,
                "source_url": f"https://www.nba.com/game/syn-vs-opp-{g.get('game_id', 'g1')}/box-score",
                "source_sha256": "ab" * 32,
                "retrieved_at": "2026-12-18T00:00:00Z",
            }
            fh.write(json.dumps(row) + "\n")
    return d


def _props_doc(tmp_path: Path, rows: list[dict]) -> Path:
    p = tmp_path / "props_9of10.json"
    p.write_text(json.dumps({"generated_at": "2026-12-18T00:00:00Z", "data_class": "PROJECTION",
                             "rows": rows}), encoding="utf-8")
    return p


def _capture_doc(tmp_path: Path, ticker: str, *, data_class: str = "LIVE") -> Path:
    p = tmp_path / "kalshi_sports.json"
    p.write_text(json.dumps({
        "generated_at": "2026-12-18T00:00:00Z", "data_class": data_class,
        "base_url": "https://external-api.demo.kalshi.co/trade-api/v2",
        "markets": [{"ticker": ticker, "api_market_url":
                     f"https://external-api.demo.kalshi.co/trade-api/v2/markets/{ticker}",
                     "close_time": "2026-12-21T01:00:00Z", "status": "active"}],
        "history": {ticker: [
            {"t": 1000, "bid": 0.4, "ask": 0.5, "px": 0.45, "px_src": "mid", "v": 0, "oi": 2},
            {"t": 1600, "bid": 0.5, "ask": 0.56, "px": 0.53, "px_src": "mid", "v": 0, "oi": 2},
        ]},
        "liquidity": {ticker: {"best_bid": 0.5, "best_ask": 0.56, "spread": 0.06,
                               "depth_yes": 10.0, "depth_no": 10.0, "source": "orderbook"}},
        "jumps": [{"t": 1600, "from": 0.45, "to": 0.53, "delta": 0.08, "direction": "up",
                   "px_src": "mid", "ticker": ticker, "league": "nba",
                   "api_market_url":
                   f"https://external-api.demo.kalshi.co/trade-api/v2/markets/{ticker}"}],
    }), encoding="utf-8")
    return p


def _prop_row(player: str, ticker: str) -> dict:
    return {
        "ticker": ticker, "series_ticker": "KXNBAPTS", "title": f"{player}: 10+ points",
        "event_ticker": "KXNBAPTS-26DEC18SYNOPP", "close_time": "2026-12-21T01:00:00Z",
        "yes_bid": 0.4, "yes_ask": 0.5, "spread": 0.1, "yes_bid_size": 5.0,
        "yes_ask_size": 5.0, "volume": 3.0, "open_interest": 2.0,
        "source_url": f"https://external-api.demo.kalshi.co/trade-api/v2/markets/{ticker}",
        "strike_source_url":
            f"https://external-api.demo.kalshi.co/trade-api/v2/markets/{ticker}",
        "league_key": "nba", "player": player, "stat": "points", "stat_phrase": "points",
        "threshold": 10, "line_definition": "cleared when points >= 10",
        "games_logged": 6, "games_season": 6, "clears_last_n": 4, "clear_rate_last10": 0.6667,
        "nine_of_ten": False, "model_e1": 0.6, "model_e1_wilson_low": 0.3,
        "model_e2": 0.55, "estimator_disagreement": 0.05, "price_context": "pre-game",
        "conservative_p": 0.3, "edge_vs_ask": -0.2, "edge_vs_mid": -0.15,
        "breakeven_p_with_fee": 0.52, "verdict": "blank",
        "reasons": ["edge -0.2 vs ask < 0.05 — numbers do not beat the price"],
        "availability": None,
    }


# ------------------------------------------------------------------- code tests

def test_dnp_rows_are_counted_separately_and_never_zero_minutes(tmp_path):
    _nba_log(tmp_path, "Test Player", [
        {"date": "2026-12-01", "minutes": 30.0, "points": 12, "game_id": "g1"},
        {"date": "2026-12-02", "minutes": 28.0, "points": 9, "game_id": "g2"},
        {"date": "2026-12-03", "minutes": None, "points": 0, "dnp": True, "game_id": "g3"},
    ])
    props = _props_doc(tmp_path, [_prop_row("Test Player", "KXNBAPTS-26DEC18SYNOPP-TP-10")])
    cap = _capture_doc(tmp_path, "KXNBAPTS-26DEC18SYNOPP-TP-10")
    doc = B.build(props_path=str(props), capture_path=str(cap),
                  logs_dir=str(tmp_path / "game_logs"), injury_index=str(tmp_path / "none.jsonl"))
    p = doc["players"][0]
    assert p["games_logged"] == 3 and p["games_played"] == 2 and p["dnp_rows"] == 1
    # a DNP carries no minutes and is not treated as a zero: n counts played games only
    assert p["minutes"]["n"] == 2
    assert p["minutes"]["recent10"] == pytest.approx((30.0 + 28.0) / 2)
    assert p["minutes"]["last5"] is None and p["minutes"]["delta"] is None
    dnp_row = [g for g in p["game_log"] if g["date"] == "2026-12-03"][0]
    assert dnp_row["played"] is False and "minutes" not in dnp_row
    assert not B.validate(doc)


def test_minutes_trend_is_like_for_like(tmp_path):
    """Both windows need a full 5 games; with 6 games the comparison stays blank."""
    ticker = "KXNBAPTS-26DEC18SYNOPP-TP-10"
    for n in (6, 10):
        sub = tmp_path / f"n{n}"
        games = [{"date": f"2026-12-{i:02d}", "minutes": float(20 + i), "game_id": f"g{i}"}
                 for i in range(1, n + 1)]
        _nba_log(sub, "Trend Player", games)
        props = _props_doc(sub, [_prop_row("Trend Player", ticker)])
        cap = _capture_doc(sub, ticker)
        doc = B.build(props_path=str(props), capture_path=str(cap),
                      logs_dir=str(sub / "game_logs"), injury_index=str(sub / "none.jsonl"))
        m = doc["players"][0]["minutes"]
        assert m["last5"] == pytest.approx((n + 20 + n + 19 + n + 18 + n + 17 + n + 16) / 5)
        if n < 10:
            # a partial earlier window is never compared against a full one
            assert m["prev5"] is None and m["delta"] is None
        else:
            assert m["prev5"] == pytest.approx((n + 15 + n + 14 + n + 13 + n + 12 + n + 11) / 5)
            assert m["delta"] == pytest.approx(m["last5"] - m["prev5"])
            assert m["delta"] == pytest.approx(5.0)


def test_unresolved_player_is_published_with_reason_and_no_rows(tmp_path):
    # no logs at all for this league -> resolution must fail closed, never guess
    props = _props_doc(tmp_path, [_prop_row("Ghost Player", "KXNBAPTS-26DEC18SYNOPP-GH-10")])
    cap = _capture_doc(tmp_path, "KXNBAPTS-26DEC18SYNOPP-GH-10")
    (tmp_path / "game_logs").mkdir()
    doc = B.build(props_path=str(props), capture_path=str(cap),
                  logs_dir=str(tmp_path / "game_logs"), injury_index=str(tmp_path / "none.jsonl"))
    p = doc["players"][0]
    assert p["resolved"] is False and p["games_logged"] == 0 and p["game_log"] == []
    assert p["unresolved_reason"]
    assert not B.validate(doc)


def test_synthetic_capture_contributes_no_prices(tmp_path):
    ticker = "KXNBAPTS-26DEC18SYNOPP-TP-10"
    _nba_log(tmp_path, "Test Player", [{"date": "2026-12-01", "minutes": 30.0, "game_id": "g1"}])
    props = _props_doc(tmp_path, [_prop_row("Test Player", ticker)])
    cap = _capture_doc(tmp_path, ticker, data_class="SYNTHETIC")
    doc = B.build(props_path=str(props), capture_path=str(cap),
                  logs_dir=str(tmp_path / "game_logs"), injury_index=str(tmp_path / "none.jsonl"))
    assert doc["capture"]["live"] is False
    market = doc["players"][0]["prop_markets"][0]
    assert market["history"] is None
    assert doc["counts"]["prop_price_points"] == 0 and doc["counts"]["prop_jumps"] == 0


def test_jump_cause_stays_unverified_and_links_the_exchange_record(tmp_path):
    ticker = "KXNBAPTS-26DEC18SYNOPP-TP-10"
    _nba_log(tmp_path, "Test Player", [{"date": "2026-12-01", "minutes": 30.0, "game_id": "g1"}])
    props = _props_doc(tmp_path, [_prop_row("Test Player", ticker)])
    cap = _capture_doc(tmp_path, ticker)
    doc = B.build(props_path=str(props), capture_path=str(cap),
                  logs_dir=str(tmp_path / "game_logs"), injury_index=str(tmp_path / "none.jsonl"))
    h = doc["players"][0]["prop_markets"][0]["history"]
    assert len(h["points"]) == 2 and len(h["jumps"]) == 1
    jump = h["jumps"][0]
    assert jump["cause"] == "unverified"
    assert jump["api_market_url"].startswith("https://external-api.demo.kalshi.co/trade-api/v2/markets/")
    # every point keeps its own recorded basis (px_src) — nothing is relabelled
    assert [pt[2] for pt in h["points"]] == ["mid", "mid"]


def test_no_league_borrows_another_leagues_injury_report(tmp_path):
    """A football player never receives an NBA injury status."""
    d = tmp_path / "game_logs" / "nfl"
    d.mkdir(parents=True, exist_ok=True)
    (d / "fixture.jsonl").write_text(json.dumps({
        "player": "T.Test", "league": "nfl", "team": "SYN", "opponent": "OPP",
        "game_id": "n1", "date": "2026-12-14", "stat_category": "pass receiving",
        "rec": 3, "rec_yds": 40,
        "source_url": "https://static.www.nfl.com/image/upload/x.pdf",
        "source_sha256": "cd" * 32, "retrieved_at": "2026-12-18T00:00:00Z",
    }) + "\n", encoding="utf-8")
    props = _props_doc(tmp_path, [{
        **_prop_row("T.Test", "KXNFLRECYDS-26DEC20SYNOPP-TT-40"),
        "league_key": "nfl", "series_ticker": "KXNFLRECYDS", "stat": "rec_yds",
        "stat_phrase": "receiving yards", "threshold": 40,
    }])
    cap = _capture_doc(tmp_path, "KXNFLRECYDS-26DEC20SYNOPP-TT-40")
    doc = B.build(props_path=str(props), capture_path=str(cap),
                  logs_dir=str(tmp_path / "game_logs"), injury_index=str(tmp_path / "none.jsonl"))
    p = doc["players"][0]
    assert p["league"] == "nfl" and p["injury_timeline"] == []
    assert p["minutes"]["supported"] is False
    assert "no minutes" in p["minutes"]["reason"]
    assert not B.validate(doc)


def test_source_host_must_be_the_leagues_official_host(tmp_path):
    _nba_log(tmp_path, "Test Player", [{"date": "2026-12-01", "minutes": 30.0, "game_id": "g1"}])
    # tamper the shared games map to a non-official host -> validation must fail
    props = _props_doc(tmp_path, [_prop_row("Test Player", "KXNBAPTS-26DEC18SYNOPP-TP-10")])
    cap = _capture_doc(tmp_path, "KXNBAPTS-26DEC18SYNOPP-TP-10")
    doc = B.build(props_path=str(props), capture_path=str(cap),
                  logs_dir=str(tmp_path / "game_logs"), injury_index=str(tmp_path / "none.jsonl"))
    doc["games"]["g1"]["source_url"] = "https://example.com/box-score"
    problems = B.validate(doc)
    assert any("not official for nba" in p for p in problems)


def test_validate_rejects_a_draftkings_cell(tmp_path):
    _nba_log(tmp_path, "Test Player", [{"date": "2026-12-01", "minutes": 30.0, "game_id": "g1"}])
    props = _props_doc(tmp_path, [_prop_row("Test Player", "KXNBAPTS-26DEC18SYNOPP-TP-10")])
    cap = _capture_doc(tmp_path, "KXNBAPTS-26DEC18SYNOPP-TP-10")
    doc = B.build(props_path=str(props), capture_path=str(cap),
                  logs_dir=str(tmp_path / "game_logs"), injury_index=str(tmp_path / "none.jsonl"))
    doc["players"][0]["prop_markets"][0]["dk_price"] = "unverified"
    problems = B.validate(doc)
    assert any("DraftKings cell" in p for p in problems)


# ------------------------------------------------------- committed document

def _committed():
    if not DOC_PATH.exists():
        pytest.skip("docs/data/players.json not built yet")
    return json.loads(DOC_PATH.read_text(encoding="utf-8"))


def test_committed_document_reproducible_from_recorded_inputs():
    """The published document must match a rebuild of its own recorded inputs.

    The capture and log collectors append on their own schedules, so the committed
    document legitimately lags the newest tick.  When the recorded inputs have moved on
    this is reported as a skip with the exact re-run command (the repo convention used
    by tests/test_time_price_robustness.py), not as a failure that blocks unrelated
    pipelines.  A stale *builder* — inputs unchanged, script changed — still fails here.
    """
    doc = _committed()
    current = B.input_fingerprints()
    if doc["inputs"] != current:
        pytest.skip("inputs moved ahead of docs/data/players.json — re-run: "
                    "python3 scripts/build_player_pages.py")
    fresh = B.build()
    a = {k: v for k, v in doc.items() if k != "generated_at"}
    b = {k: v for k, v in fresh.items() if k != "generated_at"}
    assert a == b
    assert not B.validate(doc)
    assert doc["inputs"] == current


def test_committed_document_is_a_reference_surface_not_a_bet():
    doc = _committed()
    assert doc["surface"] == "reference"
    assert doc["publishable_as_bet"] is False
    assert doc["data_class"] == "MIXED"
    assert doc["block_data_classes"]["game_log"].startswith("OBSERVED")
    assert doc["block_data_classes"]["injury_timeline"].startswith("OBSERVED")


def test_every_committed_row_carries_an_official_source_link():
    doc = _committed()
    games = doc["games"]
    for p in doc["players"]:
        for row in p["game_log"]:
            g = games.get(row["game_id"])
            assert g and g["source_url"].startswith("https://"), (p["id"], row["game_id"])
            assert B._host(g["source_url"]) in B.OFFICIAL_HOSTS[p["league"]]
            assert g["source_sha256"]
        for entry in p["injury_timeline"]:
            for field in ("first_source_url", "last_source_url"):
                assert B._host(entry[field]) in B.INJURY_PDF_HOSTS
        for m in p["prop_markets"]:
            assert m["source_url"].startswith("https://external-api.demo.kalshi.co/")


def test_committed_document_carries_no_draftkings_price():
    doc = _committed()
    text = json.dumps(doc)
    assert "dk_price" not in text
    for p in doc["players"]:
        for m in p["prop_markets"]:
            assert "dk_price" not in m


def test_counts_reconcile_with_the_players_list():
    doc = _committed()
    c = doc["counts"]
    plist = doc["players"]
    assert c["players"] == len(plist)
    assert c["players_on_slate"] == sum(1 for p in plist if p["on_slate"])
    assert c["game_rows"] == sum(p["games_logged"] for p in plist)
    assert c["prop_markets"] == sum(len(p["prop_markets"]) for p in plist)
    assert c["players"] == len(doc["players_index"])
    assert {p["id"] for p in plist} == {r["id"] for r in doc["players_index"]}


def test_page_is_wired_and_nav_linked_once():
    page = PAGE.read_text(encoding="utf-8")
    assert 'id="site-nav"' in page and 'id="page-footer"' in page
    assert "assets/js/site.js" in page and "assets/js/chart.js" in page
    assert "assets/js/player.js" in page
    for mount in ("player-stats", "player-list", "minutes-card", "injury-timeline",
                  "game-log", "market-table", "price-chart", "jump-list"):
        assert f'id="{mount}"' in page, mount
    nav = SITE_JS.read_text(encoding="utf-8")
    assert nav.count('["player.html", "Player receipts"]') == 1
    assert "assets/js/player.js" in page
    js = JS.read_text(encoding="utf-8")
    assert "dk_price" not in js
    assert "data/players.json" in js or 'Z.data("players.json")' in js


def _jsdom_available() -> bool:
    if shutil.which("node") is None:
        return False
    proc = subprocess.run(
        ["node", "-e", "import('jsdom').then(() => process.exit(0)).catch(() => process.exit(1))"],
        cwd=ROOT, capture_output=True, timeout=30, check=False,
    )
    return proc.returncode == 0


@pytest.mark.skipif(not _jsdom_available(), reason="node/jsdom behavioral harness unavailable")
def test_headless_page_renders_a_player_with_linked_rows():
    script = r"""
import { JSDOM } from "jsdom";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { webcrypto } from "node:crypto";
const docs = path.resolve("docs");
const url = pathToFileURL(path.join(docs, "player.html")).href;
async function fileFetch(input) {
  const u = typeof input === "string" ? input : input.url;
  const clean = u.split("?")[0].replace(/^\.\//, "");
  const text = await readFile(path.join(docs, clean), "utf8");
  return { ok: true, status: 200, async json() { return JSON.parse(text); }, async text() { return text; } };
}
const noop = () => {};
const ctx = new Proxy({ canvas: null, measureText: () => ({ width: 8 }),
  createLinearGradient: () => ({ addColorStop: noop }), createRadialGradient: () => ({ addColorStop: noop }),
  getImageData: () => ({ data: [] }), setLineDash: noop, roundRect: noop },
  { get: (t, k) => (k in t ? t[k] : noop), set: (t, k, v) => ((t[k] = v), true) });
const errors = [];
const dom = new JSDOM(await readFile(path.join(docs, "player.html"), "utf8"), {
  url, runScripts: "dangerously", resources: "usable", pretendToBeVisual: true,
  beforeParse(w) {
    w.fetch = fileFetch;
    Object.defineProperty(w, "crypto", { value: webcrypto, configurable: true });
    w.HTMLCanvasElement.prototype.getContext = function () { return ctx; };
    if (!w.ResizeObserver) w.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
    w.console.error = (...a) => errors.push("console.error: " + a.join(" "));
    w.addEventListener("error", (e) => errors.push("error: " + e.message));
    w.addEventListener("unhandledrejection", (e) => errors.push("rej: " + e.reason));
  },
});
await new Promise((r) => { dom.window.addEventListener("load", r); setTimeout(r, 1400); });
await new Promise((r) => setTimeout(r, 600));
const doc = dom.window.document;
const body = doc.body.textContent || "";
const out = {
  errors,
  banner: body.includes("Could not load data"),
  stats: doc.getElementById("player-stats")?.textContent || "",
  head: doc.getElementById("player-head")?.textContent || "",
  logRows: doc.querySelectorAll("#game-log tbody tr").length,
  officialLinks: doc.querySelectorAll("#game-log a[href^='https://']").length,
  marketRows: doc.querySelectorAll("#market-table tbody tr").length,
  search: !!doc.getElementById("player-search"),
};
console.log(JSON.stringify(out));
dom.window.close();
"""
    proc = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                          capture_output=True, text=True, timeout=120, check=False)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    out = json.loads(proc.stdout.strip().splitlines()[-1])
    assert out["errors"] == [], out["errors"]
    assert out["banner"] is False
    assert "Players" in out["stats"]
    assert out["logRows"] >= 1 and out["officialLinks"] == out["logRows"]
    assert out["marketRows"] >= 1
    assert out["search"] is True


# ------------------------------------------------- injury timeline (code path)

def _report_text(player_cell: str, status: str, reason: str) -> str:
    """A minimal official-format NBA injury-report text block (SYNTHETIC fixture).

    The real PDFs are parsed from one token per line; this mirrors that layout.
    """
    return "\n".join([
        "Injury", "Report:", "12/18/26", "03:30", "PM", "Page", "1", "of", "1",
        "Game", "Date", "Game", "Time", "Matchup", "Team", "Player", "Name",
        "Current", "Status", "Reason",
        "12/18/2026", "07:00", "(ET)", "GSW@TOR", "Golden", "State", "Warriors",
        *player_cell.split(" "), status, *reason.split(" "), "",
    ])


def test_injury_timeline_merges_identical_revisions_and_splits_changes(tmp_path):
    """Runs are maximal spans of identical status; a change starts a new entry. Both ends
    carry the official PDF URL of the revision they were parsed from."""
    base = tmp_path / "injuries"
    base.mkdir()
    revs = [
        ("2026-12-18 12:00 AM ET", "Curry, Stephen", "Questionable",
         "Injury/Illness - Right Elbow", "00_00AM"),
        ("2026-12-18 12:15 AM ET", "Curry, Stephen", "Questionable",
         "Injury/Illness - Right Elbow", "00_15AM"),
        ("2026-12-18 03:30 PM ET", "Curry, Stephen", "Out",
         "Injury/Illness - Right Elbow", "03_30PM"),
    ]
    recs = []
    for label, player, status, reason, tok in revs:
        text = _report_text(player, status, reason)
        path = base / f"Injury-Report_{label.replace(' ', '_').replace(':', '')}_{tok}.txt"
        path.write_text(text, encoding="utf-8")
        recs.append({
            "filename": path.name, "revision_label": label,
            "rows_parsed": 1, "sha256": "ef" * 32,
            "text_path": str(path.relative_to(ROOT)) if str(path).startswith(str(ROOT)) else str(path),
            "retrieved_at": "2026-12-18T00:00:00Z",
            "url": f"https://ak-static.cms.nba.com/referee/injury/{path.name.replace('.txt', '.pdf')}",
        })
    idx = tmp_path / "reports.jsonl"
    idx.write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8")
    runs, latest, n = B.build_injury_timelines(str(idx))
    assert n == 3
    entries = runs["Stephen Curry"]
    assert len(entries) == 2
    first, second = entries
    assert first["status"] == "Questionable" and first["revisions"] == 2
    assert first["first_revision"] == "2026-12-18 12:00 AM ET"
    assert first["last_revision"] == "2026-12-18 12:15 AM ET"
    assert first["first_source_url"].endswith("_00_00AM.pdf")
    assert first["last_source_url"].endswith("_00_15AM.pdf")
    assert second["status"] == "Out" and second["revisions"] == 1
    assert second["first_revision"] == second["last_revision"] == "2026-12-18 03:30 PM ET"
    assert "Stephen Curry" in latest
