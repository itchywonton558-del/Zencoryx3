#!/usr/bin/env python3
"""Fetch the *deployed* GitHub Pages site and assert every staged file is really there.

Why this exists
---------------
Every session on COORDINATION.md has recorded the same limitation: the Arena
sandbox cannot open a socket to ``*.github.io`` (egress is limited to github /
npm / pypi), so "the site is live" has only ever been confirmed through the
Pages *build API* — ``status: built`` — which proves a build finished, not that
any page a reader would load is present or correct.  This probe runs on a
GitHub-hosted runner, where the public site is reachable, and closes that gap.

What it checks
-------------
The expected file set is derived from the repository itself, not from a
hand-written list, so it cannot drift out of sync with what the deploy actually
publishes:

* every ``*.html`` at the repository root        -> ``<base>/<name>``
* everything ``python/site_check.py`` stages     -> ``<base>/assets/...``,
  ``<base>/data/site/...`` (``*error*`` excluded, same ignore rule)
* everything under ``docs/``                    -> ``<base>/docs/...``
* everything under ``site/`` (research site)     -> ``<base>/site/...``

Per file: HTTP 200, non-empty, HTML really closes, JSON really parses.  Two
content markers prove the response is *ours* rather than a hosting placeholder:
the repository root must redirect to ``docs/index.html``, and ``docs/index.html``
must name the site.

Usage
-----
    python tools/pages_probe.py                                   # probe the live site
    python tools/pages_probe.py --base https://example.github.io/repo
    python tools/pages_probe.py --out /tmp/probe.json --summary /tmp/probe.md
    python tools/pages_probe.py --self-test                        # offline contract test

Exit codes: 0 = every expected file served correctly, 1 = at least one failure,
2 = the probe itself could not run.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASE = "https://itchywonton558-del.github.io/Zencoryx3"
USER_AGENT = "Zencoryx3-pages-probe/1.0 (+https://github.com/itchywonton558-del/Zencoryx3)"
TIMEOUT_S = 25
WORKERS = 8

# Same exclusion python/site_check.py applies when staging data/site/.
SITE_DATA_IGNORE = ("*error*",)


def expected_files(root: Path = ROOT) -> list[tuple[str, str]]:
    """Return (relative_path, url_path) pairs for everything the deploy publishes.

    Mirrors ``python/site_check.py`` (root html + assets/ + data/site/ + docs/)
    plus ``site/``, which ``.github/workflows/pages.yml`` copies into
    ``_site/site/`` after the staging step.
    """
    out: list[tuple[str, str]] = []

    def add(rel: Path) -> None:
        out.append((rel.as_posix(), rel.as_posix()))

    for p in sorted(root.glob("*.html")):
        add(p.relative_to(root))

    for base in ("assets", "docs", "site"):
        d = root / base
        if not d.is_dir():
            continue
        for p in sorted(d.rglob("*")):
            if p.is_file():
                add(p.relative_to(root))

    site_data = root / "data" / "site"
    if site_data.is_dir():
        for p in sorted(site_data.rglob("*")):
            if not p.is_file():
                continue
            if any(pat.strip("*") in p.name for pat in SITE_DATA_IGNORE):
                continue
            add(p.relative_to(root))

    # De-duplicate while preserving order.
    seen: set[str] = set()
    uniq: list[tuple[str, str]] = []
    for rel, url in out:
        if rel not in seen:
            seen.add(rel)
            uniq.append((rel, url))
    return uniq


def _classify(rel: str) -> str:
    if Path(rel).name == ".nojekyll":
        # Jekyll suppression marker: legitimately zero bytes, published as-is.
        return "marker"
    if rel.endswith(".html"):
        return "html"
    if rel.endswith(".json"):
        return "json"
    return "asset"


def _attempt(base: str, rel: str) -> dict:
    """One fetch + validation pass. Never sleeps."""
    url = f"{base.rstrip('/')}/{rel}"
    kind = _classify(rel)
    row: dict = {"path": rel, "url": url, "kind": kind}
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            status = resp.status
            body = resp.read()
    except urllib.error.HTTPError as e:
        row.update(ok=False, status=e.code, bytes=0, error=f"HTTP {e.code}",
                   ms=int((time.monotonic() - started) * 1000))
        return row
    except Exception as e:  # noqa: BLE001 - any transport failure is a probe failure
        row.update(ok=False, status=None, bytes=0, error=f"{type(e).__name__}: {e}",
                   ms=int((time.monotonic() - started) * 1000))
        return row

    row["status"] = status
    row["bytes"] = len(body)
    row["ms"] = int((time.monotonic() - started) * 1000)
    problems: list[str] = []
    if status != 200:
        problems.append(f"HTTP {status}")
    if not body and kind != "marker":
        problems.append("empty body")
    if not problems and kind == "html":
        text = body.decode("utf-8", "replace")
        if "</html>" not in text.lower():
            problems.append("HTML does not close")
    if not problems and kind == "json":
        try:
            json.loads(body.decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            problems.append(f"invalid JSON: {e}")
    row["ok"] = not problems
    row["error"] = "; ".join(problems) if problems else None
    return row


def probe_one(base: str, rel: str, attempts: int = 3, backoff_s: float = 4.0) -> dict:
    """Fetch one file, retrying a bounded number of times.

    The probe fires the moment ``Deploy GitHub Pages`` reports success, which is
    exactly when GitHub Pages is still propagating the new deployment; a file can
    answer 404 for a few seconds after its own deploy went green. A bounded retry
    absorbs that. A file that is genuinely missing still fails every attempt, so
    this cannot turn a real gap into a pass — and ``attempts`` is recorded so a
    file that needed retrying is still visible.
    """
    attempts = max(1, attempts)
    row = _attempt(base, rel)
    row["attempts"] = 1
    for i in range(2, attempts + 1):
        if row.get("ok"):
            break
        time.sleep(backoff_s * (i - 1))
        row = _attempt(base, rel)
        row["attempts"] = i
    return row


def content_markers(base: str) -> list[dict]:
    """Two checks that the bytes are ours, not a hosting placeholder."""
    checks = [
        {
            "name": "root redirects to docs/index.html",
            "url": base.rstrip("/") + "/",
            "must_contain": "docs/index.html",
        },
        {
            "name": "docs/index.html names the site",
            "url": base.rstrip("/") + "/docs/index.html",
            "must_contain": "Zencoryx3",
        },
    ]
    for c in checks:
        # Same bounded retry as the file probes: these two requests run the moment
        # the deploy is declared successful, i.e. during propagation.
        for attempt in range(1, 3):
            req = urllib.request.Request(c["url"], headers={"User-Agent": USER_AGENT})
            try:
                with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
                    body = resp.read().decode("utf-8", "replace")
                c["status"] = resp.status
                c["ok"] = resp.status == 200 and c["must_contain"] in body
                c["error"] = None if c["ok"] else (
                    f"HTTP {resp.status}" if resp.status != 200
                    else f"marker {c['must_contain']!r} not found"
                )
            except Exception as e:  # noqa: BLE001
                c.update(status=None, ok=False, error=f"{type(e).__name__}: {e}")
            c["attempts"] = attempt
            if c["ok"] or attempt == 2:
                break
            time.sleep(3)
        c.pop("must_contain", None)
    return checks


def run(base: str, root: Path = ROOT, attempts: int = 3, backoff_s: float = 4.0) -> dict:
    expected = expected_files(root)
    rows: list[dict] = []
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = [
            pool.submit(probe_one, base, rel, attempts=attempts, backoff_s=backoff_s)
            for rel, _ in expected
        ]
        for f in cf.as_completed(futures):
            rows.append(f.result())
    rows.sort(key=lambda r: r["path"])

    markers = content_markers(base)
    failures = [r for r in rows if not r["ok"]] + [m for m in markers if not m["ok"]]
    return {
        "base": base,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "totals": {
            "expected": len(expected),
            "ok": len(expected) - len([r for r in rows if not r["ok"]]),
            "failed": len([r for r in rows if not r["ok"]]),
            "bytes": sum(r.get("bytes") or 0 for r in rows),
            "markers_ok": len([m for m in markers if m["ok"]]),
            "markers_total": len(markers),
        },
        "markers": markers,
        "failures": failures,
        "files": rows,
    }


def to_markdown(report: dict) -> str:
    t = report["totals"]
    lines = [
        f"### Live GitHub Pages probe — {report['base']}",
        "",
        f"- checked at **{report['generated_at']}** (from a GitHub-hosted runner)",
        f"- expected files: **{t['expected']}** · served correctly: **{t['ok']}** · "
        f"failed: **{t['failed']}**",
        f"- content markers: **{t['markers_ok']}/{t['markers_total']}**",
        f"- total bytes fetched: {t['bytes']:,}",
        "",
    ]
    if report["failures"]:
        lines += ["| path | status | bytes | error |", "|---|---|---|---|"]
        for f in report["failures"]:
            lines.append(
                f"| `{f.get('path', f.get('url'))}` | {f.get('status')} | "
                f"{f.get('bytes', 0)} | {f.get('error')} |"
            )
        lines.append("")
        lines.append("**The deployed site is missing or broken content — see the table above.**")
    else:
        lines.append(
            "Every staged page, asset and data file returned HTTP 200 with parseable "
            "content, and both content markers matched — the live site serves what the "
            "repository publishes."
        )
    return "\n".join(lines) + "\n"


def self_test(root: Path = ROOT) -> int:
    """Offline contract test — no network, so it can run in any CI job."""
    files = expected_files(root)
    rels = [r for r, _ in files]
    problems: list[str] = []

    if not any(r == "index.html" for r in rels):
        problems.append("root index.html missing from the expected set")
    if not any(r.startswith("docs/") and r.endswith(".html") for r in rels):
        problems.append("docs/*.html missing from the expected set")
    if not any(r.startswith("site/") and r.endswith(".html") for r in rels):
        problems.append("site/*.html missing from the expected set")
    if not any(r.startswith("assets/") for r in rels):
        problems.append("assets/ missing from the expected set")
    if not any(r.startswith("data/site/") for r in rels):
        problems.append("data/site/ missing from the expected set")
    if any("error" in Path(r).name and r.startswith("data/site/") for r in rels):
        problems.append("data/site/ *error* files must be excluded, as site_check.py does")
    if len(set(rels)) != len(rels):
        problems.append("duplicate entries in the expected set")

    # The staging rule this probe mirrors must still exist in site_check.py.
    packager = (root / "python" / "site_check.py").read_text(encoding="utf-8")
    for needle in ("data' / 'site", "docs", "assets"):
        if needle not in packager:
            problems.append(f"site_check.py no longer stages {needle!r} — probe is out of date")

    if problems:
        print("SELF-TEST FAILED")
        for p in problems:
            print(" -", p)
        return 1
    print(f"self-test ok: {len(rels)} expected files derived from the repository")
    return 0


def emit_annotations(report: dict, cap: int = 20) -> None:
    """Surface each failure as a GitHub Actions annotation.

    Why: a failed step's stdout is only reachable through the Actions log
    endpoint, which the Arena sandbox cannot fetch (egress is limited to
    github/npm/pypi). Annotations *are* readable through ``gh api``/``gh run
    view``, so a red probe can actually be diagnosed from anywhere.
    """
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    failures = report.get("failures") or []
    for f in failures[:cap]:
        label = f.get("path") or f.get("url") or "?"
        print(
            f"::error title=live-site probe::{label} "
            f"(status={f.get('status')}, bytes={f.get('bytes', 0)}) "
            f"{f.get('error') or 'failed'}"
        )
    if len(failures) > cap:
        print(f"::error title=live-site probe::...and {len(failures) - cap} more failing files")
    retried = [r for r in (report.get("files") or []) if (r.get("attempts") or 1) > 1]
    if retried:
        sample = ", ".join(r["path"] for r in retried[:5])
        print(
            f"::warning title=live-site probe::{len(retried)} file(s) needed more than one "
            f"attempt (likely Pages propagation): {sample}"
        )
    if not failures:
        t = report["totals"]
        print(
            f"::notice title=live-site probe::checked {t['expected']} files, "
            f"{t['ok']} served correctly, {t['markers_ok']}/{t['markers_total']} content markers"
        )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default=DEFAULT_BASE, help="deployed site base URL")
    ap.add_argument("--out", help="write the JSON report here")
    ap.add_argument("--summary", help="write the markdown summary here")
    ap.add_argument("--min-expected", type=int, default=50,
                    help="refuse to report success if fewer files than this were checked "
                         "(guards against a vacuous pass from an empty derived set)")
    ap.add_argument("--attempts", type=int, default=3,
                    help="bounded fetch attempts per file (propagation tolerance)")
    ap.add_argument("--backoff", type=float, default=4.0,
                    help="seconds between attempts, multiplied by the attempt number")
    ap.add_argument("--self-test", action="store_true", help="offline contract test; no network")
    args = ap.parse_args(argv)

    if args.self_test:
        return self_test()

    try:
        report = run(args.base, attempts=args.attempts, backoff_s=args.backoff)
    except Exception as e:  # noqa: BLE001
        print(f"probe could not run: {type(e).__name__}: {e}", file=sys.stderr)
        return 2

    if report["totals"]["expected"] < args.min_expected:
        print(
            f"probe checked only {report['totals']['expected']} files "
            f"(minimum {args.min_expected}) — the derived set is wrong, so this run "
            "cannot be read as a pass.",
            file=sys.stderr,
        )
        if os.environ.get("GITHUB_ACTIONS") == "true":
            print(
                f"::error title=live-site probe::derived file set too small "
                f"({report['totals']['expected']} < {args.min_expected}); refusing to pass"
            )
        return 2

    md = to_markdown(report)
    print(md)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    if args.summary:
        Path(args.summary).parent.mkdir(parents=True, exist_ok=True)
        Path(args.summary).write_text(md, encoding="utf-8")

    emit_annotations(report)
    return 0 if not report["failures"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
