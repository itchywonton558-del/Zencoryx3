"""Regressions for arena-775dff50; all external-looking fixtures are synthetic."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from pipeline.collectors import nba_cdn
from pipeline.collectors.base import Fetch
from marketlab.replay import replay_strategy
from marketlab import report as marketlab_report
from marketlab.strategies import SPECS_DIR, load_spec
from scripts.build_live_console import main as console_main


def _schedule(meta_time: str) -> bytes:
    return json.dumps({
        "meta": {"time": meta_time},
        "leagueSchedule": {"seasonYear": "2026-27", "gameDates": []},
    }).encode()


def _run_schedule(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                  meta_time: str, retrieved_at: str | None, now_fn=None) -> dict:
    monkeypatch.setattr(nba_cdn, "RESULTS_PATH", str(tmp_path / "results.json"))
    monkeypatch.setattr(nba_cdn, "FLAGS_PATH", str(tmp_path / "flags.jsonl"))
    monkeypatch.setattr(nba_cdn, "FETCH_LOG", str(tmp_path / "fetch.jsonl"))

    def fake_fetch(url: str) -> Fetch:
        assert url == nba_cdn.SCHEDULE_URL
        return Fetch(url=url, ok=True, status=200, retrieved_at=retrieved_at,
                     sha256="abc123", body=_schedule(meta_time))

    return nba_cdn.run(fetch_fn=fake_fetch, sleep_fn=lambda _: None, now_fn=now_fn)


def test_nba_freshness_uses_fetch_time_not_processing_wall_clock(
        tmp_path, monkeypatch):
    # This fixture is deliberately old relative to the real wall clock. Its age
    # at retrieval was zero, so delayed processing must not erase valid evidence.
    summary = _run_schedule(tmp_path, monkeypatch, "2026-12-17T00:00:00Z",
                            "2026-12-17T00:00:00Z")
    assert summary["schedule_fresh"] is True
    assert summary["schedule_age_hours"] == 0
    assert summary["freshness_reference"] == "schedule_fetch.retrieved_at"
    assert summary["error"] == ""


def test_nba_injected_clock_controls_generation_not_freshness(tmp_path, monkeypatch):
    summary = _run_schedule(
        tmp_path, monkeypatch, "2026-12-17T00:00:00Z", "2026-12-17T00:00:00Z",
        now_fn=lambda: datetime(2030, 1, 1, tzinfo=timezone.utc),
    )
    assert summary["generated_at"] == "2030-01-01T00:00:00Z"
    assert summary["schedule_fresh"] is True
    assert summary["schedule_age_hours"] == 0
    with pytest.raises(ValueError, match="timezone-aware"):
        _run_schedule(
            tmp_path, monkeypatch, "2026-12-17T00:00:00Z", "2026-12-17T00:00:00Z",
            now_fn=lambda: datetime(2030, 1, 1),
        )


@pytest.mark.parametrize("meta,retrieved,expected_age", [
    ("2026-12-16T00:00:00Z", "2026-12-17T13:00:00Z", 37.0),  # >36h
    ("2026-12-17T01:00:00Z", "2026-12-17T00:00:00Z", -1.0),  # future
    ("2026-12-17T00:00:00", "2026-12-17T00:00:00Z", None),  # naive meta
    ("2026-12-17T00:00:00Z", "2026-12-17T00:00:00", None),  # naive retrieval
    ("2026-12-17T00:00:00Z", None, None),  # missing retrieval
])
def test_nba_stale_future_or_naive_evidence_fails_closed(
        tmp_path, monkeypatch, meta, retrieved, expected_age):
    summary = _run_schedule(tmp_path, monkeypatch, meta, retrieved)
    assert summary["schedule_fresh"] is False
    assert summary["schedule_age_hours"] == expected_age
    assert summary["new_verified"] == 0
    assert "stale" in summary["error"] and "unparsable" in summary["error"]
    assert json.loads((tmp_path / "results.json").read_text())["rows"] == []


def test_live_console_check_is_nonwriting_and_detects_source_changes(tmp_path):
    capture = tmp_path / "capture.json"
    out = tmp_path / "console.json"
    missing = tmp_path / "missing.json"
    capture.write_text(json.dumps({"generated_at": "2026-12-18T00:00:00Z",
                                   "data_class": "LIVE", "markets": []}))
    base = ["--capture", str(capture), "--demo-summary", str(missing),
            "--demo-trades", str(missing), "--props", str(missing),
            "--out", str(out)]
    assert console_main(base) == 0
    before = hashlib.sha256(out.read_bytes()).hexdigest()
    assert console_main(base + ["--check"]) == 0
    assert hashlib.sha256(out.read_bytes()).hexdigest() == before

    capture.write_text(json.dumps({"generated_at": "2026-12-18T01:00:00Z",
                                   "data_class": "LIVE", "markets": []}))
    assert console_main(base + ["--check"]) == 1
    # A failed check never repairs or overwrites the committed artifact.
    assert hashlib.sha256(out.read_bytes()).hexdigest() == before


def _points() -> list[dict]:
    return [
        {"ts": "2026-12-17T00:00:00Z", "ticker": "MX", "event_ticker": "E",
         "topic": "KXTEST", "source": "snapshot_30m", "last": 50.0,
         "yes_bid": 49.0, "yes_ask": 51.0, "no_bid": 49.0, "no_ask": 51.0,
         "yes_ask_size": 5.0, "no_ask_size": 5.0, "status": "active",
         "provenance": {"url": "https://example.invalid/0"}},
        {"ts": "2026-12-17T00:30:00Z", "ticker": "MX", "event_ticker": "E",
         "topic": "KXTEST", "source": "snapshot_30m", "last": 62.0,
         "yes_bid": 61.0, "yes_ask": 63.0, "no_bid": 37.0, "no_ask": 39.0,
         "yes_ask_size": 5.0, "no_ask_size": 5.0, "status": "active",
         "provenance": {"url": "https://example.invalid/1"}},
    ]


def _spec():
    return load_spec(str(Path(SPECS_DIR) / "jump_fade_v1.json"))


def _resolution(close_time):
    return {"MX": {"result": "yes", "close_time": close_time,
                   "source_url": "https://example.invalid/market/MX",
                   "fetched_at": "2026-12-17T01:00:00Z"}}


@pytest.mark.parametrize("close", ["2026-12-17T00:30:00Z",
                                   "2026-12-17T00:15:00Z"])
def test_replay_rejects_signal_at_or_after_recorded_close(close):
    doc = replay_strategy(_spec(), {"MX": _points()}, _resolution(close))
    assert doc["trades"] == []
    assert any(s["reason"] == "entry_at_or_after_close" for s in doc["skips"])


def test_replay_allows_only_proven_preclose_entry_and_stamps_evidence():
    close = "2026-12-17T00:30:01Z"
    doc = replay_strategy(_spec(), {"MX": _points()}, _resolution(close))
    assert len(doc["trades"]) == 1
    trade = doc["trades"][0]
    assert trade["entry_before_close"] is True
    assert trade["close_time"] == close
    assert trade["close_time_source"] == "https://example.invalid/market/MX"


def test_replay_missing_close_is_explicitly_unverified_not_assumed():
    doc = replay_strategy(_spec(), {"MX": _points()},
                          {"MX": {"result": "yes"}})
    assert len(doc["trades"]) == 1
    assert doc["trades"][0]["entry_before_close"] is None
    assert doc["trades"][0]["close_time"] is None


def test_replay_invalid_close_fails_closed():
    doc = replay_strategy(_spec(), {"MX": _points()}, _resolution("not-a-time"))
    assert doc["trades"] == []
    assert any(s["reason"].startswith("invalid_close_time") for s in doc["skips"])


@pytest.mark.parametrize("observed,status", [
    ("2026-12-17T00:30:00Z", "INVALID_NOT_AFTER_ENTRY"),
    ("2026-12-17T00:29:59Z", "INVALID_NOT_AFTER_ENTRY"),
    ("not-a-time", "UNVERIFIED_INVALID"),
])
def test_replay_withholds_explicit_invalid_settlement_observation(observed, status):
    resolution = _resolution("2026-12-17T02:00:00Z")
    resolution["MX"]["fetched_at"] = observed
    trade = replay_strategy(_spec(), {"MX": _points()}, resolution)["trades"][0]
    assert trade["graded"] is False
    assert trade["result"] is None
    assert trade["observed_result"] == "yes"
    assert trade["pnl_cents"] is None
    assert trade["settlement_observation_status"] == status


def test_replay_marks_missing_settlement_observation_unverified():
    resolution = _resolution("2026-12-17T02:00:00Z")
    del resolution["MX"]["fetched_at"]
    trade = replay_strategy(_spec(), {"MX": _points()}, resolution)["trades"][0]
    assert trade["settlement_observation_status"] == "UNVERIFIED_MISSING"
    assert trade["settlement_observed_at"] is None


def test_replay_marks_post_entry_settlement_observation_verified():
    resolution = _resolution("2026-12-17T02:00:00Z")
    trade = replay_strategy(_spec(), {"MX": _points()}, resolution)["trades"][0]
    assert trade["graded"] is True
    assert trade["settlement_observation_status"] == "VERIFIED_AFTER_ENTRY"


def test_resolution_result_does_not_borrow_snapshot_observation_time():
    resolution = _resolution("2026-12-17T02:00:00Z")
    del resolution["MX"]["fetched_at"]
    points = _points()
    points[1]["recorded_result"] = "no"
    trade = replay_strategy(_spec(), {"MX": points}, resolution)["trades"][0]
    assert trade["observed_result"] == "yes"
    assert trade["settlement_observed_at"] is None
    assert trade["settlement_observation_status"] == "UNVERIFIED_MISSING"


def test_report_honors_frozen_bootstrap_configuration(monkeypatch):
    spec = _spec()
    spec["gates"] = dict(spec["gates"], bootstrap_seed=17,
                         bootstrap_resamples=123, min_bootstrap_n=7)
    captured = {}

    def fake_bootstrap(pnls, seed, n_resamples):
        captured.update(seed=seed, n_resamples=n_resamples)
        return {"n": len(pnls), "seed": seed, "resamples": n_resamples,
                "mean": None, "ci95_lb": None, "ci95_ub": None, "_totals": []}

    monkeypatch.setattr(marketlab_report, "bootstrap_total_pnl", fake_bootstrap)
    marketlab_report.strategy_summary({"spec": spec, "trades": [], "skips": []}, 4)
    assert captured == {"seed": 17, "n_resamples": 123}

    rows = [{"pnl_cents": 1.0, "topic": "A" if i % 2 else "B",
             "entry_ts": f"2026-12-17T00:{i:02d}:00Z"} for i in range(6)]
    gates = marketlab_report.evaluate_gates(
        spec, rows, {"ci95_lb": 1.0, "bonferroni_lb": 1.0}, 4)
    assert gates["G3_bootstrap_ci"]["status"] == "not_evaluable"
    spec["gates"]["min_bootstrap_n"] = 6
    gates = marketlab_report.evaluate_gates(
        spec, rows, {"ci95_lb": 1.0, "bonferroni_lb": 1.0}, 4)
    assert gates["G3_bootstrap_ci"]["status"] == "pass"


def test_marketlab_cli_force_rebuilds_without_fetch(tmp_path, monkeypatch, capsys):
    from marketlab import cli

    report_path = tmp_path / "report.json"
    monkeypatch.setattr(marketlab_report, "OUT_PATH", str(report_path))
    monkeypatch.setattr(marketlab_report, "SITE_PATH", str(tmp_path / "site.json"))
    monkeypatch.setattr(cli, "REPORT_PATH", str(report_path))
    assert cli.main(["run"]) == 0
    capsys.readouterr()
    assert cli.main(["run"]) == 0
    assert "skipped" in json.loads(capsys.readouterr().out)
    replay_path = tmp_path / "complete-replay.json"
    assert cli.main(["run", "--force", "--replay-out", str(replay_path)]) == 0
    forced = json.loads(capsys.readouterr().out)
    assert forced["ok"] is True and "skipped" not in forced
    assert forced["fetch_skipped_reason"] is None
    replay_doc = json.loads(replay_path.read_text())
    published = json.loads(report_path.read_text())
    assert replay_doc["replayed_at"] == published["replayed_at"]
    assert replay_doc["n_trades"] == published["totals"]["trades"]
    assert len(replay_doc["results"]) == published["totals"]["strategies"]
    assert any(path.endswith("complete-replay.json") for path in forced["wrote"])
    assert cli.main(["run", "--force", "--replay-out"]) == 2


def test_marketlab_fetch_labels_report_with_post_backfill_inputs(tmp_path, monkeypatch, capsys):
    from marketlab import backfill, cli

    report_path = tmp_path / "report.json"
    monkeypatch.setattr(marketlab_report, "OUT_PATH", str(report_path))
    monkeypatch.setattr(marketlab_report, "SITE_PATH", str(tmp_path / "site.json"))
    monkeypatch.setattr(cli, "REPORT_PATH", str(report_path))
    monkeypatch.setattr(cli, "STATUS_PATH", str(tmp_path / "missing-status.json"))
    fingerprints = iter(["pre-fetch-fingerprint", "post-backfill-fingerprint"])
    monkeypatch.setattr(cli, "_inputs_fingerprint", lambda: next(fingerprints))
    calls = []

    def fake_backfill(max_tickers):
        calls.append(max_tickers)
        return {"status": "ok", "fetched_at": "2026-12-18T23:30:00Z"}

    monkeypatch.setattr(backfill, "run", fake_backfill)
    assert cli.main(["run", "--fetch"]) == 0
    capsys.readouterr()
    assert calls == [150]
    assert json.loads(report_path.read_text())["inputs_fingerprint"] == "post-backfill-fingerprint"
