from scripts.price_time_92c2b998 import summarize


def row(t, price, ticker='KXTEST-A', **kwargs):
    return {'ticker': ticker, 'ts': t, 'last': price, **kwargs}


def test_observation_changes_and_source():
    out = summarize([row('2026-01-01T00:00:00Z', 30), row('2026-01-01T00:02:00Z', 40)])
    assert out['gap_buckets']['<=5m']['jumps_10c_or_more'] == 1
    assert out['pairs'][0]['gap_seconds'] == 120
    assert out['pairs'][0]['source_url'].endswith('/KXTEST-A')


def test_bad_inputs_and_duplicate_times_fail_closed():
    out = summarize([row('2026-01-01T00:00:00Z', 30), row('2026-01-01T00:00:00Z', 31),
                     row('2026-01-01T00:01:00', 40), row('2026-01-01T00:02:00Z', None),
                     row('2026-01-01T00:03:00Z', 101), row('2026-01-01T00:04:00Z', 20, ticker='../unsafe')])
    assert out['pairs'] == []
    assert out['excluded']['duplicate_timestamp_observations_excluded'] == 2
    assert out['excluded']['invalid_or_missing_ticker_time_last'] == 4


def test_order_and_truncation_are_observable():
    out = summarize([row('2026-01-01T00:10:00+00:00', 11, snapshot_truncated=True),
                     row('2026-01-01T00:00:00Z', 30)])
    assert out['pairs'][0]['change_cents'] == -19
    assert out['pairs'][0]['either_snapshot_truncated'] is True
    assert out['gap_buckets']['<=30m']['pairs'] == 1
