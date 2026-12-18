import json
from scripts.cadence_audit_9c5b1e9f import audit


def test_no_imputation_and_missing_sources(tmp_path):
    rows = [
        {'_meta': True},
        {'end_period_ts': 100, 'fetched_at': '1970-01-01T00:02:00Z', 'trade_close': None,
         'yes_bid_close': 60, 'yes_ask_close': 40, 'source_url': 'https://demo-api.kalshi.co/trade-api/v2/markets/candlesticks'},
        {'end_period_ts': 200, 'fetched_at': '1970-01-01T00:02:00Z', 'trade_close': 0,
         'yes_bid_close': None, 'yes_ask_close': 100},
        {'end_period_ts': 200, 'fetched_at': 'bad', 'trade_close': 101},
    ]
    (tmp_path / 'x.jsonl').write_text('\n'.join(json.dumps(r) for r in rows))
    report = audit(tmp_path)
    c = report['counts']
    assert c['candles'] == 3 and c['missing_trade_close'] == 1
    assert c['invalid_trade_close'] == 1 and c['crossed_closes'] == 1
    assert c['period_end_after_fetch'] == 1 and c['invalid_fetch_time'] == 1
    assert c['duplicate_timestamp_pairs'] == 1 and c['missing_or_unrecognized_source'] == 2
    assert report['gap_buckets_seconds']['over_1_to_60_min'] == 1


def test_empty_directory_is_not_data(tmp_path):
    assert audit(tmp_path)['counts'] == {}
