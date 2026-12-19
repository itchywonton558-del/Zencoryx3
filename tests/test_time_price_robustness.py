"""time–price robustness study: unit maths, fail-closed behaviour, and the published contract.

The study (scripts/time_price_robustness.py -> docs/data/time_price_robustness.json) is purely
descriptive over two committed inputs, so these tests pin three things:

1. the statistics are computed correctly (hand-checked and scipy cross-checked
   reference values — scipy was used only during development, it is not a test
   dependency);
2. missing data is counted, never imputed;
3. the published document and page honour the no-hallucination contract:
   inputs hashed, sources on allowlisted https hosts, blanks stay blank.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "time_price_robustness.py"
sys.path.insert(0, str(ROOT))


def _load():
    spec = importlib.util.spec_from_file_location("time_price_robustness", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


S = _load()


def _row(ticker="T1", topic="KXNBASPREAD", ts="2026-12-17T12:00:00Z",
         close="2026-12-18T12:00:00Z", bid=50, ask=52, size=10.0, title="x"):
    return {
        "ts": datetime.fromisoformat(ts.replace("Z", "+00:00")),
        "close": datetime.fromisoformat(close.replace("Z", "+00:00")),
        "ttc": (datetime.fromisoformat(close.replace("Z", "+00:00"))
                - datetime.fromisoformat(ts.replace("Z", "+00:00"))).total_seconds() / 60.0,
        "mid": None if bid is None or ask is None else (bid + ask) / 2.0,
        "spread": None if bid is None or ask is None else ask - bid,
        "size": size,
        "ticker": ticker,
        "topic": topic,
        "title": title,
        "bid_present": bid is not None,
        "ask_present": ask is not None,
    }


# ---------------------------------------------------------------- unit maths

def test_bucket_labels_include_post_close():
    assert S.bucket_label(5) == "0-10 min"
    assert S.bucket_label(30) == "10-60 min"
    assert S.bucket_label(120) == "1-4 h"
    assert S.bucket_label(600) == "4-24 h"
    assert S.bucket_label(2880) == ">24 h"
    assert S.bucket_label(-1) == "post-close"


def test_pairs_jump_threshold_is_exactly_10_cents():
    a = _row(ts="2026-12-17T12:00:00Z", bid=50, ask=52)   # mid 51
    b = _row(ts="2026-12-17T12:30:00Z", bid=60, ask=62)   # mid 61 -> +10c
    pairs = S.build_pairs([a, b])
    assert len(pairs) == 1
    p = pairs[0]
    assert p["gap_min"] == 30.0
    assert p["abs_delta_c"] == 10.0
    assert p["jump"] is True                      # >= 10c counts as a jump
    assert p["rate_c_per_hour"] == pytest.approx(20.0)   # 10c in 0.5h
    assert p["hour_utc"] == 12
    # one cent less is not a jump
    c = _row(ts="2026-12-17T12:30:00Z", bid=59, ask=61)   # mid 60 -> +9c
    assert S.build_pairs([a, c])[0]["jump"] is False


def test_missing_book_is_counted_not_imputed():
    import tempfile
    payload = [
        {"ts": "2026-12-17T12:00:00Z", "ticker": "T1", "topic": "KXNBASPREAD",
         "yes_bid": None, "yes_ask": 52, "close_time": "2026-12-18T12:00:00Z",
         "yes_ask_size": 5, "title": "x"},
        {"ts": "2026-12-17T12:00:00Z", "ticker": "T2", "topic": "KXNBASPREAD",
         "yes_bid": 50, "yes_ask": 52, "close_time": "2026-12-18T12:00:00Z",
         "yes_ask_size": 7, "title": "y"},
    ]
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
        for r in payload:
            f.write(json.dumps(r) + "\n")
        path = f.name
    try:
        rows, meta = S.load_ticks(path)
    finally:
        os.unlink(path)
    assert len(rows) == 2
    assert rows[0]["spread"] is None and rows[0]["mid"] is None   # never invented
    assert rows[1]["spread"] == 2.0 and rows[1]["mid"] == 51.0
    assert meta["missing_field_counts"]["yes_bid_null"] == 1


def test_spearman_matches_hand_checked_reference():
    # rho = 1 - 6*sum(d^2)/(n*(n^2-1)) = 1 - 24/120 = 0.8
    res = S._spearman([1.0, 2, 3, 4, 5], [2.0, 1, 4, 3, 5])
    assert res["rho"] == pytest.approx(0.8, abs=1e-9)
    # scipy.stats.spearmanr on the same data: p = 0.10408803866182788
    assert res["p_two_sided"] == pytest.approx(0.104088, rel=1e-5)
    assert res["significant_at_0.05"] is False


def test_spearman_p_keeps_tiny_values():
    # Reference: rho = 0.24, n = 17836 -> p = 4.4840437110496724e-232
    # (scipy.stats.t.sf, cross-checked during development).
    t = 0.24 * ((17836 - 2) / (1 - 0.24 ** 2)) ** 0.5
    df = float(17836 - 2)
    p = S._betai(df / 2.0, 0.5, df / (df + t * t))
    assert p == pytest.approx(4.4840437110496724e-232, rel=1e-8)
    # the rounding used for published p must not collapse such a value to 0.0
    assert float(f"{p:.6g}") > 0


def test_spearman_with_ties_matches_scipy():
    # seed-7 tie dataset (numpy default_rng(7), the generator used for the
    # cross-check); scipy.stats.spearmanr -> 0.7113401232705788,
    # p = 2.7362265725458297e-78.
    import numpy as np
    rng = np.random.default_rng(7)
    xs = [float(v) for v in rng.integers(0, 20, 500)]
    ys = [x * 0.5 + float(rng.integers(0, 10)) for x in xs]
    res = S._spearman(xs, ys)
    assert res["rho"] == pytest.approx(0.7113, abs=5e-4)
    assert res["p_two_sided"] == pytest.approx(2.7362265725458297e-78, rel=1e-4)


def test_spearman_too_small_sample_fails_closed():
    res = S._spearman([1.0, 2.0], [1.0, 2.0])
    assert res["rho"] is None and res["p_two_sided"] is None


# ------------------------------------------------------- convergence maths

def test_convergence_scores_only_verified_results_with_a_book():
    rows = [
        _row(ticker="A", ts="2026-12-17T10:00:00Z", close="2026-12-17T12:00:00Z",
             bid=40, ask=42),                       # mid 41 -> 0.41, first
        _row(ticker="A", ts="2026-12-17T11:30:00Z", close="2026-12-17T12:00:00Z",
             bid=70, ask=72),                       # mid 71 -> 0.71, last
        _row(ticker="B", ts="2026-12-17T10:00:00Z", close="2026-12-17T12:00:00Z",
             bid=None, ask=None),                   # no two-sided book
    ]
    resolutions = {
        "A": {"result": "yes", "verified": True,
              "close_time": "2026-12-17T12:00:00Z",
              "source_url": "https://demo-api.kalshi.co/trade-api/v2/markets/A"},
        "B": {"result": "yes", "verified": True,
              "close_time": "2026-12-17T12:00:00Z",
              "source_url": "https://demo-api.kalshi.co/trade-api/v2/markets/B"},
        "C": {"result": None, "verified": False,
              "close_time": "2026-12-17T12:00:00Z"},
    }
    cv = S.convergence(rows, resolutions)
    assert cv["n_resolved_markets_in_input"] == 3
    assert cv["n_eligible"] == 1
    assert cv["skip_reasons"] == {
        "no_observation_with_a_two_sided_book": 1,
        "no_official_result_or_unverified": 1,
    }
    assert cv["brier_first_observation"] == pytest.approx((0.41 - 1) ** 2, abs=1e-4)
    assert cv["brier_last_observation"] == pytest.approx((0.71 - 1) ** 2, abs=1e-4)
    assert cv["resolution_source_url_count"] == 1


def test_confounds_counts_are_derived_not_asserted():
    rows = [
        _row(ticker="F1", topic="KXUSDZARAH",
             ts="2026-12-17T11:55:00Z", close="2026-12-17T12:00:00Z"),  # 5 min out
        _row(ticker="N1", topic="KXNBASPREAD",
             ts="2026-12-17T12:00:00Z", close="2026-12-19T12:00:00Z"),  # 48 h out
    ]
    cf = S.confounds(rows)
    assert cf["observations_within_60min_of_close"] == 1
    assert cf["within_60min_non_sports_share"] == 1.0     # FX row is not in the cut
    assert cf["sports_cut_observations"] == 1
    assert cf["sports_cut_observations_within_24h_of_close"] == 0


# ------------------------------------------------- published-document contract

@pytest.fixture(scope="module")
def doc():
    path = ROOT / "docs" / "data" / "time_price_robustness.json"
    if not path.exists():
        pytest.skip("time_price_robustness.json not built")
    return json.loads(path.read_text(encoding="utf-8"))


def test_document_matches_a_fresh_build():
    """The published document must match a rebuild of its own recorded inputs.

    If the inputs have moved on since the document was built (the snapshot jobs
    update ticks.jsonl on their own cadence), the document is simply an older
    snapshot: that is reported as a skip with the exact re-run command, not as a
    failure that would block unrelated pipelines. A stale *script* — inputs
    unchanged, builder changed — still fails here.
    """
    doc_path = ROOT / "docs" / "data" / "time_price_robustness.json"
    if not doc_path.exists():
        pytest.skip("time_price_robustness.json not built")
    doc = json.loads(doc_path.read_text(encoding="utf-8"))
    for meta in doc.get("inputs", {}).values():
        path = ROOT / meta["path"]
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != meta["sha256"]:
            pytest.skip("inputs moved ahead of docs/data/time_price_robustness.json — "
                        "re-run: python3 scripts/time_price_robustness.py")
    assert S.main(["--check"]) == 0


def test_document_declares_its_data_class_and_inputs(doc):
    """The contract is always checked; the input hashes only while the inputs still match.

    The pinned SHA-256 values describe the snapshot the document was built from, and the
    capture jobs (``data_refresh.yml``, ``snapshot_watchdog.yml``) append to
    ``data/site/kalshi/ticks.jsonl`` on their own cadence, so an exact-hash assertion here
    re-fails on every push to main until the document is rebuilt. Its sibling
    ``test_document_matches_a_fresh_build`` already states the project's policy for that
    case — report a skip with the re-run command rather than failing an unrelated
    pipeline — so this test follows the same rule, while still pinning the fingerprint's
    shape and the append-only bound: a stale snapshot may lag the live input, never lead
    it. A document that dropped a field, or a path that no longer exists, still fails.
    """
    assert doc["data_class"] == "RECORDED-OBSERVATION"
    assert "not betting advice" in doc["note"]
    stale = []
    for key, meta in doc["inputs"].items():
        path = ROOT / meta["path"]
        assert path.exists(), meta["path"]
        digest = meta["sha256"]
        assert isinstance(digest, str) and len(digest) == 64 \
            and all(c in "0123456789abcdef" for c in digest), key
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            stale.append(meta["path"])
            if "rows" in meta:  # append-only input: an earlier snapshot may lag, never lead
                with path.open("rb") as fh:
                    assert meta["rows"] <= sum(1 for _ in fh), \
                        f"{key}: doc claims {meta['rows']} rows, input now has fewer"
    if stale:
        pytest.skip("inputs moved ahead of docs/data/time_price_robustness.json (" +
                    ", ".join(sorted(stale)) +
                    ") — re-run: python3 scripts/time_price_robustness.py")


def test_bucket_counts_sum_to_the_cut_total(doc):
    for cut, body in doc["cuts"].items():
        assert sum(b["n_observations"] for b in body["time_to_close"]) == body["n_observations"], cut
        assert sum(b["n_pairs"] for b in body["time_to_close"]) == body["n_pairs"], cut


def test_blank_metrics_stay_blank_when_there_is_no_data(doc):
    for cut in doc["cuts"].values():
        for b in cut["time_to_close"]:
            metric_keys = ("median_spread_c", "median_extremity_c", "median_abs_delta_c",
                           "median_rate_c_per_hour", "jump_rate", "jump_rate_short_gap",
                           "degenerate_book_share", "median_yes_ask_size")
            if b["n_observations"] == 0:
                assert all(b[k] is None for k in metric_keys), b
            if b["median_spread_c"] is not None:
                assert b["n_with_book"] > 0
            if b["jump_rate"] is not None:
                assert b["n_pairs"] > 0


def test_liquidity_is_flagged_unverified(doc):
    cov = doc["coverage"]
    assert cov["liquidity_field_verified"] is False
    assert cov["no_ask_size_populated"] == 0
    # the non-integer size values are published as a count, not explained away
    assert cov["yes_ask_size_non_integer"] >= 0


def test_every_published_source_is_https_on_an_allowlisted_host(doc):
    allowed = {"external-api.demo.kalshi.co", "demo-api.kalshi.co",
               "docs.kalshi.com", "kalshi.com", "pro.kalshi.com"}
    urls = [s["url"] for s in doc["sources"]]
    for meta in doc["inputs"].values():
        urls.append(meta["captured_from"])
    for url in urls:
        assert url.startswith("https://"), url
        host = url.split("/")[2]
        assert host in allowed, url
        assert all(s["fetched_this_session"] is False for s in doc["sources"])


def test_convergence_publishes_skip_reasons_and_sources(doc):
    cv = doc["convergence_and_calibration"]
    assert cv["n_eligible"] + cv["n_skipped"] == cv["n_resolved_markets_in_input"]
    assert sum(cv["skip_reasons"].values()) == cv["n_skipped"]
    for url in cv["resolution_source_url_sample"]:
        assert url.startswith("https://demo-api.kalshi.co/trade-api/v2/markets/")


def test_no_secret_material_in_the_published_document(doc):
    blob = json.dumps(doc)
    assert "BEGIN PRIVATE KEY" not in blob
    assert "MC4CAQAwBQYDK2Vw" not in blob


def test_confounds_section_states_the_near_close_gap(doc):
    cf = doc["confounds_and_robustness"]
    assert cf["sports_cut_observations_within_24h_of_close"] <= 5
    assert any("denser capture" in r for r in cf["reading"])
    # sensitivity and wave-level rows must be published next to the primary row
    names = [c["relationship"] for c in doc["correlations"]]
    assert any("sensitivity" in n for n in names)
    assert any(c["unit"] == "capture_wave" for c in doc["correlations"])


# ------------------------------------------------------------- page contract

def test_page_and_assets_exist_and_are_wired():
    page = (ROOT / "docs" / "time-price-robustness.html").read_text(encoding="utf-8")
    assert 'id="site-nav"' in page and 'id="page-footer"' in page
    assert 'src="assets/js/time_price_robustness.js"' in page
    assert 'href="assets/css/site.css"' in page
    js = (ROOT / "docs" / "assets" / "js" / "time_price_robustness.js").read_text(encoding="utf-8")
    assert "time_price_robustness.json" in js
    assert "Z.data(" in js


def test_nav_links_the_page_once():
    nav = (ROOT / "docs" / "assets" / "js" / "site.js").read_text(encoding="utf-8")
    assert nav.count('["time-price-robustness.html"') == 1


def test_page_renders_in_jsdom():
    """Behavioural smoke: the page must render tables without a JS error."""
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node unavailable")
    probe = subprocess.run(
        ["node", "-e", "import('jsdom').then(()=>process.exit(0)).catch(()=>process.exit(1))"],
        cwd=str(ROOT), capture_output=True)
    if probe.returncode != 0:
        pytest.skip("jsdom not installed")
    out = subprocess.run(["node", "tools/smoke_pages.mjs", "time-price-robustness.html"],
                         cwd=str(ROOT), capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "time-price-robustness.html" in out.stdout
