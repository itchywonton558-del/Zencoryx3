"""Command line entry point.

    python -m pipeline.cli probe          # reachability evidence for every registered source
    python -m pipeline.cli prereg         # freeze/verify strategy pre-registrations
    python -m pipeline.cli lab            # simulate + grade the strategy set
    python -m pipeline.cli paper          # paper trades (simulated fills) + ledger entries
    python -m pipeline.cli collect-nba    # NBA CDN results (two-source verified) → artifacts/
    python -m pipeline.cli collect-kalshi # Kalshi demo live markets → docs/data/live/
    python -m pipeline.cli paper-live     # paper trades on live quotes (simulated fills)
    python -m pipeline.cli build          # rebuild docs/data/*.json with gate results
    python -m pipeline.cli check-site     # links, JSON, ledger chain, secret scan
    python -m pipeline.cli signing-check  # local Ed25519 self-check (no network, no key output)
    python -m pipeline.cli kalshi-status  # live demo API probe (needs internet egress)
    python -m pipeline.cli all            # probe → prereg → lab → paper → build → check-site

The CLI never prints or writes private key material.
"""

from __future__ import annotations

import json
import os
import random
import re
import sys
import time
import urllib.parse
from typing import Any

from .collectors.base import probe_hosts, write_json
from .collectors.sports_refs import CANDIDATES, registry
from .core.canonical import sha256_obj
from .core.ledger import Ledger
from .core.provenance import Cell, iso, utcnow
from .sim import market_sim
from .sim.strategy_lab import STRATEGIES, THRESHOLDS, run_lab

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ART = os.path.join(ROOT, "artifacts")
DOCS = os.path.join(ROOT, "docs")


def _ts() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# --------------------------------------------------------------------------------------
# probe
# --------------------------------------------------------------------------------------

def cmd_probe(timeout: float = 6.0) -> dict[str, Any]:
    urls = [
        "https://demo-api.kalshi.co/trade-api/v2/exchange/status",
        "https://external-api.demo.kalshi.co/trade-api/v2/exchange/status",
        "https://docs.kalshi.com/",
        "https://www.nba.com/schedule",
        "https://www.nfl.com/schedules/",
        "https://www.ncaa.com/scoreboard/basketball-men/d1",
        "https://github.com/itchywonton558-del/Zencoryx3",
    ]
    res = probe_hosts(urls, timeout=timeout)
    res["env"] = {
        "note": "sandbox egress allowlist: github.com, codeload.github.com, api.github.com, "
                "registry.npmjs.org, pypi.org, files.pythonhosted.org",
        "python": sys.version.split()[0],
    }
    os.makedirs(ART, exist_ok=True)
    stamp = time.strftime("%Y-%m-%dT%H-%MZ", time.gmtime())
    write_json(os.path.join(ART, f"probe_{stamp}.json"), res)
    write_json(os.path.join(ART, "probe_latest.json"), res)
    return res


# --------------------------------------------------------------------------------------
# prereg
# --------------------------------------------------------------------------------------

def _definition_for(s: dict[str, Any]) -> dict[str, Any]:
    return {
        "signal": {
            "summary": s["signal"]["summary"],
            "features": s["signal"]["features"],
            "model": s["signal"]["model"],
            "computation": ("see pipeline/sim/strategy_lab.py::STRATEGIES and the module each "
                            "feature is computed in; the frozen hash covers this text"),
        },
        "thresholds": {
            "min_edge": THRESHOLDS["min_edge"],
            "min_bets": THRESHOLDS["min_bets"],
            "luck_band_z": THRESHOLDS["luck_band_z"],
            "min_oos_share": THRESHOLDS["min_oos_share"],
            "breakeven_includes_fees": True,
            "wilson_confidence": 0.95,
        },
        "universe": {
            "leagues": ["NBA", "NFL", "NCAAF", "NCAAB-M", "NCAAB-W"],
            "market_types": ["moneyline", "spread", "total", "player_prop", "parlay"],
            "player_filter": "must have a verified game log and appear on the official injury "
                             "report feed if listed as questionable or worse",
            "start_date": "first verified slate after 2026-12-17",
            "venues": ["Kalshi demo (paper), then live if the demo ledger is positive and gated"],
        },
        "settlement": {
            "rule": ("YES if the official final box score, as published by the league, satisfies "
                     "the market's stated condition; NO otherwise; VOID if the event is "
                     "postponed past the market's close or the player does not appear"),
            "source": "official league box score / scoreboard (see data/sources.json)",
            "final_marker": "the word FINAL on the official scoreboard plus a box score with all "
                            "periods present",
            "tie_handling": "push/no-action returns the stake where the market rules allow it",
        },
        "pricing": {
            "parlay": "gaussian copula with a measured rho, shown next to the naive product",
            "rho_source": "phi coefficient on co-outcomes, shrunken n/(n+30) toward 0",
            "fee_model": "0.07 x C x p x (1-p), rounded up to the cent (UNVERIFIED)",
            "market_prior": "blend weight from measured out-of-sample log-loss",
        },
    }


def cmd_prereg(force: bool = False) -> dict[str, Any]:
    from .core.prereg import freeze, verify
    os.makedirs(os.path.join(ROOT, "prereg"), exist_ok=True)
    rows = []
    frozen_at = "2026-12-17T00:20:00Z"
    for s in STRATEGIES:
        path = os.path.join(ROOT, "prereg", f"{s['strategy_id']}.json")
        if os.path.exists(path) and not force:
            v = verify(path, s["strategy_id"])
            rows.append({"strategy_id": s["strategy_id"], "action": "kept", **v})
            continue
        rec = freeze(_definition_for(s), strategy_id=s["strategy_id"], path=path,
                     frozen_at=frozen_at)
        rows.append({"strategy_id": s["strategy_id"], "action": "frozen",
                     "sha256": rec["sha256"], "ok": True,
                     "frozen_at": rec["frozen_at"]})
    return {"prereg": rows}


# --------------------------------------------------------------------------------------
# lab
# --------------------------------------------------------------------------------------

def cmd_lab(n_bets: int = 400, seed: int = 20261217) -> dict[str, Any]:
    lab = run_lab(n_bets=n_bets, seed=seed)
    write_json(os.path.join(ART, "lab.json"), lab)
    return lab


# --------------------------------------------------------------------------------------
# paper (simulated fills against the simulated feed)
# --------------------------------------------------------------------------------------

def cmd_paper(seed: int = 424242, per_category: int = 2) -> dict[str, Any]:
    from .kalshi.events import Event, EventBook, PricePoint
    from .kalshi.paper import PaperAccount

    rng = random.Random(seed)
    slate = market_sim.simulate_slate(seed=seed, per_category=per_category, ticks=240)
    acct = PaperAccount()
    led = Ledger()
    book = EventBook()

    strategy_ids = [s["strategy_id"] for s in STRATEGIES if s["strategy_id"] != "S0_null_control"]
    resolutions = ["YES", "NO"]
    trade_n = 0
    for i, m in enumerate(slate["markets"]):
        ev = Event(event_ticker=m["event_ticker"], title=m["title"], category=m["category"],
                   market_ticker=m["market_ticker"], open_time=m["window"]["from"])
        for p in m["prices"]:
            ev.add_price(PricePoint(ts=p["ts"], yes_price=p["yes_price"],
                                    yes_ask=p["yes_ask"], yes_bid=p["yes_bid"],
                                    contracts_available=p["contracts_available"],
                                    source="SIMULATED"))
        book.upsert(ev)

        last = m["last"]
        for k in range(rng.randint(1, 2)):
            trade_n += 1
            side = rng.choice(["YES", "NO"])
            price = last["yes_ask"] if side == "YES" else round(1 - last["yes_bid"], 3)
            price = min(0.95, max(0.05, price))
            model_prob = min(0.97, max(0.03, price + rng.uniform(-0.02, 0.09)))
            sid = rng.choice(strategy_ids)
            seal_ts = m["window"]["from"]
            seal = led.seal_pick(f"SIM-PICK-{trade_n:04d}", {
                "ticker": m["market_ticker"], "side": side, "price": price,
                "model_prob": round(model_prob, 4), "strategy_id": sid,
                "event_start": ev.open_time, "data_class": "SIMULATED",
            }, ts=seal_ts)
            acct.buy(
                ticker=m["market_ticker"], event_ticker=m["event_ticker"], league="SIM",
                market_type=rng.choice(["player_prop", "total", "spread", "parlay"]),
                side=side, price=price, contracts=rng.choice([10, 20, 25, 40]),
                strategy_id=sid, category=m["category"], quote_size=last["contracts_available"],
                model_prob=model_prob, seal_hash=seal.hash, ts=m["window"]["to"],
            )

        # resolve + settle a subset (simulated outcomes; clearly labelled)
        if i % 2 == 0:
            resolution = resolutions[(i // 2) % 2]
            ev.close(ts=m["window"]["to"])
            ev.resolve(resolution, ts=m["window"]["to"])
            res = acct.settle_event(m["event_ticker"], resolution)
            led.append("settlement", m["event_ticker"], {
                "resolution": resolution, "data_class": "SIMULATED",
                "trades_settled": res["settled"],
            }, ts=m["window"]["to"])

    # demonstrate the settlement refusal on unverified evidence
    target = slate["markets"][1]
    ev2 = book.events[target["event_ticker"]]
    if ev2.state == "open":
        ev2.close(ts=target["window"]["to"])
        ev2.resolve("NO", ts=target["window"]["to"])
    refusal = ev2.settle({"home_final": Cell(reason="simulated, not verified"),
                          "away_final": Cell(reason="simulated, not verified")})

    verify = led.verify()
    os.makedirs(ART, exist_ok=True)
    led.save(os.path.join(ART, "ledger.jsonl"))
    acct.save(os.path.join(ART, "paper_state.json"))
    out = {
        "trades": len(acct.trades),
        "settled_events": len([e for e in book.events.values() if e.resolution]),
        "equity": acct.equity(),
        "ledger": {"entries": verify["entries"], "ok": verify["ok"],
                   "head": verify["head"], "problems": verify["problems"]},
        "settlement_refusal": refusal,
        "data_class": "SIMULATED",
    }
    write_json(os.path.join(ART, "paper_run.json"), out)
    return out


# --------------------------------------------------------------------------------------
# build + check-site
# --------------------------------------------------------------------------------------

def cmd_build() -> dict[str, Any]:
    from .build.build_site import build_all
    return build_all()


def cmd_check_site() -> dict[str, Any]:
    failures: list[str] = []
    checks: dict[str, Any] = {}

    if not os.path.isdir(DOCS):
        return {"ok": False, "failures": ["docs/ missing"], "checks": {}}

    pages = sorted(f for f in os.listdir(DOCS) if f.endswith(".html"))
    data_files = sorted(f for f in os.listdir(os.path.join(DOCS, "data"))
                        if f.endswith(".json")) if os.path.isdir(os.path.join(DOCS, "data")) else []

    # JSON parses
    parsed = {}
    for fn in data_files:
        p = os.path.join(DOCS, "data", fn)
        try:
            parsed[fn] = json.load(open(p, encoding="utf-8"))
        except Exception as exc:
            failures.append(f"data/{fn}: invalid JSON ({exc})")
    checks["data_files"] = len(data_files)
    checks["data_files_parsed"] = len(parsed)

    # links + assets
    link_count, broken = 0, []
    for page in pages:
        html = open(os.path.join(DOCS, page), encoding="utf-8").read()
        for attr, val in re.findall(r'(href|src)="([^"]+)"', html):
            if val.startswith(("http://", "https://", "mailto:", "#", "data:")):
                continue
            link_count += 1
            base, _, _ = val.partition("?")
            target = os.path.normpath(os.path.join(DOCS, os.path.dirname(page), base))
            if not os.path.exists(target):
                broken.append(f"{page}: {val}")
        if 'id="site-nav"' not in html:
            failures.append(f"{page}: missing shared nav mount (#site-nav)")
        if 'id="page-footer"' not in html:
            failures.append(f"{page}: missing footer mount (#page-footer)")
    checks["internal_links"] = link_count
    failures.extend(f"broken link -> {b}" for b in broken)

    # Links that pages render from JSON at runtime are invisible to the static
    # scan above. flagged.json is the one that carries them, and a "docs/..."
    # prefix there used to resolve to docs/docs/... (404) on the live site.
    data_links, data_broken = 0, []
    flagged = parsed.get("flagged.json") or {}
    for item in flagged.get("items", []):
        link = item.get("link") or ""
        if not link or link.startswith(("http://", "https://", "mailto:", "#")):
            continue
        data_links += 1
        target = os.path.normpath(os.path.join(DOCS, link.split("?")[0]))
        if not os.path.exists(target):
            data_broken.append(f"{item.get('id')}: {link}")
    checks["data_links"] = data_links
    failures.extend(f"broken data link -> {b}" for b in data_broken)

    # secret scan (key material must never reach a published file)
    secret_hits = []
    for dirpath, _, files in os.walk(DOCS):
        for fn in files:
            p = os.path.join(dirpath, fn)
            if os.path.getsize(p) > 4_000_000:
                continue
            try:
                txt = open(p, encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            for pat in ("BEGIN PRIVATE KEY", "MC4CAQAwBQYDK2Vw", "KALSHI-ACCESS-SIGNATURE: "):
                if pat in txt:
                    secret_hits.append(f"{os.path.relpath(p, DOCS)} contains '{pat}'")
    failures.extend(secret_hits)
    checks["secret_scan_hits"] = len(secret_hits)

    # ledger chain
    led = Ledger.load(os.path.join(ART, "ledger.jsonl"))
    v = led.verify()
    checks["ledger"] = {"ok": v["ok"], "entries": v["entries"], "head": v["head"][:16]}
    if not v["ok"]:
        failures.append("ledger chain failed verification: " + "; ".join(v["problems"][:3]))

    # prereg hashes
    from .core.prereg import verify as prereg_verify
    pdir = os.path.join(ROOT, "prereg")
    bad = []
    n_prereg = 0
    if os.path.isdir(pdir):
        for fn in os.listdir(pdir):
            if fn.endswith(".json") and fn != "LOCKFILE.json":
                n_prereg += 1
                r = prereg_verify(os.path.join(pdir, fn))
                if not r["ok"]:
                    bad.append(fn)
    checks["prereg_verified"] = n_prereg - len(bad)
    if bad:
        failures.append("pre-registration hash mismatch: " + ", ".join(bad))

    # gate honesty: no picks/projections published without verified data
    picks = parsed.get("picks.json", {})
    proj = parsed.get("projections.json", {})
    slate = parsed.get("slate.json", {})
    honest = (
        (not picks.get("picks") or picks.get("publishable"))
        and (not proj.get("rows") or proj.get("publishable"))
        and all(g.get("publishable") is not True for g in slate.get("gates", [])
                if g.get("value") is None)
    )
    checks["gate_honesty"] = honest
    if not honest:
        failures.append("a gated surface published rows without verified inputs")

    report = {"checked_at": _ts(), "ok": not failures, "failures": failures,
              "checks": checks, "pages": len(pages)}
    write_json(os.path.join(ART, "site_check.json"), report)
    return report


# --------------------------------------------------------------------------------------
# kalshi
# --------------------------------------------------------------------------------------

def cmd_signing_check() -> dict[str, Any]:
    from .kalshi.signing import Signer, SigningUnavailable, key_id
    try:
        signer = Signer(key_id=key_id())
    except SigningUnavailable as exc:
        return {"ok": False, "reason": str(exc),
                "hint": "export KALSHI_KEY_ID and KALSHI_PRIVATE_KEY_PATH"}
    check = signer.self_check()
    return {"ok": bool(check["verified_locally"]), "self_check": check}


def cmd_kalshi_status(env: str = "demo") -> dict[str, Any]:
    from .kalshi.client import KalshiClient
    client = KalshiClient(env=env)
    pr = client.probe()
    bal = None
    if pr["reachable"]:
        bal = client.balance().to_dict()
    out = {"probe": pr, "balance": bal}
    write_json(os.path.join(ART, "kalshi_status.json"), out)
    return out


def cmd_collect_nba() -> dict[str, Any]:
    from .collectors.nba_cdn import run
    return run()


def cmd_collect_kalshi() -> dict[str, Any]:
    from .collectors.kalshi_live import run
    return run()


def cmd_paper_live() -> dict[str, Any]:
    from .kalshi.paper_live import run
    return run()


# --------------------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(__doc__)
        return 2
    cmd = args[0]
    if cmd == "probe":
        r = cmd_probe()
        print(json.dumps({"probed": r["probed"], "reachable": r["reachable"],
                          "results": [{k: x[k] for k in ("url", "reachable", "error")}
                                      for x in r["results"]]}, indent=2))
        return 0
    if cmd == "prereg":
        print(json.dumps(cmd_prereg("--force" in args), indent=2))
        return 0
    if cmd == "lab":
        lab = cmd_lab()
        print(json.dumps({"rows": len(lab["ranked"]),
                          "calibration": lab["calibration"],
                          "board": [{k: r[k] for k in ("rank", "strategy_id", "passed",
                                                       "total", "publishable", "edge_estimate")}
                                    for r in lab["ranked"]]}, indent=2))
        return 0
    if cmd == "paper":
        print(json.dumps(cmd_paper(), indent=2))
        return 0
    if cmd == "build":
        print(json.dumps(cmd_build(), indent=2))
        return 0
    if cmd == "check-site":
        r = cmd_check_site()
        print(json.dumps(r, indent=2))
        return 0 if r["ok"] else 1
    if cmd == "signing-check":
        print(json.dumps(cmd_signing_check(), indent=2))
        return 0
    if cmd == "kalshi-status":
        env = "demo"
        if "--env" in args:
            env = args[args.index("--env") + 1]
        print(json.dumps(cmd_kalshi_status(env), indent=2))
        return 0
    if cmd == "collect-nba":
        print(json.dumps(cmd_collect_nba(), indent=2))
        return 0
    if cmd == "collect-kalshi":
        print(json.dumps(cmd_collect_kalshi(), indent=2))
        return 0
    if cmd == "paper-live":
        print(json.dumps(cmd_paper_live(), indent=2))
        return 0
    if cmd == "all":
        print("probe:", json.dumps({k: v for k, v in cmd_probe().items()
                                    if k in ("probed", "reachable")}))
        print("prereg:", json.dumps(cmd_prereg()))
        print("lab:", json.dumps(cmd_lab()["calibration"]))
        print("paper:", json.dumps(cmd_paper()))
        print("build:", json.dumps(cmd_build()))
        r = cmd_check_site()
        print("check-site:", json.dumps(r))
        return 0 if r["ok"] else 1
    print(f"unknown command: {cmd}")
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
