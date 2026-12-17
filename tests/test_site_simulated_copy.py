"""Keep generated fixture accounting distinct from real/demo account records."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_public_performance_copy_cannot_be_mistaken_for_demo_activity():
    performance = (ROOT / "site/performance.html").read_text().lower()
    executive = (ROOT / "site/executive-summary.html").read_text().lower()
    home = (ROOT / "site/index.html").read_text().lower()

    assert "not demo-account performance" in performance
    assert "simulated fixture" in performance
    assert "not evidence of a profitable" in performance
    assert "not kalshi demo-account trades" in executive
    assert "synthetic simulator diagnostics" in executive
    assert "kalshi demo-account orders" in home
    assert "are not evidence of profitability" in home

    misleading_phrases = (
        "demo trades",
        "signed order",
        "$10k paper bankroll",
        "29.8% roi",
        "kalshi demo api path, fixture prices",
    )
    for phrase in misleading_phrases:
        assert phrase not in performance
        assert phrase not in executive
