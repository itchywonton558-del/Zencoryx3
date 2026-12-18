"""Adversarial tests for the offline demo reconciler (no network, no orders)."""
from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from scripts.demo_reconcile import (
    DATA,
    DEMO_BASE,
    ZERO_HASH,
    ReconciliationError,
    build_markdown,
    main,
    market_url,
    reconcile,
)


def append_entry(ledger: list[dict], kind: str, payload: dict, ts: str | None = None) -> dict:
    seq = len(ledger) + 1
    core = {
        "seq": seq,
        "ts": ts or f"2026-12-18T00:{seq // 60:02d}:{seq % 60:02d}Z",
        "type": kind,
        "payload": payload,
        "prev": ledger[-1]["hash"] if ledger else ZERO_HASH,
    }
    body = json.dumps(core, sort_keys=True, separators=(",", ":"))
    row = {**core, "body": body, "hash": hashlib.sha256(body.encode()).hexdigest()}
    ledger.append(row)
    return row


def direct_fixture(*, count=1, fill_count=None, remaining_count=0, price_cents=40,
                   fee_usd=0.03, side="yes", result="yes", ticker="KXTEST-26DEC18-A"):
    """Build a internally linked direct order; tests mutate it adversarially."""
    fill_count = count if fill_count is None else fill_count
    quantity = Decimal(str(fill_count))
    price = Decimal(str(price_cents)) / 100
    fee = Decimal(str(fee_usd))
    won = int(side == result)
    pnl = quantity * ((Decimal(1) if won else Decimal(0)) - price) - fee
    source = market_url(ticker)
    ledger: list[dict] = []
    pick = append_entry(ledger, "pick", {
        "strategy_id": "test_strategy", "ticker": ticker, "topic": "TEST",
        "prop_side": side, "ask_price_cents": price_cents, "count": count,
        "fee_usd": fee_usd, "data_class": "OBSERVED", "source": source,
    })
    order_id = "order-" + pick["hash"][:12]
    append_entry(ledger, "order", {
        "pick_hash": pick["hash"], "order_id": order_id,
        "fill_count": str(fill_count), "remaining_count": str(remaining_count),
    })
    append_entry(ledger, "settlement", {
        "pick_hash": pick["hash"], "result": result, "won": won,
        "pnl_usd": float(pnl),
    })
    trade = {
        "ts": "2026-12-18T00:00:00Z", "strategy_id": "test_strategy",
        "ticker": ticker, "topic": "TEST", "side": side,
        "price_cents": price_cents, "count": count, "fee_usd": fee_usd,
        "pick_hash": pick["hash"], "settled": True, "result": result,
        "won": won, "pnl_usd": float(pnl), "status": "settled",
        "settled_at": "2026-12-18T01:00:00Z", "settlement_source": source,
        "source": source, "data_class": "OBSERVED",
        "order": {
            "order_id": order_id, "fill_count": str(fill_count),
            "remaining_count": str(remaining_count),
            "endpoint": f"{DEMO_BASE}/portfolio/events/orders",
        },
    }
    return ledger, [trade], pnl


def adopted_fixture(*, adoption_status="executed", trade_status="no_fill",
                    ticker="KXTEST-26DEC18-B", side="yes", result="no"):
    ledger: list[dict] = []
    source = market_url(ticker)
    adoption = append_entry(ledger, "adoption", {
        "order_id": "adopted-order-1", "ticker": ticker, "side": side,
        "status": adoption_status, "reason": "test adoption",
        "source": f"{DEMO_BASE}/portfolio/orders",
    })
    settled = trade_status == "no_fill"
    if settled:
        append_entry(ledger, "no_fill", {"pick_hash": adoption["hash"], "result": result})
    trade = {
        "adopted": True, "count": 1, "data_class": "OBSERVED", "fee_usd": None,
        "order": {
            "order_id": "adopted-order-1", "fill_count": "0",
            "endpoint": f"{DEMO_BASE}/portfolio/orders",
        },
        "pick_hash": adoption["hash"], "pnl_usd": 0.0 if settled else None,
        "price_cents": None, "result": result if settled else None,
        "settled": settled, "settled_at": "2026-12-18T01:00:00Z" if settled else None,
        "side": side, "source": source, "status": trade_status,
        "strategy_id": "test_strategy", "ticker": ticker, "topic": "TEST",
        "ts": "2026-12-18T00:00:00Z",
    }
    return ledger, [trade]


def summary_fixture(ledger: list[dict], trades: list[dict], *, auth_ok=True) -> dict:
    settled = [t for t in trades if t.get("status") == "settled"]
    open_rows = [t for t in trades if not t.get("settled") and t.get("status") in ("filled", "partial", "resting")]
    return {
        "generated_at": "2026-12-18T02:00:00Z",
        "trades_total": len(trades),
        "settled_total": len(settled),
        "open_total": len(open_rows),
        "net_pnl_usd_settled": sum(t.get("pnl_usd") or 0 for t in settled),
        "ledger": {"entries": len(ledger), "head": ledger[-1]["hash"] if ledger else ZERO_HASH, "verifies": True},
        "probe": {"auth_ok": auth_ok},
        "run": {"reconcile": {} if auth_ok else {"skipped": "no signer"}},
    }


def codes(report: dict) -> set[str]:
    return {row["code"] for row in report["issues"]}


class DemoReconcileTests(unittest.TestCase):
    def test_single_contract_local_arithmetic(self):
        ledger, trades, expected = direct_fixture()
        report = reconcile(ledger, trades)
        self.assertEqual(report["status"], "LOCAL_ARITHMETIC_ONLY")
        self.assertEqual(report["local_settled_arithmetic"]["n"], 1)
        self.assertEqual(Decimal(report["local_settled_arithmetic"]["net_pnl_usd"]), expected)
        self.assertFalse(report["account_verified"])
        self.assertFalse(report["promotion_allowed"])

    def test_multi_contract_win_multiplies_payoff_and_subtracts_total_fee_once(self):
        ledger, trades, expected = direct_fixture(count=3, price_cents=40, fee_usd=0.05)
        report = reconcile(ledger, trades)
        local = report["local_settled_arithmetic"]
        self.assertEqual(expected, Decimal("1.75"))
        self.assertEqual(local["contracts"], "3")
        self.assertEqual(local["net_pnl_usd"], "1.75")
        self.assertEqual(local["recorded_fees_usd"], "0.05")

    def test_multi_contract_loss(self):
        ledger, trades, expected = direct_fixture(count=2, price_cents=25, fee_usd=0.04, result="no")
        report = reconcile(ledger, trades)
        self.assertEqual(expected, Decimal("-0.54"))
        self.assertEqual(report["local_settled_arithmetic"]["net_pnl_usd"], "-0.54")
        self.assertEqual(report["local_settled_arithmetic"]["largest_positive_net_winner_usd"], "0")
        self.assertEqual(report["local_settled_arithmetic"]["excluding_largest_winner_usd"], "-0.54")

    def test_false_profit_is_excluded(self):
        ledger, trades, _ = direct_fixture()
        trades[0]["pnl_usd"] = 99
        report = reconcile(ledger, trades)
        self.assertEqual(report["local_settled_arithmetic"]["n"], 0)
        self.assertEqual(report["trade_rows"][0]["classification"], "UNRECONCILED_SETTLED")
        self.assertIn("PAYOFF_ARITHMETIC_MISMATCH", codes(report))

    def test_malformed_trade_row_is_classified_and_counted(self):
        ledger, trades, _ = direct_fixture()
        report = reconcile(ledger, trades + [None])
        self.assertEqual(report["trade_rows"][-1]["classification"], "UNRECONCILED_INVALID")
        self.assertIn("INVALID_TRADE_RECORD", codes(report))
        self.assertEqual(report["coverage"]["trade_rows_classified"], 2)
        self.assertTrue(report["coverage"]["all_trade_rows_classified"])

    def test_ledger_mutation_fails_chain_verification(self):
        ledger, trades, _ = direct_fixture()
        ledger[0]["payload"]["count"] = 20
        with self.assertRaisesRegex(ReconciliationError, "body|hash"):
            reconcile(ledger, trades)

    def test_missing_trade_rows_are_reported_not_silently_excluded(self):
        ledger, trades, _ = direct_fixture()
        report = reconcile(ledger, [])
        self.assertEqual(report["status"], "FAIL_CLOSED")
        self.assertIn("ORIGIN_WITHOUT_TRADE_ROW", codes(report))
        self.assertIn("LEDGER_RECORD_WITHOUT_TRADE_ROW", codes(report))

    def test_partial_fill_with_remaining_contracts_fails_closed(self):
        ledger, trades, _ = direct_fixture(count=3, fill_count=2, remaining_count=1)
        report = reconcile(ledger, trades)
        self.assertEqual(report["local_settled_arithmetic"]["n"], 0)
        self.assertIn("SETTLED_COUNT_FILL_MISMATCH", codes(report))
        self.assertIn("SETTLED_WITH_REMAINING_CONTRACTS", codes(report))

    def test_executed_order_marked_no_fill_is_blocker(self):
        ledger, trades = adopted_fixture(adoption_status="executed", trade_status="no_fill")
        report = reconcile(ledger, trades)
        self.assertEqual(report["trade_rows"][0]["classification"], "UNRECONCILED_NO_FILL")
        self.assertIn("EXECUTED_ORDER_MARKED_NO_FILL", codes(report))
        self.assertEqual(report["local_settled_arithmetic"]["n"], 0)

    def test_executed_order_marked_resting_is_blocker(self):
        ledger, trades = adopted_fixture(adoption_status="executed", trade_status="resting")
        report = reconcile(ledger, trades)
        self.assertEqual(report["trade_rows"][0]["classification"], "UNRECONCILED_RESTING")
        self.assertIn("EXECUTED_ORDER_MARKED_RESTING", codes(report))

    def test_resting_order_with_later_independent_fill_is_not_no_fill(self):
        ledger, trades = adopted_fixture(adoption_status="resting", trade_status="resting")
        fills = [{
            "order_id": "adopted-order-1", "trade_id": "fill-1", "ticker": trades[0]["ticker"],
            "side": "yes", "count_fp": "2", "price_cents": 40, "fee_dollars": "0.03",
            "source": f"{DEMO_BASE}/portfolio/fills",
        }]
        report = reconcile(ledger, trades, fills=fills)
        self.assertIn("LATER_FILL_CONTRADICTS_LOCAL_STATUS", codes(report))
        self.assertEqual(report["trade_rows"][0]["classification"], "UNRECONCILED_RESTING")
        self.assertEqual(report["trade_rows"][0]["fill_evidence"]["quantity"], "2")

    def test_nonzero_position_with_zero_recorded_fill_is_blocker(self):
        ledger, trades = adopted_fixture(adoption_status="resting", trade_status="resting")
        portfolio = {
            "ts": "2026-12-18T02:00:00Z", "source": f"{DEMO_BASE}/portfolio/balance",
            "positions": [{
                "ticker": trades[0]["ticker"], "position_fp": "10.00",
                "last_updated_ts": "2026-12-18T01:00:00Z",
            }],
        }
        report = reconcile(ledger, trades, portfolio=portfolio)
        self.assertIn("POSITION_WITH_ZERO_RECORDED_FILL", codes(report))
        self.assertEqual(report["trade_rows"][0]["classification"], "UNRECONCILED_RESTING")

    def test_duplicate_trade_identity_is_blocker(self):
        ledger, trades, _ = direct_fixture()
        report = reconcile(ledger, trades + [copy.deepcopy(trades[0])])
        self.assertIn("DUPLICATE_PICK_HASH", codes(report))
        self.assertIn("DUPLICATE_ORDER_ID", codes(report))
        self.assertEqual(report["local_settled_arithmetic"]["n"], 0)
        self.assertTrue(report["coverage"]["all_trade_rows_classified"])

    def test_summary_open_total_cannot_omit_resting_orders(self):
        ledger, trades = adopted_fixture(adoption_status="resting", trade_status="resting")
        summary = summary_fixture(ledger, trades)
        summary["open_total"] = 0
        report = reconcile(ledger, trades, summary=summary)
        self.assertIn("SUMMARY_OPEN_TOTAL_MISMATCH", codes(report))
        self.assertEqual(report["coverage"]["raw_open_rows_including_resting"], 1)

    def test_summary_net_mismatch_is_blocker(self):
        ledger, trades, _ = direct_fixture()
        summary = summary_fixture(ledger, trades)
        summary["net_pnl_usd_settled"] = 99
        report = reconcile(ledger, trades, summary=summary)
        self.assertIn("SUMMARY_NET_PNL_MISMATCH", codes(report))

    def test_separate_portfolio_and_probe_must_match_summary(self):
        ledger, trades, _ = direct_fixture()
        summary = summary_fixture(ledger, trades)
        portfolio = {
            "ts": summary["generated_at"], "positions": [], "balance_cents": 100,
            "source": f"{DEMO_BASE}/portfolio/balance",
        }
        probe = dict(summary["probe"], auth_status=200, ts=summary["generated_at"])
        summary["portfolio"] = copy.deepcopy(portfolio)
        summary["probe"] = copy.deepcopy(probe)
        report = reconcile(ledger, trades, portfolio=portfolio, summary=summary, probe=probe)
        self.assertEqual(report["snapshot_concordance"], {
            "portfolio_matches_summary": True, "probe_matches_summary": True,
        })
        self.assertNotIn("SUMMARY_PORTFOLIO_MISMATCH", codes(report))
        self.assertNotIn("SUMMARY_PROBE_MISMATCH", codes(report))

        bad_portfolio_summary = copy.deepcopy(summary)
        bad_portfolio_summary["portfolio"] = None
        report = reconcile(ledger, trades, portfolio=portfolio,
                           summary=bad_portfolio_summary, probe=probe)
        self.assertIn("SUMMARY_PORTFOLIO_MISMATCH", codes(report))
        self.assertFalse(report["snapshot_concordance"]["portfolio_matches_summary"])

        bad_probe_summary = copy.deepcopy(summary)
        bad_probe_summary["probe"]["auth_status"] = 401
        report = reconcile(ledger, trades, portfolio=portfolio,
                           summary=bad_probe_summary, probe=probe)
        self.assertIn("SUMMARY_PROBE_MISMATCH", codes(report))
        self.assertFalse(report["snapshot_concordance"]["probe_matches_summary"])

    def test_auth_false_blocks_account_claim_but_preserves_local_arithmetic(self):
        ledger, trades, _ = direct_fixture()
        summary = summary_fixture(ledger, trades, auth_ok=False)
        report = reconcile(ledger, trades, summary=summary)
        self.assertEqual(report["status"], "FAIL_CLOSED")
        self.assertEqual(report["local_settled_arithmetic"]["n"], 1)
        self.assertFalse(report["account_verified"])
        self.assertIn("ACCOUNT_AUTHENTICATION_NOT_ESTABLISHED", codes(report))
        self.assertIn("ACCOUNT_RECONCILIATION_SKIPPED", codes(report))

    def test_unknown_status_is_classified_and_blocked(self):
        ledger, trades, _ = direct_fixture()
        trades[0]["status"] = "mystery"
        report = reconcile(ledger, trades)
        self.assertEqual(report["trade_rows"][0]["classification"], "UNRECONCILED_UNKNOWN_STATUS")
        self.assertIn("UNKNOWN_TRADE_STATUS", codes(report))
        self.assertTrue(report["coverage"]["all_trade_rows_classified"])

    def test_independent_fills_support_quantity_vwap_and_actual_fee_checks(self):
        ledger, trades, _ = direct_fixture(count=2, price_cents=40, fee_usd=0.05)
        order_id = trades[0]["order"]["order_id"]
        fills = [
            {"order_id": order_id, "trade_id": "fill-1", "ticker": trades[0]["ticker"],
             "side": "yes", "count_fp": "1", "price_cents": 40, "fee_dollars": "0.02"},
            {"order_id": order_id, "trade_id": "fill-2", "ticker": trades[0]["ticker"],
             "side": "yes", "count_fp": "1", "price_cents": 40, "fee_dollars": "0.03"},
        ]
        report = reconcile(ledger, trades, fills=fills)
        row = report["trade_rows"][0]
        self.assertEqual(row["classification"], "LOCAL_SETTLED_ARITHMETIC")
        self.assertEqual(row["fill_evidence"]["quantity"], "2")
        self.assertEqual(row["fill_evidence"]["vwap"], "0.4")
        self.assertEqual(row["fill_evidence"]["fee_usd"], "0.05")
        self.assertEqual(row["price_basis"], "INDEPENDENT_FILL_VWAP")
        self.assertFalse(report["account_verified"])

    def test_independent_fill_price_mismatch_is_blocker(self):
        ledger, trades, _ = direct_fixture(count=1, price_cents=40, fee_usd=0.03)
        fills = [{"order_id": trades[0]["order"]["order_id"], "trade_id": "fill-1",
                  "ticker": trades[0]["ticker"], "side": "yes", "count_fp": "1",
                  "price_cents": 45, "fee_dollars": "0.03"}]
        report = reconcile(ledger, trades, fills=fills)
        self.assertIn("EXECUTION_PRICE_DIFFERS_FROM_FILL", codes(report))
        self.assertEqual(report["local_settled_arithmetic"]["n"], 0)

    def test_invalid_fill_evidence_fails_closed(self):
        ledger, trades = adopted_fixture(adoption_status="resting", trade_status="resting")
        report = reconcile(ledger, trades, fills=[{"order_id": "adopted-order-1"}])
        self.assertIn("FILL_EVIDENCE_INVALID", codes(report))
        self.assertEqual(report["status"], "FAIL_CLOSED")

    def test_markdown_has_row_level_official_review_links_and_limitations(self):
        ledger, trades, _ = direct_fixture()
        report = reconcile(ledger, trades, source_commit="a" * 40)
        text = build_markdown(
            report, output_json="data/review/84129a8f/reconciliation.json",
            output_href="../data/review/84129a8f/reconciliation.json")
        self.assertIn("Not account-verified performance", text)
        self.assertIn(f"]({market_url(trades[0]['ticker'])})", text)
        self.assertIn("](../data/review/84129a8f/reconciliation.json)", text)
        self.assertIn("Included in local settled arithmetic: 1 rows. Excluded: 0 rows.", text)
        self.assertIn("| `LOCAL_SETTLED_ARITHMETIC` | 1 | 1 |", text)
        self.assertIn("GitHub and repository-local artifacts only", text)
        self.assertIn("Omit `--audit-only` for strict automation", text)

    def test_cli_strict_exit_and_explicit_audit_only_exit(self):
        ledger, trades, _ = direct_fixture()
        summary = summary_fixture(ledger, trades, auth_ok=False)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data"
            data.mkdir()
            (data / "ledger.jsonl").write_text("".join(json.dumps(r) + "\n" for r in ledger))
            (data / "trades.jsonl").write_text("".join(json.dumps(r) + "\n" for r in trades))
            (data / "summary.json").write_text(json.dumps(summary))
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                strict = main(["--data-dir", str(data)])
                output = root / "report.json"
                markdown = root / "report.md"
                audit = main(["--data-dir", str(data), "--audit-only", "--output", str(output),
                              "--markdown", str(markdown)])
            self.assertEqual(strict, 2)
            self.assertEqual(audit, 0)
            self.assertEqual(json.loads(output.read_text())["status"], "FAIL_CLOSED")
            self.assertIn("FAIL CLOSED", markdown.read_text())

    def test_cli_local_arithmetic_is_not_an_account_pass(self):
        ledger, trades, _ = direct_fixture()
        summary = summary_fixture(ledger, trades, auth_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "ledger.jsonl").write_text("".join(json.dumps(r) + "\n" for r in ledger))
            (data / "trades.jsonl").write_text("".join(json.dumps(r) + "\n" for r in trades))
            (data / "summary.json").write_text(json.dumps(summary))
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                strict = main(["--data-dir", str(data)])
            self.assertEqual(strict, 2)

    def test_committed_snapshot_has_complete_row_coverage(self):
        ledger = [json.loads(line) for line in (DATA / "ledger.jsonl").read_text().splitlines() if line]
        trades = [json.loads(line) for line in (DATA / "trades.jsonl").read_text().splitlines() if line]
        portfolio = json.loads((DATA / "portfolio.json").read_text())
        summary = json.loads((DATA / "summary.json").read_text())
        probe = json.loads((DATA / "probe.json").read_text())
        report = reconcile(ledger, trades, portfolio=portfolio, summary=summary, probe=probe)
        self.assertTrue(report["chain"]["valid"])
        self.assertTrue(report["coverage"]["all_trade_rows_classified"])
        self.assertEqual(report["coverage"]["trade_rows_classified"], len(trades))
        self.assertEqual(len(report["trade_rows"]), len(trades))
        self.assertEqual(report["snapshot_concordance"], {
            "portfolio_matches_summary": summary.get("portfolio") == portfolio,
            "probe_matches_summary": summary.get("probe") == probe,
        })
        self.assertFalse(report["account_verified"])
        self.assertFalse(report["promotion_allowed"])


if __name__ == "__main__":
    unittest.main()
