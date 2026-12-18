"""X6 — the live-site probe must mirror what the deploy actually publishes.

Every prior session recorded the same limitation: the sandbox cannot fetch
``*.github.io``, so the deployed site was only ever confirmed through the Pages
*build API*. ``tools/pages_probe.py`` closes that from a runner; these tests
pin the parts that can be verified offline so the probe cannot silently drift
out of sync with ``python/site_check.py`` (the packager it mirrors).
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "pages_probe.py"
WF = ROOT / ".github" / "workflows" / "pages_probe.yml"


def _load():
    spec = importlib.util.spec_from_file_location("pages_probe", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


P = _load()


def test_self_test_passes_offline() -> None:
    """The contract test must not need the network — it runs before the probe."""
    assert P.self_test() == 0


def test_expected_set_covers_everything_site_check_stages() -> None:
    rels = {r for r, _ in P.expected_files(ROOT)}

    # root html
    assert {p.name for p in ROOT.glob("*.html")} <= rels
    # docs/ (pages, assets, JSON data) and site/ (research site) are copied whole
    for base in ("docs", "site", "assets"):
        on_disk = {
            p.relative_to(ROOT).as_posix()
            for p in (ROOT / base).rglob("*")
            if p.is_file()
        }
        missing = on_disk - rels
        assert not missing, f"{base}/ files the probe would never check: {sorted(missing)[:5]}"
    # data/site/ with site_check.py's own ignore rule
    site_data = {
        p.relative_to(ROOT).as_posix()
        for p in (ROOT / "data" / "site").rglob("*")
        if p.is_file() and "error" not in p.name
    }
    assert site_data <= rels, "data/site files the probe would never check"
    assert not any(r.startswith("data/site/") and "error" in Path(r).name for r in rels), (
        "site_check.py excludes *error* files; the probe must too"
    )
    # nothing outside the staged set sneaks in
    allowed = (".html", ".json", ".jsonl", ".css", ".js", ".svg", ".png", ".ico",
               ".txt", ".md", ".csv", ".webmanifest", ".map")
    for r in rels:
        assert r.endswith(allowed) or Path(r).name == ".nojekyll", r


def test_no_duplicate_urls() -> None:
    files = P.expected_files(ROOT)
    rels = [r for r, _ in files]
    assert len(rels) == len(set(rels))


def test_default_base_is_the_published_site() -> None:
    assert P.DEFAULT_BASE == "https://itchywonton558-del.github.io/Zencoryx3"


def test_classification_drives_the_right_check() -> None:
    assert P._classify("docs/index.html") == "html"
    assert P._classify("docs/data/kalshi_sports.json") == "json"
    assert P._classify("data/site/kalshi/ticks.jsonl") == "asset"
    assert P._classify("assets/css/site.css") == "asset"
    # site/.nojekyll is a zero-byte marker: published as-is, never "empty content"
    assert P._classify("site/.nojekyll") == "marker"


def test_probe_end_to_end_against_a_local_server(tmp_path: Path) -> None:
    """Drive the real probe loop offline: good, empty, invalid and absent files."""
    import threading
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    # --- a miniature of the staged site -------------------------------------
    (tmp_path / "index.html").write_text(
        '<html><head><title>Z</title></head><body>'
        '<a href="docs/index.html">go</a></body></html>', encoding="utf-8")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "index.html").write_text(
        "<html><head><title>Dashboard · Zencoryx3</title></head>"
        "<body>Zencoryx3</body></html>", encoding="utf-8")
    (tmp_path / "docs" / "data").mkdir()
    (tmp_path / "docs" / "data" / "good.json").write_text('{"ok": true}', encoding="utf-8")
    (tmp_path / "docs" / "data" / "bad.json").write_text("{not json", encoding="utf-8")
    (tmp_path / "docs" / "empty.html").write_text("", encoding="utf-8")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "site.css").write_text("body{}", encoding="utf-8")
    (tmp_path / "site").mkdir()
    (tmp_path / "site" / "index.html").write_text(
        "<html><body>research</body></html>", encoding="utf-8")
    (tmp_path / "site" / ".nojekyll").write_bytes(b"")          # zero-byte marker, must pass
    (tmp_path / "data" / "site").mkdir(parents=True)
    (tmp_path / "data" / "site" / "state.json").write_text("{}", encoding="utf-8")

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *args):  # noqa: D102 - silence the test server
            pass

    handler = partial(Quiet, directory=str(tmp_path))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        report = P.run(base, root=tmp_path, attempts=1)
        # a file the deploy never published -> real HTTP 404 from the same server
        absent = P.probe_one(base, "docs/gone.html", attempts=1)
    finally:
        httpd.shutdown()
        httpd.server_close()

    by_path = {r["path"]: r for r in report["files"]}
    assert by_path["docs/index.html"]["ok"] is True
    assert by_path["docs/data/good.json"]["ok"] is True
    assert by_path["assets/site.css"]["ok"] is True
    assert by_path["site/.nojekyll"]["ok"] is True, "zero-byte marker must not count as empty"
    assert by_path["docs/data/bad.json"]["ok"] is False, "unparseable JSON must fail"
    assert "invalid JSON" in by_path["docs/data/bad.json"]["error"]
    assert by_path["docs/empty.html"]["ok"] is False, "empty HTML must fail"
    assert "empty body" in by_path["docs/empty.html"]["error"]
    # both content markers matched (root redirect + site name)
    assert report["totals"]["markers_ok"] == report["totals"]["markers_total"] == 2
    assert report["failures"], "the two bad files must be reported"
    assert {f["path"] for f in report["failures"]} == {"docs/data/bad.json", "docs/empty.html"}
    assert P.to_markdown(report).count("| `docs/") == 2
    # a file the deploy never published -> real HTTP 404, reported as a failure
    assert absent["ok"] is False and absent["status"] == 404, absent


def test_markdown_summary_reports_failures_as_a_table() -> None:
    report = {
        "base": P.DEFAULT_BASE,
        "generated_at": "2026-01-01T00:00:00Z",
        "totals": {"expected": 2, "ok": 1, "failed": 1, "bytes": 10,
                   "markers_ok": 2, "markers_total": 2},
        "markers": [],
        "failures": [{"path": "docs/x.html", "status": 404, "bytes": 0, "error": "HTTP 404"}],
        "files": [],
    }
    md = P.to_markdown(report)
    assert "| `docs/x.html` | 404 |" in md
    assert "missing or broken content" in md
    report["failures"] = []
    assert "Every staged page" in P.to_markdown(report)


def test_bounded_retry_absorbs_propagation_but_never_a_missing_file(tmp_path: Path) -> None:
    """A file can 404 for seconds after its own deploy went green; a truly absent one cannot."""
    import threading
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    (tmp_path / "flaky.html").write_text(
        "<html><body>now deployed</body></html>", encoding="utf-8")
    hits = {"n": 0}

    class Flaky(SimpleHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - stdlib naming
            if self.path.rstrip("/").endswith("flaky.html"):
                hits["n"] += 1
                if hits["n"] <= 2:                      # first two requests hit the old edge
                    self.send_error(404, "still propagating")
                    return
            super().do_GET()

        def log_message(self, *args):  # noqa: D102 - silence the test server
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Flaky, directory=str(tmp_path)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        recovered = P.probe_one(base, "flaky.html", attempts=3, backoff_s=0.1)
        missing = P.probe_one(base, "gone.html", attempts=3, backoff_s=0.1)
    finally:
        httpd.shutdown()
        httpd.server_close()

    assert recovered["ok"] is True, recovered
    assert recovered["attempts"] == 3, "the retry must be observable, not silent"
    assert missing["ok"] is False, "a genuinely absent file must still fail"
    assert missing["attempts"] == 3, "it must have exhausted every allowed attempt"
    assert missing["status"] == 404


def test_failures_become_readable_annotations(monkeypatch, capsys) -> None:
    """Logs are unreachable from the sandbox; annotations are readable via gh api."""
    report = {
        "totals": {"expected": 2, "ok": 1, "failed": 1, "bytes": 10,
                   "markers_ok": 2, "markers_total": 2},
        "failures": [{"path": "docs/x.html", "url": "u", "status": 404,
                      "bytes": 0, "error": "HTTP 404"}],
        "files": [{"path": "docs/slow.html", "attempts": 3},
                  {"path": "docs/x.html", "attempts": 1}],
    }
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    P.emit_annotations(report)
    out = capsys.readouterr().out
    assert "::error title=live-site probe::docs/x.html" in out
    assert "HTTP 404" in out
    # a file that needed retrying stays visible even when it eventually passed
    assert "::warning title=live-site probe::1 file(s) needed more than one attempt" in out
    assert "docs/slow.html" in out

    # silent outside Actions so local runs stay clean
    monkeypatch.delenv("GITHUB_ACTIONS")
    P.emit_annotations(report)
    assert capsys.readouterr().out == ""

    # success reports a notice with the counts
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    report["failures"] = []
    P.emit_annotations(report)
    assert "::notice title=live-site probe::checked 2 files" in capsys.readouterr().out


def test_probe_checks_out_the_deployed_commit_not_main_head() -> None:
    """HEAD runs a commit ahead of the site; probing it reports unpublished files.

    Measured: run 50215700164 flagged docs/live-console.* as 404 — they existed on
    main but the site had not been rebuilt for that commit yet.
    """
    text = WF.read_text(encoding="utf-8")
    assert "Resolve the commit that is actually deployed" in text
    assert "github.event.workflow_run.head_sha" in text, (
        "the workflow_run trigger must probe the commit it was triggered by"
    )
    assert "actions/workflows/pages.yml/runs?branch=main&status=success" in text, (
        "dispatch/schedule must ask GitHub which commit the newest successful deploy built"
    )
    # checkout must resolve the SHA first
    assert text.index("id: deployed") < text.index("actions/checkout@v4")
    assert "ref: ${{ steps.deployed.outputs.sha }}" in text
    # reading workflow runs needs actions: read, and only read
    assert "actions: read" in text
    assert "actions: write" not in text
    # an API failure must fall back rather than break the probe
    assert 'if [ -z "$sha" ]; then sha="$FALLBACK_SHA"; fi' in text


def test_vacuous_pass_is_refused(monkeypatch) -> None:
    """A probe that checked nothing must never be reported as a pass."""
    # Keep Actions workflow-command output out of the CI log for this synthetic case.
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    empty = {
        "base": P.DEFAULT_BASE,
        "generated_at": "2026-01-01T00:00:00Z",
        "totals": {"expected": 0, "ok": 0, "failed": 0, "bytes": 0,
                   "markers_ok": 0, "markers_total": 0},
        "markers": [],
        "failures": [],
        "files": [],
    }
    monkeypatch.setattr(P, "run", lambda base, root=None, **kw: dict(empty))
    assert P.main(["--min-expected", "50"]) == 2, "empty derived set must exit 2, not 0"
    empty["totals"]["expected"] = 147
    assert P.main(["--min-expected", "50"]) == 0


def test_workflow_is_wired_and_carries_no_credentials() -> None:
    assert WF.exists(), "the probe workflow must exist"
    text = WF.read_text(encoding="utf-8")
    assert "tools/pages_probe.py --self-test" in text
    assert "tools/pages_probe.py" in text
    assert 'workflows: ["Deploy GitHub Pages"]' in text, "probe must run after each deploy"
    assert "secrets." not in text
    for needle in ("kalshi_private_key", "kalshi_access_key_id", "private_key"):
        assert needle not in text.lower()
    # read-only: it must not be able to push to the repository
    assert "contents: read" in text
    assert "contents: write" not in text
    # a failed deploy must not be papered over by probing the previous site
    assert "workflow_run.conclusion == 'success'" in text
