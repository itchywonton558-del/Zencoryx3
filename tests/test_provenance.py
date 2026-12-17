"""The gate that decides whether a number may be published at all."""

from datetime import timedelta

import pytest

from pipeline.core.provenance import (SIMULATED, STALE, UNVERIFIED, VERIFIED, Cell, Source,
                                      freshness_gate, provenance_gate, publishability, utcnow)


def live_source(dataset="schedule", age_hours: float = 0.5) -> Source:
    ts = (utcnow() - timedelta(hours=age_hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return Source(id="src", name="NBA schedule", url="https://www.nba.com/schedule",
                  publisher="NBA", dataset=dataset, retrieved_at=ts, http_status=200,
                  sha256="a" * 64, content_length=1234, url_validated=True)


def test_fresh_live_source_passes():
    g = freshness_gate("schedule", live_source())
    assert g.passed, g.reasons


def test_never_retrieved_source_fails():
    g = freshness_gate("schedule", Source(id="s", name="n", url="u", publisher="NBA",
                                          dataset="schedule"))
    assert not g.passed
    assert any("never retrieved" in r for r in g.reasons)


def test_unvalidated_url_fails_even_with_a_payload():
    src = live_source()
    src.url_validated = False
    g = freshness_gate("schedule", src)
    assert not g.passed
    assert any("not validated" in r for r in g.reasons)


def test_non_200_fails():
    src = live_source()
    src.http_status = 503
    assert not freshness_gate("schedule", src).passed


def test_stale_payload_fails_the_window():
    g = freshness_gate("injury_report", live_source("injury_report", age_hours=7))
    assert not g.passed
    assert any("window" in r for r in g.reasons)


def test_market_data_window_is_three_minutes():
    g = freshness_gate("kalshi_market", live_source("kalshi_market", age_hours=0.1))
    assert not g.passed          # 6 minutes old, window is 3 minutes
    g2 = freshness_gate("kalshi_market", live_source("kalshi_market", age_hours=0.02))
    assert g2.passed


def test_provenance_gate_requires_a_live_registered_source():
    src = live_source()
    sources = {src.id: src}
    ok = provenance_gate({"games": Cell(value=12, status=VERIFIED, source_id="src")}, sources)
    assert ok.passed

    bad = provenance_gate({"games": Cell(value=12, status=VERIFIED, source_id="missing")}, sources)
    assert not bad.passed


def test_provenance_gate_rejects_unverified_and_simulated_cells():
    src = live_source()
    g = provenance_gate({"x": Cell(status=UNVERIFIED, reason="no source"),
                         "y": Cell(status=SIMULATED)}, {src.id: src})
    assert not g.passed
    assert len(g.reasons) == 2


def test_provenance_gate_rejects_verified_cell_from_dead_source():
    src = live_source()
    src.retrieved_at = None
    g = provenance_gate({"x": Cell(value=1, status=VERIFIED, source_id=src.id)}, {src.id: src})
    assert not g.passed
    assert any("not live" in r for r in g.reasons)


def test_publishability_summarises_hard_blockers():
    good = freshness_gate("schedule", live_source())
    bad = freshness_gate("injury_report", None)
    out = publishability([good, bad])
    assert out["publishable"] is False
    assert out["failed"] == 1
    assert out["stamp"] == "BLOCKED"
    assert publishability([good])["publishable"] is True


def test_status_vocabulary_is_stable_for_the_frontend():
    assert {VERIFIED, STALE, UNVERIFIED, SIMULATED} == {"VERIFIED", "STALE", "UNVERIFIED",
                                                        "SIMULATED"}
