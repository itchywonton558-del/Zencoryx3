"""Validation gates a strategy must clear before it is allowed to be called profitable.

The gates are deliberately harsh, because the failure mode that costs money is not "we missed
a winner", it is "we published a 9-of-10 hot streak as an edge".

G1  sample size            n >= min_bets in the graded record
G2  edge survives variance Wilson lower bound of the hit rate beats the fee-inclusive
                           break-even probability of the average price actually paid
G3  out-of-sample          the strategy was evaluated on a held-out slice of at least
                           ``min_oos_share`` of its bets, and the OOS edge is still positive
G4  luck band              no team/player carrying the signal has |z| beyond ``luck_band_z``
G5  pre-registration       a frozen pre-registration exists and its hash verifies
G6  correlation priced     every parlay quote carries a measured-ρ price, not just the product
G7  provenance             the inputs were VERIFIED (no unverified cell fed the signal)
G8  no look-ahead          every seal timestamp precedes its market's event start
"""

from __future__ import annotations

from dataclasses import dataclass, asdict, field
from typing import Any, Sequence

from .provenance import GateResult, gate, publishability
from .stats import wilson_lower


@dataclass
class StrategyResult:
    """Everything a strategy produced, in the shape the gates need."""

    strategy_id: str
    bets: int = 0
    wins: int = 0
    staked: float = 0.0
    returned: float = 0.0
    avg_price: float = 0.0
    fee_per_contract: float = 0.0
    oos_bets: int = 0
    oos_wins: int = 0
    max_abs_luck_z: float = 0.0
    prereg_sha256: str | None = None
    prereg_verified: bool = False
    parlay_quotes_missing_rho: int = 0
    unverified_inputs: int = 0
    seals_before_start: bool = True
    #: "SIMULATED" until a run grades real, verified outcomes. The G0 gate refuses
    #: to call anything publishable while this says SIMULATED.
    data_class: str = "SIMULATED"
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def evaluate(result: StrategyResult, thresholds: dict[str, float]) -> dict[str, Any]:
    min_bets = thresholds.get("min_bets", 100)
    min_edge = thresholds.get("min_edge", 0.03)
    luck_band = thresholds.get("luck_band_z", 2.0)
    min_oos = thresholds.get("min_oos_share", 0.30)

    gates: list[GateResult] = []

    # G0 evidence class — a simulated track record can never be published as a record
    g0 = result.data_class in ("OBSERVED", "LIVE")
    gates.append(gate("G0_observed_data", g0, [] if g0 else [
        f"data_class is {result.data_class}: simulated results are never publishable"],
        data_class=result.data_class))

    # G1 sample size
    gates.append(gate("G1_sample_size", result.bets >= min_bets,
                      [] if result.bets >= min_bets else
                      [f"{result.bets} graded bets, need {min_bets:.0f}"],
                      bets=result.bets, required=min_bets))

    # G2 edge survives variance
    lb = wilson_lower(result.wins, max(result.bets, 1))
    be = result.avg_price + result.fee_per_contract
    hit_rate = (result.wins / result.bets) if result.bets else 0.0
    g2 = (result.bets > 0 and lb > be and (hit_rate - be) >= min_edge)
    gates.append(gate("G2_wilson_edge", g2, [] if g2 else [
        f"Wilson lower bound {lb:.4f} vs break-even {be:.4f}; raw edge "
        f"{hit_rate - be:+.4f} vs required {min_edge:+.4f}"],
        wilson_lower=round(lb, 4), breakeven=round(be, 4),
        raw_edge=round(hit_rate - be, 4), required_edge=min_edge))

    # G3 out-of-sample
    oos_edge = None
    if result.bets:
        oos_rate = (result.oos_wins / result.oos_bets) if result.oos_bets else 0.0
        oos_edge = oos_rate - be
        share = result.oos_bets / result.bets
        g3 = share >= min_oos and oos_edge > 0
    else:
        share, g3 = 0.0, False
    gates.append(gate("G3_out_of_sample", g3, [] if g3 else [
        f"oos share {share:.2f} (need {min_oos:.2f}), oos edge "
        f"{'n/a' if oos_edge is None else f'{oos_edge:+.4f}'}"],
        oos_share=round(share, 4),
        oos_edge=None if oos_edge is None else round(oos_edge, 4)))

    # G4 luck band
    g4 = abs(result.max_abs_luck_z) <= luck_band
    gates.append(gate("G4_luck_band", g4, [] if g4 else [
        f"max |luck z| {result.max_abs_luck_z:.2f} outside ±{luck_band:.2f}: "
        "the result leans on noise"], max_abs_luck_z=result.max_abs_luck_z, band=luck_band))

    # G5 pre-registration
    g5 = bool(result.prereg_verified and result.prereg_sha256)
    gates.append(gate("G5_prereg", g5, [] if g5 else ["no verified frozen pre-registration"],
                      sha256=result.prereg_sha256))

    # G6 correlation priced
    g6 = result.parlay_quotes_missing_rho == 0
    gates.append(gate("G6_rho_priced", g6, [] if g6 else [
        f"{result.parlay_quotes_missing_rho} parlay quotes lack a measured ρ"],
        missing=result.parlay_quotes_missing_rho))

    # G7 provenance
    g7 = result.unverified_inputs == 0
    gates.append(gate("G7_provenance", g7, [] if g7 else [
        f"{result.unverified_inputs} unverified input cells fed the signal"],
        unverified_inputs=result.unverified_inputs))

    # G8 no look-ahead
    gates.append(gate("G8_no_lookahead", result.seals_before_start,
                      [] if result.seals_before_start else
                      ["a pick was sealed after its event started"]))

    pub = publishability(gates)
    return {
        "strategy_id": result.strategy_id,
        "gates": [g.to_dict() for g in gates],
        "passed": sum(1 for g in gates if g.passed),
        "total": len(gates),
        **pub,
        "edge_estimate": round((result.wins / result.bets if result.bets else 0.0)
                               - (result.avg_price + result.fee_per_contract), 4),
        "roi": round((result.returned - result.staked) / result.staked, 4)
        if result.staked else None,
    }


def leaderboard(results: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rank by *gated* quality, not by raw ROI.

    A strategy with a 12% ROI that fails three gates ranks below a 3% ROI strategy that
    passes everything, because only the second one is evidence of skill.
    """
    def g2(r: dict[str, Any]) -> bool:
        return any(g["name"] == "G2_wilson_edge" and g["passed"] for g in r["gates"])

    def key(r: dict[str, Any]) -> tuple:
        # publishable first, then "does it clear the edge gate at all", then breadth of gates,
        # and only then the size of the measured edge
        return (-(1 if r["publishable"] else 0), -(1 if g2(r) else 0),
                -(r["passed"] / max(r["total"], 1)), -(r.get("edge_estimate") or 0.0))

    ranked = sorted(results, key=key)
    for i, r in enumerate(ranked, 1):
        r["rank"] = i
        r["tier"] = "A_gated" if r["publishable"] else (
            "B_near" if r["passed"] >= r["total"] - 2 else "C_failing")
    return ranked
