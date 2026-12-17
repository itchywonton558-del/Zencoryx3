"""marketlab — recorded-market strategy testbed (Zencoryx3).

Replays frozen, pre-registered strategies against REAL recorded Kalshi demo
market data (public snapshots collected by the scheduled data-refresh job and,
when reachable, backfilled public candlesticks). No orders are ever placed; no
credentials are read; every output is labeled RECORDED-REPLAY.

Data classes used in outputs:
  RECORDED-REPLAY  replays over real recorded market data (prices are real,
                   fills are simulated at the recorded quote)
  SYNTHETIC        test fixtures only, never published as a result
"""
from __future__ import annotations

DATA_CLASS = "RECORDED-REPLAY"
VERSION = "0.1.0"

# Public demo endpoints (no auth). Schemas confirmed against the Kalshi OpenAPI
# spec copy at https://github.com/Foxnet-Lab/kalshi/blob/main/specs/openapi.yaml
# (third-party copy of the official spec — flagged as third-party evidence, see
# Flagged F-10 for the same class of evidence). Reachability from GitHub Actions
# runners is recorded per run in data/marketlab/backfill_status.json.
DEMO_BASE = "https://demo-api.kalshi.co/trade-api/v2"
