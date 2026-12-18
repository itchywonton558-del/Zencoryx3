#!/usr/bin/env python3
"""Fail-closed demo-relay execution and evidence helpers.

No credential material is read by the evidence functions. ``run_cycle`` receives
the relay token from its caller, uses it only in an HTTP header, and never logs or
writes it. The production CLI reads RELAY_TOKEN from the environment.

The preflight proves the *deployed* relay contract before a live call: POST,
token authentication, the frozen strategy hash, demo account/read gates, and a
dry run without an order response. A dry-run ``ordered`` value is only a
candidate; it is never accepted as evidence of an exchange order.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

RELAY_BASE_URL = "https://feaxzaenefobyfiuyyur.supabase.co/functions/v1/zencoryx3-demo?action=execute"
EXPECTED_STRATEGY_ID = "XVENUE_ML_v1"
EXPECTED_PREREG_SHA256 = "5c65dcd5bd8892eb7b25776188a81bf3bb98308af3e0862aed9a257d6ea345e1"
REQUIRED_UNIVERSES = ("KXNBAGAME", "KXNFLGAME", "KXNCAAFGAME")
Transport = Callable[[str, dict, str, int], tuple[int, Any]]


def evaluate_preflight(http_status: int, payload: Any) -> dict:
    """Return whether a dry response proves it is safe to attempt live mode."""
    reasons: list[str] = []
    if http_status != 200:
        reasons.append(f"preflight_http_{http_status}")
    if not isinstance(payload, dict):
        reasons.append("preflight_json_object_missing")
        return {"allowed": False, "reasons": reasons}

    if payload.get("dry_run") is not True:
        reasons.append("preflight_not_dry_run")
    if payload.get("auth_mode") != "token":
        reasons.append("deployed_token_auth_not_proven")
    if payload.get("ok") is not True:
        reasons.append("preflight_not_ok")
    if payload.get("mode") not in ("dry-run", "kalshi-demo-signed"):
        reasons.append("unexpected_relay_mode")
    if "order_response" in payload:
        reasons.append("dry_run_contains_order_response")

    strategy = payload.get("strategy")
    if not isinstance(strategy, dict) or strategy.get("id") != EXPECTED_STRATEGY_ID:
        reasons.append("strategy_id_mismatch")
    prereg = strategy.get("preregistration") if isinstance(strategy, dict) else None
    if not isinstance(prereg, str) or EXPECTED_PREREG_SHA256 not in prereg:
        reasons.append("preregistration_hash_mismatch")

    gates = payload.get("gates")
    if not isinstance(gates, dict):
        reasons.append("gates_missing")
        gates = {}
    for key in ("trades_enabled", "credentials_configured", "balance_ok", "positions_cap_ok"):
        if gates.get(key) is not True:
            reasons.append(f"gate_not_passed:{key}")
    for key in ("balance_http", "positions_http", "orders_http"):
        if gates.get(key) != 200:
            reasons.append(f"read_not_verified:{key}")
    for series in REQUIRED_UNIVERSES:
        if gates.get(f"universe_{series}") != 200:
            reasons.append(f"universe_not_verified:{series}")

    ordered = payload.get("ordered")
    if ordered is not None and not isinstance(ordered, dict):
        reasons.append("invalid_dry_run_candidate")
    return {"allowed": not reasons, "reasons": reasons}


def accepted_order(document: Any) -> dict | None:
    """Extract an accepted live order, never a dry candidate or rejected order.

    Acceptance requires a live document, explicit ``dry_run:false``, HTTP 201,
    and an echoed order with a non-empty order id and matching client order id.
    This is acceptance evidence only; it is deliberately not fill evidence.
    """
    if not isinstance(document, dict) or document.get("mode") != "live":
        return None
    relay = document.get("relay_result")
    if not isinstance(relay, dict) or relay.get("dry_run") is not False:
        return None
    order = relay.get("ordered")
    response = relay.get("order_response")
    if not isinstance(order, dict) or not isinstance(response, dict):
        return None
    if response.get("status") != 201:
        return None
    body = response.get("body")
    echoed = body.get("order") if isinstance(body, dict) else None
    if not isinstance(echoed, dict):
        return None

    order_id = echoed.get("order_id")
    client_order_id = order.get("client_order_id")
    ticker = order.get("ticker")
    if not isinstance(order_id, str) or not order_id:
        return None
    if not isinstance(client_order_id, str) or not client_order_id:
        return None
    if echoed.get("client_order_id") != client_order_id:
        return None
    if not isinstance(ticker, str) or not ticker:
        return None
    if echoed.get("ticker") != ticker:
        return None
    request = order.get("request")
    if not isinstance(request, dict):
        return None
    if request.get("ticker") != ticker or request.get("client_order_id") != client_order_id:
        return None

    return {
        "ticker": ticker,
        "order_id": order_id,
        "client_order_id": client_order_id,
        "kind": order.get("kind"),
        "price": order.get("price"),
        "size": order.get("size"),
        "requested_contract_price": order.get("price"),
        "requested_count": request.get("count"),
        "requested_yes_limit": request.get("price"),
        "price_basis": "requested_not_verified_fill",
        "size_basis": "requested_not_verified_fill",
        "order_accepted": True,
        "acceptance_basis": "live HTTP 201 with matching echoed order id; not a fill",
        "order_response_http": 201,
        "fill_verified": False,
        "official_final_verified": False,
    }


def derive_gross_pnl(entry: Any, official_result: Any) -> dict:
    """Derive gross PnL only from provenanced fills and verified official finals.

    The workflow does not currently supply either proof, so production PnL stays
    blank. The strict inputs prevent requested size/price or an exchange result
    alone from being presented as realized performance.
    """
    if not isinstance(entry, dict):
        return {"pnl_usd_gross": None, "reason": "order_entry_missing"}
    if entry.get("fill_verified") is not True:
        return {"pnl_usd_gross": None, "reason": "fill_unverified"}
    if entry.get("official_final_verified") is not True:
        return {"pnl_usd_gross": None, "reason": "official_final_unverified"}
    if official_result not in ("yes", "no"):
        return {"pnl_usd_gross": None, "reason": "official_result_missing"}
    for key in ("fill_source", "official_final_source"):
        value = entry.get(key)
        if not isinstance(value, str) or not value.startswith("https://"):
            return {"pnl_usd_gross": None, "reason": f"{key}_unverified"}
    for key in ("fill_payload_sha256", "official_final_sha256"):
        value = entry.get(key)
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            return {"pnl_usd_gross": None, "reason": f"{key}_unverified"}
    try:
        count = float(entry["filled_count"])
        price = float(entry["verified_average_fill_price"])
    except (KeyError, TypeError, ValueError):
        return {"pnl_usd_gross": None, "reason": "verified_fill_fields_missing"}
    if count <= 0 or not 0 <= price <= 1:
        return {"pnl_usd_gross": None, "reason": "verified_fill_fields_invalid"}
    kind = str(entry.get("kind", "")).upper()
    if kind not in ("YES", "NO"):
        return {"pnl_usd_gross": None, "reason": "contract_side_missing"}
    win = (kind == "YES" and official_result == "yes") or (kind == "NO" and official_result == "no")
    pnl = count * ((1 - price) if win else -price)
    return {
        "pnl_usd_gross": round(pnl, 4),
        "basis": "verified fill + verified official final; gross of fees",
    }


def _redact_token(value: Any, token: str) -> Any:
    """Remove a relay token from nested response data before evidence is written."""
    if not token:
        return value
    if isinstance(value, str):
        return value.replace(token, "[REDACTED]")
    if isinstance(value, list):
        return [_redact_token(item, token) for item in value]
    if isinstance(value, dict):
        return {
            _redact_token(key, token) if isinstance(key, str) else key: _redact_token(item, token)
            for key, item in value.items()
        }
    return value


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: N802
        return None


def _post_json(url: str, body: dict, token: str, timeout: int) -> tuple[int, Any]:
    """POST without redirects; token is used only in this request header."""
    request = urllib.request.Request(
        url,
        data=json.dumps(body, separators=(",", ":")).encode("utf-8"),
        method="POST",
        headers={"content-type": "application/json", "accept": "application/json", "x-relay-token": token},
    )
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=timeout) as response:
            status = response.status
            text = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        status = exc.code
        text = exc.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return 0, {"ok": False, "error": "transport_error", "error_type": type(exc).__name__}
    # A server or proxy must never be able to echo the header into evidence,
    # including a non-JSON error body retained for diagnosis.
    text = _redact_token(text, token)
    try:
        return status, json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return status, {"ok": False, "error": "invalid_json", "raw": text[:2000]}


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=1) + "\n", encoding="utf-8")


def run_cycle(
    mode: str,
    max_fetches: int = 1,
    token: str = "",
    transport: Transport | None = None,
    output_dir: str | os.PathLike[str] = ".",
) -> dict:
    """Run a dry cycle or a preflight-gated live cycle and write evidence files."""
    if mode not in ("dry", "live"):
        raise ValueError("mode must be dry or live")
    if isinstance(max_fetches, bool) or not isinstance(max_fetches, int) or not 1 <= max_fetches <= 4:
        raise ValueError("max_fetches must be an integer from 1 to 4")
    send = transport or _post_json
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    calls: list[dict] = []

    def call(dry_run: bool) -> tuple[int, Any]:
        # The old deployed contract read dry_run from the query string while the
        # hardened contract reads JSON. Send both on preflight so either contract
        # remains dry; live is reachable only after the new auth proof passes.
        url = f"{RELAY_BASE_URL}&max={max_fetches}" + ("&dry_run=1" if dry_run else "")
        status, payload = send(url, {"dry_run": dry_run, "max": max_fetches}, token, 240)
        # Also cover injected/alternate transports: redaction belongs at the
        # evidence boundary, not only inside the default urllib implementation.
        payload = _redact_token(payload, token)
        calls.append({"dry_run": dry_run, "http_status": status})
        return status, payload

    preflight_status = 0
    preflight: Any = None
    if token:
        preflight_status, preflight = call(True)
        _write_json(out / "relay_preflight.json", preflight)
        (out / "relay_preflight_http.txt").write_text(str(preflight_status) + "\n", encoding="utf-8")
        gate = evaluate_preflight(preflight_status, preflight)
    else:
        gate = {"allowed": False, "reasons": ["relay_token_not_configured"]}
    _write_json(out / "relay_gate.json", gate)

    live_attempted = False
    if token and mode == "dry":
        result = preflight
        result_status: int | str = preflight_status
        role = "dry_run_response"
    elif token and mode == "live" and gate["allowed"]:
        live_attempted = True
        result_status, result = call(False)
        role = "live_response"
    else:
        reason = "relay_token_not_configured" if not token else "live_preflight_failed"
        result = {
            "ok": False,
            "mode": "local-refusal",
            "dry_run": True,
            "ordered": None,
            "refusals": [reason],
        }
        result_status = "not_attempted"
        role = "local_refusal"

    _write_json(out / "relay_result.json", result)
    (out / "relay_http.txt").write_text(str(result_status) + "\n", encoding="utf-8")
    (out / "relay_result_role.txt").write_text(role + "\n", encoding="utf-8")
    summary = {
        "mode": mode,
        "result_role": role,
        "preflight_allowed": gate["allowed"],
        "preflight_reasons": gate["reasons"],
        "live_attempted": live_attempted,
        "calls": calls,
    }
    _write_json(out / "relay_cycle_summary.json", summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    cycle = sub.add_parser("cycle", help="run a dry or preflight-gated live relay cycle")
    cycle.add_argument("--mode", choices=("dry", "live"), required=True)
    cycle.add_argument("--max", type=int, default=1, dest="max_fetches")
    cycle.add_argument("--output-dir", default=".")
    preflight = sub.add_parser("preflight", help="evaluate a stored dry-run response")
    preflight.add_argument("--status", type=int, required=True)
    preflight.add_argument("--input", required=True)
    preflight.add_argument("--output", required=True)
    args = parser.parse_args(argv)

    if args.command == "cycle":
        summary = run_cycle(
            mode=args.mode,
            max_fetches=args.max_fetches,
            token=os.environ.get("RELAY_TOKEN", ""),
            output_dir=args.output_dir,
        )
        print(json.dumps(summary))
        return 0
    payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
    gate = evaluate_preflight(args.status, payload)
    _write_json(Path(args.output), gate)
    print(json.dumps(gate))
    return 0 if gate["allowed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
