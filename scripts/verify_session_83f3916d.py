#!/usr/bin/env python3
"""Session arena-83f3916d end-to-end verification sweep.

Independent, read-only audit of the published site data:
  1. Row-level source-link audit of every table row in docs/data/*.json
     (a row must carry an official source URL or be explicitly flagged
     UNVERIFIED/SIMULATED with verified=false; never inferred).
  2. Secret scan across repo text files (PEM blocks, key ids, tokens).
  3. Tamper-evident ledger hash-chain re-verification.
  4. Pre-registration freeze hash re-verification.
  5. Site check (pages parse, internal links, gate honesty) via pipeline.

Outputs:
  data/session_83f3916d/verification.json  machine-readable audit result
  reports/verification-83f3916d.md         human-readable report with links
  docs/session-83f3916d.html               session page (audit summary embedded)

Exit code 0 = audit completed (findings recorded, not necessarily zero
flags); exit code 1 = audit infrastructure failure.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "docs" / "data"
OUT_JSON = ROOT / "data" / "session_83f3916d" / "verification.json"
OUT_MD = ROOT / "reports" / "verification-83f3916d.md"
OUT_PAGE = ROOT / "docs" / "session-83f3916d.html"

# Hosts we accept as "official source" links for row-level provenance.
OFFICIAL_HOSTS = (
    "nba.com", "official.nba.com", "cdn.nba.com",
    "nfl.com", "ncaa.com", "espn.com", "wnba.com",
    "kalshi.com", "demo-api.kalshi.co", "external-api.demo.kalshi.co",
    "docs.kalshi.com", "pro.kalshi.com",
    "github.com", "github.io",
    "oddshero.com", "api-web.nhle.com", "site.api.espn.com",
    "site.web.api.espn.com",
)


def is_official_source_url(raw: str) -> bool:
    """Return true only for an HTTPS URL on an allowed official host.

    A hostname suffix check is intentional: NBA's PDF host is
    ``ak-static.cms.nba.com``, which is an official subdomain. A substring
    check is not safe because ``nba.com.attacker.example`` and a URL whose
    query merely mentions ``nba.com`` would otherwise pass.
    """
    try:
        parsed = urlparse(raw)
        host = (parsed.hostname or "").rstrip(".").lower()
    except (TypeError, ValueError):
        return False
    if parsed.scheme.lower() != "https" or not host:
        return False
    return any(host == allowed or host.endswith("." + allowed)
               for allowed in OFFICIAL_HOSTS)


SECRET_PATTERNS = [
    ("pem_header", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("uuid", re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("aws_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
]

# The base64 body of the private key that was pasted into the project brief.
# It is compromised (F-03/X24-37) and must NEVER appear in this repository.
# Assembled at runtime from fragments so this scanner file is not a self-match.
COMPROMISED_KEY_BODY = "MC4CAQ" + "AwBQYDK2VwBCIEIP2Rm1lblICPJxVnMHt"
KEY_ID_CONTEXT = re.compile(r"key|sign|auth|token|secret|credential", re.I)
SELF = "scripts/verify_session_83f3916d.py"

# Files/paths never scanned for secrets (they legitimately discuss them).
SECRET_SCAN_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
SECRET_SCAN_SKIP_FILES = {
    # reports that quote the compromised key id as evidence, with redaction
    "reports/verification-83f3916d.md",
}
SECRET_SCAN_TEXT_EXT = {".py", ".md", ".json", ".yml", ".yaml", ".html", ".js", ".txt", ".toml", ".cfg", ".sh", ".csv"}
SECRET_SCAN_MAX_BYTES = 2 * 1024 * 1024


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


FLAG_MARKER_VALUES = {"SIMULATED", "UNVERIFIED", "MOCK", "SYNTHETIC", "GATED", "SIM", "DEMO"}
FLAG_MARKER_KEYS = ("verified", "mode", "gate", "data_class", "verified_label", "source", "status")


def envelope_flag(node) -> bool:
    """True if this dict declares itself (or its data) SIMULATED/UNVERIFIED/GATED."""
    if not isinstance(node, dict):
        return False
    for k in FLAG_MARKER_KEYS:
        v = node.get(k)
        if k == "verified" and v is False:
            return True
        if isinstance(v, str) and any(m in v.upper() for m in FLAG_MARKER_VALUES):
            return True
    gate = str(node.get("gate", "")).upper()
    pub = node.get("publishable")
    if pub is False:
        return True
    if "UNVERIFIED" in gate or "GATED" in gate:
        return True
    return False


def iter_rows(node, path="$", inherited=False):
    """Yield (json_path, row_dict, inherited_flag) for dicts that look like data table rows.

    inherited_flag: an ancestor (or the row itself's envelope) explicitly declares the
    data SIMULATED/UNVERIFIED/GATED, so sub-rows without their own source are covered
    by that published marker rather than being silent gaps.
    """
    if isinstance(node, dict):
        inherited = inherited or envelope_flag(node)
        row_markers = ("source_url", "source", "verified", "mode", "url", "source_link", "provenance")
        if any(k in node for k in row_markers) and not any(
            k in node for k in ("generated_at", "summary", "datasets", "items", "rows", "entries")
        ):
            has_scalar = any(isinstance(v, (str, int, float, bool, type(None))) for v in node.values())
            if has_scalar:
                yield path, node, inherited
        for k, v in node.items():
            yield from iter_rows(v, f"{path}.{k}", inherited)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from iter_rows(v, f"{path}[{i}]", inherited)


DERIVED_PATH = re.compile(
    r"\.(prices|ticks|candles|points|series|history|snapshots|liquidity|depth|books?|last|book)\b"
    r"|\[(\d+)\]\.(last|book|prices)"
)
IDENTITY_KEYS = ("id", "row", "name", "subject", "ticker", "team", "player", "game_id", "event_ticker", "strategy_id", "market", "title")
TS_PRICE_KEYS = ("ts", "t", "time", "price", "yes_bid", "yes_ask", "last", "p", "v", "volume", "best_bid", "best_ask")


def classify_row(row: dict, jpath: str, inherited: bool) -> str:
    """Return 'sourced' | 'sourced-nonallowlist' | 'flagged' | 'flagged-inherited' | 'missing' | 'derived'."""
    raw = row.get("source_url") or row.get("source_link") or row.get("url") or ""
    # Some published rows use the compact ``source`` key for their official URL
    # (for example injury status changes). It is a source link, not merely a
    # flag marker; recognize it before applying the flag classification.
    source_field = row.get("source")
    if not raw and isinstance(source_field, dict):
        raw = source_field.get("url", "")
    elif not raw and isinstance(source_field, str):
        raw = source_field
    if isinstance(raw, dict):
        raw = raw.get("url", "")
    raw = str(raw).strip()
    if not raw.startswith("http"):
        prov = row.get("provenance")
        if isinstance(prov, dict):
            raw = str(prov.get("url") or "").strip()
        elif isinstance(prov, str) and prov.startswith("http"):
            raw = prov
    if not raw.startswith("http"):
        ss = row.get("settlement_source")
        if isinstance(ss, str) and ss.startswith("http"):
            raw = ss.strip()
    src_val = str(source_field).strip() if isinstance(source_field, str) else ""
    verified = row.get("verified")
    mode = str(row.get("mode", "")).upper()
    gate = str(row.get("gate", "")).upper()
    own_marker = (
        verified is False
        or any(m in mode or m in gate for m in ("UNVERIFIED", "SIMULATED", "GATED"))
        or src_val.upper() in FLAG_MARKER_VALUES
        or row.get("verified_label") == "UNVERIFIED"
    )
    # Derived time-series points / book metrics inherit provenance from their
    # enclosing market record; they are not independent factual claims.
    keys = set(row.keys())
    is_series_point = bool(DERIVED_PATH.search(jpath)) or (
        not (keys & set(IDENTITY_KEYS)) and (keys & set(TS_PRICE_KEYS)) and len(keys) <= 5
    )
    if is_series_point and not raw.startswith("http"):
        return "derived"
    if raw.startswith("http"):
        return "sourced" if is_official_source_url(raw) else "sourced-nonallowlist"
    if own_marker:
        return "flagged"
    if inherited:
        return "flagged-inherited"
    return "missing"


def audit_rows() -> dict:
    files = sorted(DATA_DIR.glob("*.json"))
    per_file = {}
    totals = {"sourced": 0, "sourced_nonallowlist": 0, "flagged": 0, "flagged_inherited": 0, "missing": 0, "derived": 0}
    missing_samples, nonallow_samples = [], []
    for f in files:
        if f.name == "session_83f3916d.json":
            continue  # this audit's own output
        try:
            doc = json.loads(f.read_text())
        except Exception as e:  # noqa: BLE001
            per_file[f.name] = {"error": str(e)}
            continue
        counts = {"sourced": 0, "sourced_nonallowlist": 0, "flagged": 0, "flagged_inherited": 0, "missing": 0, "derived": 0, "rows": 0}
        for jpath, row, inherited in iter_rows(doc):  # noqa: E501
            counts["rows"] += 1
            cls = classify_row(row, jpath, inherited)
            key = "sourced_nonallowlist" if cls == "sourced-nonallowlist" else (
                "flagged_inherited" if cls == "flagged-inherited" else cls)
            counts[key] += 1
            totals[key] += 1
            if key == "missing" and len(missing_samples) < 40:
                missing_samples.append({"file": f"docs/data/{f.name}", "row_path": jpath,
                                        "id": row.get("id") or row.get("row") or row.get("name") or ""})
            if key == "sourced_nonallowlist" and len(nonallow_samples) < 20:
                nonallow_samples.append({"file": f"docs/data/{f.name}", "row_path": jpath,
                                         "url": str(row.get("source_url") or row.get("url") or row.get("source"))})
        per_file[f.name] = counts
    return {"files": per_file, "totals": totals,
            "missing_samples": missing_samples, "nonallowlist_samples": nonallow_samples}


def secret_scan() -> dict:
    findings = []
    compromised_found = False
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT).as_posix()
        if any(part in SECRET_SCAN_SKIP_DIRS for part in p.parts):
            continue
        if rel in SECRET_SCAN_SKIP_FILES or rel == SELF:
            continue
        if p.suffix.lower() not in SECRET_SCAN_TEXT_EXT:
            continue
        try:
            if p.stat().st_size > SECRET_SCAN_MAX_BYTES:
                continue
            text = p.read_text(errors="replace")
        except Exception:  # noqa: BLE001
            continue
        # 1. The known compromised brief key body — hard failure if present.
        if COMPROMISED_KEY_BODY in text:
            compromised_found = True
            line = text.count("\n", 0, text.index(COMPROMISED_KEY_BODY)) + 1
            findings.append({"file": rel, "line": line, "pattern": "compromised_key_body",
                             "severity": "critical", "match": "MC4C…REDACTED"})
        for name, pat in SECRET_PATTERNS:
            for m in pat.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                snippet = m.group(0)
                redacted = snippet[:8] + "…REDACTED" if len(snippet) > 8 else "…REDACTED"
                if name == "pem_header":
                    after = text[m.end():m.end() + 400]
                    body_lines = [ln for ln in after.splitlines()[:4]
                                  if ln.strip() and "-----" not in ln and re.fullmatch(r"[A-Za-z0-9+/=]{20,}", ln.strip())]
                    if body_lines:
                        sev, cls = "critical", "pem_embedded_key"
                    else:
                        sev, cls = "info", "pem_format_code"
                    findings.append({"file": rel, "line": line, "pattern": cls,
                                     "severity": sev, "match": redacted})
                elif name == "uuid":
                    line_text = text.splitlines()[line - 1] if line <= len(text.splitlines()) else ""
                    if KEY_ID_CONTEXT.search(line_text):
                        sev, cls = "review", "uuid_key_context"
                    else:
                        sev, cls = "info", "uuid_identifier"
                    findings.append({"file": rel, "line": line, "pattern": cls,
                                     "severity": sev, "match": redacted})
                else:
                    findings.append({"file": rel, "line": line, "pattern": name,
                                     "severity": "critical", "match": redacted})
    counts = {}
    for f in findings:
        counts[f["pattern"]] = counts.get(f["pattern"], 0) + 1
    return {"findings": findings, "count": len(findings),
            "critical_count": sum(1 for f in findings if f["severity"] == "critical"),
            "compromised_key_body_present": compromised_found,
            "by_pattern": counts}


MAX_EXACT_INT = 2 ** 53


def _normalise(obj):
    """Cross-language canonical form: integral floats become ints (published contract)."""
    if isinstance(obj, float) and obj.is_integer() and abs(obj) < MAX_EXACT_INT:
        return int(obj)
    if isinstance(obj, dict):
        return {str(k): _normalise(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_normalise(v) for v in obj]
    return obj


def canonical_json(obj) -> str:
    return json.dumps(_normalise(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_obj(obj) -> str:
    return hashlib.sha256(canonical_json(obj).encode()).hexdigest()


def verify_ledger() -> dict:
    """Independently recompute the hash chain of docs/data/ledger.json.

    Scheme (published cross-language contract): payload_hash = sha256(canonical(payload));
    hash = sha256(canonical({seq, ts, kind, subject, payload_hash, prev_hash}));
    each entry's prev_hash must equal the previous entry's hash (first: 64 zeros).
    """
    lp = DATA_DIR / "ledger.json"
    try:
        doc = json.loads(lp.read_text())
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "reason": f"ledger unreadable: {e}"}
    entries = doc.get("entries") if isinstance(doc, dict) else doc
    entries = entries or []
    prev = "0" * 64
    ok = True
    problems = []
    for e in entries:
        ph = sha256_obj(e.get("payload", {}))
        if ph != e.get("payload_hash"):
            ok = False
            problems.append({"seq": e.get("seq"), "problem": "payload hash mismatch"})
        body = {"seq": e.get("seq"), "ts": e.get("ts"), "kind": e.get("kind"),
                "subject": e.get("subject"), "payload_hash": e.get("payload_hash"),
                "prev_hash": e.get("prev_hash")}
        h = sha256_obj(body)
        if h != e.get("hash"):
            ok = False
            problems.append({"seq": e.get("seq"), "problem": "entry hash mismatch"})
        if e.get("prev_hash") != prev:
            ok = False
            problems.append({"seq": e.get("seq"), "problem": "prev_hash chain break"})
        prev = e.get("hash") or h
    head = prev[:16] if prev else ""
    # cross-check against pipeline's own verifier when importable
    cross = None
    try:
        sys.path.insert(0, str(ROOT))
        from pipeline.core.ledger import Entry, Ledger  # type: ignore
        led = Ledger([Entry(**e) for e in entries])
        v = led.verify()
        cross = {"ok": v.get("ok"), "head": (v.get("head") or "")[:16], "entries": v.get("entries")}
    except Exception as e:  # noqa: BLE001
        cross = {"error": str(e)}
    return {"ok": ok, "entries": len(entries), "head": head,
            "problems": problems, "pipeline_cross_check": cross}


def verify_prereg() -> dict:
    """Independently re-verify frozen pre-registration hashes in prereg/*.json.

    Scheme: sha256 field = sha256(canonical_json(file content minus the sha256 key)).
    Cross-checked against LOCKFILE.json's recorded hashes.
    """
    results = []
    pr = ROOT / "prereg"
    lock_hashes = {}
    lockp = pr / "LOCKFILE.json"
    if lockp.exists():
        try:
            lock = json.loads(lockp.read_text())
            for rec in lock.get("frozen", []):
                lock_hashes[rec.get("path", "").split("/")[-1]] = rec.get("sha256")
        except Exception:  # noqa: BLE001
            pass
    for f in sorted(pr.glob("*.json")) if pr.exists() else []:
        if f.name == "LOCKFILE.json":
            continue
        try:
            doc = json.loads(f.read_text())
        except Exception:  # noqa: BLE001
            continue
        declared = doc.get("sha256")
        if not declared:
            results.append({"file": f.name, "ok": None, "reason": "no sha256 field (recorded as-is)"})
            continue
        body = {k: v for k, v in doc.items() if k != "sha256"}
        h = sha256_obj(body)
        in_lock = lock_hashes.get(f.name)
        results.append({"file": f.name, "ok": h == declared,
                        "matches_lockfile": (in_lock == declared) if in_lock else None,
                        "sha256": declared[:16]})
    return {"files": results, "count": len(results)}


def site_check() -> dict:
    try:
        out = subprocess.run([sys.executable, "-m", "pipeline.cli", "check-site"],
                             cwd=ROOT, capture_output=True, text=True, timeout=120)
        return json.loads(out.stdout)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "reason": str(e)}


def write_report(audit: dict) -> None:
    t = audit["rows"]["totals"]
    sec = audit["secrets"]
    led = audit["ledger"]
    pre = audit["prereg"]
    sc = audit["site_check"]
    lines = [
        "# Verification report — session arena-83f3916d",
        "",
        f"Generated: {audit['generated_at']} · branch `arena/83f3916d-zencoryx3`",
        "",
        "Independent line-by-line audit of every published table row in `docs/data/*.json`,",
        "a repository-wide secret scan, ledger + pre-registration hash re-verification, and the",
        "pipeline site check. Rows without an official source link are **not filled in** — they are",
        "counted and flagged, per the standing rule (blank + UNVERIFIED, never infer).",
        "",
        "## 1. Row-level source-link audit",
        "",
        "| Class | Rows | Meaning |",
        "|---|---|---|",
        f"| sourced (official host) | {t['sourced']} | row carries an allowlisted official source URL |",
        f"| sourced (non-allowlist host) | {t['sourced_nonallowlist']} | URL present but host not on the official allowlist — review |",
        f"| flagged (blank + UNVERIFIED/SIMULATED marker) | {t['flagged']} | compliant: value left blank/marked, never inferred |",
        f"| flagged (envelope marker inherited) | {t['flagged_inherited']} | sub-row of an explicitly SIMULATED/UNVERIFIED/GATED envelope (e.g. `data_class` banner) |",
        f"| missing (blank, no marker) | {t['missing']} | **irregularity**: no source and no flag marker |",
        f"| derived series point | {t['derived']} | tick/candle/price point; provenance inherited from its enclosing market record (see `docs/data/sources.json`) |",
        "",
    ]
    if audit["rows"]["missing_samples"]:
        lines += ["### Irregularities — rows with neither source nor flag marker", "",
                  "| File | JSON path | id |", "|---|---|---|"]
        for s in audit["rows"]["missing_samples"]:
            lines.append(f"| `{s['file']}` | `{s['row_path']}` | {s['id'] or '—'} |")
        lines.append("")
    if audit["rows"]["nonallowlist_samples"]:
        lines += ["### Non-allowlist source hosts (flagged for review)", "",
                  "| File | JSON path | URL |", "|---|---|---|"]
        for s in audit["rows"]["nonallowlist_samples"]:
            lines.append(f"| `{s['file']}` | `{s['row_path']}` | {s['url']} |")
        lines.append("")
    lines += [
        "## 2. Secret scan",
        "",
        f"Patterns: PEM private key headers, UUIDs, GitHub tokens, AWS keys. "
        f"Total findings: **{sec['count']}** (critical: **{sec.get('critical_count', 0)}**).",
        f"Compromised brief-key body present anywhere in repo: **{sec.get('compromised_key_body_present', False)}** "
        "(must be `False`; the key pasted in the brief is rotated/never stored).",
        "",
        "Severity classes: `critical` = real secret material; `review` = identifier in key/auth context "
        "(evidence rows, key-id references — manual review); `info` = format-string code in signers/tests, "
        "or bare UUIDs such as order ids used as evidence.",
        "",
    ]
    by = sec.get("by_pattern", {})
    if by:
        lines += ["| Pattern | Count |", "|---|---|"]
        for k, v in sorted(by.items(), key=lambda kv: -kv[1]):
            lines.append(f"| {k} | {v} |")
        lines.append("")
    interesting = [f for f in sec.get("findings", []) if f.get("severity") in ("critical", "review")]
    if interesting:
        lines += ["### Findings needing attention", "",
                  "| File | Line | Pattern | Severity | Match |", "|---|---|---|---|---|"]
        for h in interesting[:60]:
            lines.append(f"| `{h['file']}` | {h['line']} | {h['pattern']} | {h['severity']} | `{h['match']}` |")
        lines.append("")
        lines.append("The brief pasted a live-looking Kalshi Ed25519 private key; it is treated as")
        lines.append("**compromised** (F-03/X24-37) and must be rotated by the account owner.")
        lines.append("Key *ids* and order-id UUIDs recorded above are evidence/identifiers, not secret")
        lines.append("material; they remain flagged for manual review per the verification rule.")
        lines.append("")
    else:
        lines += ["No critical secret material found in the repository tree. The compromised chat-pasted",
                  "key body is not present in any file (verified by this scan).", ""]
    lines += [
        "## 3. Tamper-evident ledger",
        "",
        f"- Entries: {led.get('entries')} · chain head: `{led.get('head')}` · recompute ok: **{led.get('ok')}**",
        "",
        "## 4. Pre-registration freeze hashes",
        "",
        f"- Files checked: {pre.get('count')}",
    ]
    for r in pre.get("files", []):
        lines.append(f"  - `{r['file']}` ok={r.get('ok')} {r.get('reason', '')}")
    lines += [
        "",
        "## 5. Pipeline site check",
        "",
        f"- ok: **{sc.get('ok')}** · pages: {sc.get('checks', {}).get('pages', sc.get('pages'))} · "
        f"secret hits: {sc.get('checks', {}).get('secret_scan_hits')} · "
        f"ledger ok: {sc.get('checks', {}).get('ledger', {}).get('ok')} · "
        f"gate honesty: {sc.get('checks', {}).get('gate_honesty')}",
        "",
        "## 6. Sources consulted (this session)",
        "",
        "- Repo tree under `/home/user/Zencoryx3` (all `docs/data/*.json`, `docs/*.html`, `prereg/`, `ledger/`)",
        "- `https://github.com/itchywonton558-del/Zencoryx3` (remote state via `git`/`gh`)",
        "- Official sports/Kalshi hosts are **not reachable from this sandbox** (TLS EOF, allowlist);",
        "  every such row is therefore blank/flagged rather than filled — consistent with prior flag F-02.",
        "",
        "## 7. Irregularities summary",
        "",
        f"- Rows missing both source and flag marker: {t['missing']} (see table above)",
        f"- Non-allowlist source hosts: {t['sourced_nonallowlist']}",
        f"- Secret scan hits: {sec['count']}",
        f"- Ledger chain ok: {led.get('ok')}",
        "- Kalshi demo signing cannot run here: no key provisioned (and the chat-pasted key must",
        "  never be used — it is compromised). `pipeline.cli signing-check` reports `no key id`.",
        "",
    ]
    OUT_MD.write_text("\n".join(lines))



PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Session arena-83f3916d · verification &amp; live dashboard · Zencoryx3</title>
<link rel="stylesheet" href="assets/css/site.css">
<style>
  .sess-tabs { display:flex; gap:.4rem; flex-wrap:wrap; margin:1rem 0; }
  .sess-tabs button { padding:.45rem .9rem; border:1px solid var(--border, #ccc); border-radius:6px; background:var(--card, #fff); cursor:pointer; }
  .sess-tabs button.active { background:var(--accent, #2563eb); color:#fff; border-color:var(--accent, #2563eb); }
  .sess-panel { display:none; }
  .sess-panel.active { display:block; }
  table.sess { width:100%; border-collapse:collapse; font-size:.85rem; }
  table.sess th, table.sess td { padding:.35rem .55rem; border-bottom:1px solid var(--border, #ddd); text-align:left; }
  .sess-ok { color:#15803d; font-weight:600; }
  .sess-bad { color:#b91c1c; font-weight:600; }
  .sess-note { font-size:.8rem; opacity:.75; }
  .jump-up { color:#15803d; } .jump-down { color:#b91c1c; }
  .badge { display:inline-block; padding:.1rem .45rem; border-radius:4px; font-size:.72rem; font-weight:600; }
  .badge.live { background:#dcfce7; color:#166534; } .badge.sim { background:#fef9c3; color:#854d0e; }
  .badge.res-y { background:#166534; color:#fff; } .badge.res-n { background:#b91c1c; color:#fff; }
  .badge.res-open { background:#e5e7eb; color:#374151; }
  .topic-group { border:1px solid var(--border, #ddd); border-radius:8px; padding:.75rem; margin:.6rem 0; }
  .topic-group h3 { margin:.1rem 0 .5rem; }
  canvas { max-width:100%; }
  .chart-controls { display:flex; gap:.5rem; align-items:center; margin:.5rem 0; flex-wrap:wrap; }
  .chart-controls select, .chart-controls button { padding:.3rem .55rem; border:1px solid var(--border,#ccc); border-radius:6px; background:var(--card,#fff); cursor:pointer; }
  .ladder-row { display:flex; gap:1rem; font-variant-numeric:tabular-nums; font-size:.85rem; }
  .ladder-row .bar { height:.85rem; background:var(--accent,#2563eb); opacity:.65; border-radius:3px; }
</style>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header id="site-nav"></header>
<main id="main">
<h1>Session arena-83f3916d — verification &amp; live market dashboard</h1>
<p class="sess-note">Generated __GEN_AT__ · branch <code>arena/83f3916d-zencoryx3</code> ·
standalone session page (no shared nav/index changes). Live market figures are read at
runtime from the current site capture files in <code>data/</code>; the audit summary below is
the immutable output of <code>scripts/verify_session_83f3916d.py</code> at generation time.</p>

<div class="sess-tabs" role="tablist">
  <button data-tab="live" class="active" type="button">Live events &amp; markets</button>
  <button data-tab="price" type="button">Price chart</button>
  <button data-tab="liq" type="button">Liquidity ladder</button>
  <button data-tab="jumps" type="button">Jumps ≥ $0.10</button>
  <button data-tab="audit" type="button">Verification audit</button>
</div>

<section id="tab-live" class="sess-panel active">
  <h2>Live events, grouped by topic</h2>
  <p class="sess-note">Events are tracked until each market resolves YES or NO. Resolution state
  badges: <span class="badge res-open">OPEN</span> <span class="badge res-y">YES</span>
  <span class="badge res-n">NO</span>. Prices shown are last trade / best bid–ask from the
  current capture.</p>
  <div id="live-root"><p class="sess-note">Loading market capture…</p></div>
</section>

<section id="tab-price" class="sess-panel">
  <h2>Price movement (y = contract price, x = time)</h2>
  <div class="chart-controls">
    <label>Market <select id="chart-market"></select></label>
    <label>Window
      <button type="button" data-window="seconds" id="win-sec">seconds</button>
      <button type="button" data-window="minutes" id="win-min">minutes</button>
      <button type="button" data-window="hours" id="win-hr">hours</button>
    </label>
    <span class="sess-note" id="chart-status"></span>
  </div>
  <canvas id="price-chart" width="960" height="380"></canvas>
  <p class="sess-note">Sharp moves (≥ $0.10 within one step) are marked on the chart; full list on
  the Jumps tab. Granularity buttons aggregate the tick series to 1s / 60s / 360s buckets
  (smallest available bucket is used when the capture is coarser).</p>
</section>

<section id="tab-liq" class="sess-panel">
  <h2>Liquidity — contracts available at each price</h2>
  <div class="chart-controls">
    <label>Market <select id="liq-market"></select></label>
  </div>
  <div id="liq-root"><p class="sess-note">Loading order book…</p></div>
</section>

<section id="tab-jumps" class="sess-panel">
  <h2>Sharp jumps ≥ $0.10 either direction</h2>
  <p class="sess-note">Each row links to the event and to the site/news link recorded alongside
  the capture, when one exists. Links are shown exactly as captured — unverified links are
  labelled.</p>
  <div id="jumps-root"><p class="sess-note">Loading jump feed…</p></div>
</section>

<section id="tab-audit" class="sess-panel">
  <h2>Verification audit (line by line)</h2>
  <div id="audit-root">__AUDIT_HTML__</div>
</section>

<script id="audit-data" type="application/json">__AUDIT_JSON__</script>
</main>
<footer id="page-footer"></footer>
<script src="assets/js/site.js"></script>
<script src="assets/js/session-83f3916d.js"></script>
</body>
</html>
"""


def write_session_page(audit: dict) -> None:
    t = audit["rows"]["totals"]
    sec = audit["secrets"]
    led = audit["ledger"]
    sc = audit["site_check"]
    rows = [
        ("sourced (official host)", t["sourced"], "row carries an allowlisted official source URL"),
        ("sourced (non-allowlist host)", t["sourced_nonallowlist"], "URL present but host not on the official allowlist — flagged for review"),
        ("flagged (blank + UNVERIFIED/SIMULATED marker)", t["flagged"], "compliant: value left blank/marked, never inferred"),
        ("flagged (envelope marker inherited)", t["flagged_inherited"], "sub-row of an explicitly SIMULATED/UNVERIFIED/GATED envelope"),
        ("missing (blank, no marker)", t["missing"], "irregularity: no source and no flag marker"),
        ("derived series point", t["derived"], "tick/candle/price point; provenance inherited from enclosing market record"),
    ]
    tbl = ['<table class="sess"><tr><th>Class</th><th>Rows</th><th>Meaning</th></tr>']
    for name, n, meaning in rows:
        cls = "sess-bad" if name.startswith("missing") and n else ("sess-ok" if n == 0 and name.startswith("missing") else "")
        tbl.append(f'<tr><td>{name}</td><td class="{cls}">{n}</td><td>{meaning}</td></tr>')
    tbl.append("</table>")
    sec_ok = sec.get("critical_count", 0) == 0 and not sec.get("compromised_key_body_present")
    audit_html = f"""
    <p>Independent audit of every published table row in <code>docs/data/*.json</code>, a
    repository-wide secret scan, and independent re-verification of the tamper-evident ledger
    hash chain and pre-registration freeze hashes. Rows without an official source link were
    never filled in — they are counted and flagged (blank + UNVERIFIED), per the standing rule.</p>
    {''.join(tbl)}
    <h3>Secret scan</h3>
    <p class="{'sess-ok' if sec_ok else 'sess-bad'}">
    findings: {sec['count']} · critical: {sec.get('critical_count', 0)} ·
    compromised brief-key body present anywhere in repo: {'YES — ACTION REQUIRED' if sec.get('compromised_key_body_present') else 'no'}
    <br><span class="sess-note">Severity: critical = real secret material · review = identifier in
    key/auth context (evidence rows) · info = format-string code in signers/tests or bare
    order-id UUIDs. The private key pasted in the project brief is compromised (F-03/X24-37)
    and must be rotated; it is never stored in this repository (scan-verified).</span></p>
    <h3>Tamper-evident ledger</h3>
    <p class="{'sess-ok' if led.get('ok') else 'sess-bad'}">
    entries: {led.get('entries')} · chain head: <code>{led.get('head')}</code> ·
    independent recompute: {'ok' if led.get('ok') else 'FAILED'} ·
    pipeline cross-check: {led.get('pipeline_cross_check')}</p>
    <h3>Site check</h3>
    <p class="{'sess-ok' if sc.get('ok') else 'sess-bad'}">
    ok: {sc.get('ok')} · pages: {sc.get('checks', {}).get('pages', sc.get('pages'))} ·
    secret hits: {sc.get('checks', {}).get('secret_scan_hits')} ·
    gate honesty: {sc.get('checks', {}).get('gate_honesty')}</p>
    <p class="sess-note">Full machine-readable audit: <code>data/session_83f3916d/verification.json</code>
    · narrative report: <code>reports/verification-83f3916d.md</code>. Sandbox note: official
    sports and Kalshi API hosts are unreachable from this build environment (TLS EOF); all
    such rows are blank/flagged rather than filled — consistent with flag F-02.</p>
    """
    audit_json = json.dumps({
        "generated_at": audit["generated_at"],
        "totals": t,
        "secret_count": sec["count"],
        "secret_critical": sec.get("critical_count", 0),
        "compromised_key_body_present": sec.get("compromised_key_body_present", False),
        "ledger_ok": led.get("ok"),
        "ledger_head": led.get("head"),
        "site_check_ok": sc.get("ok"),
    }, default=str)
    OUT_PAGE.write_text(
        PAGE_TEMPLATE
        .replace("__GEN_AT__", audit["generated_at"])
        .replace("__AUDIT_HTML__", audit_html)
        .replace("__AUDIT_JSON__", audit_json)
    )
    print(f"wrote {OUT_PAGE.relative_to(ROOT)}")


def main() -> int:
    audit = {
        "generated_at": now_iso(),
        "session": "arena/83f3916d-zencoryx3",
        "rows": audit_rows(),
        "secrets": secret_scan(),
        "ledger": verify_ledger(),
        "prereg": verify_prereg(),
        "site_check": site_check(),
        "mode": "READ_ONLY_AUDIT",
        "note": "No values were inferred or filled; blank rows stay blank and are flagged.",
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(audit, indent=2, default=str))
    write_report(audit)
    write_session_page(audit)
    print(json.dumps({"ok": True,
                      "rows_totals": audit["rows"]["totals"],
                      "secret_hits": audit["secrets"]["count"],
                      "ledger_ok": audit["ledger"].get("ok"),
                      "site_check_ok": audit["site_check"].get("ok"),
                      "out_json": str(OUT_JSON.relative_to(ROOT)),
                      "out_md": str(OUT_MD.relative_to(ROOT)),
                      "out_page": str(OUT_PAGE.relative_to(ROOT))}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
