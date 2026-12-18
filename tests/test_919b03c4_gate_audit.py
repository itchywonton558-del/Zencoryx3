"""Isolated regression documenting a legacy prop-promotion gate defect.

Synthetic inputs only; the legacy daily job is separately hard-blocked.
"""
from datetime import datetime, timezone
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from props_engine import scan_slate


@pytest.mark.xfail(reason="legacy scan trusts input flags despite using dependent estimators", strict=False)
def test_legacy_scanner_must_not_promote_same_log_estimators():
    now = datetime.now(timezone.utc).isoformat()
    props = [{
        "league": "NBA", "player": "Synthetic", "market": "points", "line": 9.5,
        "odds": 100, "game_log": [{"stat": v} for v in ([10.5, 12.5] * 5 + [11.5] * 10)],
        "source": "https://www.nba.com/", "retrieved_at": now,
        "market_source": "https://sportsbook.draftkings.com/", "market_retrieved_at": now,
        "official_source_verified": True, "market_source_verified": True,
        "estimators_independent_validated": True, "model_validation_passed": True,
        "rotation_availability": "synthetic",
    }]
    assert scan_slate(props)["bets"] == []
