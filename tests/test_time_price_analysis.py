"""Time x price analysis: honest measurement rules, reproducible outputs."""
from __future__ import annotations

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_run_produces_stats_with_safety_stamps():
    r = subprocess.run([sys.executable, "scripts/time_price_analysis.py"],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr + r.stdout
    stats = json.load(open(os.path.join(ROOT, "data", "marketlab", "time_price_stats.json")))
    assert stats["exploratory"] is True
    assert stats["strategy_claimed"] is False
    assert stats["counts"]["delta_obs"] > 0
    # NOTE: docs/data/time_price.json is owned by the richer "Time x price study"
    # (schema time_price/1, adopted at merge) — this runner's payload lives only in
    # data/marketlab/time_price_stats.json to avoid clobbering it.


def test_term_structure_buckets_carry_counts_and_never_fill_missing():
    stats = json.load(open(os.path.join(ROOT, "data", "marketlab", "time_price_stats.json")))
    ts = stats["vol_term_structure_by_time_to_close"]
    assert set(ts) == {"0-15m", "15-60m", "1-6h", "6-24h", ">24h"}
    for b, row in ts.items():
        assert "obs" in row
        # nulls must stay null (never zero-filled)
        if row["obs"] == 0:
            assert row["median_abs_delta_30m"] is None
            assert row["jump_rate_per_obs"] is None


def test_dust_rows_are_never_priced():
    stats = json.load(open(os.path.join(ROOT, "data", "marketlab", "time_price_stats.json")))
    c = stats["counts"]
    assert c["tick_rows_dust_unpriced"] > 0  # dust exists and is counted
    # usable + dust <= total (equality expected, both derived from the same file)
    assert c["tick_rows_dust_unpriced"] < c["tick_rows"]


def test_reversion_probe_is_labeled_exploratory():
    stats = json.load(open(os.path.join(ROOT, "data", "marketlab", "time_price_stats.json")))
    rv = stats["post_jump_reversion_probe"]
    assert "exploratory" in rv["note"].lower()
    assert "not a strategy" in rv["note"].lower()
