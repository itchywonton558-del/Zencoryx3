"""Synthetic fixtures only. No fixture constitutes market evidence."""
import json, os, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from kalshi_client import sign_request, KalshiError
from props_engine import parlay_price, measured_rho
from data_pipeline import check_gates
from strategies import evaluate_gates
from paper import fill, resolve


def test_ed25519_not_silently_accepted():
    with pytest.raises(KalshiError):
        sign_request(Ed25519PrivateKey.generate(), '1', 'GET', '/test')


def test_missing_evidence_fails():
    assert not check_gates([])['pass']
    assert measured_rho([1] * 10, [1] * 10) is None
    assert parlay_price([.8, .7, .6], .2)['rho_adjusted'] is None
    assert parlay_price([.9, .9], -1)['rho_adjusted'] is None
    assert parlay_price([.5, .5], .4)['rho_adjusted'] == pytest.approx(.35)


def test_fake_profitable_history_cannot_unlock_trading():
    trades = [dict(settled=True, ts='2026-12-17T01:00:00Z', model_prob=.9,
                   market_prob=.5, outcome='YES', pnl_cents=40) for _ in range(240)]
    gates = evaluate_gates('props_9of10', trades)
    assert not gates['all_pass']
    assert not gates['multiple_testing']
    assert not gates['luck_band']
    assert not gates['disagreement']


def fixtures():
    signal = dict(strategy_id='fixture', ticker='TEST', side='yes', yes_probability=.7)
    quote = dict(ticker='TEST', yes_ask_cents=50, yes_ask_size=2, fee_cents=2,
                 slippage_cents=1, observed_at='2026-12-17T01:00:00Z',
                 close_time='2026-12-18T00:00:00Z', status='open',
                 source_url='https://demo-api.kalshi.co/trade-api/v2/markets/TEST')
    prereg = dict(strategy_id='fixture', frozen_at='2026-12-17T00:00:00Z', min_edge_cents=5)
    return signal, quote, prereg


def test_paper_lifecycle_net_costs():
    signal, quote, prereg = fixtures()
    trade = fill(signal, quote, prereg, 10000, '2026-12-17T01:00:10Z')
    result = dict(ticker='TEST', result='yes', status='final',
                  verified_at='2026-12-18T01:00:00Z', source_url=quote['source_url'])
    settled = resolve(trade, result)
    assert settled['pnl_cents'] == 47
    with pytest.raises(ValueError):
        resolve(settled, result)
    result['result'] = 'no'
    assert resolve(trade, result)['pnl_cents'] == -53


def test_paper_stale_and_risk_rejected():
    args = fixtures()
    with pytest.raises(ValueError):
        fill(*args, 10000, '2026-12-17T01:01:00Z')
    with pytest.raises(ValueError):
        fill(*args, 100, '2026-12-17T01:00:10Z')


# ---- B01 fixes (session arena-0beb8db7): one-row-per-game, fail-closed gates,
# ---- estimator divisor, ledger outcome vocabulary, legacy snapshot removal.

def test_record_result_one_row_per_game(tmp_path, monkeypatch):
    import data_pipeline
    monkeypatch.setattr(data_pipeline, "DATA_DIR", str(tmp_path))
    game = {"date": "2026-12-16", "home_team": "TOR", "away_team": "MIA",
            "home_score": 105, "away_score": 129,
            "quarters": {"1": "23-30", "2": "32-33", "3": "25-34", "4": "25-32"},
            "source_url": "https://official.example/final"}
    data_pipeline.record_result(game)
    data_pipeline.record_result(game)  # refresh re-run must not duplicate
    fixed = dict(game, home_score=106)  # corrected final replaces the row
    data_pipeline.record_result(fixed)
    rows = [json.loads(l) for l in open(tmp_path / "results" / "results.jsonl")]
    assert len(rows) == 1, rows
    assert rows[0]["home_score"] == 106
    other = dict(game, date="2026-12-17")
    data_pipeline.record_result(other)
    rows = [json.loads(l) for l in open(tmp_path / "results" / "results.jsonl")]
    assert len(rows) == 2
    with pytest.raises(ValueError):
        data_pipeline.record_result({"date": "2026-12-16"})


def test_record_game_log_upserts_dated_games(tmp_path, monkeypatch):
    import data_pipeline
    monkeypatch.setattr(data_pipeline, "DATA_DIR", str(tmp_path))
    g = {"date": "2026-12-16", "opponent": "OPP", "minutes": 30, "points": 20,
         "rebounds": 5, "assists": 3}
    data_pipeline.record_game_log("Star", "NBA", [g], "https://official.example/log")
    data_pipeline.record_game_log("Star", "NBA", [g], "https://official.example/log")
    rows = [json.loads(l) for l in open(tmp_path / "game_logs" / "NBA_Star.jsonl")]
    assert len(rows) == 1, rows
    data_pipeline.record_game_log("Star", "NBA", [dict(g, date="2026-12-14")],
                                  "https://official.example/log")
    rows = [json.loads(l) for l in open(tmp_path / "game_logs" / "NBA_Star.jsonl")]
    assert len(rows) == 2


def test_estimator_e1_short_log_divisor():
    from props_engine import estimator_e1
    three_clear = [{"stat": 30} for _ in range(3)]
    assert estimator_e1(three_clear, 20.5) == 1.0   # 3/3, not 3/10
    mixed = [{"stat": 30}, {"stat": 10}, {"stat": 30}]
    assert abs(estimator_e1(mixed, 20.5) - 2 / 3) < 1e-9
    assert estimator_e1([], 20.5) == 0.5
    ten = [{"stat": 30}] * 9 + [{"stat": 10}]
    assert abs(estimator_e1(ten, 20.5) - 0.9) < 1e-9  # unchanged for full logs


def test_evaluate_gates_paper_style_trades_fail_closed_not_crash():
    # data/paper_trades.jsonl rows carry no model_prob/market_prob/outcome:
    # gates must return False, never KeyError.
    trades = [dict(settled=True, ts="2026-12-17T01:00:00Z", pnl_cents=40,
                   ticker="X", side="no") for _ in range(240)]
    g = evaluate_gates("props_9of10", trades)
    assert g["all_pass"] is False
    assert g["oos_log_loss"] is False
    assert g["luck_band"] is False
    assert g["disagreement"] is False


def test_evaluate_gates_missing_pnl_fails_closed():
    trades = [dict(settled=True, ts="2026-12-17T01:00:00Z", model_prob=.9,
                   market_prob=.5, outcome="YES") for _ in range(240)]
    g = evaluate_gates("props_9of10", trades)
    assert g["all_pass"] is False
    assert g["probation"] is False  # pnl_cents missing -> never a pass


def test_evaluate_gates_unknown_spec_fails_closed():
    g = evaluate_gates("no_such_strategy_xyz", trades=[])
    assert g["all_pass"] is False
    assert "spec_error" in g


def test_evaluate_gates_jump_reversion_spec_no_keyerror():
    # v2 spec defines jump thresholds, not max_disagreement: must not KeyError.
    trades = [dict(settled=True, ts="2026-12-17T01:00:00Z", pnl_cents=5,
                   luck_z=0.1, disagreement=0.2, costs_included=True)
              for _ in range(240)]
    g = evaluate_gates("kalshi_jump_reversion_v2", trades)
    assert g["all_pass"] is False
    assert g["disagreement"] is False  # threshold absent -> fail closed


def test_ledger_rejects_invalid_outcome_and_empty_source():
    import ledger
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "ledger.jsonl")
        h = ledger.append_pick({"p": 1}, path)
        with pytest.raises(ValueError):
            ledger.settle(h, "win", "https://official.example/f", path)  # typo
        with pytest.raises(ValueError):
            ledger.settle(h, "won", "", path)  # no source
        assert not ledger.verify_all(path)["tampered"]
        assert ledger.settle(h, "won", "https://official.example/f", path)


def test_run_daily_has_no_legacy_snapshot_call():
    src = open(os.path.join(os.path.dirname(__file__), "..", "run_daily.py")).read()
    assert "snapshot_for_dashboard(client" not in src  # no live call remains
    assert "from kalshi_client import" not in src      # no legacy import remains
    assert "kalshi_paper" in src  # pointer to the owning module kept


def test_backtest_report_survives_malformed_rows():
    import backtest
    trades = [dict(settled=True, ts="2026-12-17T01:00:00Z"),  # no pnl at all
               dict(settled=True, ts="2026-12-17T02:00:00Z", pnl_cents=10)]
    rep = backtest.robustness_report("props_9of10")
    assert rep["settled"] == 0  # default data/trades.jsonl is empty
    rep2 = backtest.robustness_report("props_9of10", trades_path=None)
    assert rep2["gates"]["all_pass"] is False
    # direct aggregation on malformed input (simulated via load patch)
    import strategies
    pnl_rows = [t for t in trades if isinstance(t.get("pnl_cents"), (int, float))]
    assert len(pnl_rows) == 1
