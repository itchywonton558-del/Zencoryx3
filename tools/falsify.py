#!/usr/bin/env python3
"""Falsification harness — does the strategy/gate stack have power, or does it
only look good on a generator that builds the edge in by construction?

Run it:  python3 tools/falsify.py [--days 40] [--seeds 8] [--delta 0.06] [--quick]

Why this exists
---------------
`reports/performance.md` reports +$2,965.28 over 200 settled SIMULATED trades and
`data/backtest_report.json` reports 6 of 7 strategies passing every validation
gate. Those numbers come from `src/data/fixtures.py`, whose own header says the
model inputs "see the full latent probability" while the market is blind to the
minutes/rotation component. A positive result there is *guaranteed by the
generator*: it is a plumbing test, not evidence of skill.

This tool separates the three things that number could mean by re-running the
unmodified strategy + gate stack (`src/strategy/backtest.py`, `src/strategy/validation.py`)
against three controls built from the same rows:

  generator_edge   rows exactly as the generator emits them. Positive ROI is
                   expected BY CONSTRUCTION. It reproduces the headline and
                   measures the generator, not the strategy.

  null_calibrated  the same rows with outcomes redrawn as Bernoulli(market_p).
                   The price is then perfectly calibrated and the model has no
                   private information, so every strategy's expected ROI is
                   exactly 0 and every gate acceptance is a FALSE POSITIVE.
                   This null is the right one for price-selection strategies:
                   permuting outcomes instead would break calibration and make
                   cheap contracts free money, which is not a null at all.

  planted_model    outcomes redrawn so the true probability sits `delta` away
                   from the price IN THE DIRECTION THE MODEL POINTS. A rule
                   that bets with the model therefore has a real, measurable
                   edge. A useful gate stack must DETECT it; failing to do so
                   is a power problem, not a virtue.

  planted_side     outcomes redrawn as Bernoulli(market_p + delta): a real,
                   known mispricing on the YES side only. Rules that end up
                   on the NO side of the book are paid the wrong way, so this
                   control measures asymmetric detection, not raw power.

Every row, every trade and every number here is SIMULATED and can never be
published as a track record (gate G0).

It also emits the required-sample-size table behind `docs/falsification.html`:
how many settled bets it takes to tell an edge of a given size from luck, with
the analytic figure cross-checked by Monte Carlo.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import random
import sys
import time
from statistics import NormalDist
from typing import Any, Callable

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.data.fixtures import generate                      # noqa: E402
from src.strategy.backtest import run_all                    # noqa: E402

OUT_PATH = os.path.join(ROOT, "data", "falsification.json")

DATA_CLASS = "SIMULATED"
ALPHA = 0.05          # one-sided
POWER = 0.80
ND = NormalDist()


# ----------------------------------------------------------------------------------
# controls
# ----------------------------------------------------------------------------------
def _clone(rows: list[dict]) -> list[dict]:
    return copy.deepcopy(rows)


def control_generator_edge(rows: list[dict], seed: int, delta: float) -> list[dict]:
    """Rows untouched. The generator already planted the edge; nothing is
    re-drawn. `seed` is accepted for a uniform interface and is unused."""
    return _clone(rows)


def control_null_calibrated(rows: list[dict], seed: int, delta: float) -> list[dict]:
    """Outcome ~ Bernoulli(market_p).

    After this transform the price is the true probability for every row:
    E[outcome] = market_p exactly, so E[ROI] = 0 for ANY betting rule that only
    uses the price and the model, whatever the rule is. Anything the gates
    accept here is a false positive.
    """
    out = _clone(rows)
    rng = random.Random(10_000 + seed)
    for r in out:
        q = min(0.99, max(0.01, float(r["market_p"])))
        r["outcome"] = 1 if rng.random() < q else 0
    return out


def control_planted_model(rows: list[dict], seed: int, delta: float) -> list[dict]:
    """Outcome drawn `delta` away from the price in the model's own direction.

    If the model says the over is worth more than the price, the true P(over)
    is price + delta; if it says the under is worth more, the true P(over) is
    price - delta. A rule that bets with the model then has a known edge of
    `delta` per contract, whichever side it takes. This is the fair power
    control: it does not reward one side of the book over the other.
    """
    out = _clone(rows)
    rng = random.Random(20_000 + seed)
    for r in out:
        q = float(r["market_p"])
        model = float(r.get("raw_p", q))
        direction = 1.0 if model >= q else -1.0
        p = min(0.99, max(0.01, q + direction * delta))
        r["outcome"] = 1 if rng.random() < p else 0
    return out


def control_planted_side(rows: list[dict], seed: int, delta: float) -> list[dict]:
    """Outcome ~ Bernoulli(market_p + delta): a known mispricing on YES only.

    Every YES contract is worth `delta` more than its price, so YES-side rules
    profit and NO-side rules are paid the wrong way. Asymmetric by design; use
    `planted_model` for a side-neutral power measurement.
    """
    out = _clone(rows)
    rng = random.Random(30_000 + seed)
    for r in out:
        p = min(0.99, max(0.01, float(r["market_p"]) + delta))
        r["outcome"] = 1 if rng.random() < p else 0
    return out


CONTROLS: list[tuple[str, str, Callable[[list[dict], int, float], list[dict]]]] = [
    ("generator_edge", "rows as generated (edge built in by construction)", control_generator_edge),
    ("null_calibrated", "outcome ~ Bernoulli(price): calibrated price, model has no private info",
     control_null_calibrated),
    ("planted_model", "outcome ~ Bernoulli(price +/- delta) in the model's own direction",
     control_planted_model),
    ("planted_side", "outcome ~ Bernoulli(price + delta): known one-sided mispricing on YES",
     control_planted_side),
]


# ----------------------------------------------------------------------------------
# run + grade
# ----------------------------------------------------------------------------------
def _strategy_outcome(result: dict[str, Any]) -> dict[str, Any]:
    metrics = result.get("metrics") or {}
    report = result.get("validation") or {}
    gates = report.get("gates") or []
    failed = [g["gate"] for g in gates if not g.get("passed")]
    return {
        "n_bets": result.get("n_bets"),
        "roi": metrics.get("roi"),
        "hit_rate": metrics.get("hit_rate"),
        "gates_run": len(gates),
        "gates_failed": failed,
        "passed_all": bool(report.get("passed")),
    }


def run_control(rows: list[dict], seed: int, delta: float,
                transform: Callable[[list[dict], int, float], list[dict]]) -> dict[str, Any]:
    suite = run_all(transform(rows, seed, delta))
    return {sid: _strategy_outcome(res) for sid, res in suite.items()}


def _summarise(per_seed: list[dict[str, Any]]) -> dict[str, Any]:
    strategies: dict[str, Any] = {}
    sids = sorted({sid for row in per_seed for sid in row["results"]})
    for sid in sids:
        rois, passes, n_bets = [], 0, []
        gate_failures: dict[str, int] = {}
        for row in per_seed:
            res = row["results"].get(sid)
            if not res:
                continue
            if res.get("roi") is not None:
                rois.append(float(res["roi"]))
            if res.get("n_bets") is not None:
                n_bets.append(int(res["n_bets"]))
            if res.get("passed_all"):
                passes += 1
            for g in res.get("gates_failed") or []:
                gate_failures[g] = gate_failures.get(g, 0) + 1
        strategies[sid] = {
            "seeds": len(per_seed),
            "seeds_passed_all_gates": passes,
            "pass_rate": round(passes / len(per_seed), 4) if per_seed else None,
            "roi_mean": round(sum(rois) / len(rois), 4) if rois else None,
            "roi_min": round(min(rois), 4) if rois else None,
            "roi_max": round(max(rois), 4) if rois else None,
            "n_bets_median": sorted(n_bets)[len(n_bets) // 2] if n_bets else None,
            "gate_failures": dict(sorted(gate_failures.items())),
        }
    accepted = [sum(1 for res in row["results"].values() if res.get("passed_all"))
                for row in per_seed]
    n_strategies = max(1, len(sids))
    rate = (round(sum(accepted) / (len(per_seed) * n_strategies), 4)
            if per_seed else None)
    return {
        "strategies": strategies,
        "accepted_per_seed": accepted,
        "accepted_mean": round(sum(accepted) / len(accepted), 2) if accepted else None,
        "acceptance_rate": rate,
        # a false positive is only defined against the null; elsewhere the key is null
        "false_positive_rate": None,
    }


# ----------------------------------------------------------------------------------
# power: how many settled bets before an edge is distinguishable from luck?
# ----------------------------------------------------------------------------------
def required_n(delta: float, price: float, alpha: float = ALPHA,
               power: float = POWER) -> int:
    """Settled bets needed to detect an edge of `delta` (in probability points)
    per contract bought at `price`, one-sided test at `alpha` with `power`.

    For a bet at price q whose true win probability is p = q + delta:
      per-bet ROI  = (1-q)/q on a win, -1 on a loss
      E[ROI]       = delta/q
      Var[ROI]     = p(1-p)/q^2
      n            = ((z_{1-a} + z_{power}) * sd)^2 / E[ROI]^2
                   = (z_{1-a} + z_{power})^2 * p(1-p) / delta^2
    """
    p = min(0.999, max(0.001, price + delta))
    z = ND.inv_cdf(1 - alpha) + ND.inv_cdf(power)
    return int(round(z * z * p * (1 - p) / (delta * delta)))


def monte_carlo_power(delta: float, price: float, n: int, alpha: float = ALPHA,
                      trials: int = 4000, seed: int = 11) -> float:
    """Empirical detection rate at sample size n. Should land near POWER."""
    p = min(0.999, price + delta)
    win = (1.0 - price) / price
    crit = ND.inv_cdf(1 - alpha)
    rng = random.Random(seed)
    detected = 0
    for _ in range(trials):
        s = 0.0
        s2 = 0.0
        for _ in range(n):
            r = win if rng.random() < p else -1.0
            s += r
            s2 += r * r
        mean = s / n
        var = max(1e-12, s2 / n - mean * mean)
        se = (var / n) ** 0.5
        if se > 0 and mean / se > crit:
            detected += 1
    return round(detected / trials, 3)


def power_block() -> dict[str, Any]:
    deltas = [0.02, 0.04, 0.06, 0.08]
    prices = [0.40, 0.50, 0.60]
    table = []
    for delta in deltas:
        for price in prices:
            table.append({
                "delta": delta,
                "price": price,
                "roi_per_bet": round(delta / price, 4),
                "required_n": required_n(delta, price),
            })
    check = {"delta": 0.04, "price": 0.50,
             "n": required_n(0.04, 0.50),
             "monte_carlo_power": monte_carlo_power(0.04, 0.50, required_n(0.04, 0.50)),
             "target_power": POWER, "trials": 4000}
    return {
        "alpha": ALPHA, "power": POWER, "one_sided": True,
        "formula": "n = (z_{1-alpha} + z_{power})^2 * p(1-p) / delta^2, p = price + delta",
        "table": table,
        "monte_carlo_check": check,
        "read_this": ("A 2-cent edge at 50 cents needs ~3.9k settled bets for 80% power. "
                      "A 'few strong picks a day' cadence (~1k bets a year, if that) cannot "
                      "confirm an edge that small inside a season; only large edges are "
                      "detectable quickly."),
    }


# ----------------------------------------------------------------------------------
# main
# ----------------------------------------------------------------------------------
def run(days: int = 40, seeds: int = 8, delta: float = 0.06,
        start_date: str = "2026-10-15") -> dict[str, Any]:
    t0 = time.time()
    rows = generate(n_days=days, seed="falsify-2026", start_date=start_date)
    controls: dict[str, Any] = {}
    for key, label, fn in CONTROLS:
        per_seed = []
        for seed in range(seeds):
            res = run_control(rows, seed, delta, fn)
            per_seed.append({"seed": seed, "results": res})
        summary = _summarise(per_seed)
        if key == "null_calibrated":
            summary["false_positive_rate"] = summary["acceptance_rate"]
        expectations = {
            "generator_edge": "positive ROI by construction; measures the generator, not skill",
            "null_calibrated": "expected ROI 0 for every rule; any acceptance is a false positive",
            "planted_model": "real edge of about delta/price per bet in the model's direction; "
                             "gates should detect it",
            "planted_side": "real edge on YES only; NO-side rules are paid the wrong way, so "
                            "detection here is asymmetric",
        }
        controls[key] = {"label": label, "expected": expectations[key],
                         "per_seed": per_seed, "summary": summary}

    payload = {
        "tool": "tools/falsify.py",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "data_class": DATA_CLASS,
        "publishable": False,
        "note": ("SIMULATED controls. Nothing here is sports data and nothing here is a "
                 "track record. The point is to find out whether the gate stack can fail."),
        "params": {"days": days, "seeds": seeds, "delta": delta, "rows": len(rows)},
        "controls": controls,
        "power": power_block(),
        "duration_ms": int((time.time() - t0) * 1000),
    }
    return payload


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=int, default=40)
    ap.add_argument("--seeds", type=int, default=8)
    ap.add_argument("--delta", type=float, default=0.06)
    ap.add_argument("--quick", action="store_true", help="3 days, 2 seeds — for CI smoke")
    ap.add_argument("--out", default=OUT_PATH)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    days, seeds = (4, 2) if args.quick else (args.days, args.seeds)
    payload = run(days=days, seeds=seeds, delta=args.delta)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1)
        fh.write("\n")

    if not args.quiet:
        for key, block in payload["controls"].items():
            s = block["summary"]
            print(f"\n{key}: {block['label']}")
            print(f"  accepted per seed: {s['accepted_per_seed']}  "
                  f"acceptance rate: {s['acceptance_rate']}")
            for sid, row in s["strategies"].items():
                print(f"    {sid:<26} pass {row['seeds_passed_all_gates']}/{row['seeds']}  "
                      f"roi {row['roi_mean']}  n~{row['n_bets_median']}")
        chk = payload["power"]["monte_carlo_check"]
        print(f"\npower check: {chk['n']} bets @ delta={chk['delta']} -> "
              f"monte-carlo power {chk['monte_carlo_power']} (target {chk['target_power']})")
        print(f"\nwrote {args.out} in {payload['duration_ms']} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
