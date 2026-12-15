"""Phase 9.3 Mathematical Fleet-Wide Objective Function, Fairness & Uncertainty Metrics.

Objective J balances competing operational objectives without sacrificing individual UAV
viability or hard safety/capacity constraints for fleet mean SNR:

    J = w1 * FleetLinkUtility
      + w2 * WorstCaseLinkUtility
      - w3 * MeanOutageRisk
      - w4 * CapacityViolationPenalty
      - w5 * MeanHandoverCost
      - w6 * MeanPredictedRisk
      - w7 * AllocationInstability
      - w8 * UncertaintyPenalty
      + w9 * FairBalanceBonus (Jain index reward)

All components are normalized onto a comparable ~[0, 1] per-UAV scale.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from network_intelligence.phase9_3.state_model import (
    FleetOptimizationSnapshot,
    PropagationAiState,
    UavOperationalState,
)


@dataclass(frozen=True)
class ObjectiveWeights:
    """Documented normalized weights for multi-objective fleet optimization."""

    w1_fleet_link_utility: float = 1.00
    w2_worst_case_utility: float = 0.70  # Protects weakest-link UAV against starvation
    w3_outage_risk: float = 1.25         # Strong soft barrier against sub-threshold links
    w4_capacity_violation: float = 3.50  # Heavy overload penalty beyond gNB max_drones
    w5_handover_cost: float = 0.22       # Suppresses gratuitous gNB/beam churn
    w6_predicted_risk: float = 0.65      # Phase 8.6 blockage/degradation & horizon drop risk
    w7_allocation_instability: float = 0.14
    w8_uncertainty_penalty: float = 0.35 # Penalizes high pos_std / TENTATIVE / COASTING risk
    w9_fairness_bonus: float = 0.20      # Encourages high Jain fairness index across fleet

    def to_dict(self) -> Dict[str, float]:
        return asdict(self)


@dataclass(frozen=True)
class ObjectiveBreakdown:
    total_objective: float
    fleet_link_utility: float
    worst_case_link_utility: float
    jains_fairness_index: float
    mean_outage_risk: float
    capacity_violations: int
    capacity_violation_penalty: float
    mean_handover_cost: float
    mean_predicted_risk: float
    allocation_instability: float
    mean_uncertainty_penalty: float
    per_uav_utilities: Dict[str, float]
    per_uav_risk_penalties: Dict[str, float]
    hard_constraint_violations: Tuple[str, ...]

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["hard_constraint_violations"] = list(self.hard_constraint_violations)
        return d


def snr_to_normalized_utility(snr_db: Optional[float], outage_thr_db: float = 0.0, ref_max_db: float = 32.0) -> float:
    """Concave risk-averse normalized utility in [0, 1].

    Compresses diminishing gains above ~25 dB while falling steeply near/below reactive threshold (< 10 dB).
    """
    if snr_db is None or not math.isfinite(float(snr_db)):
        return 0.0
    s = float(snr_db)
    if s <= outage_thr_db:
        return 0.0
    # Smooth concave map anchored at (0 dB -> 0.05, 10 dB -> ~0.55, 22 dB -> ~0.88, 32 dB -> ~0.97)
    linear_clip = min(1.0, max(0.0, (s - outage_thr_db) / max(1.0, ref_max_db - outage_thr_db)))
    concave = math.sqrt(linear_clip)
    return round(float(0.65 * concave + 0.35 * linear_clip), 6)


def compute_jains_fairness_index(utilities: Sequence[float]) -> float:
    """Compute Jain's fairness index in [1/N, 1.0]. Returns 1.0 when all utilities equal 0."""
    vals = [max(0.0, float(v)) for v in utilities]
    if not vals:
        return 1.0
    s = sum(vals)
    sq = sum(v * v for v in vals)
    if sq <= 1e-12:
        return 1.0
    return round(float((s * s) / (len(vals) * sq)), 6)


def compute_uav_uncertainty_penalty(uav: UavOperationalState, link: PropagationAiState) -> float:
    """Normalized [0, 1] uncertainty penalty reflecting tracking error, lifecycle, and prediction validity."""
    if not uav.available:
        return 1.0
    pos_unc_norm = min(1.0, max(0.0, float(uav.position_std_m) / 10.0))
    lifecycle_pen = {
        "CONFIRMED": 0.0,
        "ONBOARD_ONLY": 0.12,
        "TENTATIVE": 0.25,
        "COASTING": 0.35,
        "STALE": 0.90,
        "UNAVAILABLE": 1.0,
    }.get(uav.lifecycle_state, 0.5)
    age_pen = min(0.35, max(0.0, (uav.telemetry_age_s - 0.5) / 3.0)) if math.isfinite(uav.telemetry_age_s) else 0.5
    pred_unc = 0.0 if link.prediction_valid else 0.12
    raw = 0.45 * pos_unc_norm + 0.35 * lifecycle_pen + 0.20 * age_pen + pred_unc
    return round(float(min(1.0, max(0.0, raw))), 6)


def evaluate_pair_marginal_score(
    *,
    uav: UavOperationalState,
    link: PropagationAiState,
    chosen_beam_idx: int,
    horizon_risk: float,
    horizon_expected_snr_db: Optional[float],
    snapshot: FleetOptimizationSnapshot,
    weights: ObjectiveWeights,
    enable_ml: bool = True,
) -> Dict[str, Any]:
    """Evaluate single-(UAV, gNB, beam) marginal utility, cost, risk, and feasibility."""
    if not uav.available or link.estimated_best_beam_snr_db is None:
        return {
            "net_utility": -10.0,
            "link_utility": 0.0,
            "outage_risk": 1.0,
            "handover_cost": 0.0,
            "predicted_risk": 1.0,
            "instability": 0.0,
            "uncertainty_penalty": 1.0,
            "chosen_beam_idx": uav.serving_beam_idx,
            "chosen_snr_db": None,
            "switching_gnb": False,
            "switching_beam": False,
        }

    b_snrs = link.beam_snrs_db
    b_idx = min(int(chosen_beam_idx), max(0, len(b_snrs) - 1)) if b_snrs else int(link.estimated_best_beam_idx)
    inst_snr = float(b_snrs[b_idx]) if b_snrs else float(link.estimated_best_beam_snr_db)

    switching_gnb = (not uav.is_initial_bootstrap) and (link.gnb_idx != uav.serving_gnb_idx)
    switching_beam = (not uav.is_initial_bootstrap) and (not switching_gnb) and (b_idx != uav.serving_beam_idx)

    # Blend immediate SNR with causally projected SNR when ML/horizon rollout is valid
    if horizon_expected_snr_db is not None and math.isfinite(float(horizon_expected_snr_db)):
        eff_snr = 0.65 * inst_snr + 0.35 * float(horizon_expected_snr_db)
    else:
        eff_snr = inst_snr

    u_link = snr_to_normalized_utility(eff_snr) * float(uav.priority_weight)

    # Continuous outage risk barrier (< 10 dB reactive floor, < 2 dB critical)
    outage_risk = 0.0
    if eff_snr < 10.0:
        outage_risk = min(1.0, (10.0 - eff_snr) / 12.0)
    if not link.geom_los and inst_snr < 12.0:
        outage_risk = max(outage_risk, 0.55)
    if enable_ml and link.prediction_valid and link.predicted_outage_prob is not None:
        outage_risk = max(outage_risk, float(link.predicted_outage_prob))

    pred_risk = 0.0
    if enable_ml and link.prediction_valid:
        blk_p = float(link.predicted_blockage_prob or 0.0)
        deg_p = float(link.predicted_degradation_prob or 0.0)
        conf_w = float(max(0.25, link.prediction_confidence))
        pred_risk = conf_w * (0.60 * blk_p + 0.40 * deg_p)
    pred_risk = max(pred_risk, min(1.0, max(0.0, float(horizon_risk))))

    handover_cost = 0.0
    instability = 0.0
    if switching_gnb:
        handover_cost = snapshot.gnb_switch_cost_db / 16.0
        # Recent switches elevate instability penalty (anti-ping-pong)
        instability = 1.0 if uav.steps_since_gnb_switch < 6 else 0.35
    elif switching_beam:
        handover_cost = snapshot.beam_switch_cost_db / 16.0
        instability = 0.35 if uav.steps_since_beam_switch < 3 else 0.15

    unc_pen = compute_uav_uncertainty_penalty(uav, link)

    net = (
        weights.w1_fleet_link_utility * u_link
        - weights.w3_outage_risk * outage_risk
        - weights.w5_handover_cost * handover_cost
        - weights.w6_predicted_risk * pred_risk
        - weights.w7_allocation_instability * instability
        - weights.w8_uncertainty_penalty * unc_pen
    )

    return {
        "net_utility": round(float(net), 6),
        "link_utility": round(float(u_link), 6),
        "outage_risk": round(float(outage_risk), 6),
        "handover_cost": round(float(handover_cost), 6),
        "predicted_risk": round(float(pred_risk), 6),
        "instability": round(float(instability), 6),
        "uncertainty_penalty": round(float(unc_pen), 6),
        "chosen_beam_idx": int(b_idx),
        "chosen_snr_db": round(float(inst_snr), 4),
        "switching_gnb": switching_gnb,
        "switching_beam": switching_beam,
    }


def evaluate_fleet_objective(
    *,
    snapshot: FleetOptimizationSnapshot,
    assignment: Mapping[str, Tuple[int, int]],  # uav_id -> (gnb_idx, beam_idx)
    horizon_evals: Mapping[Tuple[str, int], Tuple[float, Optional[float]]],  # (uav_id, gnb_idx) -> (horizon_risk, exp_snr_db)
    weights: Optional[ObjectiveWeights] = None,
    enable_ml: bool = True,
) -> ObjectiveBreakdown:
    """Compute exact global fleet objective J over a complete candidate (gNB, beam) assignment."""
    w = weights or ObjectiveWeights()
    n_uav = max(1, len(snapshot.uavs))
    loads = {g.gnb_idx: 0 for g in snapshot.gnbs}
    hard_violations: List[str] = []

    link_utils: List[float] = []
    outage_risks: List[float] = []
    ho_costs: List[float] = []
    pred_risks: List[float] = []
    instab_vals: List[float] = []
    unc_vals: List[float] = []
    per_uav_u: Dict[str, float] = {}
    per_uav_risk: Dict[str, float] = {}

    for uav in snapshot.uavs:
        g_idx, b_idx = assignment.get(uav.uav_id, (uav.serving_gnb_idx, uav.serving_beam_idx))
        g_idx = min(max(0, int(g_idx)), max(0, len(snapshot.gnbs) - 1))
        gnb = snapshot.gnbs[g_idx]
        if not gnb.available and uav.available:
            hard_violations.append(f"{uav.uav_id}->OUTAGE_{gnb.gnb_id}")
        if uav.available:
            loads[g_idx] = loads.get(g_idx, 0) + 1
        if not uav.separation_safe:
            hard_violations.append(f"SEPARATION_UNSAFE_{uav.uav_id}")

        link = snapshot.links[uav.uav_id][g_idx]
        h_risk, h_snr = horizon_evals.get((uav.uav_id, g_idx), (0.0, None))
        pair = evaluate_pair_marginal_score(
            uav=uav,
            link=link,
            chosen_beam_idx=b_idx,
            horizon_risk=h_risk,
            horizon_expected_snr_db=h_snr,
            snapshot=snapshot,
            weights=w,
            enable_ml=enable_ml,
        )
        link_utils.append(pair["link_utility"])
        outage_risks.append(pair["outage_risk"])
        ho_costs.append(pair["handover_cost"])
        pred_risks.append(pair["predicted_risk"])
        instab_vals.append(pair["instability"])
        unc_vals.append(pair["uncertainty_penalty"])
        per_uav_u[uav.uav_id] = round(pair["net_utility"], 5)
        per_uav_risk[uav.uav_id] = round(pair["outage_risk"] + pair["predicted_risk"], 5)

    cap_excess = 0
    for g in snapshot.gnbs:
        if g.available and loads.get(g.gnb_idx, 0) > g.capacity:
            diff = loads[g.gnb_idx] - g.capacity
            cap_excess += diff
            hard_violations.append(f"CAPACITY_EXCEEDED_{g.gnb_id}:{loads[g.gnb_idx]}/{g.capacity}")

    fleet_lu = float(np.mean(link_utils)) if link_utils else 0.0
    worst_lu = float(np.min(link_utils)) if link_utils else 0.0
    jain = compute_jains_fairness_index([max(0.0, u) for u in link_utils])
    mean_out = float(np.mean(outage_risks)) if outage_risks else 0.0
    mean_ho = float(np.mean(ho_costs)) if ho_costs else 0.0
    mean_pred = float(np.mean(pred_risks)) if pred_risks else 0.0
    mean_inst = float(np.mean(instab_vals)) if instab_vals else 0.0
    mean_unc = float(np.mean(unc_vals)) if unc_vals else 0.0
    cap_pen = float(cap_excess) / float(n_uav)

    total_j = (
        w.w1_fleet_link_utility * fleet_lu
        + w.w2_worst_case_utility * worst_lu
        - w.w3_outage_risk * mean_out
        - w.w4_capacity_violation * cap_pen
        - w.w5_handover_cost * mean_ho
        - w.w6_predicted_risk * mean_pred
        - w.w7_allocation_instability * mean_inst
        - w.w8_uncertainty_penalty * mean_unc
        + w.w9_fairness_bonus * jain
    )

    return ObjectiveBreakdown(
        total_objective=round(float(total_j), 6),
        fleet_link_utility=round(fleet_lu, 6),
        worst_case_link_utility=round(worst_lu, 6),
        jains_fairness_index=round(jain, 6),
        mean_outage_risk=round(mean_out, 6),
        capacity_violations=cap_excess,
        capacity_violation_penalty=round(cap_pen, 6),
        mean_handover_cost=round(mean_ho, 6),
        mean_predicted_risk=round(mean_pred, 6),
        allocation_instability=round(mean_inst, 6),
        mean_uncertainty_penalty=round(mean_unc, 6),
        per_uav_utilities=per_uav_u,
        per_uav_risk_penalties=per_uav_risk,
        hard_constraint_violations=tuple(hard_violations),
    )
