"""Tests for the cross-venue price check (session arena/ee229337-zencoryx3).

The point of these tests is not that the numbers look nice. It is that the published table
is a deterministic function of two committed captures, that a missing quote can never turn
into a number, and that the page cannot print a "candidate" that the gate did not allow.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_cross_venue.py"
PUBLISHED = ROOT / "docs" / "data" / "cross_venue.json"
DK_RAW = ROOT / "data" / "session_ee229337" / "dk_ml_nba_2026-12-18.json"
KALSHI_RAW = ROOT / "data" / "session_ee229337" / "kalshi_ml_nba_2026-12-18.json"


def _load():
    spec = importlib.util.spec_from_file_location("build_cross_venue", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


CV = _load()


def _load_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


@pytest.fixture(scope="module")
def published() -> dict:
    return _load_json(PUBLISHED)


@pytest.fixture(scope="module")
def rebuilt() -> dict:
    ref = _load_json(PUBLISHED).get("reference_time")
    return CV.build(_load_json(DK_RAW), _load_json(KALSHI_RAW), reference_time=ref)


# ---------------------------------------------------------------- arithmetic


def test_american_to_decimal():
    assert CV.american_to_decimal(-165) == pytest.approx(1.606060606, rel=1e-6)
    assert CV.american_to_decimal(139) == pytest.approx(2.39)
    assert CV.american_to_decimal(-100) == pytest.approx(2.0)   # even money
    assert CV.american_to_decimal(0) is None                    # not a valid price
    assert CV.american_to_decimal(-99) is None                  # under the 100 floor


def test_devig_sums_to_one_and_reports_overround():
    dv = CV.devig_multiplicative(1 / 1.60606061, 1 / 2.39)
    assert dv["fair_away"] + dv["fair_home"] == pytest.approx(1.0)
    assert 1.03 < dv["overround"] < 1.05
    # the stronger side keeps the larger share
    assert dv["fair_away"] > dv["fair_home"]


def test_taker_fee_rounds_up_to_the_cent_with_a_floor():
    assert CV.taker_fee_per_contract(0.50) == pytest.approx(0.02)   # 1.75c -> 2c
    assert CV.taker_fee_per_contract(0.15) == pytest.approx(0.01)   # 0.89c -> 1c (floor)
    assert CV.taker_fee_per_contract(0.05) == pytest.approx(0.01)   # 0.33c -> floor of 1c
    assert CV.taker_fee_per_contract(None) == 0.0
    # symmetric around 0.50 and zero at the extremes
    assert CV.taker_fee_per_contract(0.30) == CV.taker_fee_per_contract(0.70)
    assert CV.taker_fee_per_contract(0.0) == 0.0
    assert CV.taker_fee_per_contract(1.0) == 0.0


def test_edges_have_the_expected_sign():
    # fair 0.60: buying at 0.55 is +EV before fees, selling at 0.55 is -EV
    assert CV.edge_buy_yes(0.60, 0.55, 0.02) == pytest.approx(0.03)
    assert CV.edge_sell_yes(0.60, 0.55, 0.02) == pytest.approx(-0.07)
    assert CV.edge_buy_yes(None, 0.55, 0.02) is None


# ---------------------------------------------------------------- reproduction


def test_published_table_is_reproduced_by_the_builder(published, rebuilt):
    def strip(payload: dict) -> dict:
        out = json.loads(json.dumps(payload))
        out.pop("generated_at", None)
        return out

    assert strip(published) == strip(rebuilt), (
        "docs/data/cross_venue.json is not a function of the committed captures; "
        "re-run scripts/build_cross_venue.py instead of editing the output"
    )


def test_every_row_carries_the_documents_it_used(published):
    for row in published["rows"]:
        assert str(row["dk_source_url"]).startswith("https://"), row
        if row["kalshi_ticker"]:
            assert str(row["source_url"]).startswith("https://"), row
        else:
            # no Kalshi market was observed: the row must say so and carry no Kalshi price
            assert row["source_url"] is None
            assert row["kalshi_ask"] is None and row["kalshi_bid"] is None


def test_measured_rows_publish_every_input_they_used(published):
    for row in published["rows"]:
        if row["best_edge"] is None:
            continue
        for key in ("dk_american", "dk_decimal", "dk_implied_raw", "dk_fair_devig",
                    "kalshi_ask", "kalshi_bid", "fee_buy_yes", "fee_sell_yes",
                    "edge_buy_yes", "edge_sell_yes"):
            assert row[key] is not None, (key, row)


def test_no_candidate_below_the_gate(published):
    gate = published["thresholds"]["edge_gate_after_fee"]
    for row in published["rows"]:
        if row["verdict"] == "CANDIDATE":
            assert row["best_edge"] >= gate, row
        if row["best_edge"] is not None and row["best_edge"] < gate:
            assert row["verdict"] != "CANDIDATE", row


def test_unobserved_quote_never_becomes_a_number(published):
    was = [r for r in published["rows"] if r["abbrev"] == "WAS"]
    assert was, "the WAS row should exist so the omission is visible"
    for row in was:
        assert row["verdict"] == "NOT COMPARABLE"
        assert row["kalshi_ask"] is None and row["kalshi_bid"] is None
        assert row["best_edge"] is None
        assert row["verdict_reason"]

    atl = [r for r in published["rows"] if r["abbrev"] in ("ATL", "DEN")]
    assert atl and all(r["verdict"] == "NOT COMPARABLE" for r in atl)


def test_headline_counts_match_the_rows(published):
    rows = published["rows"]
    measured = [r for r in rows if r["best_edge"] is not None]
    head = published["headline"]
    assert head["measured_rows"] == len(measured)
    assert head["candidates"] == sum(1 for r in rows if r["verdict"] == "CANDIDATE")
    assert head["not_comparable_rows"] == len(rows) - len(measured)
    best = max(measured, key=lambda r: r["best_edge"])
    assert head["best_edge_after_fee"] == pytest.approx(best["best_edge"])


def test_losing_pre_game_gate_is_enforced():
    """If the reference time is after tip-off, no row may be a candidate."""
    payload = CV.build(_load_json(DK_RAW), _load_json(KALSHI_RAW),
                       reference_time="2026-12-20T00:00:00Z")
    assert payload["counts"]["candidates"] in (0,)
    for row in payload["rows"]:
        assert row["verdict"] != "CANDIDATE", row


def test_page_and_renderer_are_wired_to_the_document():
    page = (ROOT / "docs" / "cross-venue.html").read_text(encoding="utf-8")
    js = (ROOT / "docs" / "assets" / "js" / "cross_venue.js").read_text(encoding="utf-8")
    assert "assets/js/cross_venue.js" in page
    assert 'Z.data("cross_venue.json")' in js
    assert 'id="cv-rows"' in page


# ---------------------------------------------------------------- engine probe


def test_engine_probe_is_read_from_committed_evidence(published):
    probe = published.get("engine_probe")
    if probe is None:
        pytest.skip("no dry-run probe evidence committed yet")
    evidence = ROOT / probe["evidence_path"]
    assert evidence.exists(), f"{probe['evidence_path']} is referenced but missing"
    raw = json.loads(evidence.read_text(encoding="utf-8"))
    assert probe["captured_at"] == raw["captured_at"]
    assert probe["gates"] == (raw["execute"] or {}).get("gates", {})
    assert probe["orders_placed"] == (raw["execute"] or {}).get("ordered")


def test_probe_cannot_claim_an_order_that_is_not_in_the_response(published):
    probe = published.get("engine_probe")
    if probe is None:
        pytest.skip("no dry-run probe evidence committed yet")
    # A dry run must never report an order, and a null `ordered` must stay null.
    if probe.get("dry_run"):
        assert probe.get("orders_placed") in (None,), probe
    if probe.get("orders_placed") is None:
        assert "placed nothing" in (probe.get("reading") or "") or \
               "order was placed" not in (probe.get("reading") or "")
