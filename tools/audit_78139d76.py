#!/usr/bin/env python3
"""Offline static audit of high-risk Kalshi demo order paths.

This check reads repository source only. It does not read environment variables,
credentials, workflow-run data, or contact GitHub, Kalshi, DraftKings, or any other
network service. Findings are emitted with file paths and line numbers only.

Usage:
  python3 tools/audit_78139d76.py
  python3 tools/audit_78139d76.py --self-test
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SENSITIVE_INPUT_NAMES = {
    "api_key", "access_key", "key_id", "private_key", "secret", "token",
    "access_token", "password", "credential", "credentials",
}


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def sensitive_dispatch_inputs(text: str) -> list[tuple[str, int]]:
    """Return sensitive workflow_dispatch input names and declaration lines.

    This deliberately parses only the small YAML structure needed for the audit;
    it is not a general YAML parser. Comments and blank lines are ignored.
    """
    lines = text.splitlines()
    for dispatch_i, line in enumerate(lines):
        if line.strip() != "workflow_dispatch:":
            continue
        dispatch_indent = _indent(line)
        inputs_i = None
        for i in range(dispatch_i + 1, len(lines)):
            candidate = lines[i]
            stripped = candidate.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if _indent(candidate) <= dispatch_indent:
                break
            if stripped == "inputs:":
                inputs_i = i
                break
        if inputs_i is None:
            continue

        inputs_indent = _indent(lines[inputs_i])
        found: list[tuple[str, int]] = []
        for i in range(inputs_i + 1, len(lines)):
            candidate = lines[i]
            stripped = candidate.strip()
            if not stripped or stripped.startswith("#"):
                continue
            current_indent = _indent(candidate)
            if current_indent <= inputs_indent:
                break
            if current_indent != inputs_indent + 2:
                continue
            match = re.match(r"^\s*([A-Za-z0-9_-]+)\s*:", candidate)
            if not match:
                continue
            name = match.group(1).lower().replace("-", "_")
            if name in SENSITIVE_INPUT_NAMES or any(
                part in name for part in ("private_key", "api_key", "access_token", "password")
            ):
                found.append((match.group(1), i + 1))
        return found
    return []


def input_mapping_lines(text: str, input_name: str) -> list[int]:
    pattern = re.compile(r"\$\{\{\s*inputs\." + re.escape(input_name) + r"\s*\}\}", re.I)
    return [i for i, line in enumerate(text.splitlines(), 1) if pattern.search(line)]


def execute_action_has_auth(text: str) -> bool:
    start = text.find("if (action === 'execute')")
    if start < 0:
        return True  # no matching executable route to flag
    end = text.find("if (PRIVATE_ACTIONS.has(action))", start)
    block = text[start:end if end >= 0 else None]
    return "tokenOk(" in block or bool(re.search(r"\bauthori[sz]e\w*\s*\(", block, re.I))


def order_lookup_has_fail_closed_guard(text: str) -> bool:
    lookup = text.find("const ord = await call('GET', '/portfolio/orders")
    post = text.find("call('POST', '/portfolio/events/orders'")
    if lookup < 0 or post < 0 or post <= lookup:
        return True  # incomplete/unrecognised source; do not claim a detected bypass
    between = text[lookup:post]
    conditions = re.findall(r"\bif\s*\((.*?)\)", between, flags=re.S)
    return any(re.search(r"\b(?:ord\.status|orders_http)\b", condition) for condition in conditions)


def demo_base_has_host_allowlist(text: str) -> bool:
    start = text.find("async function call(")
    end = text.find("\nfunction cors(", start)
    if start < 0:
        return True
    block = text[start:end if end >= 0 else None]
    parses_base = bool(re.search(r"new\s+URL\s*\(\s*DEMO_BASE\s*\)", block))
    checks_host = bool(re.search(r"\b(?:hostname|host)\b", block))
    checks_demo = bool(re.search(r"demo(?:-api)?\.kalshi\.co", block, re.I))
    return parses_base and checks_host and checks_demo


def statistical_gate_present(execution_source: str) -> bool:
    markers = (
        r"min[_ -]?settled[_ -]?(?:bets|trades)",
        r"promotion[_ -]?gate",
        r"validation[_ -]?(?:passed|gate|status)",
        r"out[_ -]?of[_ -]?sample[_ -]?(?:gate|pass)",
    )
    return any(re.search(marker, execution_source, re.I) for marker in markers)


def _line(path: Path, needle: str) -> int | None:
    try:
        for i, value in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if needle in value:
                return i
    except OSError:
        return None
    return None


def _finding(
    finding_id: str,
    severity: str,
    title: str,
    detail: str,
    evidence: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "id": finding_id,
        "severity": severity,
        "title": title,
        "detail": detail,
        "evidence": evidence,
    }


def audit() -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    workflow_dir = ROOT / ".github" / "workflows"

    for workflow in sorted([*workflow_dir.glob("*.yml"), *workflow_dir.glob("*.yaml")]):
        text = workflow.read_text(encoding="utf-8", errors="replace")
        sensitive_fields = sensitive_dispatch_inputs(text)
        mapped_fields = [(name, declaration_line, input_mapping_lines(text, name))
                         for name, declaration_line in sensitive_fields]
        mapped_fields = [item for item in mapped_fields if item[2]]
        if mapped_fields:
            evidence: list[dict[str, Any]] = []
            for input_name, declaration_line, mapped_lines in mapped_fields:
                evidence.append({"path": workflow.relative_to(ROOT).as_posix(),
                                 "line": declaration_line,
                                 "role": f"sensitive workflow_dispatch input declaration ({input_name})"})
                evidence.extend({"path": workflow.relative_to(ROOT).as_posix(), "line": line,
                                 "role": f"dispatch input {input_name} mapped into workflow expression"}
                                for line in mapped_lines)
            findings.append(_finding(
                "SEC-01", "high",
                "Sensitive credential fields accepted as workflow-dispatch inputs",
                "Credential-shaped inputs are declared in workflow_dispatch and mapped into the runner environment. The audit records field names and line numbers only; it never reads or emits input values.",
                evidence,
            ))

    route_path = ROOT / "relay" / "api" / "demo.js"
    route_text = route_path.read_text(encoding="utf-8", errors="replace")
    if not execute_action_has_auth(route_text):
        findings.append(_finding(
            "SEC-02", "high",
            "Live-capable execute route has no request authentication check",
            "The execute action invokes the order engine without checking the relay token. If this route is deployed with demo trading enabled and credentials configured, any caller able to reach it can trigger the strategy. Deployment reachability was not tested.",
            [
                {"path": "relay/api/demo.js", "line": _line(route_path, "if (action === 'execute')"),
                 "role": "execute branch"},
                {"path": "relay/api/demo.js", "line": _line(route_path, "const result = await runExecute({ dryRun });"),
                 "role": "order engine invoked"},
                {"path": "relay/README.md", "line": 16,
                 "role": "repository documentation labels execute unauthenticated"},
            ],
        ))

    execute_path = ROOT / "relay" / "execute.js"
    execute_text = execute_path.read_text(encoding="utf-8", errors="replace")
    if not order_lookup_has_fail_closed_guard(execute_text):
        findings.append(_finding(
            "SEC-03", "high",
            "Order-list read status is recorded but not required before order submission",
            "The idempotency lookup records the GET status, then derives existing order IDs from its body. There is no status guard before the POST. If the lookup fails and yields no order list, a repeat run can miss an existing client_order_id and submit a duplicate.",
            [
                {"path": "relay/execute.js", "line": _line(execute_path, "const ord = await call('GET', '/portfolio/orders"),
                 "role": "order-list read"},
                {"path": "relay/execute.js", "line": _line(execute_path, "report.gates.orders_http = ord.status;"),
                 "role": "status recorded"},
                {"path": "relay/execute.js", "line": _line(execute_path, "const alreadyOrdered ="),
                 "role": "idempotency check"},
                {"path": "relay/execute.js", "line": _line(execute_path, "const placed = await call('POST', '/portfolio/events/orders'"),
                 "role": "order submission"},
            ],
        ))

    transport_path = ROOT / "relay" / "api" / "_lib.js"
    transport_text = transport_path.read_text(encoding="utf-8", errors="replace")
    if not demo_base_has_host_allowlist(transport_text):
        findings.append(_finding(
            "SEC-04", "high",
            "Relay transport does not enforce a demo-host allowlist before signing requests",
            "KALSHI_BASE_URL overrides the default demo base, and the transport builds a signed request from that base without validating its hostname. This is a configuration hazard, not evidence that the currently deployed environment is misconfigured.",
            [
                {"path": "relay/api/_lib.js", "line": _line(transport_path, "const DEMO_BASE ="),
                 "role": "environment-controlled base URL"},
                {"path": "relay/api/_lib.js", "line": _line(transport_path, "const url = DEMO_BASE + API + pathWithQuery;"),
                 "role": "base used to construct request URL"},
                {"path": "relay/api/_lib.js", "line": _line(transport_path, "const r = await f(url, {"),
                 "role": "signed request sent to constructed URL"},
                {"path": "relay/README.md", "line": 24,
                 "role": "documented demo-only configuration expectation"},
            ],
        ))

    if not statistical_gate_present(execute_text):
        findings.append(_finding(
            "STRAT-01", "medium",
            "Order boundary does not consult a statistical promotion/validation gate",
            "The execution path applies a live edge threshold and account/size checks, but this file contains no minimum-settlement, out-of-sample, or promotion-gate check before POST. A frozen specification is not evidence of a profitable strategy; this path can therefore execute a strategy without its requested robustness criteria being enforced.",
            [
                {"path": "relay/execute.js", "line": _line(execute_path, "const NET_THRESHOLD ="),
                 "role": "single-signal edge threshold"},
                {"path": "relay/execute.js", "line": _line(execute_path, "report.gates.trades_enabled = tradesEnabled();"),
                 "role": "runtime gates begin"},
                {"path": "relay/execute.js", "line": _line(execute_path, "if (!pick)"),
                 "role": "signal decision"},
                {"path": "relay/execute.js", "line": _line(execute_path, "const placed = await call('POST', '/portfolio/events/orders'"),
                 "role": "order boundary"},
                {"path": "strategies/demo_lab/xvenue_ml_v1.json", "line": 14,
                 "role": "frozen spec describes its pre-registration; no performance claim is made here"},
            ],
        ))

    return {
        "audit": "static repository review; no network or credential access",
        "checked_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "credential_values_read": False,
        "external_requests_made": False,
        "workflows_scanned": len(list(workflow_dir.glob("*.yml"))) + len(list(workflow_dir.glob("*.yaml"))),
        "findings": findings,
        "summary": {
            "finding_count": len(findings),
            "high": sum(item["severity"] == "high" for item in findings),
            "medium": sum(item["severity"] == "medium" for item in findings),
            "low": sum(item["severity"] == "low" for item in findings),
            "overall": "needs review" if findings else "no findings detected by this limited static check",
        },
        "limits": [
            "Static pattern checks do not prove runtime behavior or deployment configuration.",
            "No trading workflow was dispatched; no Kalshi, DraftKings, Vercel, Supabase, or other service was contacted.",
            "The audit does not establish profitability, API reachability, or the current state of external documentation.",
        ],
    }


def self_test() -> None:
    unsafe_workflow = """on:\n  workflow_dispatch:\n    inputs:\n      private_key:\n        required: true\njobs:\n  run:\n    env:\n      KALSHI_PRIVATE_KEY: ${{ inputs.private_key }}\n"""
    safe_workflow = """on:\n  workflow_dispatch:\n    inputs:\n      mode:\n        required: true\njobs:\n  run:\n    env:\n      KALSHI_PRIVATE_KEY: ${{ secrets.KALSHI_PRIVATE_KEY }}\n"""
    assert sensitive_dispatch_inputs(unsafe_workflow) == [("private_key", 4)]
    assert input_mapping_lines(unsafe_workflow, "private_key") == [9]
    assert sensitive_dispatch_inputs(safe_workflow) == []
    assert not execute_action_has_auth("if (action === 'execute') { runExecute(); } if (PRIVATE_ACTIONS.has(action)) { tokenOk(req); }")
    assert execute_action_has_auth("if (action === 'execute') { if (!tokenOk(req)) return; runExecute(); } if (PRIVATE_ACTIONS.has(action)) { tokenOk(req); }")
    unsafe_order = "const ord = await call('GET', '/portfolio/orders?limit=200');\nconst ids = ord.json.orders;\nconst placed = await call('POST', '/portfolio/events/orders');"
    safe_order = "const ord = await call('GET', '/portfolio/orders?limit=200');\nif (ord.status !== 200) return;\nconst placed = await call('POST', '/portfolio/events/orders');"
    assert not order_lookup_has_fail_closed_guard(unsafe_order)
    assert order_lookup_has_fail_closed_guard(safe_order)
    unsafe_transport = "async function call() { const url = DEMO_BASE + API; return fetch(url); }\nfunction cors() {}"
    safe_transport = "async function call() { const u = new URL(DEMO_BASE); if (u.hostname !== 'external-api.demo.kalshi.co') throw Error(); const url = DEMO_BASE + API; return fetch(url); }\nfunction cors() {}"
    assert not demo_base_has_host_allowlist(unsafe_transport)
    assert demo_base_has_host_allowlist(safe_transport)
    assert not statistical_gate_present("if (edge >= 0.05) place();")
    assert statistical_gate_present("if (min_settled_bets_passed) place();")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true", help="run local parser self-tests only")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("self-test: PASS (offline fixtures only)")
        return 0
    print(json.dumps(audit(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
