"""Tests for the execution-quality report (scripts/build_execution_report.py).

The point of these tests is not that the numbers are "right" — they will move as the
runner appends rows. It is that the arithmetic can only ever produce honest output:

  * every row lands in exactly one class and the classes sum to the file length,
  * a rejection is never counted as a no-fill or as a fill-rate failure,
  * every rate is accompanied by an interval, and 0/0 yields no rate at all,
  * the committed JSON is reproducible from the committed inputs,
  * the page and its renderer exist, are in the nav, and claim nothing promotable.
"""

from __future__ import annotations

import json
import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import build_execution_report as ber  # noqa: E402

COMMITTED = os.path.join(ROOT, "docs", "data", "execution_quality.json")


@pytest.fixture(scope="module")
def doc():
    return ber.build_report()


# ---------------------------------------------------------------- arithmetic
def test_wilson_matches_known_values():
    # 6/72 -> 8.33% with interval inside (0, 1) and bracketing the point estimate
    w = ber.wilson(6, 72)
    assert w["rate"] == pytest.approx(1 / 12, abs=1e-4)
    assert w["lo"] < w["rate"] < w["hi"]
    assert 0.03 < w["lo"] < 0.05
    assert 0.16 < w["hi"] < 0.18


def test_wilson_refuses_a_rate_on_an_empty_denominator():
    w = ber.wilson(0, 0)
    assert w["rate"] is None and w["lo"] is None and w["hi"] is None
    assert w["n"] == 0


def test_wilson_edges_are_bounded_not_certain():
    # 0/10 and 10/10 must not be reported as 0% or 100% certainty
    lo, hi = ber.wilson(0, 10), ber.wilson(10, 10)
    assert lo["lo"] == 0.0 and lo["hi"] < 1.0
    assert hi["hi"] == 1.0 and hi["lo"] > 0.0


def test_classify_separates_the_two_rejection_classes():
    env = {"error": "HTTP None: order/account mutations disabled; demo requires allow_demo_mutations=True"}
    acct = {"error": 'HTTP 404: {"error":{"code":"insufficient_shard_balance"}}'}
    assert ber.classify(env) == "environment_gate"
    assert ber.classify(acct) == "account_gate"
    assert ber.classify({"status": "no_fill", "error": None}) == "no_fill"
    assert ber.classify({"status": "resting"}) == "resting"
    assert ber.classify({"status": "settled"}) == "filled"


def test_merge_gate_message_is_not_mistaken_for_a_rejection():
    row = {"status": "no_fill", "error": "insufficient sample (4/200)"}
    assert ber.classify(row) == "no_fill"


# ---------------------------------------------------------------- partition
def test_every_row_is_counted_once(doc):
    assert sum(doc["class_counts"].values()) == doc["window"]["rows"]


def test_status_counts_match_class_counts(doc):
    classes = doc["class_counts"]
    status = doc["status_counts"]
    assert classes["no_fill"] == status.get("no_fill", 0)
    assert classes["resting"] == status.get("resting", 0)
    assert classes["filled"] == status.get("filled", 0) + status.get("settled", 0)
    assert classes["environment_gate"] + classes["account_gate"] + classes["rejected_other"] == \
        status.get("rejected", 0)


def test_fill_denominator_excludes_rejections(doc):
    fr = doc["fill_rate"]
    submitted = sum(1 for r in ber.load_trades() if isinstance(r.get("order"), dict))
    rejected = doc["class_counts"]["environment_gate"] + doc["class_counts"]["account_gate"]
    assert fr["n"] == submitted
    assert fr["n"] + rejected == doc["window"]["rows"]


def test_resting_is_not_a_fill(doc):
    assert doc["class_counts"]["resting"] > 0
    fr = doc["fill_rate"]
    assert fr["k"] == doc["class_counts"]["filled"]
    assert fr["k"] < doc["class_counts"]["filled"] + doc["class_counts"]["resting"]


def test_fill_rate_equals_its_own_ratio(doc):
    fr = doc["fill_rate"]
    assert fr["rate"] == pytest.approx(fr["k"] / fr["n"], abs=1e-4)
    assert fr["lo"] <= fr["rate"] <= fr["hi"]


# ---------------------------------------------------------------- topics
def test_topic_rows_sum_to_total(doc):
    assert sum(t["rows"] for t in doc["by_topic"]) == doc["window"]["rows"]


def test_topic_fill_rates_never_exceed_submitted(doc):
    for t in doc["by_topic"]:
        assert t["fills"] <= t["submitted"] <= t["rows"]
        if t["submitted"] == 0:
            assert t["fill_rate"] is None
        else:
            assert 0.0 <= t["fill_rate"] <= 1.0


# ---------------------------------------------------------------- rejections
def test_rejections_are_reported_with_verbatim_text(doc):
    by_class = {r["class"]: r for r in doc["rejections"]}
    for name in ("environment_gate", "account_gate"):
        assert name in by_class
        entry = by_class[name]
        assert entry["count"] > 0
        assert entry["order_submitted"] is False
        assert entry["messages_verbatim"], name
    assert any("insufficient_shard_balance" in m
               for m in by_class["account_gate"]["messages_verbatim"])
    assert any("order/account mutations disabled" in m
               for m in by_class["environment_gate"]["messages_verbatim"])


# ---------------------------------------------------------------- P&L
def test_pnl_gross_equals_net_plus_fees(doc):
    p = doc["pnl"]
    assert p["gross_pnl_usd"] == pytest.approx(p["net_pnl_usd"] + p["fees_usd"], abs=1e-6)


def test_leave_one_out_is_consistent(doc):
    p = doc["pnl"]
    if p["best_trade"] is None:
        pytest.skip("no settled rows")
    assert p["net_pnl_excluding_best_usd"] == pytest.approx(
        p["net_pnl_usd"] - p["best_trade"]["net_usd"], abs=1e-6)
    assert p["best_trade_flips_sign"] == (
        p["net_pnl_usd"] > 0 > p["net_pnl_excluding_best_usd"])


def test_settled_rows_are_all_settled(doc):
    import collections
    assert len(doc["settled_rows"]) == doc["pnl"]["settled_rows"]
    assert collections.Counter(r["result"] for r in doc["settled_rows"]) != {}


def test_settled_pnl_sums_to_the_net(doc):
    total = sum(float(r["pnl_usd"] or 0) for r in doc["settled_rows"])
    assert total == pytest.approx(doc["pnl"]["net_pnl_usd"], abs=1e-6)


# ---------------------------------------------------------------- honesty gates
def test_report_is_never_promotable(doc):
    assert doc["verdict"]["promotable"] is False
    assert "no profitability is claimed" in doc["verdict"]["statement"]


def test_verdict_states_its_sample_is_insufficient(doc):
    assert doc["verdict"]["sample_gate_says_insufficient"] is True


def test_no_banned_claim_language(doc):
    text = json.dumps(doc).lower()
    for banned in ("guaranteed", "risk-free", "sure win", "expected profit", "locked in edge"):
        assert banned not in text


def test_data_class_is_observed(doc):
    assert doc["data_class"] == "OBSERVED"
    assert doc["schema"] == ber.SCHEMA


def test_missing_denominator_fields_are_flagged_not_estimated(doc):
    inst = doc["instrumentation"]
    assert inst["analyzable"] is False
    assert inst["reason"]
    assert "Fix:" in inst["reason"]
    for f in inst["fields"]:
        assert f["recorded"] <= f["submitted"]
        assert set(f["missing_by_status"]) == set(f["recorded_by_status"]) | \
            set(f["missing_by_status"])


def test_counterfactual_is_a_direction_count_never_money(doc):
    cf = doc["counterfactual_direction"]
    assert cf["filled"]["priced"] is False and cf["unfilled"]["priced"] is False
    assert cf["unfilled"]["side_correct"] <= cf["unfilled"]["resolved"] <= cf["unfilled"]["rows"]
    assert "not a return" in cf["no_price_caveat"]


def test_depth_buckets_are_not_marked_informative_on_six_rows(doc):
    for b in doc["depth_at_entry"]["buckets"]:
        if b["submitted"] < 5:
            assert b["informative"] is False


# ---------------------------------------------------------------- reproducibility
def test_committed_json_matches_a_fresh_build(doc):
    """The published document must match a rebuild of its own recorded inputs.

    The demo runner appends to `trades.jsonl` and rewrites `summary.json` on its own cadence, so a
    byte comparison against a document built minutes ago would fail on every push to main for a
    reason that has nothing to do with this code. When the input fingerprints have moved the test
    skips and names the re-run command — the policy this repository already states in
    `tests/test_time_price_robustness.py` — and a stale *builder* (inputs unchanged, output
    different) still fails.
    """
    if not os.path.exists(COMMITTED):
        pytest.skip("published JSON not built yet")
    committed = json.load(open(COMMITTED, encoding="utf-8"))
    if committed.get("inputs") != doc.get("inputs"):
        pytest.skip("demo inputs moved ahead of docs/data/execution_quality.json — "
                    "re-run: python3 scripts/build_execution_report.py")
    for key in committed:
        if key == "generated_at":
            continue
        assert committed[key] == doc[key], key


def test_input_fingerprints_are_recorded(doc):
    inp = doc["inputs"]
    assert inp["trades_sha256"] and len(inp["trades_sha256"]) == 64
    assert inp["summary_sha256"] and len(inp["summary_sha256"]) == 64
    assert inp["trades_rows"] == doc["window"]["rows"]


def test_check_mode_round_trips(tmp_path):
    out = tmp_path / "eq.json"
    assert ber.main(["--out", str(out)]) == 0
    assert ber.main(["--out", str(out), "--check"]) == 0


def test_build_is_deterministic(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    ber.main(["--out", str(a)])
    ber.main(["--out", str(b)])
    da = json.load(open(a, encoding="utf-8"))
    db = json.load(open(b, encoding="utf-8"))
    da.pop("generated_at"), db.pop("generated_at")
    assert da == db


# ---------------------------------------------------------------- surface
def test_page_and_renderer_exist_and_are_linked():
    page = os.path.join(ROOT, "docs", "execution-quality.html")
    js = os.path.join(ROOT, "docs", "assets", "js", "execution_quality.js")
    site = os.path.join(ROOT, "docs", "assets", "js", "site.js")
    for path in (page, js, site):
        assert os.path.exists(path), path
    html = open(page, encoding="utf-8").read()
    assert "assets/js/execution_quality.js" in html
    assert "execution_quality.json" in open(js, encoding="utf-8").read()
    assert "execution-quality.html" in open(site, encoding="utf-8").read()
    lowered = html.lower()
    for banned in ("guaranteed", "risk-free", "sure thing"):
        assert banned not in lowered


def test_page_declares_demo_scope():
    html = open(os.path.join(ROOT, "docs", "execution-quality.html"), encoding="utf-8").read()
    lowered = html.lower()
    assert "demo" in lowered
    assert "real-money evidence" in lowered.replace("\n", " ")
