"""Regression checks for the independent audit of the published simulated ledger.

These assertions describe committed repository artifacts. They do not validate a
strategy's edge, a sports result, or a Kalshi account.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRADE_FILE = ROOT / "reports" / "trades.jsonl"
PERFORMANCE_FILE = ROOT / "reports" / "performance.json"
FIXTURE_META_FILE = ROOT / "data" / "fixtures" / "props_simulated.jsonl.meta.json"


def _trades() -> list[dict]:
    return [json.loads(line) for line in TRADE_FILE.read_text().splitlines() if line.strip()]


def test_reported_performance_is_simulated_and_denominator_mixes_open_rows() -> None:
    trades = _trades()
    published = json.loads(PERFORMANCE_FILE.read_text())
    settled = [row for row in trades if row.get("status") == "settled"]
    open_rows = [row for row in trades if row.get("status") != "settled"]

    pnl = sum(row["settlement"]["pnl_usd"] for row in settled)
    all_stake = sum(row["stake_usd"] for row in trades)
    settled_stake = sum(row["stake_usd"] for row in settled)
    open_stake = sum(row["stake_usd"] for row in open_rows)

    assert len(trades) == 367
    assert len(settled) == 200
    assert len(open_rows) == 167
    assert {row.get("data_mode") for row in trades} == {"SIMULATED"}
    assert math.isclose(pnl, 2965.28, abs_tol=0.01)
    assert math.isclose(all_stake, 18291.01, abs_tol=0.01)
    assert math.isclose(settled_stake, 9968.72, abs_tol=0.01)
    assert math.isclose(open_stake, 8322.29, abs_tol=0.01)
    assert math.isclose(published["overall"]["roi"], pnl / all_stake, abs_tol=1e-4)
    assert not math.isclose(pnl / all_stake, pnl / settled_stake, abs_tol=1e-3)

    wins = sum(row["settlement"].get("won", 0) for row in settled)
    assert wins == 128
    # The naive Wilson interval is descriptive only; it is not a strategy ROI interval.
    z = 1.959963984540054
    p = wins / len(settled)
    denominator = 1 + z * z / len(settled)
    center = (p + z * z / (2 * len(settled))) / denominator
    radius = z * math.sqrt(
        p * (1 - p) / len(settled) + z * z / (4 * len(settled) ** 2)
    ) / denominator
    assert math.isclose(center - radius, 0.571415, abs_tol=1e-5)
    assert math.isclose(center + radius, 0.703308, abs_tol=1e-5)


def test_trade_rows_do_not_include_source_links_or_source_hashes() -> None:
    provenance_keys = {
        "source_url", "market_url", "url", "source_hash", "source_sha256",
        "input_hash", "result_url", "result_source_url",
    }
    trades = _trades()
    missing = [row for row in trades if not any(row.get(key) for key in provenance_keys)]
    assert len(missing) == len(trades)


def test_fixture_metadata_explicitly_forbids_interpreting_rows_as_real_results() -> None:
    metadata = json.loads(FIXTURE_META_FILE.read_text())
    assert metadata["fixture"] == "SIMULATED"
    assert "Synthetic data" in metadata["disclaimer"]
    assert "not real sports results" in metadata["disclaimer"]


def test_settlement_timing_is_not_evidence_of_real_event_resolution() -> None:
    settled = [row for row in _trades() if row.get("status") == "settled"]
    lags = [row["settlement"]["settled_ts"] - row["ts"] for row in settled]
    settlement_span = max(row["settlement"]["settled_ts"] for row in settled) - min(
        row["settlement"]["settled_ts"] for row in settled
    )
    assert max(lags) < 8
    assert settlement_span < 2


def test_published_audit_table_rows_link_to_evidence() -> None:
    page = (ROOT / "docs" / "performance-audit-5978f553.html").read_text()
    rows = re.findall(r"<tr>(.*?)</tr>", page, flags=re.DOTALL)
    assert len(rows) >= 15
    assert all(re.search(r"<a\s+href=", row) for row in rows if "<th>" not in row)
    assert "not a Kalshi account statement" in page
    assert "no strategy has verified profitability evidence" in page
