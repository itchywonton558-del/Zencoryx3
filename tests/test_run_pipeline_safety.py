"""Safety checks for legacy runner mode selection."""
import subprocess
import sys


def test_legacy_runner_refuses_live_mode_before_side_effects():
    result = subprocess.run(
        [sys.executable, "scripts/run_pipeline.py", "--mode", "live"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert "LIVE mode is disabled" in result.stderr
