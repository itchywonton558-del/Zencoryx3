"""Event lifecycle: one-way states, jump detection at exactly $0.10, verified settlement."""

import pytest

from pipeline.core.provenance import VERIFIED, Cell
from pipeline.kalshi.events import Event, EventBook, PricePoint


def ev() -> Event:
    return Event(event_ticker="E1", title="Test market", category="nba",
                 market_ticker="M1", open_time="2026-12-17T00:00:00Z")


def test_open_to_closed_to_resolved():
    e = ev()
    assert e.state == "open"
    e.close()
    assert e.state == "closed"
    e.resolve("YES")
    assert e.state == "resolved" and e.resolution == "YES"


def test_illegal_transitions_raise():
    e = ev()
    e.close()
    with pytest.raises(ValueError):
        e.close()
    with pytest.raises(ValueError):
        ev().resolve("MAYBE")


def test_settle_requires_resolution_first():
    with pytest.raises(ValueError):
        ev().settle({})


def test_settle_refused_without_verified_score():
    e = ev()
    e.resolve("NO")
    out = e.settle({"home_final": Cell(reason="unverified")})
    assert out["settled"] is False
    assert e.state == "resolved"


def test_settle_succeeds_with_verified_scores():
    e = ev()
    e.resolve("YES")
    ok = Cell(value=110, status=VERIFIED, source_id="ncaa_mbb_scores")
    out = e.settle({"home_final": ok, "away_final": ok})
    assert out["settled"] is True
    assert e.state == "settled"
    assert e.settled_at


def test_jump_detected_at_exactly_ten_cents():
    e = ev()
    assert e.add_price(PricePoint("t0", 0.50)) is None
    j = e.add_price(PricePoint("t1", 0.60))
    assert j is not None and j["direction"] == "up"
    assert j["delta"] == pytest.approx(0.10)


def test_small_move_is_not_a_jump():
    e = ev()
    e.add_price(PricePoint("t0", 0.50))
    assert e.add_price(PricePoint("t1", 0.59)) is None
    assert e.jumps == []


def test_down_jump_is_flagged():
    e = ev()
    e.add_price(PricePoint("t0", 0.70))
    j = e.add_price(PricePoint("t1", 0.55))
    assert j["direction"] == "down"


def test_jump_cause_is_unverified_not_invented():
    e = ev()
    e.add_price(PricePoint("t0", 0.50))
    j = e.add_price(PricePoint("t1", 0.65))
    assert j["cause"] is None
    assert j["cause_status"] == "unverified"


def test_book_counts_resolutions():
    book = EventBook()
    a, b = ev(), Event("E2", "t", "nfl", "M2")
    a.resolve("YES")
    b.resolve("NO")
    book.upsert(a)
    book.upsert(b)
    counts = book.resolution_counts()
    assert counts["YES"] == 1 and counts["NO"] == 1
    assert book.summary()["events"] == 2
