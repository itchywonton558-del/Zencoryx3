"""Guard the scheduled capture/derived-console publication sequence."""
from pathlib import Path


def test_capture_workflow_rebuilds_and_checks_console_before_push():
    text = (Path(__file__).resolve().parents[1] / '.github/workflows/kalshi_sports.yml').read_text()
    assert text.index('python scripts/kalshi_sports.py --check') < text.index('python scripts/build_live_console.py')
    assert 'git add docs/data/kalshi_sports.json docs/data/live_console.json' in text
    rebase = text.index('git pull --rebase origin')
    assert rebase < text.index('python -m pytest tests/test_live_console.py -q', rebase) < text.index('git push origin', rebase)
