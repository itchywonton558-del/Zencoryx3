"""Strategy framework: frozen pre-registration, validation gates, paper trades.

A strategy may place demo trades ONLY after passing every gate in
docs/HYPOTHESIS.md. Gates are computed from settled trade history — no gate
can be waived by hand.
"""
from __future__ import annotations
import hashlib, json, math, os, time
from typing import Any, Optional

STRATEGY_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "strategies")
REGISTRY_PATH = os.path.join(STRATEGY_DIR, "registry.json")
TRADES_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "trades.jsonl")


def load_strategy(strategy_id: str) -> dict:
    path = os.path.realpath(os.path.join(STRATEGY_DIR, f"{strategy_id}.json"))
    if not path.startswith(os.path.realpath(STRATEGY_DIR) + os.sep):
        raise ValueError("invalid strategy id")
    with open(path) as handle:
        strategy = json.load(handle)
    integrity_ok = False
    try:
        with open(REGISTRY_PATH) as handle:
            registrations = json.load(handle).get("registrations", [])
        registration = next((r for r in registrations if r.get("strategy_id") == strategy_id), None)
        if registration and registration.get("file") == os.path.basename(path):
            with open(path, "rb") as handle:
                integrity_ok = hashlib.sha256(handle.read()).hexdigest() == registration.get("sha256")
        strategy["_registration_integrity"] = integrity_ok
    except (OSError, ValueError, TypeError):
        strategy["_registration_integrity"] = False
    return strategy


def log_trade(trade: dict, path: str = TRADES_PATH) -> None:
    trade.setdefault("ts", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(trade) + "\n")


def load_trades(strategy_id: Optional[str] = None, path: str = TRADES_PATH) -> list:
    if not os.path.exists(path):
        return []
    rows = [json.loads(l) for l in open(path)]
    return [r for r in rows if strategy_id is None or r.get("strategy_id") == strategy_id]


def _log_loss(probs: list, outcomes: list) -> float:
    eps = 1e-9
    return -sum(o * math.log(max(p, eps)) + (1 - o) * math.log(max(1 - p, eps))
                for p, o in zip(probs, outcomes)) / max(len(probs), 1)


def evaluate_gates(strategy_id: str, trades: Optional[list] = None) -> dict:
    """Return gate results. All must pass for the strategy to trade."""
    trades = trades if trades is not None else load_trades(strategy_id)
    try:
        s = load_strategy(strategy_id)
    except (OSError, ValueError) as e:
        # Unknown or unreadable spec: fail closed with the reason visible,
        # never raise (a report must not crash the daily job) and never pass.
        return {"all_pass": False, "spec_error": f"{type(e).__name__}: {e}",
                "settled_bets": len([t for t in trades if t.get("settled")]),
                "net_pnl_cents": 0.0}
    settled = [t for t in trades if t.get("settled")]
    n = len(settled)
    gates = {}

    # G1 pre-registration frozen before first bet
    first_bet = min((t["ts"] for t in trades), default=None)
    gates["pre_registered"] = (
        s.get("_registration_integrity") is True
        and bool(s.get("frozen_at"))
        and s.get("registration_status") == "frozen"
        and s.get("settlement_rule_verified") is True
        and (first_bet is None or s["frozen_at"] <= first_bet)
    )

    def _all_have(rows: list, *keys: str) -> bool:
        """Every row must carry the field with the right type; a gap fails the
        gate instead of raising — missing evidence never becomes a pass."""
        return all(all(isinstance(t.get(k), (int, float)) if k in ("pnl_cents", "model_prob",
                                                                  "market_prob", "luck_z", "disagreement")
                       else t.get(k) is not None for k in keys) for t in rows)

    # Thresholds are read fail-closed: a spec that does not define them
    # (e.g. a jump-reversion spec without a disagreement cap) can never pass
    # the gate that depends on them, instead of raising KeyError.
    min_settled = s.get("gates", {}).get("min_settled_bets")
    max_dis = s.get("thresholds", {}).get("max_disagreement")

    # G2 out-of-sample log-loss vs market prior
    if (isinstance(min_settled, int) and n >= min_settled
            and _all_have(settled, "model_prob", "market_prob", "outcome")):
        probs = [t["model_prob"] for t in settled]
        outs = [1 if t["outcome"] == "YES" else 0 for t in settled]
        mkt = [t["market_prob"] for t in settled]
        gates["oos_log_loss"] = _log_loss(probs, outs) < _log_loss(mkt, outs)
    else:
        gates["oos_log_loss"] = False

    # G3 chronological walk-forward evidence; interleaved/shuffled folds are invalid.
    ordered = sorted(settled, key=lambda t: t.get("ts") or "")
    if n >= 40 and all(t.get("out_of_sample") is True for t in ordered) \
            and _all_have(ordered, "pnl_cents"):
        folds = [ordered[i * n // 4:(i + 1) * n // 4] for i in range(4)]
        fold_pnl = [sum(t["pnl_cents"] for t in fold) for fold in folds]
        total = sum(fold_pnl) or 1
        gates["walk_forward"] = sum(p > 0 for p in fold_pnl) >= 3 and max(fold_pnl) / total <= 0.4
    else:
        gates["walk_forward"] = False

    # G4 cannot pass without a stored, reproducible family-wise adjusted p-value.
    adjusted_p = s.get("validation", {}).get("familywise_adjusted_p_value")
    gates["multiple_testing"] = isinstance(adjusted_p, (int, float)) and 0 <= adjusted_p < 0.05

    # G5/G6 fail when required evidence is absent; unknown is not treated as zero.
    gates["luck_band"] = bool(settled) and all(
        isinstance(t.get("luck_z"), (int, float)) and abs(t["luck_z"]) < 2 for t in settled)
    gates["disagreement"] = (bool(settled) and isinstance(max_dis, (int, float)) and all(
        isinstance(t.get("disagreement"), (int, float))
        and t["disagreement"] <= max_dis for t in settled))

    # G7 paper-trade probation: at least 30 reconciled trades with costs represented.
    gates["probation"] = (n >= 30 and all(t.get("costs_included") is True for t in settled)
                          and _all_have(settled, "pnl_cents")
                          and sum(t["pnl_cents"] for t in settled) > 0)

    gates["all_pass"] = all(gates.values())
    gates["settled_bets"] = n
    gates["net_pnl_cents"] = sum(t["pnl_cents"] for t in settled
                                 if isinstance(t.get("pnl_cents"), (int, float)))
    return gates


def maybe_trade(strategy_id: str, signal: dict, client: Any = None) -> dict:
    """Place a demo trade only if gates pass and signal clears thresholds.
    signal: {ticker, side, model_prob, market_prob, disagreement, luck_z, count, price_cents}"""
    s = load_strategy(strategy_id)
    gates = evaluate_gates(strategy_id)
    if not gates["all_pass"]:
        return {"placed": False, "reason": "gates not passed", "gates": gates}
    if signal["disagreement"] > s["thresholds"]["max_disagreement"]:
        return {"placed": False, "reason": "disagreement too high"}
    if abs(signal["luck_z"]) >= 2:
        return {"placed": False, "reason": "luck outside noise band"}
    if signal.get("side") != "yes":
        return {"placed": False, "reason": "unsupported or ambiguous contract side"}
    edge = signal["model_prob"] - signal["market_prob"]
    if edge < s["thresholds"]["min_edge"]:
        return {"placed": False, "reason": "no positive YES-side edge after price comparison"}
    if client is None:
        return {"placed": False, "reason": "no client (dry run)"}
    # The API order adapter is currently disabled until its official schema and
    # market/settlement mapping are verified; this call must fail closed.
    resp = client.place_order(signal["ticker"], "yes", signal["count"], signal["price_cents"])
    log_trade({"strategy_id": strategy_id, "ticker": signal["ticker"],
               "model_prob": signal["model_prob"], "market_prob": signal["market_prob"],
               "disagreement": signal["disagreement"], "luck_z": signal["luck_z"],
               "order": resp, "settled": False, "pnl_cents": 0})
    return {"placed": True, "order": resp}
