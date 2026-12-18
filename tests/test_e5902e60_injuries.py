"""Offline regressions for official NBA injury revision provenance (arena-e5902e60)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from pipeline.build import build_site
from pipeline.collectors import nba_web

ROOT = Path(__file__).resolve().parents[1]
HUB = nba_web.INJURY_HUB_URL
PDF_ROOT = "https://ak-static.cms.nba.com/referee/injury/"


def _url(stamp: str) -> str:
    return f"{PDF_ROOT}Injury-Report_2026-12-17_{stamp}.pdf"


def _label(stamp: str) -> str:
    hour, minute, ampm = stamp[:2], stamp[3:5], stamp[5:]
    return f"2026-12-17 {hour}:{minute} {ampm} ET"


def _text(status: str) -> str:
    return (
        "Injury Report: 12/17/26 10:30 AM\n"
        "12/17/2026 07:00 (ET) DAL@PHI Philadelphia 76ers Brown, Jaylen "
        f"{status} Injury/Illness - Illness\n"
    )


class FakeFetch:
    def __init__(self, routes: dict[str, str | bytes]):
        self.routes = routes

    def __call__(self, url: str, max_bytes: int | None = None) -> dict:
        del max_bytes
        body = self.routes.get(url)
        if body is None:
            return {"ok": False, "body": b"", "error": "not found", "status": 404,
                    "sha256": "", "retrieved_at": "", "bytes": 0}
        raw = body.encode() if isinstance(body, str) else body
        return {"ok": True, "body": raw, "error": None, "status": 200,
                "sha256": hashlib.sha256(raw).hexdigest(),
                "retrieved_at": "2026-12-17T20:40:15Z", "bytes": len(raw)}


def _isolate_collector(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(nba_web, "INJ_MANIFEST", str(tmp_path / "inj" / "reports.jsonl"))
    monkeypatch.setattr(nba_web, "INJ_LATEST", str(tmp_path / "inj" / "latest.json"))
    monkeypatch.setattr(nba_web, "INJ_PDF_TEXT_DIR", str(tmp_path / "inj" / "pdfs"))
    monkeypatch.setattr(nba_web, "STATUS_PATH", str(tmp_path / "status.json"))


def _hub(*stamps: str) -> str:
    return "".join(f'<a href="{_url(stamp)}">report</a>' for stamp in stamps)


def test_revision_key_is_chronological_and_fail_closed():
    stamps = ["12_00PM", "10_00AM", "12_15AM", "09_00AM", "12_00AM"]
    records = [{"revision_label": _label(stamp)} for stamp in stamps]
    ordered = sorted(records, key=nba_web.injury_revision_key)
    assert [r["revision_label"] for r in ordered] == [
        "2026-12-17 12:00 AM ET", "2026-12-17 12:15 AM ET",
        "2026-12-17 09:00 AM ET", "2026-12-17 10:00 AM ET",
        "2026-12-17 12:00 PM ET",
    ]
    with pytest.raises(ValueError, match="revision_label"):
        nba_web.injury_revision_key({})
    with pytest.raises(ValueError, match="invalid official injury revision_label"):
        nba_web.injury_revision_key({"revision_label": "later today"})


def test_batch_diff_uses_immediate_predecessor_not_prebatch_latest(tmp_path, monkeypatch):
    _isolate_collector(tmp_path, monkeypatch)
    stamps = ["12_00AM", "09_00AM", "10_00AM"]
    routes: dict[str, str | bytes] = {HUB: _hub("10_00AM", "12_00AM", "09_00AM")}
    texts = {}
    for stamp, status in zip(stamps, ["Questionable", "Doubtful", "Out"]):
        routes[_url(stamp)] = f"pdf-{stamp}".encode()
        texts[f"pdf-{stamp}"] = _text(status)
    fetch = FakeFetch(routes)

    result = nba_web.collect_injuries(
        fetch_fn=fetch, text_fn=lambda body: texts[body.decode()], max_new=4)

    assert result["stored_this_run"] == 3
    latest = json.loads((tmp_path / "inj" / "latest.json").read_text())
    assert latest["revision_label"] == "2026-12-17 10:00 AM ET"
    assert latest["previous_revision_label"] == "2026-12-17 09:00 AM ET"
    assert latest["previous_pdf_url"] == _url("09_00AM")
    assert latest["previous_pdf_sha256"] == hashlib.sha256(b"pdf-09_00AM").hexdigest()
    assert latest["previous_retrieved_at"] == "2026-12-17T20:40:15Z"
    assert latest["changes_vs_previous"] == [{
        "matchup": "DAL@PHI", "team": "Philadelphia 76ers", "player": "Brown, Jaylen",
        "prev_status": "Doubtful", "new_status": "Out", "change": "status_change",
    }]


def test_late_older_pdf_does_not_regress_latest_and_noop_is_idempotent(tmp_path, monkeypatch):
    _isolate_collector(tmp_path, monkeypatch)
    routes: dict[str, str | bytes] = {HUB: _hub("12_00PM"), _url("12_00PM"): b"pdf-12_00PM"}
    texts = {"pdf-12_00PM": _text("Probable"), "pdf-10_00AM": _text("Questionable"),
             "pdf-11_00AM": _text("Doubtful")}
    fetch = FakeFetch(routes)
    text_fn = lambda body: texts[body.decode()]
    nba_web.collect_injuries(fetch_fn=fetch, text_fn=text_fn)

    routes[HUB] = _hub("11_00AM", "12_00PM", "10_00AM")
    routes[_url("10_00AM")] = b"pdf-10_00AM"
    routes[_url("11_00AM")] = b"pdf-11_00AM"
    result = nba_web.collect_injuries(fetch_fn=fetch, text_fn=text_fn)
    assert result["stored_this_run"] == 2

    latest_path = tmp_path / "inj" / "latest.json"
    latest = json.loads(latest_path.read_text())
    assert latest["revision_label"] == "2026-12-17 12:00 PM ET"
    assert latest["pdf_url"] == _url("12_00PM")
    assert latest["previous_revision_label"] == "2026-12-17 11:00 AM ET"
    assert latest["previous_pdf_url"] == _url("11_00AM")
    assert latest["changes_vs_previous"][0]["prev_status"] == "Doubtful"
    assert latest["changes_vs_previous"][0]["new_status"] == "Probable"

    before = latest_path.read_bytes()
    noop = nba_web.collect_injuries(fetch_fn=fetch, text_fn=text_fn)
    assert noop["stored_this_run"] == 0
    assert latest_path.read_bytes() == before


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1, sort_keys=True) + "\n")


def _build_fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                   previous_label: str = "2026-12-17 10:00 AM ET") -> dict:
    monkeypatch.setattr(build_site, "ROOT", str(tmp_path))
    monkeypatch.setattr(build_site, "DATA_DIR", str(tmp_path / "docs" / "data"))
    previous = {
        "filename": "Injury-Report_2026-12-17_10_00AM.pdf",
        "revision_label": "2026-12-17 10:00 AM ET", "url": _url("10_00AM"),
        "retrieved_at": "2026-12-17T15:00:00Z", "sha256": "a" * 64,
        "rows_parsed": 1, "text_path": "data/injuries/nba/pdfs/previous.txt",
    }
    current = {
        "filename": "Injury-Report_2026-12-17_10_15AM.pdf",
        "revision_label": "2026-12-17 10:15 AM ET", "url": _url("10_15AM"),
        "retrieved_at": "2026-12-17T15:15:00Z", "sha256": "b" * 64,
        "rows_parsed": 1, "text_path": "data/injuries/nba/pdfs/current.txt",
    }
    pdf_dir = tmp_path / "data" / "injuries" / "nba" / "pdfs"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    previous_text = _text("Questionable").replace("10:30 AM", "10:00 AM")
    current_text = _text("Out").replace("10:30 AM", "10:15 AM")
    (pdf_dir / "previous.txt").write_text(previous_text)
    (pdf_dir / "current.txt").write_text(current_text)
    previous_rows = nba_web.parse_injury_text(previous_text)
    current_rows = nba_web.parse_injury_text(current_text)
    expected_changes = nba_web.diff_injury_rows(previous_rows, current_rows)

    manifest_path = tmp_path / "data" / "injuries" / "nba" / "reports.jsonl"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    # Deliberately reverse append order: publisher must use official revision chronology.
    manifest_path.write_text("\n".join(json.dumps(r) for r in [current, previous]) + "\n")
    _write_json(tmp_path / "data" / "injuries" / "nba" / "latest.json", {
        "generated_at": "2026-12-17T15:15:01Z", "league": "NBA",
        "revision_label": current["revision_label"], "pdf_url": current["url"],
        "pdf_sha256": current["sha256"], "retrieved_at": current["retrieved_at"],
        "hub_url": HUB, "hub_sha256": "c" * 64,
        "previous_revision_label": previous_label,
        "previous_pdf_url": previous["url"], "previous_pdf_sha256": previous["sha256"],
        "previous_retrieved_at": previous["retrieved_at"],
        "rows": current_rows, "changes_vs_previous": expected_changes,
    })
    return build_site.build_injuries()


def test_publisher_adds_row_sources_and_both_consecutive_report_identities(tmp_path, monkeypatch):
    out = _build_fixture(tmp_path, monkeypatch)
    assert out["data_class"] == "OBSERVED"
    assert out["banner"]["status"] == "VERIFIED"
    assert [r["report_revision_time"] for r in out["reports"]] == [
        "2026-12-17 10:00 AM ET", "2026-12-17 10:15 AM ET"]
    assert out["latest_rows"][0]["source_url"] == _url("10_15AM")
    change = out["status_changes"][0]
    assert change["previous_revision_time"] == "2026-12-17 10:00 AM ET"
    assert change["changed_at"] == "2026-12-17 10:15 AM ET"
    assert change["previous_retrieval_time"] == "2026-12-17T15:00:00Z"
    assert change["retrieval_time"] == "2026-12-17T15:15:00Z"
    assert change["previous_report_sha256"] == "a" * 64
    assert change["report_sha256"] == "b" * 64
    assert change["previous_source_url"] == _url("10_00AM")
    assert change["source_url"] == _url("10_15AM")
    assert change["source"] == change["source_url"]  # PR #111 legacy-auditor compatibility


def test_publisher_withholds_latest_and_diff_for_nonconsecutive_metadata(tmp_path, monkeypatch):
    out = _build_fixture(tmp_path, monkeypatch, previous_label="2026-12-17 09:45 AM ET")
    assert out["data_class"] == "GATED"
    assert out["banner"]["status"] == "UNVERIFIED"
    assert out["latest_rows"] == []
    assert out["status_changes"] == []
    assert len(out["reports"]) == 2  # official timeline remains reviewable
    assert out["provenance"]["consecutive_predecessor_matches"] is False


def test_publisher_withholds_a_tampered_cached_diff(tmp_path, monkeypatch):
    out = _build_fixture(tmp_path, monkeypatch)
    assert out["data_class"] == "OBSERVED"
    latest_path = tmp_path / "data" / "injuries" / "nba" / "latest.json"
    latest = json.loads(latest_path.read_text())
    latest["changes_vs_previous"][0]["new_status"] = "Probable"
    _write_json(latest_path, latest)

    gated = build_site.build_injuries()
    assert gated["data_class"] == "GATED"
    assert gated["latest_rows"] == []
    assert gated["status_changes"] == []
    assert gated["provenance"]["latest_rows_recompute_from_stored_text"] is True
    assert gated["provenance"]["diff_recomputes_from_stored_texts"] is False
    assert "do not recompute exactly" in gated["banner"]["reason"]


def test_checked_in_latest_recomputes_from_actual_consecutive_stored_reports():
    manifest_path = ROOT / "data" / "injuries" / "nba" / "reports.jsonl"
    latest_path = ROOT / "data" / "injuries" / "nba" / "latest.json"
    if not manifest_path.exists() or not latest_path.exists():
        pytest.skip("no stored official injury capture in this checkout")
    manifest = [json.loads(line) for line in manifest_path.read_text().splitlines() if line.strip()]
    latest = json.loads(latest_path.read_text())
    ordered = sorted(manifest, key=nba_web.injury_revision_key)
    for entry in manifest:
        assert entry["url"].startswith(PDF_ROOT)
        assert entry["retrieved_at"]
        assert len(entry["sha256"]) == 64
        assert (ROOT / entry["text_path"]).is_file()
    current, previous = ordered[-1], ordered[-2]
    assert latest["revision_label"] == current["revision_label"]
    assert latest["pdf_url"] == current["url"]
    assert latest["pdf_sha256"] == current["sha256"]
    assert latest["retrieved_at"] == current["retrieved_at"]
    assert latest["previous_revision_label"] == previous["revision_label"]
    assert latest["previous_pdf_url"] == previous["url"]
    assert latest["previous_pdf_sha256"] == previous["sha256"]
    assert latest["previous_retrieved_at"] == previous["retrieved_at"]
    previous_rows = nba_web.parse_injury_text((ROOT / previous["text_path"]).read_text())
    current_rows = nba_web.parse_injury_text((ROOT / current["text_path"]).read_text())
    assert latest["rows"] == current_rows
    assert latest["changes_vs_previous"] == nba_web.diff_injury_rows(previous_rows, current_rows)


def test_injury_page_renders_source_links_and_no_stale_empty_state_copy():
    html = (ROOT / "docs" / "injuries.html").read_text()
    assert html.count('key: "source_url"') >= 2
    assert "previous_source_url" in html
    assert "Z.link(r.source_url" in html
    assert "Z.link(r.previous_source_url" in html
    assert "In this environment neither timestamp exists" not in html
