#!/usr/bin/env python3
"""Describe changes between observed Kalshi snapshots, not trading returns.

Input is the existing demo snapshot JSONL in cents. Times are observation times,
not execution times. No network requests, orders, or inferred missing values.
"""
from __future__ import annotations
import argparse
import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

TICKER = re.compile(r'^[A-Za-z0-9_-]+$')
SOURCE = 'https://external-api.demo.kalshi.co/trade-api/v2/markets/'


def timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return dt.astimezone(timezone.utc) if dt.tzinfo is not None else None
    except ValueError:
        return None


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def summarize(rows):
    groups, flags = defaultdict(list), Counter()
    for row in rows:
        if not isinstance(row, dict):
            flags['invalid_row'] += 1
            continue
        ticker, ts, price = row.get('ticker'), timestamp(row.get('ts')), number(row.get('last'))
        if not isinstance(ticker, str) or not TICKER.fullmatch(ticker) or ts is None or price is None or not 0 <= price <= 100:
            flags['invalid_or_missing_ticker_time_last'] += 1
            continue
        groups[ticker].append((ts, price, row))
    buckets = defaultdict(lambda: {'pairs': 0, 'absolute_change_sum_cents': 0.0, 'jumps_10c_or_more': 0})
    details = []
    for ticker, items in sorted(groups.items()):
        items.sort(key=lambda x: x[0])
        # Conflicting or duplicate same-time observations cannot define a reliable sequence.
        by_time = defaultdict(list)
        for item in items:
            by_time[item[0]].append(item)
        cleaned = []
        for t, observations in sorted(by_time.items()):
            if len(observations) != 1:
                flags['duplicate_timestamp_observations_excluded'] += len(observations)
            else:
                cleaned.append(observations[0])
        for previous, current in zip(cleaned, cleaned[1:]):
            seconds = (current[0] - previous[0]).total_seconds()
            if seconds <= 0:
                continue
            change = current[1] - previous[1]
            bucket = '<=5m' if seconds <= 300 else '<=30m' if seconds <= 1800 else '<=6h' if seconds <= 21600 else '>6h'
            b = buckets[bucket]
            b['pairs'] += 1
            b['absolute_change_sum_cents'] += abs(change)
            b['jumps_10c_or_more'] += abs(change) >= 10
            details.append({'ticker': ticker, 'source_url': SOURCE + ticker,
                            'earlier_observed_at': previous[0].isoformat(),
                            'later_observed_at': current[0].isoformat(),
                            'gap_seconds': seconds, 'earlier_last_cents': previous[1],
                            'later_last_cents': current[1], 'change_cents': round(change, 4),
                            'either_snapshot_truncated': bool(previous[2].get('snapshot_truncated') or current[2].get('snapshot_truncated'))})
    result = {}
    for name, b in sorted(buckets.items()):
        result[name] = {'pairs': b['pairs'], 'mean_absolute_change_cents': round(b['absolute_change_sum_cents'] / b['pairs'], 4),
                        'jumps_10c_or_more': b['jumps_10c_or_more']}
    return {'input_rows': len(rows), 'valid_market_count': len(groups), 'excluded': dict(flags),
            'gap_buckets': result, 'pairs': details,
            'caveats': ['Last price may be stale; observation time is not trade time.',
                        'Repeated observations and selected markets are dependent; no causal or profitable strategy is established.',
                        'No bid/ask, fees, fill, execution or resolution is assumed.',
                        'Snapshot truncation means market coverage may be incomplete.']}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('input', type=Path, help='Observed snapshot JSONL')
    ap.add_argument('--output', type=Path, help='Optional JSON output; otherwise stdout')
    args = ap.parse_args()
    with args.input.open(encoding='utf-8') as f:
        rows = [json.loads(line) for line in f if line.strip()]
    text = json.dumps(summarize(rows), indent=2, sort_keys=True) + '\n'
    if args.output:
        args.output.write_text(text, encoding='utf-8')
    else:
        print(text, end='')


if __name__ == '__main__':
    main()
