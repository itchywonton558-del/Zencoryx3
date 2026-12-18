from scripts.price_kind_audit_9c5b1e9f import inspect_series, price_kind


def test_kinds_mirror_priority():
    assert price_kind({'last': 50, 'trade_close': 55, 'yes_bid': 40, 'yes_ask': 60}) == 'last'
    assert price_kind({'last': 0, 'trade_close': 55}) == 'trade_close'
    assert price_kind({'yes_bid': 40, 'yes_ask': 60}) == 'midpoint'
    assert price_kind({'yes_ask': 50}) is None


def test_cross_kind_threshold_and_time_window():
    data = {'T': [
        {'ts': '2026-12-18T12:00:00Z', 'last': 40},
        {'ts': '2026-12-18T12:01:00Z', 'yes_bid': 50, 'yes_ask': 60},
        {'ts': '2026-12-18T12:01:00Z', 'trade_close': 70},
        {'ts': '2026-12-18T16:00:00Z', 'trade_close': 20},
    ]}
    result = inspect_series(data)
    assert result['counts'] == {'eligible_pairs': 1, 'different_kind_pairs': 1,
                                'threshold_pairs': 1, 'different_kind_threshold_pairs': 1,
                                'nonpositive_gap_pairs': 1, 'over_window_pairs': 1}
    assert result['transitions'] == {'last->midpoint': 1}
