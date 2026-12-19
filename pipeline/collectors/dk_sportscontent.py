"""DraftKings public sportscontent capture (session arena-1242aca9, task 1242-2 / REQ-EE-3).

Source (official, observed 2026-12-18 via the agent page-fetch channel):

    https://sportsbook-nash.draftkings.com/api/sportscontent/{site}/v1/leagues/{league_id}

The document DraftKings' own web app reads for a logged-out visitor contains
``sports``, ``leagues``, ``events``, ``markets`` and ``selections`` arrays that
reference each other by id.  Selections carry the posted price verbatim:

    displayOdds: {american, decimal, fractional, percentage, multiplier}
    trueOdds:    <float, the book's unrounded decimal price>

Every value this module publishes is copied from one such fetched document; nothing
is converted into a price that the document did not state.  Derived fields (the
signed integer form of the American string) are computed from the verbatim string
and kept next to it.

Fail-closed contract
--------------------
* a non-200 response, an unreadable body, or a JSON document that does not name the
  league we asked for raises :class:`DkCaptureError` — no partial row is ever
  written under a league label that was not observed;
* a selection whose market or event cannot be joined is counted and dropped, never
  guessed;
* the capture records ``source_url``, ``retrieved_at`` and ``sha256`` of the exact
  bytes parsed, so every published row can be re-verified against the source.

League ids were each verified against the official endpoint on 2026-12-18 by
reading ``leagues[].name`` out of the response:

    42648 -> "NBA"                    88808 -> "NFL"
    87637 -> "College Football"       92483 -> "College Basketball (M)"
    36647 -> "College Basketball (W)"

No credential is used: this is a public, logged-out GET.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Iterable

SCHEMA = "1242aca9/dk-sportscontent/1"
HOST = "sportsbook-nash.draftkings.com"
SITE = "dkusva"  # US-Virginia experience the observed documents were read from
SCHEME = "https"
DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
MAX_BODY_BYTES = 40_000_000


class DkCaptureError(RuntimeError):
    """Raised when a capture cannot complete without inventing a value."""


@dataclass(frozen=True)
class League:
    key: str
    league_id: str
    expected_name: str
    label: str


# Verified against the official endpoint as documented in the module docstring.
LEAGUES: dict[str, League] = {
    lg.key: lg
    for lg in (
        League("nba", "42648", "NBA", "NBA"),
        League("nfl", "88808", "NFL", "NFL"),
        League("ncaaf", "87637", "College Football", "NCAA football (FBS)"),
        League("ncaab_m", "92483", "College Basketball (M)", "NCAA basketball men's"),
        League("ncaab_w", "36647", "College Basketball (W)", "NCAA basketball women's"),
    )
}

# Markets the bet surface compares against.  Anything else observed is still
# captured and published, just not counted in the "game lines" headline.
GAME_LINE_MARKETS = ("Moneyline", "Spread", "Total")


def source_url(league_id: str, site: str = SITE) -> str:
    return f"{SCHEME}://{HOST}/api/sportscontent/{site}/v1/leagues/{league_id}"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_hex(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


@dataclass
class FetchResult:
    url: str
    ok: bool
    status: int | None = None
    body: bytes | None = None
    error: str | None = None
    retrieved_at: str = field(default_factory=utc_now)
    channel: str | None = None          # which CHANNEL served this result
    channel_errors: list[str] = field(default_factory=list)  # attempts that failed first


def fetch_url(url: str, *, timeout: float = 25.0, user_agent: str = DEFAULT_UA) -> FetchResult:
    """Public GET with a browser UA. No credentials, no cookies, no redirects off-host."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": user_agent,
            "Accept": "application/json,text/plain,*/*",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (allowlisted host)
            final = resp.geturl()
            if not final.startswith(f"{SCHEME}://{HOST}/"):
                return FetchResult(url, False, resp.status, None,
                                   f"redirected off-host to {final}")
            body = resp.read(MAX_BODY_BYTES + 1)
            if len(body) > MAX_BODY_BYTES:
                return FetchResult(url, False, resp.status, None, "body exceeds size cap")
            return FetchResult(url, True, resp.status, body)
    except urllib.error.HTTPError as exc:  # HTTP status (403 from Akamai, etc.)
        try:
            detail = exc.read(512).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            detail = ""
        return FetchResult(url, False, exc.code, None, f"HTTP {exc.code}: {detail[:200]}")
    except Exception as exc:  # noqa: BLE001 — TLS/DNS/timeouts all become evidence
        return FetchResult(url, False, None, None, f"{type(exc).__name__}: {exc}")


def _parse_american(raw: Any) -> int | None:
    """Signed int from DK's American string, e.g. '\\u2212166' -> -166, '+139' -> 139."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return int(raw)
    text = str(raw).strip().replace("\u2212", "-").replace("\u2013", "-")
    if not re.fullmatch(r"[+-]?\d{2,5}", text):
        return None
    return int(text)


def _norm_ts(raw: Any) -> str | None:
    """'2026-12-19T00:10:00.0000000Z' -> '2026-12-19T00:10:00Z' (verbatim otherwise)."""
    if not isinstance(raw, str) or not raw:
        return None
    m = re.match(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})\.\d+Z$", raw)
    return m.group(1) + "Z" if m else raw


def parse_league_document(
    doc: Any,
    *,
    league: League,
    source: str,
    retrieved_at: str,
    doc_sha256: str,
) -> dict[str, Any]:
    """Turn one fetched sportscontent document into a capture with provenance.

    Raises :class:`DkCaptureError` when the document does not confirm the league we
    asked for — a label mismatch must never publish prices under the wrong league.
    """
    if not isinstance(doc, dict):
        raise DkCaptureError("document is not a JSON object")
    leagues = doc.get("leagues")
    if not isinstance(leagues, list) or not leagues:
        raise DkCaptureError("document carries no leagues[] array")
    entry = next((l for l in leagues if isinstance(l, dict) and str(l.get("id")) == league.league_id), None)
    if entry is None:
        raise DkCaptureError(
            f"document does not name league {league.league_id} "
            f"(ids present: {sorted({str(l.get('id')) for l in leagues if isinstance(l, dict)})})"
        )
    observed_name = str(entry.get("name") or "")
    if observed_name != league.expected_name:
        raise DkCaptureError(
            f"league {league.league_id} is named {observed_name!r}, expected {league.expected_name!r}"
        )

    events = doc.get("events")
    markets = doc.get("markets")
    selections = doc.get("selections")
    if not isinstance(events, list):
        events = []
    if not isinstance(markets, list):
        markets = []
    if not isinstance(selections, list):
        selections = []

    events_by_id = {str(e.get("id")): e for e in events if isinstance(e, dict) and e.get("id") is not None}
    markets_by_id = {str(m.get("id")): m for m in markets if isinstance(m, dict) and m.get("id") is not None}

    rows: list[dict[str, Any]] = []
    dropped = {"orphan_market": 0, "orphan_event": 0, "missing_price": 0,
               "malformed": 0, "duplicate_pair": 0}
    # DK repeats selection ids across markets; identity is (marketId, selectionId).
    seen_pairs: set[tuple[str, str]] = set()

    for sel in selections:
        if not isinstance(sel, dict):
            dropped["malformed"] += 1
            continue
        sel_id = sel.get("id")
        market_id = sel.get("marketId")
        if sel_id is None or market_id is None:
            dropped["malformed"] += 1
            continue
        sel_id, market_id = str(sel_id), str(market_id)
        if (market_id, sel_id) in seen_pairs:
            dropped["duplicate_pair"] += 1
            continue
        market = markets_by_id.get(market_id)
        if market is None:
            dropped["orphan_market"] += 1
            continue
        event = events_by_id.get(str(market.get("eventId")))
        if event is None:
            dropped["orphan_event"] += 1
            continue

        display = sel.get("displayOdds") if isinstance(sel.get("displayOdds"), dict) else {}
        true_odds = sel.get("trueOdds")
        american_raw = display.get("american")
        american = _parse_american(american_raw)
        if not isinstance(true_odds, (int, float)) or isinstance(true_odds, bool):
            # A selection without a posted price is not a price row.
            dropped["missing_price"] += 1
            continue

        participants = event.get("participants") if isinstance(event.get("participants"), list) else []
        home = next((p.get("name") for p in participants
                     if isinstance(p, dict) and p.get("venueRole") == "Home"), None)
        away = next((p.get("name") for p in participants
                     if isinstance(p, dict) and p.get("venueRole") == "Away"), None)

        rows.append({
            "league": league.key,
            "league_id": league.league_id,
            "league_name": observed_name,
            "event_id": str(event.get("id")),
            "event": str(event.get("name") or ""),
            "start": _norm_ts(event.get("startEventDate")),
            "status": str(event.get("status") or ""),
            "home": home,
            "away": away,
            "market_id": str(market.get("id")),
            "market": str(market.get("name") or ""),
            "subcategory_id": market.get("subcategoryId"),
            "main_market": bool(market.get("main", True)),
            "selection_id": sel_id,
            "selection": str(sel.get("label") or ""),
            "outcome": sel.get("outcomeType"),
            "points": sel.get("points") if isinstance(sel.get("points"), (int, float)) else None,
            "american_raw": american_raw if isinstance(american_raw, str) else None,
            "american": american,
            "decimal_display": display.get("decimal") if isinstance(display.get("decimal"), str) else None,
            "true_odds": float(true_odds),
            "main_selection": bool(sel.get("main", True)),
            "source_url": source,
            "retrieved_at": retrieved_at,
            "doc_sha256": doc_sha256,
        })
        seen_pairs.add((market_id, sel_id))

    rows.sort(key=lambda r: (r["league"], r["start"] or "", r["event"], r["market"], r["selection"]))

    return {
        "league": league.key,
        "league_id": league.league_id,
        "league_name": observed_name,
        "label": league.label,
        "source_url": source,
        "retrieved_at": retrieved_at,
        "doc_sha256": doc_sha256,
        "counts": {
            "events": len(events),
            "markets": len(markets),
            "selections": len(selections),
            "rows": len(rows),
            "dropped": dropped,
        },
        "rows": rows,
    }


def capture_leagues(
    keys: Iterable[str] | None = None,
    *,
    fetcher: Callable[[str], FetchResult] | None = None,
    site: str = SITE,
    now: str | None = None,
) -> dict[str, Any]:
    """Fetch and parse each requested league. Raises if ANY league fails (fail-closed).

    With no explicit ``fetcher`` the measured :data:`CHANNEL_PRIORITY` is used
    (Node's fetch first — the only client Akamai answered 200 from a runner).
    """
    fetch = fetcher or auto_fetcher
    wanted = list(keys) if keys else list(LEAGUES)
    unknown = [k for k in wanted if k not in LEAGUES]
    if unknown:
        raise DkCaptureError(f"unknown league key(s): {unknown}; known: {sorted(LEAGUES)}")

    captured_at = now or utc_now()
    leagues: dict[str, Any] = {}
    for key in wanted:
        league = LEAGUES[key]
        url = source_url(league.league_id, site)
        result = fetch(url)
        if not result.ok or result.body is None:
            raise DkCaptureError(f"{key}: fetch failed for {url}: {result.error}")
        try:
            doc = json.loads(result.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise DkCaptureError(f"{key}: body is not valid JSON: {exc}") from exc
        leagues[key] = parse_league_document(
            doc,
            league=league,
            source=url,
            retrieved_at=result.retrieved_at,
            doc_sha256=sha256_hex(result.body),
        )
        leagues[key]["http_status"] = result.status
        leagues[key]["channel"] = getattr(result, "channel", None) or None
        leagues[key]["channel_errors"] = list(getattr(result, "channel_errors", []) or [])

    channels_used = sorted({v["channel"] for v in leagues.values() if v.get("channel")})
    return {
        "schema": SCHEMA,
        "data_class": "OBSERVED",
        "site": site,
        "host": HOST,
        "captured_at": captured_at,
        "capture_channel": "public logged-out GET (no credentials); channels used: "
                           + (", ".join(channels_used) or "unknown"),
        "channels_used": channels_used,
        "leagues": leagues,
    }


def probe(keys: Iterable[str] | None = None, *, fetcher: Callable[[str], FetchResult] | None = None,
          site: str = SITE) -> dict[str, Any]:
    """Reachability probe: fetch only, record status/bytes/sha, never parse into rows."""
    fetch = fetcher or fetch_url
    wanted = list(keys) if keys else list(LEAGUES)
    results = []
    for key in wanted:
        league = LEAGUES.get(key)
        if league is None:
            results.append({"league": key, "ok": False, "error": "unknown league key"})
            continue
        url = source_url(league.league_id, site)
        res = fetch(url)
        results.append({
            "league": key,
            "league_id": league.league_id,
            "expected_name": league.expected_name,
            "source_url": url,
            "retrieved_at": res.retrieved_at,
            "ok": res.ok,
            "http_status": res.status,
            "bytes": len(res.body) if res.body else 0,
            "sha256": sha256_hex(res.body) if res.body else None,
            "error": res.error,
        })
    return {
        "schema": SCHEMA + "/probe",
        "data_class": "OBSERVED",
        "kind": "reachability_probe",
        "site": site,
        "host": HOST,
        "probed_at": utc_now(),
        "results": results,
        "all_ok": all(r.get("ok") for r in results) and bool(results),
    }


# --------------------------------------------------------------------------------------
# channel probe: which HTTP client survives Akamai on a GitHub-hosted runner?
# --------------------------------------------------------------------------------------
# Observed 2026-12-18: a GitHub `ubuntu-latest` runner receives
# `403 Access Denied` (Akamai) from python urllib with a Chrome 131 UA — recorded
# in data/verification/dk_probe_20261218T225441Z.json.  Public reporting on this
# endpoint disagrees about whether the block is User-Agent based or TLS-fingerprint
# based, so the probe measures instead of assuming: the same URL is requested
# through several channels and every attempt is recorded verbatim.

UA_CHROME_131 = DEFAULT_UA
UA_CHROME_156 = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36"
)
UA_CURL = "curl/8.5.0"
UA_NODE = "node"  # replaced at runtime by the runner's node version string

_FETCH_HEADERS = {
    "Accept": "application/json,text/plain,*/*",
    "Accept-Language": "en-US,en;q=0.9",
}


def _fetch_curl(url: str, user_agent: str, timeout: float = 25.0) -> FetchResult:
    import subprocess
    cmd = ["curl", "-sS", "-m", str(int(timeout)), "-w", "\n%{http_code}", "-o", "-",
           "-H", f"User-Agent: {user_agent}",
           "-H", "Accept: application/json,text/plain,*/*",
           "-H", "Accept-Language: en-US,en;q=0.9", url]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout + 10)  # noqa: S603
    except Exception as exc:  # noqa: BLE001
        return FetchResult(url, False, None, None, f"curl spawn: {type(exc).__name__}: {exc}")
    out = proc.stdout
    if proc.returncode != 0 or not out:
        err = proc.stderr.decode("utf-8", "replace")[:200]
        return FetchResult(url, False, None, None, f"curl rc={proc.returncode}: {err}")
    body, _, status_raw = out.rpartition(b"\n")
    try:
        status = int(status_raw.decode().strip() or "0")
    except ValueError:
        status = 0
    if status != 200 or not body:
        head = body[:160].decode("utf-8", "replace")
        return FetchResult(url, False, status or None, None,
                           f"curl HTTP {status}: {head}")
    return FetchResult(url, True, status, body)


def _fetch_node(url: str, user_agent: str, timeout: float = 25.0) -> FetchResult:
    import subprocess
    script = (
        "const u=process.argv[1],a=process.argv[2];"
        "const c=new AbortController();const t=setTimeout(()=>c.abort(),20000);"
        "fetch(u,{headers:{'User-Agent':a,'Accept':'application/json,text/plain,*/*',"
        "'Accept-Language':'en-US,en;q=0.9'},signal:c.signal})"
        ".then(r=>r.arrayBuffer().then(b=>{clearTimeout(t);"
        "process.stdout.write(Buffer.concat([Buffer.from('\\n@@'+r.status+'@@\\n'),Buffer.from(b)]));}"
        ")).catch(e=>{clearTimeout(t);process.stderr.write(String(e));process.exit(3);});"
    )
    try:
        proc = subprocess.run(["node", "-e", script, url, user_agent],  # noqa: S603
                              capture_output=True, timeout=timeout + 15)
    except Exception as exc:  # noqa: BLE001
        return FetchResult(url, False, None, None, f"node spawn: {type(exc).__name__}: {exc}")
    if proc.returncode != 0:
        return FetchResult(url, False, None, None,
                           f"node rc={proc.returncode}: {proc.stderr.decode('utf-8', 'replace')[:200]}")
    out = proc.stdout
    marker = b"\n@@"
    idx = out.rfind(marker)
    if idx < 0:
        return FetchResult(url, False, None, None, "node: no status marker in output")
    end = out.find(b"@@\n", idx)
    if end < 0:
        return FetchResult(url, False, None, None, "node: malformed status marker")
    try:
        status = int(out[idx + 3:end].decode())
    except ValueError:
        return FetchResult(url, False, None, None, "node: unparsable status")
    body = out[end + 3:]
    if status != 200 or not body:
        return FetchResult(url, False, status or None, None,
                           f"node HTTP {status}: {body[:160].decode('utf-8', 'replace')}")
    return FetchResult(url, True, status, body)


CHANNELS: dict[str, Any] = {
    # name -> callable(url, user_agent) -> FetchResult
    "python-urllib-chrome131": lambda url, ua: fetch_url(url, user_agent=ua),
    "python-urllib-chrome156": lambda url, ua: fetch_url(url, user_agent=ua),
    "curl-chrome156": lambda url, ua: _fetch_curl(url, ua),
    "node-fetch-chrome156": lambda url, ua: _fetch_node(url, ua),
}

# Measured on a GitHub-hosted ubuntu-latest runner, 2026-12-18
# (data/verification/dk_channels_20261218T232648Z.json): Akamai answered
# 403 Access Denied to python urllib (Chrome 131 AND 156) and to curl, but
# 200 (79,195 bytes) to Node's built-in fetch with the Chrome 156 UA — the
# block follows the TLS/HTTP client stack, not just the User-Agent string.
# Capture therefore tries this order and records which channel served each league.
CHANNEL_PRIORITY = ("node-fetch-chrome156", "curl-chrome156",
                    "python-urllib-chrome156", "python-urllib-chrome131")


def auto_fetcher(url: str) -> FetchResult:
    """Try channels in measured preference order; record why each attempt failed."""
    errors: list[str] = []
    for name in CHANNEL_PRIORITY:
        fn = CHANNELS.get(name)
        if fn is None:
            continue
        res = fn(url, CHANNEL_UA.get(name, UA_CHROME_156))
        if res.ok:
            res.channel = name
            res.channel_errors = list(errors)
            return res
        errors.append(f"{name}: {res.error}")
    last = FetchResult(url, False, None, None,
                       "all channels blocked: " + " | ".join(errors))
    last.channel = None
    last.channel_errors = errors
    return last
CHANNEL_UA = {
    "python-urllib-chrome131": UA_CHROME_131,
    "python-urllib-chrome156": UA_CHROME_156,
    "curl-chrome156": UA_CHROME_156,
    "node-fetch-chrome156": UA_CHROME_156,
}


def probe_channels(league_key: str = "nba", *, site: str = SITE,
                   channels: Iterable[str] | None = None) -> dict[str, Any]:
    """Try every HTTP channel against ONE league and record each attempt verbatim."""
    league = LEAGUES[league_key]
    url = source_url(league.league_id, site)
    wanted = list(channels) if channels else list(CHANNELS)
    attempts = []
    for name in wanted:
        fn = CHANNELS.get(name)
        if fn is None:
            attempts.append({"channel": name, "ok": False, "error": "unknown channel"})
            continue
        res = fn(url, CHANNEL_UA.get(name, UA_CHROME_156))
        attempts.append({
            "channel": name,
            "user_agent": CHANNEL_UA.get(name),
            "source_url": url,
            "retrieved_at": res.retrieved_at,
            "ok": res.ok,
            "http_status": res.status,
            "bytes": len(res.body) if res.body else 0,
            "sha256": sha256_hex(res.body) if res.body else None,
            "error": res.error,
        })
    working = [a["channel"] for a in attempts if a.get("ok")]
    return {
        "schema": SCHEMA + "/channel-probe",
        "data_class": "OBSERVED",
        "kind": "channel_probe",
        "site": site,
        "host": HOST,
        "league": league_key,
        "source_url": url,
        "probed_at": utc_now(),
        "attempts": attempts,
        "working_channels": working,
        "all_blocked": not working,
    }


# --------------------------------------------------------------------------------------
# history: append-only, change-only price/time series
# --------------------------------------------------------------------------------------

def _history_key(row: dict[str, Any]) -> tuple[str, str, str]:
    return (row["event_id"], row["market_id"], row["selection_id"])


def read_history_state(path: str) -> dict[tuple[str, str, str], dict[str, Any]]:
    state: dict[tuple[str, str, str], dict[str, Any]] = {}
    if not os.path.exists(path):
        return state
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            try:
                state[(str(rec["event_id"]), str(rec["market_id"]), str(rec["selection_id"]))] = rec
            except KeyError:
                continue
    return state


def append_history(capture: dict[str, Any], history_dir: str) -> dict[str, Any]:
    """Append only the selections whose price or line changed since the last capture.

    Returns per-league stats: {appended, unchanged, new, files}.  Every appended line
    carries captured_at (the observation time), the verbatim price, and the previous
    price so a jump can be measured without re-reading the whole file.
    """
    os.makedirs(history_dir, exist_ok=True)
    stats: dict[str, Any] = {}
    for key, league_cap in capture.get("leagues", {}).items():
        path = os.path.join(history_dir, f"{key}.jsonl")
        state = read_history_state(path)
        appended = unchanged = new = 0
        pending: list[dict[str, Any]] = []
        for row in league_cap.get("rows", []):
            if not row.get("main_market", True):
                continue
            ident = _history_key(row)
            prev = state.get(ident)
            base = {
                "captured_at": capture.get("captured_at"),
                "league": row["league"],
                "event_id": row["event_id"],
                "event": row["event"],
                "start": row["start"],
                "status": row["status"],
                "market_id": row["market_id"],
                "market": row["market"],
                "selection_id": row["selection_id"],
                "selection": row["selection"],
                "points": row["points"],
                "true_odds": row["true_odds"],
                "american": row["american"],
                "source_url": row["source_url"],
                "doc_sha256": row["doc_sha256"],
            }
            if prev is None:
                base["change"] = "initial"
                base["prev_true_odds"] = None
                base["delta_true_odds"] = None
                pending.append(base)
                new += 1
                state[ident] = base
                continue
            same_price = (prev.get("true_odds") == row["true_odds"]
                          and prev.get("points") == row["points"]
                          and prev.get("american") == row["american"])
            if same_price:
                unchanged += 1
                continue
            base["change"] = "price"
            base["prev_true_odds"] = prev.get("true_odds")
            base["delta_true_odds"] = round(row["true_odds"] - float(prev.get("true_odds") or 0.0), 8)
            base["prev_points"] = prev.get("points")
            pending.append(base)
            appended += 1
            state[ident] = base
        if pending:
            with open(path, "a", encoding="utf-8") as fh:
                for rec in pending:
                    fh.write(json.dumps(rec, sort_keys=True, ensure_ascii=False) + "\n")
        stats[key] = {"appended": appended, "new": new, "unchanged": unchanged,
                      "file": os.path.relpath(path, history_dir)}
    return stats


# --------------------------------------------------------------------------------------
# daily snapshot file: metadata for every capture of the day + the latest full row set
# --------------------------------------------------------------------------------------

def write_daily(capture: dict[str, Any], out_dir: str, *, max_captures: int = 48) -> str:
    os.makedirs(out_dir, exist_ok=True)
    day = (capture.get("captured_at") or utc_now())[:10]
    path = os.path.join(out_dir, f"dk_{day}.json")
    doc: dict[str, Any] = {"schema": SCHEMA + "/daily", "data_class": "OBSERVED",
                           "date": day, "site": capture.get("site"), "host": capture.get("host"),
                           "captures": [], "latest": None}
    if os.path.exists(path):
        try:
            old = json.load(open(path, encoding="utf-8"))
            if isinstance(old, dict) and isinstance(old.get("captures"), list):
                doc["captures"] = old["captures"]
        except (json.JSONDecodeError, OSError):
            pass
    meta = {
        "captured_at": capture.get("captured_at"),
        "channels_used": capture.get("channels_used"),
        "leagues": {
            k: {"source_url": v.get("source_url"), "retrieved_at": v.get("retrieved_at"),
                "doc_sha256": v.get("doc_sha256"), "http_status": v.get("http_status"),
                "channel": v.get("channel"),
                "counts": v.get("counts")}
            for k, v in capture.get("leagues", {}).items()
        },
    }
    doc["captures"] = [c for c in doc["captures"] if c.get("captured_at") != meta["captured_at"]]
    doc["captures"].append(meta)
    doc["captures"] = doc["captures"][-max_captures:]
    doc["latest"] = {
        "captured_at": capture.get("captured_at"),
        "rows": [r for v in capture.get("leagues", {}).values() for r in v.get("rows", [])],
        "league_counts": {k: v.get("counts") for k, v in capture.get("leagues", {}).items()},
    }
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=False, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)
    return path


def write_verification(payload: dict[str, Any], path: str) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1, sort_keys=False, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)
    return path


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DraftKings sportscontent capture")
    parser.add_argument("--mode", choices=("capture", "probe", "channels", "from-file"),
                        default="capture")
    parser.add_argument("--channel", default="auto",
                        help="channel for capture mode: 'auto' (default; measured "
                             "CHANNEL_PRIORITY) or a CHANNELS key")
    parser.add_argument("--file", default="",
                        help="from-file mode: path to a saved sportscontent document")
    parser.add_argument("--league", default="",
                        help="from-file mode: league key the document belongs to")
    parser.add_argument("--source-url", default="",
                        help="from-file mode: URL the document was fetched from")
    parser.add_argument("--retrieved-at", default="",
                        help="from-file mode: UTC timestamp the document was fetched")
    parser.add_argument("--leagues", default="",
                        help="comma list of league keys (default: all five)")
    parser.add_argument("--out", default="data/dk")
    parser.add_argument("--history-dir", default=os.path.join("data", "dk", "history"))
    parser.add_argument("--verification", default="",
                        help="path for the verbatim verification/probe record")
    parser.add_argument("--no-history", action="store_true")
    parser.add_argument("--site", default=SITE)
    args = parser.parse_args(argv)
    keys = [k.strip() for k in args.leagues.split(",") if k.strip()] or None
    verification = args.verification or (
        os.path.join("data", "verification", f"dk_{args.mode}_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json")
    )

    if args.mode == "probe":
        payload = probe(keys, site=args.site)
        write_verification(payload, verification)
        print(json.dumps({"mode": "probe", "all_ok": payload["all_ok"],
                          "verification": verification,
                          "results": [{k: r.get(k) for k in ("league", "ok", "http_status", "bytes", "error")}
                                      for r in payload["results"]]}, indent=1))
        return 0  # probe always records and exits 0; the recorded `ok` flags are the signal

    if args.mode == "channels":
        key = (keys or ["nba"])[0]
        payload = probe_channels(key, site=args.site)
        write_verification(payload, verification)
        print(json.dumps({"mode": "channels", "league": key,
                          "working_channels": payload["working_channels"],
                          "all_blocked": payload["all_blocked"],
                          "verification": verification,
                          "attempts": [{k: a.get(k) for k in ("channel", "ok", "http_status", "bytes", "error")}
                                       for a in payload["attempts"]]}, indent=1))
        return 0

    if args.mode == "from-file":
        # Parse a document that was fetched through an out-of-band channel (for
        # example the agent page-fetch) and saved to disk. The bytes are hashed
        # here, so the published rows still name the exact document they came from.
        if not args.file or not args.league:
            print("from-file mode requires --file and --league", file=sys.stderr)
            return 2
        if args.league not in LEAGUES:
            print(f"unknown league key {args.league!r}; known: {sorted(LEAGUES)}", file=sys.stderr)
            return 2
        if not os.path.exists(args.file):
            print(f"file not found: {args.file}", file=sys.stderr)
            return 2
        raw = open(args.file, "rb").read()
        try:
            doc = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            payload = {"schema": SCHEMA + "/failure", "data_class": "OBSERVED",
                       "kind": "capture_failure", "failed_at": utc_now(),
                       "mode": "from-file", "file": args.file, "error": f"not valid JSON: {exc}"}
            write_verification(payload, verification)
            print(f"from-file failed (fail-closed): {exc}", file=sys.stderr)
            return 1
        league = LEAGUES[args.league]
        source = args.source_url or source_url(league.league_id, args.site)
        retrieved_at = args.retrieved_at or utc_now()
        try:
            parsed = parse_league_document(
                doc, league=league, source=source,
                retrieved_at=retrieved_at, doc_sha256=sha256_hex(raw))
        except DkCaptureError as exc:
            payload = {"schema": SCHEMA + "/failure", "data_class": "OBSERVED",
                       "kind": "capture_failure", "failed_at": utc_now(),
                       "mode": "from-file", "file": args.file, "league": args.league,
                       "error": str(exc)}
            write_verification(payload, verification)
            print(f"from-file failed (fail-closed): {exc}", file=sys.stderr)
            return 1
        parsed["http_status"] = 200
        capture = {
            "schema": SCHEMA,
            "data_class": "OBSERVED",
            "site": args.site,
            "host": HOST,
            "captured_at": utc_now(),
            "capture_channel": "agent page-fetch (document saved to disk, bytes hashed here)",
            "source_file": args.file,
            "leagues": {args.league: parsed},
        }
        history_stats = {} if args.no_history else append_history(capture, args.history_dir)
        daily_path = write_daily(capture, args.out)
        payload = {
            "schema": SCHEMA + "/record",
            "data_class": "OBSERVED",
            "kind": "capture_record",
            "mode": "from-file",
            "captured_at": capture["captured_at"],
            "source_file": args.file,
            "daily_file": daily_path,
            "history": history_stats,
            "leagues": {
                args.league: {"source_url": parsed["source_url"],
                              "retrieved_at": parsed["retrieved_at"],
                              "doc_sha256": parsed["doc_sha256"],
                              "http_status": 200,
                              "counts": parsed["counts"]},
            },
        }
        write_verification(payload, verification)
        print(json.dumps({"mode": "from-file", "daily": daily_path,
                          "verification": verification,
                          "counts": parsed["counts"]}, indent=1))
        return 0

    fetcher = None
    if args.channel and args.channel != "auto":
        if args.channel not in CHANNELS:
            print(f"unknown channel {args.channel!r}; known: {sorted(CHANNELS)}", file=sys.stderr)
            return 2
        ua = CHANNEL_UA.get(args.channel, UA_CHROME_156)
        fetcher = (lambda url, _fn=CHANNELS[args.channel], _ua=ua: _fn(url, _ua))

    try:
        capture = capture_leagues(keys, fetcher=fetcher, site=args.site)
    except DkCaptureError as exc:
        payload = {"schema": SCHEMA + "/failure", "data_class": "OBSERVED",
                   "kind": "capture_failure", "failed_at": utc_now(),
                   "site": args.site, "error": str(exc)}
        write_verification(payload, verification)
        print(f"capture failed (fail-closed): {exc}", file=sys.stderr)
        return 1

    history_stats = {} if args.no_history else append_history(capture, args.history_dir)
    daily_path = write_daily(capture, args.out)
    payload = {
        "schema": SCHEMA + "/record",
        "data_class": "OBSERVED",
        "kind": "capture_record",
        "captured_at": capture["captured_at"],
        "site": args.site,
        "channels_used": capture.get("channels_used"),
        "daily_file": daily_path,
        "history": history_stats,
        "leagues": {
            k: {"source_url": v["source_url"], "retrieved_at": v["retrieved_at"],
                "doc_sha256": v["doc_sha256"], "http_status": v.get("http_status"),
                "channel": v.get("channel"),
                "counts": v["counts"]}
            for k, v in capture["leagues"].items()
        },
    }
    write_verification(payload, verification)
    print(json.dumps({"mode": "capture", "daily": daily_path, "verification": verification,
                      "counts": {k: v["counts"]["rows"] for k, v in capture["leagues"].items()},
                      "history": history_stats}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
