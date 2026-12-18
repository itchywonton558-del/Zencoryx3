#!/usr/bin/env python3
"""Bounded, public-only Kalshi demo snapshots; preserves raw payload provenance.

Polling times are request times, not trade times. No credentials, trading or P&L.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = 'https://external-api.demo.kalshi.co/trade-api/v2'
SERIES = ('KXNBAPTS', 'KXNFLGAME', 'KXNCAAFGAME', 'KXNCAABGAME', 'KXNCAAWBGAME')
TICKER = re.compile(r'^[A-Za-z0-9_-]{1,200}$')
MAX_BYTES = 2_000_000


def now():
    return datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')


def fetch(path):
    """Only predetermined relative paths to the demo market API are used."""
    url = BASE + path
    started = now()
    status, raw, error = None, b'', None
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'zencoryx-public-capture/1.0', 'Accept': 'application/json'})
        with urllib.request.urlopen(req, timeout=6) as response:
            status = response.status
            raw = response.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raw, error = b'', 'response_too_large'
    except urllib.error.HTTPError as exc:
        status, error = exc.code, 'http_error'
    except (urllib.error.URLError, TimeoutError, OSError):
        error = 'transport_error'
    decoded, text = None, None
    if raw:
        try:
            text = raw.decode('utf-8')
            decoded = json.loads(text)
        except (ValueError, UnicodeDecodeError):
            text, error = None, 'invalid_json'
    return {'url': url, 'requested_at': started, 'retrieved_at': now(),
            'http_status': status, 'sha256': hashlib.sha256(raw).hexdigest() if raw else None,
            'body_utf8': text, 'error': error}, decoded


def capture(fetcher=fetch, *, limit_per_series=3):
    records = []
    for series in SERIES:
        listing, payload = fetcher(f'/markets?series_ticker={series}&status=open&limit={limit_per_series}')
        records.append({'kind': 'market_listing', 'series': series, **listing})
        if not isinstance(payload, dict) or not isinstance(payload.get('markets'), list):
            continue
        # A nonempty cursor signals more results; selected rows are not a random sample.
        seen = set()
        for market in payload['markets'][:limit_per_series]:
            if not isinstance(market, dict):
                continue
            ticker = market.get('ticker')
            if not isinstance(ticker, str) or not TICKER.fullmatch(ticker) or ticker in seen:
                continue
            seen.add(ticker)
            book, _ = fetcher(f'/markets/{ticker}/orderbook?depth=10')
            records.append({'kind': 'orderbook', 'series': series, 'ticker': ticker, **book})
    return records


def follow(tracked, fetcher=fetch):
    """Re-read the initially selected tickers, even if they leave the open listing.

    Errors and unavailable/settled orderbooks are recorded, never carried forward.
    This only follows markets within this run; it does not guarantee resolution.
    """
    records = []
    for series, ticker in tracked:
        market, _ = fetcher(f'/markets/{ticker}')
        records.append({'kind': 'market_detail', 'series': series, 'ticker': ticker, **market})
        book, _ = fetcher(f'/markets/{ticker}/orderbook?depth=10')
        records.append({'kind': 'orderbook', 'series': series, 'ticker': ticker, **book})
    return records


def run(fetcher=fetch, *, samples=3, interval=30, sleeper=time.sleep):
    if not 1 <= samples <= 10 or not 0 <= interval <= 300:
        raise ValueError('samples/interval outside safe limits')
    initial = capture(fetcher)
    tracked = [(r['series'], r['ticker']) for r in initial if r['kind'] == 'orderbook']
    frames = [{'sample': 1, 'records': initial}]
    for i in range(1, samples):
        sleeper(interval)
        frames.append({'sample': i + 1, 'records': follow(tracked, fetcher)})
    # Success means at least one valid listing; it does not imply any particular
    # market, orderbook, pair, trade, or resolution was observed.
    usable = any(r['kind'] == 'market_listing' and r['http_status'] == 200 and
                 r['error'] is None and isinstance(json.loads(r['body_utf8']), dict) and
                 isinstance(json.loads(r['body_utf8']).get('markets'), list)
                 for r in initial if r['body_utf8'])
    return {'schema': 'demo_quote_capture/1', 'generated_at': now(), 'venue': 'kalshi_demo',
            'data_class': 'PUBLIC_API_CAPTURE', 'samples_requested': samples,
            'interval_seconds': interval, 'series_requested': list(SERIES),
            'selection': 'first up to 3 open markets returned per requested series in the first sample; followed only within this run; not representative',
            'tracked_markets': [{'series': series, 'ticker': ticker} for series, ticker in tracked],
            'warning': 'Request times are not exchange trade times; response and orderbook retrievals are not atomic. Raw source fields have not been independently verified.',
            'usable': usable, 'frames': frames}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--samples', type=int, default=3)
    p.add_argument('--interval', type=int, default=30)
    args = p.parse_args()
    result = run(samples=args.samples, interval=args.interval)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return 0 if result['usable'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
