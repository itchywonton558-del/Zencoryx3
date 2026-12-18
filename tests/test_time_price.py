"""TP-2 — time × price study: builder invariants, honesty rules, committed-JSON sync.

Filesystem only. No network, no credentials, no orders, no invented values: every
number asserted here is either recomputed from the committed recorded data or
checked for an internal consistency rule.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import pytest

from scripts.build_time_price import (
    CLOSE_BINS,
    DELTA_BINS,
    JUMP_CENTS,
    PRICE_BUCKETS,
    build_time_price,
)

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
JSON_PATH = DOCS / "data" / "time_price.json"
PAGE = DOCS / "time-price.html"
JS = DOCS / "assets" / "js" / "time_price.js"
SITE_JS = DOCS / "assets" / "js" / "site.js"


@pytest.fixture(scope="module")
def doc() -> dict:
    return build_time_price()


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads(JSON_PATH.read_text(encoding="utf-8"))


# ------------------------------------------------------------------ contract

def test_committed_json_describes_its_recorded_inputs(doc, committed):
    """The committed study must be reproducible from the inputs it names.

    ``data_refresh.yml`` appends a snapshot every 30 minutes, so the committed
    document legitimately lags the newest tick.  The rule enforced here is therefore:

    * if the input fingerprints still match, the document must equal a fresh build
      exactly (a code change without a rebuild fails), and
    * if the inputs have advanced, the committed document must still be a genuine
      *earlier* snapshot of the same append-only data — never a document whose
      counts exceed what the recorded inputs contain.
    """
    from scripts.build_time_price import input_fingerprints

    a = {k: v for k, v in doc.items() if k != "generated_at"}
    b = {k: v for k, v in committed.items() if k != "generated_at"}
    if committed.get("inputs") == doc.get("inputs"):
        assert a == b, ("docs/data/time_price.json is out of date with unchanged inputs — "
                        "re-run `python3 scripts/build_time_price.py`")
        return

    now = input_fingerprints()
    was = committed.get("inputs") or {}
    assert was, "committed document must record the input fingerprints it was built from"
    assert was.get("ticks_lines", 0) <= now["ticks_lines"], "input shrank: not append-only"
    assert was.get("candle_files", 0) <= now["candle_files"], "candle set shrank"
    inv = committed["inventory"]
    assert inv["points_total"] <= doc["inventory"]["points_total"], "stale doc claims more data than exists"
    assert inv["resolved_markets_used"] <= doc["inventory"]["resolved_markets_used"] + 0
    # An earlier snapshot must still be internally consistent on its own terms.
    assert sum(r["n_obs"] for r in committed["price_vs_close"]) == inv["resolved_observations"]
    assert committed["window"]["series_last_ts"] <= doc["window"]["series_last_ts"]


def test_schema_and_data_class(committed):
    assert committed["schema"] == "time_price/1"
    assert committed["data_class"] == "RECORDED-REPLAY"
    assert "not a track record" in committed["note"]
    assert committed["verdict"]["exploratory"] is True


def test_every_source_is_https_and_labelled(committed):
    assert committed["sources"], "no sources recorded"
    for src in committed["sources"]:
        assert src["url"].startswith("https://"), src
        assert src.get("what"), src
        assert isinstance(src.get("rows"), int), src
    assert committed["fee_schedule_url"].startswith("https://")
    hosts = {re.sub(r"^https://([^/]+).*$", r"\1", s["url"]) for s in committed["sources"]}
    assert hosts <= {"demo-api.kalshi.co", "external-api.demo.kalshi.co"}, hosts


def test_no_network_and_no_credentials_in_the_builder():
    src = (ROOT / "scripts" / "build_time_price.py").read_text(encoding="utf-8")
    for forbidden in ("requests", "urllib.request", "http.client", "KALSHI_PRIVATE",
                      "KALSHI_KEY_ID", "PRIVATE KEY"):
        assert forbidden not in src, forbidden


# ------------------------------------------------------------------ honesty

def test_empty_bins_are_null_not_zero(doc):
    for row in doc["price_vs_close"]:
        if row["n_obs"] == 0:
            assert row["mean_price"] is None and row["obs_rate"] is None
            assert row["gap"] is None and row["brier"] is None and row["mae"] is None
            assert row["tested"] is False


def test_gap_equals_rate_minus_price(doc):
    for row in doc["price_vs_close"] + doc["calibration"]:
        if row["n_obs"] and row["gap"] is not None:
            expect = round(row["obs_rate"] - row["mean_price"], 6)
            assert abs(row["gap"] - expect) < 1e-4, (row["bucket"], row["gap"], expect)


def test_intervals_contain_the_point_estimate(doc):
    for row in doc["price_vs_close"] + doc["calibration"]:
        if row["gap"] is None or row["ci_lo"] is None:
            continue
        assert row["ci_lo"] <= row["gap"] <= row["ci_hi"], row["bucket"]


def test_brier_is_a_squared_error_between_zero_and_one(doc):
    for row in doc["price_vs_close"]:
        if row["brier"] is not None:
            assert 0.0 <= row["brier"] <= 1.0
            assert 0.0 <= row["brier_base_rate"] <= 1.0
            assert 0.0 <= row["mae"] <= 1.0


def test_bonferroni_is_the_advertised_correction(doc):
    m = doc["calibration_bonferroni_family_size"]
    tested = [c for c in doc["calibration"] if c["tested"]]
    assert m == len(tested)
    for c in doc["calibration"]:
        if c["tested"] and c["p_one_sided"] is not None:
            assert c["p_bonferroni"] == pytest.approx(min(1.0, c["p_one_sided"] * m), abs=1e-9)
            # a bucket may only claim to clear zero if the corrected p AND the CI agree
            expect = bool(c["p_bonferroni"] < 0.05 and (c["ci_lo"] or 0) > 0)
            assert c["clears_zero"] is expect
        else:
            assert c["p_bonferroni"] is None and c["clears_zero"] is False


def test_untested_buckets_are_labelled_untested(doc):
    min_obs = doc["inventory"]["min_obs_tested"]
    min_events = doc["inventory"]["min_events_tested"]
    for c in doc["calibration"]:
        if c["n_obs"] < min_obs or c["n_events"] < min_events:
            assert c["tested"] is False, c["bucket"]


def test_verdict_never_claims_a_validated_edge(doc):
    v = doc["verdict"]
    assert v["exploratory"] is True
    assert "not a pick" in v["statement"] or "Nothing here is a pick" in v["statement"]
    if not v["calibration_buckets_clearing_bonferroni"]:
        assert "no calibration gap here is a validated edge" in v["statement"]


def test_power_rows_only_for_tested_buckets(doc):
    tested = {c["bucket"] for c in doc["calibration"] if c["tested"]}
    assert {p["bucket"] for p in doc["power"]} == tested


# ------------------------------------------------------------------ arithmetic

def test_observations_partition_across_time_bins(doc):
    assert sum(r["n_obs"] for r in doc["price_vs_close"]) == doc["inventory"]["resolved_observations"]


def test_bins_are_the_declared_ones(doc):
    assert tuple(r["bucket"] for r in doc["price_vs_close"]) == tuple(b for _, _, b in CLOSE_BINS)
    assert tuple(r["bucket"] for r in doc["move_vs_time"]) == tuple(b for _, _, b in DELTA_BINS)
    assert len(doc["calibration"]) == len(PRICE_BUCKETS)


def test_counts_cannot_exceed_the_recorded_inventory(doc):
    inv = doc["inventory"]
    assert 0 < inv["resolved_markets_used"] <= inv["resolved_markets"]
    assert 0 < inv["resolved_events_used"]
    assert inv["resolved_observations"] <= inv["points_total"]
    assert doc["scatter"]["shown"] <= doc["scatter"]["total"]


def test_move_vs_time_is_internally_consistent(doc):
    for row in doc["move_vs_time"]:
        if row["n_pairs"] == 0:
            assert row["median_abs_cents"] is None and row["jumps_per_hour"] is None
            continue
        assert 0 <= row["jumps_ge_10c"] <= row["n_pairs"]
        assert row["median_abs_cents"] is not None
        assert row["rms_cents"] >= row["median_abs_cents"] - 1e-9
        assert 0.0 <= row["at_or_below_one_cent"] <= 1.0
        assert row["jumps_per_hour"] >= 0


def test_friction_includes_two_official_taker_fees(doc):
    """friction = median spread + 2 x fee(price); fee = ceil(0.07*C*P*(1-P)*1e4)/100."""
    for liq in doc["liquidity"]:
        if liq["round_trip_friction_cents"] is None:
            continue
        price = liq["median_price"] if liq["median_price"] is not None else 50.0
        p = price / 100.0
        fee = math.ceil(0.07 * p * (1 - p) * 10000 - 1e-9) / 100.0
        expect = round(liq["median_spread_cents"] + 2 * fee, 4)
        assert liq["round_trip_friction_cents"] == pytest.approx(expect, abs=1e-6), liq["bucket"]


def test_persistence_intervals_bracket_the_estimate(doc):
    conditions = {r["condition"] for r in doc["persistence"]}
    assert {"all_nonzero_moves", "trade_prints_only", f"prior_move_ge_{int(JUMP_CENTS)}c"} <= conditions
    for row in doc["persistence"]:
        if row["p_same_sign"] is None:
            continue
        assert 0.0 <= row["p_same_sign"] <= 1.0
        assert row["ci_lo"] <= row["p_same_sign"] <= row["ci_hi"], row["condition"]


def test_scatter_points_are_prices_from_the_recorded_set(doc):
    pts = doc["scatter"]["points"]
    assert pts, "scatter is empty"
    for p in pts:
        assert 0.0 <= p["y"] <= 100.0
        assert p["x"] >= 0.0
        assert p["y_"] in (0, 1)
        assert p["t"], "every plotted point must name its market"


def test_builder_is_deterministic(doc):
    again = build_time_price()
    a = {k: v for k, v in doc.items() if k != "generated_at"}
    b = {k: v for k, v in again.items() if k != "generated_at"}
    assert a == b


# ------------------------------------------------------------------ wiring

def test_page_and_javascript_exist_and_are_wired():
    html = PAGE.read_text(encoding="utf-8")
    assert 'assets/js/time_price.js' in html
    assert 'id="scatter"' in html
    assert "time_price.json" in JS.read_text(encoding="utf-8")
    # every section anchor referenced by the page body is present
    for anchor in ("tbl-close", "tbl-cal", "tbl-move", "tbl-liq", "tbl-persist",
                   "tbl-power", "coverage-kv", "notes-list", "verdict-banner",
                   "sources-list", "tp-stats", "tp-banner"):
        assert f'id="{anchor}"' in html, anchor


def test_nav_links_to_the_page():
    nav = SITE_JS.read_text(encoding="utf-8")
    assert '["time-price.html", "Time × price study"]' in nav


def test_page_does_not_promise_a_bet():
    html = PAGE.read_text(encoding="utf-8").lower()
    for phrase in ("guaranteed", "risk-free", "sure thing"):
        assert phrase not in html
    assert "not betting advice" in html or "not a pick" in html
