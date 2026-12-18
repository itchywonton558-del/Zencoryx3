from pathlib import Path


def test_capture_and_console_publish_together():
    root = Path(__file__).resolve().parents[1]
    workflow = (root / '.github/workflows/kalshi_sports.yml').read_text()
    commands = [
        'python scripts/kalshi_sports.py --check',
        'python scripts/build_live_console.py',
        'python -m pytest -q tests/test_live_console.py',
        'git add docs/data/kalshi_sports.json docs/data/live_console.json',
        'git push origin',
    ]
    positions = [workflow.index(command) for command in commands]
    assert positions == sorted(positions)
