"""Full simulated cycle against the local emulator; no Kalshi account calls."""
import json
import os
import threading

import pytest
from werkzeug.serving import make_server

from src.kalshi.client import KalshiClient
from src.kalshi.emulator import create_app, default_slate
from src.kalshi.sim_engine import SimEngine
from src.paper import trader, performance
from src.strategy.backtest import default_spec, run_all
from src.strategy.ledger import Ledger
from src.strategy.pre_registration import freeze
from src.data import fixtures
from tests.conftest import load_key_id, load_pem


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    # 1) backtest on fixture -> gates
    rows = fixtures.generate(n_days=45, seed="paper-test")
    report = run_all(rows)
    data_dir = tmp_path_factory.mktemp("data")
    bt_path = data_dir / "backtest_report.json"
    with open(bt_path, "w") as f:
        json.dump(report, f)

    # 2) freeze passing strategies + ledger publication (pre-bet requirement)
    strat_dir = str(tmp_path_factory.mktemp("strategies"))
    ledger = Ledger(str(tmp_path_factory.mktemp("ledger") / "picks.jsonl"))
    passing = []
    for sid, res in report.items():
        if res.get("validation", {}).get("passed"):
            spec = default_spec(sid)
            spec.update({
                "hypothesis_ref": "test", "signal": sid, "universe": "fixture",
                "settlement_rule": "official outcome column, 1=line cleared",
                "created_utc": "2026-12-17", "author": "test",
            })
            freeze(spec, ledger, base_dir=strat_dir)
            passing.append(sid)
    assert passing, "fixture should yield at least one gate-passing strategy"

    # 3) emulator
    engine = SimEngine(state_path=None, speed=1.0, seed=7)
    default_slate(engine)
    app = create_app(engine, load_key_id(), load_pem())
    srv = make_server("127.0.0.1", 0, app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.socket.getsockname()[1]

    yield {"base": f"http://127.0.0.1:{port}/trade-api/v2", "engine": engine,
           "ledger": ledger, "passing": passing, "strat_dir": strat_dir,
           "bt_path": str(bt_path)}
    srv.shutdown()


def test_full_cycle(env, tmp_path, monkeypatch):
    trades_path = str(tmp_path / "trades.jsonl")
    monkeypatch.setattr(trader, "TRADES_PATH", trades_path)
    monkeypatch.setattr(trader, "REPORT_DIR", str(tmp_path))
    monkeypatch.setattr(trader, "BACKTEST_PATH", env["bt_path"])
    monkeypatch.setenv("LEDGER_PATH", env["ledger"].path)
    monkeypatch.setenv("STRATEGY_DIR", env["strat_dir"])
    monkeypatch.setenv("TRADES_PATH", trades_path)
    monkeypatch.setenv("PERF_MD", str(tmp_path / "perf.md"))
    monkeypatch.setattr(performance, "PERF_JSON", str(tmp_path / "perf.json"))

    out = trader.run_pass(env["base"], load_key_id(), load_pem(),
                          data_mode="SIMULATED", settle_after=False,
                          fast_forward=True, universe_limit=150)
    assert "error" not in out, out
    assert out["trades"] > 0, "gate-passing strategies should create local emulator trades"

    trades = [json.loads(l) for l in open(trades_path)]
    assert trades

    # every trade's pick was published BEFORE its order (hash chain)
    ok, msg = env["ledger"].verify()
    assert ok, msg
    picks = [e for e in env["ledger"].entries if e["type"] == "pick"]
    orders = [e for e in env["ledger"].entries if e["type"] == "order"]
    assert picks and orders
    pick_hashes = {e["hash"] for e in picks}
    for o in orders:
        assert o["payload"]["pick_hash"] in pick_hashes

    # fast-forward settled markets and stamped the ledger
    settled = [e for e in env["ledger"].entries if e["type"] == "settlement"]
    assert settled, "fast-forward should settle markets and stamp ledger"

    # performance report written and categorized
    perf = json.load(open(tmp_path / "perf.json"))
    assert perf["overall"]["n"] == len(trades)
    assert perf["by_strategy"], "must categorize by strategy"
    assert perf["by_league"], "must categorize by league"
    assert perf["by_edge_bucket"], "must categorize by edge bucket"


def test_failing_strategies_are_not_tradable(env, tmp_path, monkeypatch):
    rep = json.load(open(env["bt_path"]))
    failed = [sid for sid, res in rep.items()
              if res.get("validation") and not res["validation"]["passed"]]
    assert failed, "fixture should include at least one refused strategy"
    for sid in failed:
        assert sid not in env["passing"]
        with pytest.raises(Exception):
            from src.strategy.pre_registration import assert_can_bet
            assert_can_bet(sid, env["ledger"], base_dir=env["strat_dir"])


def test_live_demo_is_refused_before_client_construction(monkeypatch):
    def unexpected_client(*args, **kwargs):
        pytest.fail("LIVE_DEMO must be refused before creating a client")

    monkeypatch.setattr(trader, "KalshiClient", unexpected_client)
    result = trader.run_pass(
        "https://external-api.demo.kalshi.co/trade-api/v2",
        "unused-key-id", "unused-private-key", data_mode="LIVE_DEMO")

    assert "error" in result
    assert "LIVE_DEMO is disabled" in result["error"]
    assert "synthetic fixtures" in result["error"]


def test_simulated_run_refuses_remote_target_before_client_construction(monkeypatch):
    def unexpected_client(*args, **kwargs):
        pytest.fail("remote targets must be refused before creating a client")

    monkeypatch.setattr(trader, "KalshiClient", unexpected_client)
    result = trader.run_pass(
        "https://external-api.demo.kalshi.co/trade-api/v2",
        "unused-key-id", "unused-private-key", data_mode="SIMULATED")

    assert "error" in result
    assert "restricted to a loopback emulator" in result["error"]
    assert "No order was sent" in result["error"]


def test_execute_repeats_guard_for_direct_call(tmp_path, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(trader, "REPORT_DIR", str(tmp_path))
    remote_client = SimpleNamespace(
        base_url="https://external-api.demo.kalshi.co/trade-api/v2")
    with pytest.raises(RuntimeError, match="loopback emulator"):
        trader.execute(remote_client, [], ledger=None, specs={}, data_mode="SIMULATED")

    local_client = SimpleNamespace(base_url="http://127.0.0.1:8099/trade-api/v2")
    with pytest.raises(RuntimeError, match="LIVE_DEMO is disabled"):
        trader.execute(local_client, [], ledger=None, specs={}, data_mode="LIVE_DEMO")
    assert not list(tmp_path.iterdir())


def test_cli_refuses_live_demo_before_loading_key_files(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("KALSHI_KEY_ID", raising=False)
    monkeypatch.delenv("KALSHI_PRIVATE_KEY", raising=False)
    with pytest.raises(SystemExit) as exc:
        trader.main(["--base-url", "http://127.0.0.1:8099/trade-api/v2",
                     "--data-mode", "LIVE_DEMO"])
    assert exc.value.code == 2


def test_loopback_url_check_is_literal():
    assert trader.is_loopback_base_url("http://127.0.0.1:8099/trade-api/v2")
    assert trader.is_loopback_base_url("http://[::1]:8099/trade-api/v2")
    assert trader.is_loopback_base_url("http://localhost:8099/trade-api/v2")
    assert not trader.is_loopback_base_url("https://external-api.demo.kalshi.co/trade-api/v2")
    assert not trader.is_loopback_base_url("http://localhost.example/trade-api/v2")


def test_daily_workflow_never_injects_credentials_or_calls_remote_trader():
    from pathlib import Path

    workflow = (Path(__file__).resolve().parents[1]
                / ".github" / "workflows" / "daily.yml").read_text(encoding="utf-8")
    assert "secrets." not in workflow
    assert "KALSHI_PRIVATE_KEY" not in workflow
    assert "src.paper.trader" not in workflow
    assert "scripts/run_backtest.py" not in workflow
    assert "git push" not in workflow
    assert "python -m pipeline.cli paper" in workflow
    assert "SIMULATED" in workflow
