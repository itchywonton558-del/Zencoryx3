"""Diagnostic for reference-price definition changes in the recorded replay.

Read-only; no exchange access, signals, trades, or profitability inference.
"""
from collections import Counter
from datetime import datetime
import json
from marketlab.series import build_series, reference_price


def price_kind(p):
    # Mirror marketlab.series.reference_price selection without changing it.
    for key in ('last', 'trade_close'):
        value = p.get(key)
        if value is not None and 0 < float(value) < 100:
            return key
    if p.get('yes_bid') is not None and p.get('yes_ask') is not None:
        return 'midpoint'
    return None


def dt(value):
    d = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if d.tzinfo is None:
        raise ValueError('naive timestamp')
    return d


def inspect_series(series, max_gap_seconds=7200, jump_cents=10):
    counts, transitions = Counter(), Counter()
    for points in series.values():
        for a, b in zip(points, points[1:]):
            try:
                gap = (dt(b['ts']) - dt(a['ts'])).total_seconds()
                ap, bp = reference_price(a), reference_price(b)
                ka, kb = price_kind(a), price_kind(b)
                if ap is None or bp is None or not ka or not kb:
                    raise ValueError('no reference price')
            except (KeyError, TypeError, ValueError, OverflowError):
                counts['invalid_pairs'] += 1
                continue
            if gap <= 0:
                counts['nonpositive_gap_pairs'] += 1
                continue
            if gap > max_gap_seconds:
                counts['over_window_pairs'] += 1
                continue
            counts['eligible_pairs'] += 1
            transitions[f'{ka}->{kb}'] += 1
            changed = ka != kb
            if changed:
                counts['different_kind_pairs'] += 1
            if abs(bp - ap) >= jump_cents:
                counts['threshold_pairs'] += 1
                if changed:
                    counts['different_kind_threshold_pairs'] += 1
    return {'counts': dict(counts), 'transitions': dict(sorted(transitions.items())),
            'max_gap_seconds': max_gap_seconds, 'threshold_cents': jump_cents}


if __name__ == '__main__':
    series, _ = build_series()
    print(json.dumps(inspect_series(series), sort_keys=True, indent=2))
