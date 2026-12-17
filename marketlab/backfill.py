"""CI-only backfill of REAL public Kalshi demo market history (no auth).

Endpoints used (schemas confirmed against the Kalshi OpenAPI spec copy at
https://github.com/Foxnet-Lab/kalshi/blob/main/specs/openapi.yaml — a
third-party copy of the official spec, flagged as third-party evidence):

  GET /markets/candlesticks?market_tickers=…&start_ts=…&end_ts=…&period_interval=60
      -> hourly OHLC for up to 100 tickers/request, hard caps enforced
         (<=10,000 candlestick periods per request; we batch to stay under).
  GET /markets/{ticker}
      -> official `status` and `result` ('yes'/'no') for settlement.

Everything written here carries per-row provenance (source URL + fetch time)
and every failure is recorded in backfill_status.json — a failed fetch is
reported as a failure, never guessed around. This module is only ever run
with network access (GitHub Actions); the sandbox has none and callers must
use --offline there.

No credentials. No order endpoints. Read-only GETs.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from typing import Callable, Optional

from . import DEMO_BASE

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_DIR = os.path.join(ROOT, "data", "marketlab")
CANDLES_DIR = os.path.join(OUT_DIR, "candles")
RESOLUTIONS_PATH = os.path.join(OUT_DIR, "resolutions.json")
STATUS_PATH = os.path.join(OUT_DIR, "backfill_status.json")
TICKS_PATH = os.path.join(ROOT, "data", "site", "kalshi", "ticks.jsonl")

WINDOW_DAYS = 14
PERIOD_INTERVAL_MIN = 60
MAX_TICKERS_TOTAL = 150
BATCH_SIZE = 25          # 25 tickers x 360 hourly periods = 9,000 <= 10,000 cap
PER_REQUEST_PAUSE_S = 0.25
MAX_PAGES_PER_TICKER = 1

SPEC_EVIDENCE_URL = ("https://github.com/Foxnet-Lab/kalshi/blob/main/"
                     "specs/openapi.yaml")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _cents(v) -> Optional[float]:
    """Dollars fixed-point string -> cents. None/'' -> None. Out-of-range -> None."""
    if v is None or v == "":
        return None
    try:
        x = round(float(v) * 100, 4)
    except (TypeError, ValueError):
        return None
    return x if 0 < x <= 100 else None


def select_tickers(ticks_path: str = TICKS_PATH,
                   limit: int = MAX_TICKERS_TOTAL) -> list[str]:
    """Tickers to backfill: recorded in the public snapshot, not combo markets,
    highest recorded volume first. Deterministic."""
    if not os.path.exists(ticks_path):
        return []
    vol: dict[str, float] = {}
    combo: set[str] = set()
    with open(ticks_path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            t = r.get("ticker")
            if not t:
                continue
            if (str(r.get("event_ticker") or "").startswith("KXMVE")
                    or str(t).startswith("KXMVE")):
                combo.add(t)
            v = r.get("volume")
            if isinstance(v, (int, float)):
                vol[t] = max(vol.get(t, 0.0), float(v))
    ranked = sorted((t for t in vol if t not in combo),
                    key=lambda t: (-vol[t], t))
    return ranked[:limit]


def _default_transport(method: str, url: str, params: Optional[dict] = None,
                       timeout: float = 30.0):
    """Returns (http_status:int|None, json_body|None, error:str|None)."""
    import requests  # imported lazily: only the CI path needs it
    try:
        resp = requests.request(method, url, params=params, timeout=timeout,
                                headers={"User-Agent": "zencoryx3-marketlab/0.1"})
    except Exception as exc:  # network/TLS failures are evidence, not crashes
        return None, None, f"{type(exc).__name__}: {exc}"
    body = None
    if resp.status_code == 200:
        try:
            body = resp.json()
        except ValueError:
            return resp.status_code, None, "response was not JSON"
    else:
        try:
            body = resp.text[:300]
        except Exception:
            body = None
    return resp.status_code, body, None if resp.status_code == 200 else \
        f"HTTP {resp.status_code}: {str(body)[:200]}"


# ---------------------------------------------------------------------------

def fetch_candlesticks(tickers: list[str], transport=_default_transport,
                       now: Optional[datetime] = None) -> dict:
    """Hourly candles for `tickers` -> data/marketlab/candles/<ticker>.jsonl.

    Returns a status dict (also the `endpoint_evidence` section of the run).
    """
    os.makedirs(CANDLES_DIR, exist_ok=True)
    now = now or datetime.now(timezone.utc)
    start = int(now.timestamp()) - WINDOW_DAYS * 86400
    end = int(now.timestamp())
    evidence: dict[str, dict] = {}
    errors: list[str] = []
    written: dict[str, int] = {}
    fetched_at = _now()

    def bump(ep: str, key: str):
        evidence.setdefault(ep, {})
        evidence[ep][key] = evidence[ep].get(key, 0) + 1

    for i in range(0, len(tickers), BATCH_SIZE):
        batch = tickers[i:i + BATCH_SIZE]
        url = f"{DEMO_BASE}/markets/candlesticks"
        params = {"market_tickers": ",".join(batch),
                  "start_ts": start, "end_ts": end,
                  "period_interval": PERIOD_INTERVAL_MIN}
        status, body, err = transport("GET", url, params)
        bump("GET /markets/candlesticks",
             f"http_{status}" if status is not None else "transport_error")
        if err or not isinstance(body, dict) or "markets" not in body:
            errors.append(f"candlesticks batch {i // BATCH_SIZE}: "
                          f"{err or 'unexpected shape keys=' + str(list(body)[:8] if isinstance(body, dict) else type(body).__name__)}")
            continue
        for entry in body.get("markets") or []:
            ticker = entry.get("market_ticker")
            rows = entry.get("candlesticks") or []
            if not ticker:
                continue
            path = os.path.join(CANDLES_DIR, f"{ticker}.jsonl")
            n = 0
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({
                    "_meta": True, "ticker": ticker,
                    "source_url": url, "fetched_at": fetched_at,
                    "params": {k: str(v) for k, v in params.items()},
                    "spec_evidence": SPEC_EVIDENCE_URL,
                }) + "\n")
                for c in rows:
                    ets = c.get("end_period_ts")
                    if ets is None:
                        continue
                    ya = c.get("yes_ask") or {}
                    yb = c.get("yes_bid") or {}
                    pr = c.get("price") or {}
                    row = {
                        "end_period_ts": int(ets),
                        "yes_bid_close": _cents(yb.get("close_dollars")),
                        "yes_ask_close": _cents(ya.get("close_dollars")),
                        "trade_close": _cents(pr.get("close_dollars")),
                        "volume": c.get("volume_fp"),
                        "source_url": url,
                        "fetched_at": fetched_at,
                    }
                    if row["yes_bid_close"] is None and row["yes_ask_close"] is None \
                            and row["trade_close"] is None:
                        continue  # no usable quote in this candle: drop, don't guess
                    fh.write(json.dumps(row, separators=(",", ":")) + "\n")
                    n += 1
            written[ticker] = n
        time.sleep(PER_REQUEST_PAUSE_S)

    return {"endpoint": "GET /markets/candlesticks", "evidence": evidence,
            "errors": errors, "files": len(written),
            "points": sum(written.values()),
            "window_days": WINDOW_DAYS,
            "period_interval_min": PERIOD_INTERVAL_MIN}


def fetch_resolutions(tickers: list[str], transport=_default_transport,
                      pause_s: float = 0.15) -> dict:
    """Official status/result per ticker -> data/marketlab/resolutions.json."""
    os.makedirs(OUT_DIR, exist_ok=True)
    markets: dict[str, dict] = {}
    evidence: dict[str, dict] = {}
    errors: list[str] = []
    fetched_at = _now()

    for t in tickers:
        url = f"{DEMO_BASE}/markets/{t}"
        status, body, err = transport("GET", url, None)
        key = f"http_{status}" if status is not None else "transport_error"
        evidence[key] = evidence.get(key, 0) + 1
        if err or not isinstance(body, dict) or not isinstance(body.get("market"), dict):
            errors.append(f"{t}: {err or 'unexpected shape'}")
            continue
        m = body["market"]
        result = m.get("result")
        markets[t] = {
            "result": result if result in ("yes", "no") else None,
            "status": m.get("status"),
            "close_time": m.get("close_time"),
            "source_url": url,
            "fetched_at": fetched_at,
            "verified": True,   # value came from the exchange response itself
        }
        time.sleep(pause_s)

    doc = {"fetched_at": fetched_at, "base": DEMO_BASE,
           "spec_evidence": SPEC_EVIDENCE_URL, "markets": markets}
    with open(RESOLUTIONS_PATH, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
        fh.write("\n")
    return {"endpoint": "GET /markets/{ticker}", "evidence": evidence,
            "errors": errors, "recorded": len(markets),
            "resolved": sum(1 for v in markets.values() if v["result"])}


def run(max_tickers: int = MAX_TICKERS_TOTAL,
        transport=_default_transport) -> dict:
    """Full backfill pass. Returns (and writes) the status document."""
    tickers = select_tickers(limit=max_tickers)
    started = _now()
    errors: list[str] = []
    ev: dict[str, dict] = {}

    candle_res = {"files": 0, "points": 0, "errors": [], "evidence": {}}
    res_res = {"recorded": 0, "resolved": 0, "errors": [], "evidence": {}}
    if tickers:
        candle_res = fetch_candlesticks(tickers, transport=transport)
        errors.extend(candle_res["errors"])
        for ep, counts in candle_res["evidence"].items():
            ev.setdefault(ep, {}).update(counts)
        res_res = fetch_resolutions(tickers, transport=transport)
        errors.extend(res_res["errors"])
        ep = res_res["endpoint"]
        for k, v in res_res["evidence"].items():
            ev.setdefault(ep, {})[k] = v

    status = {
        "status": "ok" if not errors else ("partial" if
                                           (candle_res["files"] or res_res["recorded"])
                                           else "failed"),
        "started_at": started,
        "fetched_at": _now(),
        "base": DEMO_BASE,
        "read_only": True,
        "credentials_used": False,
        "tickers_selected": len(tickers),
        "candle_files": candle_res["files"],
        "candle_points": candle_res["points"],
        "resolutions_recorded": res_res["recorded"],
        "resolutions_resolved": res_res["resolved"],
        "endpoint_evidence": ev,
        "spec_evidence": SPEC_EVIDENCE_URL,
        "errors": errors[:50],
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(STATUS_PATH, "w", encoding="utf-8") as fh:
        json.dump(status, fh, indent=1, sort_keys=True)
        fh.write("\n")
    return status
