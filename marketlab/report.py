"""Aggregate replay results into the published report — with the robustness
machinery attached: bootstrap confidence intervals, a chronological (no
in-sample tuning) split, per-topic cuts, strategy correlation, and the
pre-registered gates.

Honesty rules encoded here:
  * only GRADED trades (official result 'yes'/'no') carry P&L; open trades are
    listed but never counted;
  * a gate that cannot be evaluated on the available sample reports
    `not_evaluable` — never `pass`;
  * promotion requires every gate to be an actual `pass`;
  * the multiple-testing bound (Bonferroni over the strategies actually tested)
    is printed next to the plain bootstrap bound, and the `robust` label
    requires it.
"""
from __future__ import annotations

import json
import math
import os
import random
from datetime import datetime, timezone
from typing import Optional

from . import DATA_CLASS, VERSION
from .fees import FEE_SCHEDULE_URL
from .strategies import load_specs, sha256_file

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_PATH = os.path.join(ROOT, "data", "marketlab", "report.json")
SITE_PATH = os.path.join(ROOT, "docs", "data", "market_lab.json")

BOOTSTRAP_SEED = 20261217
BOOTSTRAP_N = 10_000
MIN_FOR_BOOTSTRAP = 10
MIN_FOR_SPLIT = 5
MIN_FOR_TOPIC = 10
MIN_FOR_CORRELATION = 5
MAX_REPORT_TRADES = 500

NOTE = ("RECORDED-REPLAY: real recorded Kalshi demo market prices, simulated "
        "fills at the recorded quote, settlement only from recorded official "
        "results. No order was placed. This is a research replay, not a track "
        "record and not betting advice.")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _frozen_int(gates: dict, key: str, default: int) -> int:
    """Read an integer frozen gate setting, rejecting booleans/invalid values."""
    value = gates.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"frozen gate {key} must be a positive integer")
    return value


def bootstrap_total_pnl(pnls: list[float], seed: int = BOOTSTRAP_SEED,
                        n_resamples: int = BOOTSTRAP_N) -> dict:
    """Percentile bootstrap of the TOTAL net PnL over graded trades."""
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("bootstrap seed must be an integer")
    if (isinstance(n_resamples, bool) or not isinstance(n_resamples, int)
            or n_resamples < 1):
        raise ValueError("bootstrap resamples must be a positive integer")
    if not pnls:
        return {"n": 0, "seed": seed, "resamples": n_resamples,
                "mean": None, "ci95_lb": None, "ci95_ub": None}
    rng = random.Random(seed)
    n = len(pnls)
    totals = []
    for _ in range(n_resamples):
        totals.append(sum(pnls[rng.randrange(n)] for _ in range(n)))
    totals.sort()

    def pct(q: float) -> float:
        idx = min(n_resamples - 1, max(0, int(round(q * (n_resamples - 1)))))
        return round(totals[idx], 4)

    return {
        "n": n,
        "seed": seed,
        "resamples": n_resamples,
        "mean": round(sum(totals) / n_resamples, 4),
        "ci95_lb": pct(0.025),
        "ci95_ub": pct(0.975),
        "_totals": totals,            # internal; stripped before publish
    }


def bonferroni_lower_bound(totals_sorted: list[float], k: int) -> Optional[float]:
    """One-sided lower bound at alpha=0.05/k from the sorted bootstrap totals."""
    if not totals_sorted or k < 1:
        return None
    q = 0.05 / k
    idx = min(len(totals_sorted) - 1, max(0, int(round(q * (len(totals_sorted) - 1)))))
    return round(totals_sorted[idx], 4)


def pearson(xs: list[float], ys: list[float]) -> Optional[float]:
    n = len(xs)
    if n < 2:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if sx == 0 or sy == 0:
        return None
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return round(cov / (sx * sy), 4)


def _gate(status: str, detail: str) -> dict:
    return {"status": status, "detail": detail}


def evaluate_gates(spec: dict, graded: list[dict], bootstrap: dict,
                   k_strategies: int) -> dict:
    g = spec["gates"]
    n = len(graded)
    out: dict[str, dict] = {}

    # G1 sample size
    need = int(g.get("min_graded_trades", 30))
    if n >= need:
        out["G1_sample"] = _gate("pass", f"{n} graded >= {need}")
    else:
        out["G1_sample"] = _gate("not_evaluable",
                                 f"{n} graded < {need} required")

    # G2 positive net PnL after fees
    net = round(sum(t["pnl_cents"] for t in graded), 4) if n else None
    if n == 0:
        out["G2_positive_pnl"] = _gate("not_evaluable", "no graded trades")
    elif net > 0:
        out["G2_positive_pnl"] = _gate("pass", f"net {net:+.2f}c > 0 after fees")
    else:
        out["G2_positive_pnl"] = _gate("fail", f"net {net:+.2f}c <= 0 after fees")

    # G3 bootstrap confidence interval; the minimum is frozen per spec.
    lb = bootstrap.get("ci95_lb")
    min_bootstrap = _frozen_int(g, "min_bootstrap_n", MIN_FOR_BOOTSTRAP)
    if n < min_bootstrap:
        out["G3_bootstrap_ci"] = _gate(
            "not_evaluable", f"n={n} < {min_bootstrap} for a bootstrap bound")
    elif lb is not None and lb > 0:
        out["G3_bootstrap_ci"] = _gate("pass", f"95% CI lower bound {lb:+.2f}c > 0")
    elif lb is not None:
        out["G3_bootstrap_ci"] = _gate("fail", f"95% CI lower bound {lb:+.2f}c <= 0")
    else:
        out["G3_bootstrap_ci"] = _gate("not_evaluable", "bootstrap unavailable")

    # G4 chronological split (both halves non-negative — no half may carry the edge)
    split = chronological_split(graded)
    if split["first_half_pnl"] is None or split["second_half_pnl"] is None:
        out["G4_chrono_split"] = _gate(
            "not_evaluable", f"need >= {MIN_FOR_SPLIT} graded trades per half")
    elif split["first_half_pnl"] >= 0 and split["second_half_pnl"] >= 0:
        out["G4_chrono_split"] = _gate(
            "pass", f"first {split['first_half_pnl']:+.1f}c, "
                    f"second {split['second_half_pnl']:+.1f}c — both >= 0")
    else:
        out["G4_chrono_split"] = _gate(
            "fail", f"first {split['first_half_pnl']:+.1f}c, "
                    f"second {split['second_half_pnl']:+.1f}c — one half negative")

    # G5 topic concentration: no single topic may carry >80% of gross PnL
    by_topic: dict[str, float] = {}
    for t in graded:
        by_topic[t["topic"]] = by_topic.get(t["topic"], 0.0) + float(t["pnl_cents"])
    gross_pos = sum(v for v in by_topic.values() if v > 0)
    if n < MIN_FOR_TOPIC or len(by_topic) < 2:
        out["G5_topic_concentration"] = _gate(
            "not_evaluable",
            f"n={n}, topics={len(by_topic)} (need n>={MIN_FOR_TOPIC} and >=2 topics)")
    elif gross_pos <= 0:
        out["G5_topic_concentration"] = _gate("not_evaluable",
                                              "no positive topic PnL to concentrate")
    else:
        top_topic = max(by_topic, key=by_topic.get)
        share = by_topic[top_topic] / gross_pos
        limit = float(g.get("max_topic_share", 0.80))
        if share <= limit:
            out["G5_topic_concentration"] = _gate(
                "pass", f"top topic {top_topic} carries {share:.0%} of positive PnL "
                        f"(<= {limit:.0%})")
        else:
            out["G5_topic_concentration"] = _gate(
                "fail", f"top topic {top_topic} carries {share:.0%} of positive PnL "
                        f"(> {limit:.0%})")

    all_pass = all(v["status"] == "pass" for v in out.values())
    bon_lb = bootstrap.get("bonferroni_lb")
    robust = bool(all_pass and bon_lb is not None and bon_lb > 0)
    out["_promotion"] = {
        "promising": all_pass,
        "robust_to_multiple_testing": robust,
        "bonferroni_k": k_strategies,
        "bonferroni_lb": bon_lb,
    }
    return out


def chronological_split(graded: list[dict]) -> dict:
    rows = sorted(graded, key=lambda t: t["entry_ts"])
    if len(rows) < 2 * MIN_FOR_SPLIT:
        return {"first_half_pnl": None, "second_half_pnl": None,
                "first_half_n": 0, "second_half_n": len(rows),
                "split_at": None}
    mid = len(rows) // 2
    first, second = rows[:mid], rows[mid:]
    return {
        "first_half_n": len(first),
        "second_half_n": len(second),
        "first_half_pnl": round(sum(t["pnl_cents"] for t in first), 4),
        "second_half_pnl": round(sum(t["pnl_cents"] for t in second), 4),
        "split_at": second[0]["entry_ts"] if second else None,
    }


def strategy_summary(result: dict, k_strategies: int) -> dict:
    spec = result["spec"]
    trades = result["trades"]
    graded = [t for t in trades if t["graded"]]
    open_t = [t for t in trades if not t["graded"]]
    pnls = [float(t["pnl_cents"]) for t in graded]
    frozen_gates = spec.get("gates") or {}
    boot = bootstrap_total_pnl(
        pnls,
        seed=frozen_gates.get("bootstrap_seed", BOOTSTRAP_SEED),
        n_resamples=_frozen_int(frozen_gates, "bootstrap_resamples", BOOTSTRAP_N),
    )
    bon_lb = bonferroni_lower_bound(boot.pop("_totals", []), k_strategies) \
        if pnls else None
    boot["bonferroni_lb"] = bon_lb
    boot["bonferroni_k"] = k_strategies

    staked = round(sum(t["entry_price_cents"] for t in graded), 4)
    returned = round(sum(t["entry_price_cents"] + t["pnl_cents"] for t in graded), 4) \
        if graded else 0.0
    net = round(sum(pnls), 4)
    wins = sum(1 for p in pnls if p > 0)
    losses = sum(1 for p in pnls if p < 0)

    by_topic: dict[str, dict] = {}
    for t in graded:
        b = by_topic.setdefault(t["topic"], {"topic": t["topic"], "n": 0, "pnl_cents": 0.0})
        b["n"] += 1
        b["pnl_cents"] = round(b["pnl_cents"] + t["pnl_cents"], 4)
    for b in by_topic.values():
        b["pnl_cents"] = round(b["pnl_cents"], 4)

    by_fill: dict[str, dict] = {}
    for t in graded:
        b = by_fill.setdefault(t["fill_quality"],
                               {"fill_quality": t["fill_quality"], "n": 0,
                                "pnl_cents": 0.0})
        b["n"] += 1
        b["pnl_cents"] = round(b["pnl_cents"] + t["pnl_cents"], 4)

    split = chronological_split(graded)
    gates = evaluate_gates(spec, graded, boot, k_strategies)
    promotion = gates.pop("_promotion")

    spec_path = os.path.join(os.path.dirname(__file__), "specs",
                             f"{spec['id']}.json")
    return {
        "id": spec["id"],
        "title": spec.get("title"),
        "frozen_at": spec.get("frozen_at"),
        "spec_sha256": sha256_file(spec_path) if os.path.exists(spec_path) else None,
        "signal": spec.get("signal"),
        "thresholds": spec.get("thresholds"),
        "settlement_rule": spec.get("settlement_rule"),
        "n_trades": len(trades),
        "n_graded": len(graded),
        "n_open": len(open_t),
        "n_skips": len(result["skips"]),
        "net_pnl_cents": net if graded else None,
        "staked_cents": staked,
        "returned_cents": returned,
        "roi": round(net / staked, 6) if staked > 0 else None,
        "wins": wins,
        "losses": losses,
        "win_rate": round(wins / len(graded), 4) if graded else None,
        "bootstrap": boot,
        "split": split,
        "gates": gates,
        "promotion": promotion,
        "by_topic": sorted(by_topic.values(), key=lambda b: -b["pnl_cents"]),
        "by_fill_quality": sorted(by_fill.values(), key=lambda b: -b["pnl_cents"]),
        "skips_sample": result["skips"][:20],
    }


def strategy_correlations(summaries: list[dict], results: list[dict]) -> list[dict]:
    """Pairwise Pearson correlation of per-ticker graded PnL (strategies that
    traded the same tickers). Null with a reason when not computable."""
    out = []
    for i in range(len(results)):
        for j in range(i + 1, len(results)):
            a, b = results[i], results[j]
            pnl_a = {t["ticker"]: 0.0 for t in a["trades"] if t["graded"]}
            pnl_b = {t["ticker"]: 0.0 for t in b["trades"] if t["graded"]}
            for t in a["trades"]:
                if t["graded"]:
                    pnl_a[t["ticker"]] += float(t["pnl_cents"])
            for t in b["trades"]:
                if t["graded"]:
                    pnl_b[t["ticker"]] += float(t["pnl_cents"])
            common = sorted(set(pnl_a) & set(pnl_b))
            rec = {"a": summaries[i]["id"], "b": summaries[j]["id"],
                   "common_tickers": len(common)}
            if len(common) < MIN_FOR_CORRELATION:
                rec.update({"pearson": None,
                            "reason": f"only {len(common)} common tickers "
                                      f"(need >= {MIN_FOR_CORRELATION})"})
            else:
                r = pearson([pnl_a[t] for t in common], [pnl_b[t] for t in common])
                rec.update({"pearson": r,
                            "reason": None if r is not None else
                                      "zero variance in one leg"})
            out.append(rec)
    return out


def build_report(replay_doc: dict, series_stats: Optional[dict] = None,
                 backfill_status: Optional[dict] = None) -> dict:
    results = replay_doc.get("results", [])
    k = len(results)
    summaries = [strategy_summary(r, k) for r in results]
    all_trades = [t for r in results for t in r["trades"]]
    graded = [t for t in all_trades if t["graded"]]
    net = round(sum(float(t["pnl_cents"]) for t in graded), 4) if graded else None
    staked = round(sum(t["entry_price_cents"] for t in graded), 4) if graded else 0.0

    report = {
        "data_class": DATA_CLASS,
        "version": VERSION,
        "generated_at": _now(),
        "note": NOTE,
        "fee_schedule_url": FEE_SCHEDULE_URL,
        "replayed_at": replay_doc.get("replayed_at"),
        "series": series_stats or replay_doc.get("series_stats"),
        "backfill": {
            "status": (backfill_status or {}).get("status"),
            "fetched_at": (backfill_status or {}).get("fetched_at"),
            "candle_files": (backfill_status or {}).get("candle_files"),
            "resolutions_recorded": (backfill_status or {}).get("resolutions_recorded"),
            "endpoint_evidence": (backfill_status or {}).get("endpoint_evidence"),
            "errors": (backfill_status or {}).get("errors", [])[:10],
        },
        "totals": {
            "strategies": k,
            "trades": len(all_trades),
            "graded": len(graded),
            "open": len(all_trades) - len(graded),
            "net_pnl_cents": net,
            "staked_cents": staked,
            "roi": round(net / staked, 6) if staked > 0 else None,
            "promising": sum(1 for s in summaries if s["promotion"]["promising"]),
            "robust": sum(1 for s in summaries
                          if s["promotion"]["robust_to_multiple_testing"]),
        },
        "strategies": summaries,
        "correlations": strategy_correlations(summaries, results),
        "trades": sorted(all_trades, key=lambda t: t["entry_ts"],
                         reverse=True)[:MAX_REPORT_TRADES],
        "trades_truncated": len(all_trades) > MAX_REPORT_TRADES,
        "specs": [
            {"id": s["id"], "frozen_at": s.get("frozen_at"),
             "sha256": s.get("spec_sha256")} for s in summaries
        ],
    }
    return report


def write_report(report: dict) -> tuple[str, str]:
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    os.makedirs(os.path.dirname(SITE_PATH), exist_ok=True)
    for path in (OUT_PATH, SITE_PATH):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=1, sort_keys=False)
            fh.write("\n")
    return OUT_PATH, SITE_PATH
