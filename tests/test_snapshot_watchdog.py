"""B02 snapshot watchdog: public-data only, loop-safe, fail-closed contract."""
import json
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows" / "snapshot_watchdog.yml"


def test_watchdog_is_public_only_and_loop_safe():
    text = WF.read_text(encoding="utf-8")
    lowered = text.lower()
    # no credentials, no order placement, no live-mode switches
    assert "secrets." not in text
    assert "kalshi_private_key" not in lowered
    assert "kalshi_access_key_id" not in lowered
    assert "kalshi_demo_trading" not in lowered
    assert "place_demo_order" not in lowered
    assert "portfolio/orders" not in lowered
    # commits must be loop-safe and branch-scoped to main
    assert "[skip ci]" in text
    assert "git push origin HEAD:main" in text
    # staleness gate present: refresh only when the newest snapshot is old
    assert "45.0" in text
    assert 'stale ==' in text


def test_watchdog_age_gate_logic_current_state():
    """Mirror of the workflow's age gate against the committed state file."""
    p = ROOT / "data" / "site" / "kalshi" / "state.json"
    if not p.exists():
        return  # no state stored -> workflow would refresh (stale=True)
    st = json.loads(p.read_text())
    newest = max((r.get("ts", "") for r in st.values() if isinstance(r, dict)), default="")
    assert newest, "state rows must carry ts"
    t = datetime.fromisoformat(newest.replace("Z", "+00:00")).timestamp()
    age_min = (time.time() - t) / 60.0
    # The committed state must never claim to be fresher than it is; a
    # negative age (future timestamp) is itself a failure condition.
    assert age_min > -5.0, f"snapshot ts in the future: {age_min:.1f} min"
