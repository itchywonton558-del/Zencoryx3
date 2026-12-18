import hashlib
import json
from scripts.capture_price_time_92c2b998 import BASE, SERIES, capture, run


def mk(body, status=200):
    text = json.dumps(body)
    return {'url': BASE + '/test', 'requested_at': '2026-01-01T00:00:00Z',
            'retrieved_at': '2026-01-01T00:00:01Z', 'http_status': status,
            'sha256': hashlib.sha256(text.encode()).hexdigest(), 'body_utf8': text, 'error': None}, body


def test_capture_bounded_and_market_paths_validated():
    calls = []
    def fake(path):
        calls.append(path)
        if path.startswith('/markets?'):
            return mk({'markets': [{'ticker': 'A-1'}, {'ticker': '../unsafe'}, {'ticker': 'A-1'}, {'ticker': 'B'}], 'cursor': 'more'})
        return mk({'orderbook_fp': {'yes_dollars': [['0.50', '10.00']]}})
    out = capture(fake)
    assert len(calls) == len(SERIES) * 2
    assert len([x for x in out if x['kind'] == 'orderbook']) == len(SERIES)
    assert all('../' not in path for path in calls)
    assert json.loads(out[0]['body_utf8'])['cursor'] == 'more'


def test_capture_records_failures_and_preserves_raw_hash():
    def fake(path):
        if path.startswith('/markets?'):
            return mk({'markets': [{'ticker': 'KXTEST'}]})
        return {'url': BASE + path, 'requested_at': 't1', 'retrieved_at': 't2', 'http_status': 429,
                'sha256': None, 'body_utf8': None, 'error': 'http_error'}, None
    out = run(fake, samples=2, interval=0, sleeper=lambda _: None)
    assert out['usable'] and len(out['frames']) == 2
    listing, book = out['frames'][0]['records'][:2]
    assert hashlib.sha256(listing['body_utf8'].encode()).hexdigest() == listing['sha256']
    assert book['http_status'] == 429 and book['body_utf8'] is None


def test_empty_failure_never_reports_success():
    def fail(path):
        return {'url': BASE + path, 'requested_at': 't', 'retrieved_at': 't', 'http_status': 503,
                'sha256': None, 'body_utf8': None, 'error': 'http_error'}, None
    out = run(fail, samples=1, interval=0)
    assert not out['usable']
    assert len(out['frames'][0]['records']) == len(SERIES)
