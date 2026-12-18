"""Descriptive, non-trading audit of recorded candle timing and missing fields.

A candle timestamp is the period *end*, not the time of its last transaction.
This script never fills missing prices, creates signals, or infers executions.
"""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import json
import math

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / 'data/marketlab/candles'


def audit(directory: Path) -> dict:
    counts = Counter()
    gaps = Counter()
    urls = set()
    for path in sorted(directory.glob('*.jsonl')):
        counts['files'] += 1
        timestamps = []
        for line in path.read_text(encoding='utf-8').splitlines():
            try:
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError('non-object')
            except (ValueError, TypeError):
                counts['invalid_json_or_row'] += 1
                continue
            if row.get('_meta'):
                continue
            counts['candles'] += 1
            url = row.get('source_url')
            if isinstance(url, str) and url.startswith('https://demo-api.kalshi.co/trade-api/v2/'):
                urls.add(url)
            else:
                counts['missing_or_unrecognized_source'] += 1
            ts = row.get('end_period_ts')
            if not isinstance(ts, (int, float)) or isinstance(ts, bool) or not math.isfinite(ts):
                counts['invalid_timestamp'] += 1
            else:
                timestamps.append(ts)
                try:
                    fetched = datetime.fromisoformat(row['fetched_at'].replace('Z', '+00:00'))
                    if fetched.tzinfo is None:
                        raise ValueError('naive timestamp')
                    if ts > fetched.astimezone(timezone.utc).timestamp():
                        counts['period_end_after_fetch'] += 1
                except (KeyError, ValueError, TypeError, OverflowError):
                    counts['invalid_fetch_time'] += 1
            for field in ('trade_close', 'yes_bid_close', 'yes_ask_close'):
                val = row.get(field)
                if val is None:
                    counts['missing_' + field] += 1
                elif isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val) or not 0 <= val <= 100:
                    counts['invalid_' + field] += 1
            bid, ask = row.get('yes_bid_close'), row.get('yes_ask_close')
            if all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and 0 <= x <= 100 for x in (bid, ask)) and bid > ask:
                counts['crossed_closes'] += 1
        ordered = sorted(timestamps)
        for a, b in zip(ordered, ordered[1:]):
            delta = b - a
            if delta == 0: counts['duplicate_timestamp_pairs'] += 1
            elif delta <= 60: gaps['up_to_1_min'] += 1
            elif delta <= 3600: gaps['over_1_to_60_min'] += 1
            else: gaps['over_60_min'] += 1
        if len(ordered) >= 2:
            counts['files_with_two_timestamps'] += 1
    return {'counts': dict(counts), 'gap_buckets_seconds': dict(gaps), 'source_urls': sorted(urls)}


if __name__ == '__main__':
    print(json.dumps(audit(DIRECTORY), indent=2, sort_keys=True))
