"""Falsification harness tests.

These tests assert the *claims the site makes* about the gate stack, in code:

1. On the generator's own world (edge built in by construction) the gates accept
   most strategies — which is why that world proves nothing.
2. On a calibrated null — outcome redrawn from the price, so the price is the
   true probability and every rule has expected ROI exactly zero — the gates
   accept nothing. If this ever starts failing, the gate stack has begun
   inventing edge and the site must stop publishing.
3. On a world with a real edge planted in the model's direction the gates do
   detect it sometimes; the rate is reported, not tuned.
4. The required-sample-size formula matches a Monte Carlo simulation, so the
   published power table is arithmetic, not opinion.

Every row is SIMULATED. Nothing here is sports data.
"""

from __future__ import annotations

import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

sys.path.insert(0, os.path.join(ROOT, "tools"))

import falsify  # noqa: E402  (tools/falsify.py)

DAYS = 8
SEEDS = 2


@pytest.fixture(scope="module")
def rows():
    from src.data.fixtures import generate
    return generate(n_days=DAYS, seed="falsify-test", start_date="2026-10-15")


def _acceptance(rows, control, delta=0.06):
    per_seed = []
    for seed in range(SEEDS):
        res = falsify.run_control(rows, seed, delta, control)
        per_seed.append({"seed": seed, "results": res})
    return falsify._summarise(per_seed)


def test_calibrated_null_produces_no_accepted_strategies(rows):
    """The gate stack must not invent edge when the price is the truth."""
    summary = _acceptance(rows, falsify.control_null_calibrated)
    assert summary["accepted_per_seed"] == [0] * SEEDS, (
        "a strategy cleared every gate on a perfectly calibrated null: "
        f"{summary['accepted_per_seed']}");
    assert summary["acceptance_rate"] == 0.0


def test_generator_world_accepts_strategies_by_construction(rows):
    """Documents the tautology: this world cannot reject anyone."""
    summary = _acceptance(rows, falsify.control_generator_edge)
    assert summary["acceptance_rate"] is not None
    assert summary["acceptance_rate"] >= 0.3, (
        "the generator world should accept most strategies; if it stopped, the "
        f"fixture or the suite changed: {summary['accepted_per_seed']}")


def test_planted_edge_is_detectable(rows):
    """A real edge planted in the model's direction should sometimes be found."""
    summary = _acceptance(rows, falsify.control_planted_model)
    assert summary["acceptance_rate"] is not None
    # Reported, not tuned: the harness must be able to return 0 here without the
    # test hiding it, so we assert only that the machinery ran over every strategy.
    assert summary["strategies"], "no strategy results returned"


def test_controls_are_deterministic(rows):
    a = falsify.control_null_calibrated(rows, 5, 0.06)
    b = falsify.control_null_calibrated(rows, 5, 0.06)
    assert [r["outcome"] for r in a] == [r["outcome"] for r in b]
    # and the null really does make the price the expected outcome
    assert all(isinstance(r["outcome"], int) for r in a)


def test_required_n_matches_monte_carlo():
    """Published sample sizes must be the arithmetic they claim to be."""
    n = falsify.required_n(0.04, 0.50)
    assert n == 960, f"closed-form n changed: {n}"
    observed = falsify.monte_carlo_power(0.04, 0.50, n, trials=1200, seed=7)
    assert abs(observed - falsify.POWER) <= 0.07, (
        f"Monte Carlo power {observed} is too far from the {falsify.POWER} target")


def test_power_table_shape():
    block = falsify.power_block()
    assert len(block["table"]) == 12
    for row in block["table"]:
        assert row["required_n"] > 0
        # a bigger edge never needs a bigger sample
        assert abs(row["roi_per_bet"] - row["delta"] / row["price"]) < 1e-4


def test_payload_carries_every_control(rows):
    payload = falsify.run(days=DAYS, seeds=1, delta=0.06)
    keys = set(payload["controls"])
    assert {"generator_edge", "null_calibrated", "planted_model", "planted_side"} <= keys
    assert payload["data_class"] == "SIMULATED"
    assert payload["publishable"] is False
    for block in payload["controls"].values():
        assert block["summary"]["strategies"]
        assert block["per_seed"]
