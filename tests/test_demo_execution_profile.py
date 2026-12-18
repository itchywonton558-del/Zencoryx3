"""Offline tests for scripts/demo_execution_profile.py (no network, no orders)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import demo_execution_profile as dp  # noqa: E402


def _row(status, order="o1", settled=False, price=None, err=None):
    return {"status": status, "order": order, "settled": settled,
            "price_cents": price, "error": err, "strategy_id": "s"}


def test_fill_rate_excludes_rejected_and_unattempted():
    rows = [_row("filled", price=50), _row("settled", settled=True, price=60),
            _row("no_fill", settled=True), _row("rejected", err="HTTP None: mutations disabled"),
            _row("resting"), _row("no_fill", order=None)]
    out = dp.profile(rows)
    assert out["orders_attempted"] == 5
    assert out["rejected"] == 1
    assert out["fill_rate_denominator"] == 4
    assert out["fill_rate"] == 0.5


def test_no_fill_settled_flag_is_counted_separately_from_filled_settled():
    rows = [_row("no_fill", settled=True), _row("no_fill", settled=True),
            _row("settled", settled=True, price=40)]
    out = dp.profile(rows)
    assert out["filled_settled"] == 1
    assert out["settled_flag_true_rows"] == 3
    assert out["settled_flag_true_but_not_filled"] == 2


def test_error_classes_are_named_not_dropped():
    rows = [_row("rejected", err="HTTP None: order/account mutations disabled"),
            _row("no_fill", err='HTTP 404: {"error":{"code":"insufficient_shard_balance"}}'),
            _row("no_fill", err="HTTP 500: boom")]
    out = dp.profile(rows)
    assert out["error_classes"] == {"mutations_disabled": 1,
                                    "insufficient_shard_balance": 1, "other": 1}


def test_price_bands_only_use_filled_rows_and_keep_zero_counts():
    rows = [_row("filled", price=10), _row("settled", settled=True, price=100),
            _row("no_fill", price=None)]
    bands = {b["price_cents"]: b["n"] for b in dp.profile(rows)["filled_price_bands"]}
    assert bands == {"0-25": 1, "25-50": 0, "50-75": 0, "75-100": 1}


def test_no_attempts_gives_null_fill_rate_not_zero():
    out = dp.profile([_row("rejected", err="x")])
    assert out["fill_rate"] is None
