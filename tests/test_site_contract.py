"""The published surface must not contain an ungated number, or a secret."""

import json
import os

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA = os.path.join(ROOT, "docs", "data")


def load(name):
    path = os.path.join(DATA, name)
    if not os.path.exists(path):
        pytest.skip(f"{name} not built yet")
    return json.load(open(path, encoding="utf-8"))


def test_picks_surface_is_empty_while_inputs_are_unverified():
    picks = load("picks.json")
    slate = load("slate.json")
    publishable = sum(1 for g in slate["gates"] if g["publishable"])
    if publishable == 0:
        assert picks["picks"] == []
        assert picks["publishable"] is False


def test_projections_surface_is_separate_from_prices():
    proj = load("projections.json")
    assert proj["surface"] == "PROJECTION"
    assert "price" not in [c.lower() for c in proj["columns"]]


def test_bet_surface_never_hides_the_price_column():
    picks = load("picks.json")
    assert "dk_price_or_quote" in picks["columns"]
    assert "rotation_availability" in picks["columns"]
    assert "rho_source" in picks["columns"]


def test_every_gate_reports_a_reason_when_it_fails():
    slate = load("slate.json")
    for g in slate["gates"]:
        if not g["publishable"]:
            assert g["reason"], g["dataset"]


def test_flagged_page_lists_the_known_irregularities():
    flagged = load("flagged.json")
    areas = {i["area"] for i in flagged["items"]}
    assert "security" in areas          # exposed key
    assert "kalshi" in areas            # unreachable demo API
    assert flagged["count"] > 5


def test_ledger_is_verified_in_the_published_data():
    led = load("ledger.json")
    assert led["verification"]["ok"] is True
    assert led["verification"]["entries"] >= 1


def test_paper_report_is_labelled_simulated():
    paper = load("paper.json")
    assert paper["data_class"] == "SIMULATED"
    assert paper["report"]["trades"] >= 1


def test_no_secret_material_in_published_data():
    if not os.path.isdir(DATA):
        pytest.skip("nothing built")
    for fn in os.listdir(DATA):
        if not fn.endswith(".json"):
            continue
        txt = open(os.path.join(DATA, fn), encoding="utf-8", errors="ignore").read()
        assert "BEGIN PRIVATE KEY" not in txt, fn
        assert "MC4CAQAwBQYDK2Vw" not in txt, fn


def test_status_json_reconciles_with_its_own_files():
    status = load("status.json")
    assert status["build_hash"]
    assert status["counts"]["picks_published"] == 0


def test_every_data_class_is_declared():
    for name in ("slate.json", "picks.json", "projections.json", "paper.json", "events.json"):
        d = load(name)
        assert d["data_class"] in ("GATED", "SIMULATED", "MIXED", "FLAGGED", "LIVE"), name
