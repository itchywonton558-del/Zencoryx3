"""Focused checks for the standalone 2F-3 evidence review page.

The shared index/navigation and generated feeds are deliberately not modified.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs/review-2f6d5539.html"
SCRIPT = ROOT / "docs/assets/js/review_2f6d5539.js"
PAYLOAD = ROOT / "docs/data/review_2f6d5539.json"
REPORT = ROOT / "data/review/2f6d5539/report.json"
AUDIT = ROOT / "data/review/2f6d5539/audit/accounting_check.json"
EXPECTED_SOURCE_SHA256 = "b9bd4584bac63ebfcfa3a6e6242e3a6d289306a5f1a7a33acbf70544c9573407"
EXPECTED_RESULTS_COMMIT = "b6a66b3511b5f1649ddd98430ef2e7acd393ea0e"


def test_exact_session_scope_is_preserved() -> None:
    coordination = (ROOT / "COORDINATION.md").read_text()
    claim = next(line for line in coordination.splitlines() if line.startswith("| 2F-3 |"))
    claimed_paths = set(re.findall(r"`([^`]+)`", claim))
    assert claimed_paths == {
        "docs/review-2f6d5539.html",
        "docs/assets/js/review_2f6d5539.js",
        "docs/data/review_2f6d5539.json",
        "tests/test_2f6d5539_review_page.py",
    }
    for path in (PAGE, SCRIPT, PAYLOAD):
        assert path.is_file(), path


def test_page_is_standalone_and_separates_research_from_bet_surface() -> None:
    html = PAGE.read_text()
    assert 'id="projection-surface"' in html
    assert 'id="bet-surface"' in html
    assert 'id="review-accounting"' in html
    assert 'id="review-methodology"' in html
    assert 'id="review-fee-method"' in html
    assert 'id="review-reward-note"' in html
    assert html.index('id="projection-surface"') < html.index('id="bet-surface"')
    assert 'href="live-console.html"' in html
    assert 'src="assets/js/review_2f6d5539.js"' in html
    assert 'href="data/review_2f6d5539.json"' in html
    assert "RECORDED-REPLAY" in html
    assert "not a real-money track record" in html
    assert 'id="site-nav"' in html and 'src="assets/js/site.js"' in html
    # No shared generator/navigation duplication or third-party browser dependency.
    assert "review_2f6d5539" not in (ROOT / "docs/assets/js/site.js").read_text()
    assert "http://" not in html and "https://" not in html


def test_payload_is_derived_from_exact_audited_report_and_keeps_original_fields() -> None:
    doc = json.loads(PAYLOAD.read_text())
    report = json.loads(REPORT.read_text())
    lineage = doc.pop("page_payload")
    assert doc.pop("mode") == "SIMULATED"
    assert doc == report, "page payload must preserve the complete audited report"
    assert lineage["schema"] == "research_2f6d5539/page-payload/v1"
    assert lineage["source_report"] == "data/review/2f6d5539/report.json"
    assert lineage["source_report_sha256"] == EXPECTED_SOURCE_SHA256
    assert hashlib.sha256(REPORT.read_bytes()).hexdigest() == EXPECTED_SOURCE_SHA256
    assert lineage["results_commit"] == EXPECTED_RESULTS_COMMIT
    assert lineage["replay_code_commit"] == report["preflight"]["git_head"]
    assert lineage["interactive_market_console"] == "live-console.html"
    assert lineage["projection_surface"] == "research only; no pick projection"
    assert lineage["bet_surface"] == "gated; no supported bets"
    assert lineage["shared_index_or_navigation_modified"] is False
    assert lineage["independent_audit"]["ok"] is True
    assert lineage["independent_audit"]["errors"] == []
    assert lineage["independent_audit"]["open_pnl_null"] is True
    assert lineage["independent_audit"]["all_total_costs_centicent_aligned"] is True
    assert json.loads(AUDIT.read_text())["ok"] is True


def test_published_outcomes_are_not_promoted_or_combined() -> None:
    doc = json.loads(PAYLOAD.read_text())
    assert doc["data_class"] == "RECORDED-REPLAY"
    assert doc["mode"] == "SIMULATED"
    assert doc["preflight"]["specs_and_inputs_verified"] is True
    assert doc["totals"]["simulated_fills"] == 52
    assert doc["totals"]["graded"] == 14
    assert doc["totals"]["open"] == 38
    assert doc["totals"]["skips"] == doc["skips_total"] == 114
    assert len(doc["skips"]) == 100 and doc["skips_truncated"] is True
    assert doc["totals"]["promising"] == 0
    assert doc["totals"]["robust"] == 0
    assert doc["totals"]["combined_portfolio_pnl"] is None
    by_id = {row["id"]: row for row in doc["strategies"]}
    fade = by_id["jump_fade_next_quote_v1"]
    momentum = by_id["jump_momentum_next_quote_v1"]
    assert fade["n_graded"] == momentum["n_graded"] == 7
    assert fade["n_open"] == momentum["n_open"] == 19
    assert fade["net_pnl_cents"] == pytest.approx(-193.59)
    assert momentum["net_pnl_cents"] == pytest.approx(80.04)
    assert all(row["promotion"]["promising"] is False for row in doc["strategies"])
    assert all(row["promotion"]["robust"] is False for row in doc["strategies"])
    for row in doc["strategies"]:
        assert row["gates"]["G1_sample"]["status"] == "not_evaluable"
        assert row["gates"]["G2_liquidity"]["status"] == "not_evaluable"
        assert row["gates"]["G7_chronological"]["status"] == "not_evaluable"
        assert row["gates"]["G8_concentration"]["status"] == "fail"
        assert row["concentration"]["topics"] == 1
        assert row["bootstrap"]["n_clusters"] == 2
    assert doc["correlations"][0]["per_ticker"]["common"] == 7
    assert doc["correlations"][0]["per_ticker"]["pearson"] == pytest.approx(-0.872679)
    assert doc["correlations"][0]["per_utc_entry_day"]["pearson"] is None
    assert {flag["id"] for flag in doc["flags"]} == {"2F-FEE-HISTORY-01", "2F-LIQUIDITY-01"}
    assert doc["coverage"]["eligible"]["no_ask_size"]["missing"] == 6844
    assert doc["reward_program"]["verified"] is False
    assert doc["reward_program"]["rewards"] is None
    schedule = doc["fee_evidence"]["schedule"]
    assert schedule["raw_fee_formula_dollars"] == "M * 0.07 * C * P * (1-P)"
    assert "$1.75" in schedule["general_table_check"]
    assert schedule["settlement_fee_dollars"] == "0"
    assert "fails closed" in doc["fee_evidence"]["policy"]


def test_every_trade_retains_lineage_and_open_pnl_is_never_zero() -> None:
    doc = json.loads(PAYLOAD.read_text())
    assert len(doc["trades"]) == 52
    for trade in doc["trades"]:
        assert trade["provenance"]["market_url"].startswith("https://")
        assert len(trade["provenance"]["input_sha256"]) == 64
        assert trade["fee_schedule_source"].startswith("https://")
        assert len(trade["fee_schedule_sha256"]) == 64
        assert isinstance(trade["entry_price_exact_cents"], str)
        assert isinstance(trade["fee_exact_cents"], str)
        assert isinstance(trade["total_cost_exact_cents"], str)
        if trade["fill_quality"] == "liquidity_checked":
            assert trade["size_at_ask"] >= 1
        else:
            assert trade["fill_quality"] == "liquidity_unverified"
            assert trade["size_at_ask"] is None
        if trade["graded"]:
            assert trade["settlement_source"].startswith("https://")
            assert trade["pnl_cents"] is not None
            assert trade["result"] in {"yes", "no"}
            assert trade["settlement_win"] is trade["profitable"]
        else:
            assert trade["pnl_cents"] is None
            assert trade["pnl_exact_cents"] is None
            assert trade["state"] == "open"
            assert trade["result"] is None
            assert trade["settlement_win"] is None
    assert sum(t["graded"] for t in doc["trades"]) == 14
    assert sum(not t["graded"] for t in doc["trades"]) == 38


def _run_js_exports(doc: dict) -> dict:
    """Execute the actual browser helper functions in Node, with DOM stubs."""
    runner = r"""
const fs = require('fs');
const vm = require('vm');
const elements = new Map();
function element() { return {textContent:'', value:'all', addEventListener(){}, appendChild(){}}; }
const document = {
  getElementById(id) { if (!elements.has(id)) elements.set(id, element()); return elements.get(id); },
  createTextNode(value) { return {value}; },
  createElement() { return element(); },
  addEventListener() {},
};
const context = {
  document, console, URL, Number, String, Object, Array, Set, Promise, Error,
  window: {}, setTimeout, clearTimeout,
  fetch: () => Promise.reject(new Error('network must be stubbed by caller')),
};
vm.createContext(context);
vm.runInContext(fs.readFileSync('docs/assets/js/site.js', 'utf8'), context);
// Do not perform load(); expose functions for isolated checks by removing only its call.
let source = fs.readFileSync('docs/assets/js/review_2f6d5539.js', 'utf8');
source = source.replace('  load();\n', '\n');
vm.runInContext(source, context);
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const exported = context.window.Review2F;
const result = {
  problems: exported.payloadProblems(input),
  filters: {
    both: exported.selectTrades(input.trades, 'all', 'all').length,
    fade: exported.selectTrades(input.trades, 'jump_fade_next_quote_v1', 'all').length,
    graded: exported.selectTrades(input.trades, 'all', 'graded').length,
    open: exported.selectTrades(input.trades, 'all', 'open').length,
  },
  nullPnl: exported.fmtCents(null, true),
  positivePnl: exported.fmtCents(12.345, true),
  badUrl: exported.githubUrl('../secret', input.page_payload.results_commit),
  goodUrl: exported.githubUrl('data/review/2f6d5539/report.json', input.page_payload.results_commit),
};
process.stdout.write(JSON.stringify(result));
"""
    completed = subprocess.run(
        ["node", "-e", runner], cwd=ROOT, input=json.dumps(doc),
        text=True, capture_output=True, check=True,
    )
    return json.loads(completed.stdout)


def test_actual_javascript_helpers_validate_and_filter_without_network() -> None:
    doc = json.loads(PAYLOAD.read_text())
    result = _run_js_exports(doc)
    assert result["problems"] == []
    assert result["filters"] == {"both": 52, "fade": 26, "graded": 14, "open": 38}
    assert result["nullPnl"] == "—"
    assert result["positivePnl"] == "+12.35¢"
    assert result["badUrl"] is None
    assert result["goodUrl"] == (
        "https://github.com/itchywonton558-del/Zencoryx3/blob/" +
        EXPECTED_RESULTS_COMMIT + "/data/review/2f6d5539/report.json"
    )


@pytest.mark.parametrize("mutation", [
    "data_class", "preflight", "combined_pnl", "audit", "open_pnl", "raw_hash",
    "source_lineage", "fill_count", "graded_flag", "liquidity", "envelope_mode",
])
def test_actual_javascript_guard_fails_closed_on_corrupt_payload(mutation: str) -> None:
    doc = copy.deepcopy(json.loads(PAYLOAD.read_text()))
    if mutation == "data_class":
        doc["data_class"] = "LIVE"
    elif mutation == "envelope_mode":
        doc["mode"] = "LIVE"
    elif mutation == "preflight":
        doc["preflight"]["specs_and_inputs_verified"] = False
    elif mutation == "combined_pnl":
        doc["totals"]["combined_portfolio_pnl"] = 0
    elif mutation == "audit":
        doc["page_payload"]["independent_audit"]["ok"] = False
    elif mutation == "open_pnl":
        open_trade = next(trade for trade in doc["trades"] if not trade["graded"])
        open_trade.update(pnl_cents=0, pnl_exact_cents="0")
    elif mutation == "raw_hash":
        doc["trades"][0]["provenance"]["input_sha256"] = "bad"
    elif mutation == "source_lineage":
        doc["page_payload"]["source_report_sha256"] = "0" * 64
    elif mutation == "fill_count":
        doc["totals"]["simulated_fills"] = 51
    elif mutation == "graded_flag":
        doc["trades"][0]["graded"] = "yes"
    elif mutation == "liquidity":
        checked = next(trade for trade in doc["trades"] if trade["fill_quality"] == "liquidity_checked")
        checked["size_at_ask"] = None
    else:  # pragma: no cover - protects future parametrization typos
        raise AssertionError("unknown mutation")
    result = _run_js_exports(doc)
    assert result["problems"], "corrupt payload must not render as verified"
