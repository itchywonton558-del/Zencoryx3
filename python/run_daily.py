"""Daily job: refresh data -> provenance gates -> scan props -> hash picks ->
snapshot Kalshi -> write site data files. Run with network access + env creds.

Usage: KALSHI_KEY_ID=... KALSHI_PRIVATE_KEY=... python python/run_daily.py
Without creds it still runs the props scan on any local input files.
"""
from __future__ import annotations
import json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from props_engine import scan_slate  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
SITE_DATA = os.path.join(ROOT, "data", "site")


def main() -> int:
    os.makedirs(SITE_DATA, exist_ok=True)
    # 1) Props scan: inputs come from data/inputs/<league>.json (fetched by the
    #    pipeline from official sources with provenance). Empty = no picks.
    all_props = []
    inputs = os.path.join(ROOT, "data", "inputs")
    if os.path.isdir(inputs):
        for f in sorted(os.listdir(inputs)):
            if f.endswith(".json"):
                all_props.extend(json.load(open(os.path.join(inputs, f))))
    result = scan_slate(all_props)
    # The scanner does not verify official provenance, freshness, model
    # independence, or execution prices. Never publish its candidates as bets.
    # Move them to the review queue until those gates are actually implemented.
    result["unverified"].extend({**pick, "flag": "bet publication gates not implemented"}
                                for pick in result["bets"])
    result["bets"] = []
    with open(os.path.join(SITE_DATA, "picks.json"), "w") as f:
        json.dump(result, f, indent=2)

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
