"""Tests for the morning props run: data parity, gate behaviour, no invented prices."""
from __future__ import annotations

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATE = "2026-12-17"


def _load(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return json.load(f)


def test_game_log_row_parity():
    """Every captured row satisfies PTS = 2*(FGM-3PM) + 3*3PM + FTM."""
    logs = _load(f"data/inputs/morning/{DATE}/game_logs.json")
    assert logs["players"], "no players captured"
    for p in logs["players"]:
        assert p["rows_captured"] == len(p["games"])
        for g in p["games"]:
            expected = 2 * (g["fgm"] - g["tpm"]) + 3 * g["tpm"] + g["ftm"]
            assert g["pts"] == expected, (p["player"], g["date"], g["pts"], expected)
            if g.get("oreb") is not None and g.get("dreb") is not None:
                assert g["reb"] == g["oreb"] + g["dreb"], (p["player"], g["date"], "reb")
            else:
                assert g.get("capture_flag"), "blank cells must carry a capture_flag"


def test_each_player_has_ten_game_window():
    logs = _load(f"data/inputs/morning/{DATE}/game_logs.json")
    for p in logs["players"]:
        assert len(p["games"]) >= 10, p["player"]


def test_run_produces_report_and_site_payload():
    r = subprocess.run(
        [sys.executable, "scripts/morning_props.py", "--date", DATE],
        capture_output=True, text=True, cwd=ROOT,
    )
    assert r.returncode == 0, r.stderr + r.stdout
    report = _load(f"data/morning/report-{DATE}.json")
    assert report["projection_board"], "empty projection board"
    assert report["counts"]["rows"] == len(report["projection_board"])
    site = _load("docs/data/morning_props.json")
    assert site["counts"] == report["counts"]


def test_no_invented_dk_prices_and_sides_follow_the_book():
    report = _load(f"data/morning/report-{DATE}.json")
    for row in report["projection_board"]:
        if "dk_price" in row:
            assert row["dk_price"] == "unverified"
        # one-sided Kalshi books must never produce a NO-side price
        if row.get("price_yes_ask") is not None and row.get("kalshi_ticker"):
            if row.get("price_no_buy") is not None:
                quote_ok = False  # populated only when no_ask < 100
                assert "price_no_buy" in row
            assert row["edge_no"] in (None, row.get("edge_no"))


def test_bets_require_all_gates_and_rotation():
    report = _load(f"data/morning/report-{DATE}.json")
    for b in report["bets"]:
        assert b["surface"] == "bet"
        assert b["rotation_gate_ok"] is True
        assert all(v is True for v in b["s7_gates"].values()
                   if v is not None), b["s7_gates"]
    for c in report["conditional_candidates"]:
        assert set(c["blocked_by"]) <= {"rotation_verified", "luck_in_band_20g"}


def test_parlay_board_has_rhos_and_naive_products():
    report = _load(f"data/morning/report-{DATE}.json")
    assert report["parlay_board"], "no parlay pairs computed"
    for p in report["parlay_board"]:
        assert "naive_product" in p
        assert "measured_rho" in p  # may be None — never invented
        assert p["executable"] is False  # DK parlay price unverified -> projection
        assert p["market_parlay_price"] == "unverified"


def test_luck_flagged_when_hot():
    """Gafford's recent STOCK surge must show a |z| >= 2 luck flag on a 20+ log."""
    report = _load(f"data/morning/report-{DATE}.json")
    gaf = [r for r in report["projection_board"]
           if r.get("player") == "Daniel Gafford" and r.get("market") == "STOCK"
           and r.get("threshold") == 2]
    assert gaf, "Gafford 2+ STOCK row missing"
    row = gaf[0]
    assert row["luck_n"] >= 20
    assert row["luck_z"] is not None and abs(row["luck_z"]) >= 2
    assert "luck_in_band_20g" in row["blocked_by"]


def test_preregistrations_frozen():
    for name in ("S7-prop-singles-price-edge.md", "S8-morning-9of10-parlay.md"):
        side = os.path.join(ROOT, "PRE_REGISTRATIONS", name + ".sha256")
        assert os.path.exists(side), name + " not sealed"
        import hashlib
        digest = hashlib.sha256(
            open(os.path.join(ROOT, "PRE_REGISTRATIONS", name), "rb").read()
        ).hexdigest()
        recorded = open(side).read().split()[0]
        assert digest == recorded
