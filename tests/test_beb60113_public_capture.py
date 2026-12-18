"""Offline regressions for the session-owned read-only public capture."""
from __future__ import annotations

import ast
import hashlib
import io
import json
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts.beb60113_public_capture import (
    DEMO_BASES,
    DEFAULT_CANDIDATES,
    CaptureClient,
    Candidate,
    run_capture,
    validate_base,
    validate_output_dir,
    verify_capture,
)


class FakeResponse:
    def __init__(self, body: bytes, status: int = 200, url: str | None = None):
        self.body = body
        self.status = status
        self.url = url or "https://external-api.demo.kalshi.co/trade-api/v2/markets"

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def getcode(self):
        return self.status

    def read(self, size=-1):
        return self.body if size < 0 else self.body[:size]


class FakeOpener:
    def __init__(self, handler):
        self.handler = handler
        self.requests = []

    def open(self, request, timeout):
        self.requests.append((request, timeout))
        return self.handler(request)


@pytest.fixture
def clock():
    values = iter(
        [
            datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc),
            datetime(2026, 12, 18, 12, 0, 1, tzinfo=timezone.utc),
            datetime(2026, 12, 18, 12, 0, 2, tzinfo=timezone.utc),
        ]
        + [datetime(2026, 12, 18, 13, 0, tzinfo=timezone.utc)] * 300
    )
    return lambda: next(values)


def response_for(request):
    url = request.full_url
    if "/series/" in url and "/markets/" not in url:
        return FakeResponse(json.dumps({"series": {"ticker": "KXNBAGAME"}}).encode())
    if url.endswith("/orderbook?depth=10"):
        return FakeResponse(b'{"orderbook":{"yes":[[50,2]],"no":[]}}')
    if "/candlesticks?" in url:
        return FakeResponse(b'{"candlesticks":[{"price":50}]}')
    if "/markets?" in url:
        if "series_ticker=KXNBAGAME" in url:
            if "status=settled" in url:
                return FakeResponse(b'{"markets":[{"ticker":"OLD","result":"yes"}],"cursor":""}')
            return FakeResponse(
                b'{"markets":[{"ticker":"NBA-1","series_ticker":"KXNBAGAME"}],"cursor":"next"}'
            )
        return FakeResponse(b'{"markets":[{"ticker":"GLOBAL-1"}],"cursor":""}')
    raise AssertionError(url)


def make_client(tmp_path, handler=response_for, now=None):
    opener = FakeOpener(handler)
    client = CaptureClient(
        DEMO_BASES[0],
        tmp_path / "data" / "session_beb60113" / "run",
        opener=opener,
        now_fn=now or (lambda: datetime(2026, 12, 18, 12, tzinfo=timezone.utc)),
        request_interval_seconds=0,
    )
    return client, opener


def test_allowlists_reject_other_hosts_and_directories(tmp_path):
    for value in (
        "https://api.elections.kalshi.com/trade-api/v2",
        "https://external-api.demo.kalshi.co.evil.example/trade-api/v2",
        "http://external-api.demo.kalshi.co/trade-api/v2",
    ):
        with pytest.raises(ValueError):
            validate_base(value)
    assert validate_base(DEMO_BASES[1]) == DEMO_BASES[1]
    assert validate_base(DEMO_BASES[1] + "/") == DEMO_BASES[1]
    with pytest.raises(ValueError):
        validate_output_dir(tmp_path / "other" / "capture")
    with pytest.raises(ValueError):
        CaptureClient(DEMO_BASES[0], tmp_path / "data" / "session_beb60113_evil" / "run")


def test_output_directory_must_be_new(tmp_path):
    root = tmp_path / "data" / "session_beb60113" / "run"
    root.mkdir(parents=True)
    with pytest.raises(FileExistsError):
        CaptureClient(DEMO_BASES[0], root)


def test_candidates_exactly_match_the_existing_five_league_list():
    source_path = Path(__file__).resolve().parents[1] / "scripts/kalshi_sports.py"
    tree = ast.parse(source_path.read_text())
    values = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id in {"LEAGUES", "CORE_LEAGUES"}:
                values[node.target.id] = ast.literal_eval(node.value)
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id == "CORE_LEAGUES":
                values[target.id] = ast.literal_eval(node.value)
    expected = [
        Candidate(series, f"{league['key']}_candidate")
        for league in values["LEAGUES"]
        if league["key"] in values["CORE_LEAGUES"]
        for series in league["series"]
    ]
    assert list(DEFAULT_CANDIDATES) == expected
    assert len(DEFAULT_CANDIDATES) == 16


def test_path_is_bound_to_kind_before_any_network(tmp_path):
    client, opener = make_client(tmp_path)
    with pytest.raises(ValueError, match="not allowlisted"):
        client.get(
            "/portfolio/balance",
            kind="orderbook",
            series_ticker="KXNBAGAME",
            ticker="NBA-1",
        )
    with pytest.raises(ValueError, match="not allowlisted"):
        client.get(
            "/markets/NBA-1/orderbook",
            kind="candlesticks_fine",
            series_ticker="KXNBAGAME",
            ticker="NBA-1",
        )
    with pytest.raises(ValueError, match="not allowlisted"):
        client.get(
            "/series/KXNBAGAME",
            kind="series_metadata",
            series_ticker="KXNFLGAME",
        )
    assert opener.requests == []


def test_request_spacing_uses_injectable_monotonic_clock(tmp_path):
    monotonic_value = [100.0]
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        monotonic_value[0] += seconds

    client = CaptureClient(
        DEMO_BASES[0],
        tmp_path / "data/session_beb60113/spacing",
        opener=FakeOpener(response_for),
        now_fn=lambda: datetime(2026, 12, 18, 12, tzinfo=timezone.utc),
        monotonic_fn=lambda: monotonic_value[0],
        sleep_fn=sleep,
    )
    for _ in range(2):
        status, _, _ = client.get(
            "/markets", {"status": "open", "limit": 200}, kind="open_markets_global"
        )
        assert status == 200
    assert sleeps == pytest.approx([0.12])


def test_raw_bytes_manifest_and_independent_verification(tmp_path, clock):
    client, opener = make_client(tmp_path, now=clock)
    candidates = (Candidate("KXNBAGAME", "nba_candidate"),)
    summary = run_capture(client, candidates=candidates, global_pages=1)
    assert summary["ok"] and summary["complete"]
    assert summary["authentication_used"] is False
    assert summary["orders_placed"] == 0
    assert all(request.get_method() == "GET" for request, _ in opener.requests)
    assert all(request.full_url.startswith(DEMO_BASES[0]) for request, _ in opener.requests)
    assert summary["counts"]["detail_selected"] == 1
    assert summary["counts"]["detail_truncated"] == 0
    assert {row["classification"] for row in summary["series"]} == {"UNVERIFIED"}
    detail = summary["details"][0]
    assert detail["raw_series_ticker"] == "KXNBAGAME"
    assert detail["series_ticker_basis"] == "raw_market_row"
    source = next(record for record in client.records if record["kind"] == "open_markets")
    assert detail["source_market_url"] == source["url"]
    assert detail["source_market_response"] == source["file"]
    assert detail["source_market_sha256"] == source["sha256"]
    assert len(detail["coverage"]) == 3
    assert detail["coverage"][0]["levels_by_raw_field"] == {"yes": 1, "no": 0}
    assert detail["coverage"][0]["total_levels"] == 1
    assert detail["coverage"][1]["points"] == 1
    assert detail["coverage"][2]["points"] == 1
    assert summary["counts"]["detail_coverage_rows"] == 3
    assert summary["counts"]["orderbooks_with_levels"] == 1
    assert summary["counts"]["fine_candlesticks_with_points"] == 1
    assert summary["counts"]["coarse_candlesticks_with_points"] == 1
    assert summary["counts"]["candlestick_points"] == 2
    result = verify_capture(client.output_dir)
    assert result["records"] == len(client.records)
    assert result["detail_rows_verified"] == 1
    assert result["coverage_rows_verified"] == 3
    for record in client.records:
        body = (client.output_dir / record["file"]).read_bytes()
        assert hashlib.sha256(body).hexdigest() == record["sha256"]
        assert record["retrieved_at"].endswith("Z")
    manifest = (client.output_dir / "manifest.jsonl").read_text()
    assert len(manifest.splitlines()) == len(client.records)


def test_verifier_detects_tampering(tmp_path):
    client, _ = make_client(tmp_path)
    run_capture(client, candidates=(Candidate("KXNBAGAME", "nba_candidate"),), global_pages=1)
    record = next(row for row in client.records if row["file"])
    target = client.output_dir / record["file"]
    target.write_bytes(target.read_bytes() + b" ")
    with pytest.raises(ValueError, match="byte-count mismatch|SHA-256 mismatch"):
        verify_capture(client.output_dir)


def test_verifier_detects_coverage_tampering(tmp_path):
    client, _ = make_client(tmp_path)
    run_capture(
        client,
        candidates=(Candidate("KXNBAGAME", "nba_candidate"),),
        global_pages=1,
    )
    summary_path = client.output_dir / "capture_summary.json"
    summary = json.loads(summary_path.read_text())
    summary["details"][0]["coverage"][1]["points"] = 99
    summary_path.write_text(json.dumps(summary))
    with pytest.raises(ValueError, match="coverage value mismatch: points"):
        verify_capture(client.output_dir)


def test_verifier_detects_unmanifested_files_and_rewritten_urls(tmp_path):
    client, _ = make_client(tmp_path)
    run_capture(client, candidates=(), global_pages=1)
    extra = client.output_dir / "responses/999999_open_markets_global.json"
    extra.write_bytes(b"{}")
    with pytest.raises(ValueError, match="unmanifested|missing"):
        verify_capture(client.output_dir)
    extra.unlink()

    manifest_path = client.output_dir / "manifest.jsonl"
    record = json.loads(manifest_path.read_text())
    record["url"] = DEMO_BASES[0] + "/portfolio/balance"
    manifest_path.write_text(json.dumps(record) + "\n")
    with pytest.raises(ValueError, match="not allowlisted"):
        verify_capture(client.output_dir)


def test_pagination_is_bounded_and_cursor_is_forwarded(tmp_path):
    calls = []

    def handler(request):
        calls.append(request.full_url)
        if "GLOBAL" in request.full_url:
            raise AssertionError
        if "series_ticker=KXNBAGAME" in request.full_url and "status=open" in request.full_url:
            return FakeResponse(
                json.dumps(
                    {
                        "markets": [{"ticker": f"T{len(calls)}", "series_ticker": "KXNBAGAME"}],
                        "cursor": "next-cursor",
                    }
                ).encode()
            )
        return response_for(request)

    client, _ = make_client(tmp_path, handler=handler)
    summary = run_capture(
        client,
        candidates=(Candidate("KXNBAGAME", "nba_candidate"),),
        global_pages=1,
        series_pages=2,
        details_per_series=0,
    )
    assert summary["complete"]
    open_calls = [url for url in calls if "series_ticker=KXNBAGAME" in url and "status=open" in url]
    assert len(open_calls) == 2
    assert "cursor=next-cursor" in open_calls[1]


def test_detail_skips_missing_mismatched_and_duplicate_tickers(tmp_path):
    def handler(request):
        if "series_ticker=KXNBAGAME" in request.full_url and "status=open" in request.full_url:
            return FakeResponse(
                json.dumps(
                    {
                        "markets": [
                            {"series_ticker": "KXNBAGAME"},
                            {"ticker": "WRONG", "series_ticker": "OTHER"},
                            {"ticker": "SAME", "series_ticker": "KXNBAGAME"},
                            {"ticker": "SAME", "series_ticker": "KXNBAGAME"},
                        ],
                        "cursor": "",
                    }
                ).encode()
            )
        return response_for(request)

    client, opener = make_client(tmp_path, handler=handler)
    summary = run_capture(
        client,
        candidates=(Candidate("KXNBAGAME", "nba_candidate"),),
        global_pages=1,
    )
    assert summary["counts"]["detail_selected"] == 1
    warning_codes = {row["code"] for row in summary["warnings"]}
    assert {"detail_skipped_missing_ticker", "detail_skipped_series_mismatch", "detail_skipped_duplicate"} <= warning_codes
    paths = [request.full_url for request, _ in opener.requests]
    assert sum(path.endswith("/orderbook?depth=10") for path in paths) == 1


def test_missing_raw_series_uses_disclosed_query_routing_and_aggregates_warnings(tmp_path):
    def handler(request):
        if "series_ticker=KXNBAGAME" in request.full_url and "status=open" in request.full_url:
            return FakeResponse(
                json.dumps(
                    {
                        "markets": [
                            {"ticker": "MISSING-A", "event_ticker": "KXNBAGAME-EVENT"},
                            {"ticker": "MISSING-B", "event_ticker": "KXNBAGAME-EVENT"},
                        ],
                        "cursor": "",
                    }
                ).encode()
            )
        return response_for(request)

    client, opener = make_client(tmp_path, handler=handler)
    summary = run_capture(
        client,
        candidates=(Candidate("KXNBAGAME", "nba_candidate"),),
        global_pages=1,
        details_per_series=1,
    )
    assert summary["counts"]["detail_candidates"] == 2
    assert summary["counts"]["detail_selected"] == 1
    assert summary["counts"]["detail_truncated"] == 1
    assert summary["counts"]["warnings"] == 2
    assert summary["counts"]["warning_groups"] == 1
    assert summary["warnings"] == [
        {"code": "detail_series_field_missing", "detail": "KXNBAGAME", "count": 2}
    ]
    detail = summary["details"][0]
    assert detail["ticker"] == "MISSING-A"
    assert detail["series_ticker"] == "KXNBAGAME"
    assert detail["raw_series_ticker"] is None
    assert detail["series_ticker_basis"] == "explicit_candidate_query_raw_field_missing"
    assert detail["classification"] == "UNVERIFIED"
    detail_records = [record for record in client.records if record["ticker"] == "MISSING-A"]
    assert len(detail_records) == 3
    assert {record["series_ticker_basis"] for record in detail_records} == {
        "explicit_candidate_query_raw_field_missing"
    }
    paths = [request.full_url for request, _ in opener.requests]
    assert sum(path.endswith("/orderbook?depth=10") for path in paths) == 1
    assert sum("/candlesticks?" in path for path in paths) == 2
    assert verify_capture(client.output_dir)["detail_rows_verified"] == 1

    summary_path = client.output_dir / "capture_summary.json"
    tampered = json.loads(summary_path.read_text())
    tampered["details"][0]["raw_series_ticker"] = "KXNBAGAME"
    summary_path.write_text(json.dumps(tampered))
    with pytest.raises(ValueError, match="silently filled"):
        verify_capture(client.output_dir)


def test_http_error_raw_body_is_preserved_and_exit_is_not_ok(tmp_path):
    def handler(request):
        raise urllib.error.HTTPError(
            request.full_url, 429, "rate limited", {}, io.BytesIO(b'{"error":"limited"}')
        )

    client, _ = make_client(tmp_path, handler=handler)
    summary = run_capture(client, candidates=(), global_pages=1)
    assert not summary["ok"] and not summary["complete"]
    record = client.records[0]
    assert record["status"] == 429
    assert (client.output_dir / record["file"]).read_bytes() == b'{"error":"limited"}'


def test_valid_json_with_unexpected_schema_is_not_usable_evidence(tmp_path):
    client, _ = make_client(
        tmp_path, handler=lambda request: FakeResponse(b'{"error":"unexpected"}')
    )
    summary = run_capture(client, candidates=(), global_pages=1)
    record = client.records[0]
    assert record["status"] == 200
    assert record["json_valid"] is True
    assert record["schema_valid"] is False
    assert not summary["ok"] and not summary["complete"]
    assert summary["counts"]["schema_valid"] == 0
    assert {row["code"] for row in summary["warnings"]} == {"invalid_response_schema"}
    assert verify_capture(client.output_dir)["schema_valid_responses"] == 0


def test_transport_error_and_oversize_response_are_recorded(tmp_path):
    def unavailable(request):
        raise urllib.error.URLError("offline")

    client, _ = make_client(tmp_path, handler=unavailable)
    summary = run_capture(client, candidates=(), global_pages=1)
    assert not summary["ok"]
    assert client.records[0]["error_type"] == "URLError"
    assert client.records[0]["file"] is None
    assert verify_capture(client.output_dir)["ok"]

    oversized, _ = make_client(
        tmp_path / "second", handler=lambda request: FakeResponse(b"x" * 2048)
    )
    oversized.max_response_bytes = 1024
    summary = run_capture(oversized, candidates=(), global_pages=1)
    assert summary["counts"]["raw_files"] == 0
    assert oversized.records[0]["error_type"] == "response_too_large"


def test_naive_clock_is_rejected_before_network(tmp_path):
    client, opener = make_client(tmp_path, now=lambda: datetime(2026, 12, 18, 12))
    with pytest.raises(ValueError, match="timezone-aware"):
        run_capture(client, candidates=(), global_pages=1, now_fn=client.now_fn)
    assert opener.requests == []


def test_invalid_pagination_and_intervals_are_rejected(tmp_path):
    client, opener = make_client(tmp_path)
    for kwargs in (
        {"global_pages": 0},
        {"global_pages": 6},
        {"series_pages": 4},
        {"details_per_series": 6},
        {"fine_hours": 0},
        {"coarse_hours": 10},
    ):
        with pytest.raises(ValueError):
            run_capture(client, candidates=(), **kwargs)
    with pytest.raises(ValueError, match="unchanged subset"):
        run_capture(client, candidates=(Candidate("UNKNOWN", "unverified"),))
    with pytest.raises(ValueError, match="duplicate candidates"):
        run_capture(client, candidates=(DEFAULT_CANDIDATES[0], DEFAULT_CANDIDATES[0]))
    assert opener.requests == []


def test_default_capture_is_bounded(tmp_path):
    client, opener = make_client(tmp_path)
    summary = run_capture(client)
    expected_upper_bound = 2 + 16 * (1 + 1 + 1) + 16 * 1 * 3
    assert summary["counts"]["requests"] <= expected_upper_bound
    assert summary["request_bound"] == expected_upper_bound
    assert summary["exhaustive"] is False
    assert len(opener.requests) == summary["counts"]["requests"]


def test_redirect_handler_never_follows_to_another_host(tmp_path):
    # The opener constructed by CaptureClient has the explicit no-redirect policy;
    # inspect that policy rather than making a network request.
    policy = CaptureClient(
        DEMO_BASES[0], tmp_path / "data/session_beb60113/redirect-test"
    ).opener.handlers
    assert any(type(handler).__name__ == "_NoRedirect" for handler in policy)


def test_workflow_is_branch_scoped_read_only_and_verifies_before_push():
    root = Path(__file__).resolve().parents[1]
    workflow_path = root / ".github/workflows/beb60113_public_capture.yml"
    text = workflow_path.read_text()
    # Standard-library structural checks avoid adding a YAML package to CI's
    # requirements. The trigger block ends at the next top-level key.
    trigger = text.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
    assert "  workflow_dispatch:\n" in trigger
    assert "  push:\n" in trigger
    assert "      - arena/beb60113-zencoryx3\n" in trigger
    for path in (
        ".github/workflows/beb60113_public_capture.yml",
        "scripts/beb60113_public_capture.py",
        "tests/test_beb60113_public_capture.py",
    ):
        assert f"      - {path}\n" in trigger
    assert "  schedule:" not in trigger
    assert "\npermissions:\n  contents: write\n" in text
    assert 'run: python -m pip install --quiet "pytest>=8.0"' in text
    assert "PyYAML" not in text
    assert "--details-per-series 5" in text
    assert "KALSHI_" not in text
    assert "if: always() && steps.capture.outputs.dir != ''" in text
    assert "/orders" not in text and "portfolio/" not in text
    assert text.index("verify_capture") < text.index("upload-artifact") < text.index("git pull --rebase")
    assert "|| true" not in text
    assert "[skip ci]" in text


def test_capture_module_has_no_secret_or_order_code_path():
    source = Path(__file__).resolve().parents[1].joinpath(
        "scripts/beb60113_public_capture.py"
    ).read_text()
    assert "os.environ" not in source and "getenv" not in source
    assert '"POST"' not in source and '"DELETE"' not in source
    assert '"PUT"' not in source and '"PATCH"' not in source
    assert "/orders" not in source and "/portfolio/" not in source
