"""Daily scaffold: require a freshness/provenance manifest, scan validated local
inputs, write an empty/blocked result otherwise, and optionally snapshot public
Kalshi markets. This module does NOT fetch official sports or DraftKings sources.
"""
from __future__ import annotations
import json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from props_engine import scan_slate  # noqa: E402
from ledger import append_pick  # noqa: E402
from data_pipeline import check_gates  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
SITE_DATA = os.path.join(ROOT, "data", "site")


def main() -> int:
    os.makedirs(SITE_DATA, exist_ok=True)
    # 1) Require explicit fresh/provenance manifest from an upstream adapter.
    # No such official-source adapter exists yet, so this job fails closed.
    inputs = os.path.join(ROOT, "data", "inputs")
    manifest_path = os.path.join(inputs, "manifest.json")
    result = {"projection": [], "bets": [], "unverified": [],
              "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    gate = {"pass": False, "failures": ["official-source manifest missing; no sports source fetcher is implemented"]}
    if os.path.isfile(manifest_path):
        with open(manifest_path) as handle:
            manifest = json.load(handle)
        gate = check_gates(manifest.get("artifacts", []))
        if gate["pass"]:
            all_props = []
            for filename in sorted(os.listdir(inputs)):
                if filename.endswith(".json") and filename != "manifest.json":
                    with open(os.path.join(inputs, filename)) as handle:
                        rows = json.load(handle)
                    if isinstance(rows, list):
                        all_props.extend(rows)
            result = scan_slate(all_props)
    result["data_gates"] = gate
    with open(os.path.join(SITE_DATA, "picks.json"), "w") as f:
        json.dump(result, f, indent=2)

    # 2) Hash every bet-surface pick before tip.
    for pick in result["bets"]:
        append_pick(pick)

    # 3) Kalshi snapshot (public data only) for the static dashboard.
    try:
        from kalshi_client import KalshiClient, snapshot_for_dashboard
        client = KalshiClient()
        snapshot_for_dashboard(client, os.path.join(SITE_DATA, "kalshi_snapshot.json"))
    except Exception as e:  # noqa: BLE001 - keep the job alive; flag it
        with open(os.path.join(SITE_DATA, "kalshi_error.txt"), "w") as f:
            f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {e}\n")
        print(f"Kalshi snapshot skipped: {e}", file=sys.stderr)

    print(f"projection={len(result['projection'])} bets={len(result['bets'])} unverified={len(result['unverified'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
