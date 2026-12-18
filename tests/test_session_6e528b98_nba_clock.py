"""The NBA fixture clock must not weaken the production freshness gate."""
from pipeline.collectors.base import Fetch
from pipeline.collectors.nba_cdn import run
from tests.test_nba_cdn import _schedule_body


def test_stale_schedule_is_still_refused_with_a_fixture_clock(tmp_path, monkeypatch):
    import pipeline.collectors.nba_cdn as mod

    class StaleFixtureClock(mod.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(
                2026, 12, 18, 13, tzinfo=mod.timezone.utc
            ).astimezone(tz)

    monkeypatch.setattr(mod, "datetime", StaleFixtureClock)
    monkeypatch.setattr(mod, "RESULTS_PATH", str(tmp_path / "results.json"))
    monkeypatch.setattr(mod, "FLAGS_PATH", str(tmp_path / "flags.jsonl"))
    monkeypatch.setattr(mod, "FETCH_LOG", str(tmp_path / "fetch.jsonl"))

    def fake_fetch(url):
        return Fetch(
            url=url,
            ok=True,
            status=200,
            retrieved_at="2026-12-17T00:00:00Z",
            sha256="schedule-hash",
            body=_schedule_body(),
        )

    summary = run(fetch_fn=fake_fetch, sleep_fn=lambda _: None)
    assert summary["new_verified"] == 0
    assert summary["schedule_fresh"] is False
    assert "stale" in summary["error"]
