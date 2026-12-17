"""Fetch-with-provenance and the reachability probe.

A collector is only allowed to hand a parser a :class:`Fetch` object that carries the URL,
HTTP status, retrieval timestamp and SHA-256 of the exact bytes parsed. If the fetch fails,
the collector returns a failed ``Fetch`` — never an empty-but-successful value, because an
empty success is indistinguishable from "the team scored zero" downstream.
"""

from __future__ import annotations

import hashlib
import json
import ssl
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, asdict
from typing import Any

USER_AGENT = "Zencoryx3-research/1.0 (evidence-gated research; contact via repo issues)"


@dataclass
class Fetch:
    url: str
    ok: bool
    status: int | None = None
    retrieved_at: str | None = None
    sha256: str | None = None
    content_length: int | None = None
    body: bytes | None = None
    error: str = ""
    error_kind: str = ""
    elapsed_ms: int = 0

    def to_dict(self, include_body: bool = False) -> dict[str, Any]:
        d = asdict(self)
        if not include_body:
            d.pop("body", None)
        return d


def fetch(url: str, *, timeout: float = 12.0, headers: dict[str, str] | None = None,
          max_bytes: int = 8_000_000) -> Fetch:
    hdrs = {"User-Agent": USER_AGENT, "Accept": "text/html,application/json;q=0.9,*/*;q=0.8"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    started = time.time()
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as fh:
            body = fh.read(max_bytes)
            status = fh.status
        return Fetch(
            url=url, ok=status == 200, status=status,
            retrieved_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            sha256=hashlib.sha256(body).hexdigest(), content_length=len(body), body=body,
            elapsed_ms=int((time.time() - started) * 1000),
            error="" if status == 200 else f"HTTP {status}", error_kind="" if status == 200 else "http",
        )
    except urllib.error.HTTPError as exc:
        return Fetch(url=url, ok=False, status=exc.code,
                     elapsed_ms=int((time.time() - started) * 1000),
                     error=f"HTTP {exc.code}", error_kind="http")
    except Exception as exc:
        return Fetch(url=url, ok=False,
                     elapsed_ms=int((time.time() - started) * 1000),
                     error=f"{type(exc).__name__}: {exc}", error_kind="network")


def probe_hosts(urls: list[str], timeout: float = 6.0) -> dict[str, Any]:
    """Record reachability evidence for every URL. Never raises."""
    rows = []
    for u in urls:
        f = fetch(u, timeout=timeout)
        rows.append({
            "url": u, "reachable": f.ok, "http_status": f.status,
            "error_kind": f.error_kind, "error": f.error, "elapsed_ms": f.elapsed_ms,
            "sha256": f.sha256,
        })
    return {
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "probed": len(rows),
        "reachable": sum(1 for r in rows if r["reachable"]),
        "results": rows,
        "note": ("A 'reachable: false' row with error_kind 'network' means the sandbox could "
                 "not open a connection. That is a limitation of the environment, not proof "
                 "the publisher is down."),
    }


def write_json(path: str, obj: Any) -> None:
    import os
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, sort_keys=True)
        fh.write("\n")
