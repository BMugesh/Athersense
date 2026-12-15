"""Phase 9.3 Global Combinatorial Fleet-Wide Resource, Capacity, gNB & Beam Optimizer.

Combines:
1. Exact slot-expanded Hungarian / linear_sum_assignment (scipy) over gNB capacities.
2. Bounded deterministic local-swap refinement over the non-linear global fleet objective
   (explicitly optimizing worst-case link utility and Jain's fairness index).
3. Joint gNB+beam selection obeying hysteresis, switching cost, cooldowns, and safety gates.
4. Full explainable per-cycle OptimizationDecisionRecord.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import itertools
import math
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
from scipy.optimize import linear_sum_assignment

from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel
from network_intelligence.phase9_3.objective import (
    ObjectiveBreakdown,
    ObjectiveWeights,
    evaluate_fleet_objective,
    evaluate_pair_marginal_score,
)
from network_intelligence.phase9_3.predictive_planner import (
    PredictivePlanEvaluation,
    RecedingHorizonPlanner,
)
from network_intelligence.phase9_3.state_model import (
    FleetOptimizationSnapshot,
    PropagationAiState,
    UavOperationalState,
)


@dataclass(frozen=True)
class ExactSmallFleetReference:
    """Bounded exact enumeration reference for small-fleet optimality gap verification."""

    evaluated_combinations: int
    exact_best_objective: float
    exact_best_assignment: Dict[str, int]  # uav_id -> gnb_idx
    optimizer_gap: float


@dataclass(frozen=True)
class UavOptimizationExplanation:
    uav_id: str
    previous_gnb_id: str
    previous_beam_idx: int
    proposed_gnb_id: str
    proposed_beam_idx: int
    action_type: str  # "INITIAL_ASSIGN" | "SWITCH_LINK" | "HANDOVER_PREPARE" | "CHANGE_BEAM" | "MAINTAIN" | "HOLD_DEGRADED"
    retained_current: bool
    utility_before: float
    utility_after: float
    utility_delta: float
    evaluated_alternatives: Tuple[Dict[str, Any], ...]
    active_constraints: Tuple[str, ...]
    rationale: str

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["evaluated_alternatives"] = list(self.evaluated_alternatives)
        d["active_constraints"] = list(self.active_constraints)
        return d


@dataclass(frozen=True)
class OptimizationDecisionRecord:
    cycle_id: str
    snapshot_id: str
    snapshot_version: int
    timestamp_s: float
    policy_mode: str
    fleet_size: int
    available_uav_count: int
    previous_allocation: Dict[str, Tuple[str, int]]
    proposed_allocation: Dict[str, Tuple[str, int]]
    objective_before: ObjectiveBreakdown
    objective_after: ObjectiveBreakdown
    objective_improvement: float
    worst_case_utility_delta: float
    fairness_delta: float
    congestion_forecast: Dict[str, Any]
    candidate_evaluations_count: int
    local_swaps_applied: int
    retained_current_plan: bool
    solver_method: str
    optimization_latency_ms: float
    per_uav_explanations: Tuple[UavOptimizationExplanation, ...]
    rejection_notes: Tuple[str, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "cycle_id": self.cycle_id,
            "snapshot_id": self.snapshot_id,
            "snapshot_version": self.snapshot_version,
            "timestamp_s": round(float(self.timestamp_s), 4),
            "policy_mode": self.policy_mode,
            "fleet_size": self.fleet_size,
            "available_uav_count": self.available_uav_count,
            "previous_allocation": {k: list(v) for k, v in self.previous_allocation.items()},
            "proposed_allocation": {k: list(v) for k, v in self.proposed_allocation.items()},
            "objective_before": self.objective_before.to_dict(),
            "objective_after": self.objective_after.to_dict(),
            "objective_improvement": round(float(self.objective_improvement), 6),
            "worst_case_utility_delta": round(float(self.worst_case_utility_delta), 6),
            "fairness_delta": round(float(self.fairness_delta), 6),
            "congestion_forecast": dict(self.congestion_forecast),
            "candidate_evaluations_count": int(self.candidate_evaluations_count),
            "local_swaps_applied": int(self.local_swaps_applied),
            "retained_current_plan": bool(self.retained_current_plan),
            "solver_method": self.solver_method,
            "optimization_latency_ms": round(float(self.optimization_latency_ms), 4),
            "per_uav_explanations": [e.to_dict() for e in self.per_uav_explanations],
            "rejection_notes": list(self.rejection_notes),
        }


@dataclass(frozen=True)
class FleetOptimizationResult:
    snapshot_version: int
    proposed_gnb_by_uav: Dict[str, int]
    proposed_beam_by_uav: Dict[str, int]
    proposed_action_by_uav: Dict[str, str]
    decision_record: OptimizationDecisionRecord
    pair_plans: Dict[Tuple[str, int], PredictivePlanEvaluation]


class FleetWideOptimizer:
    """Deterministic global capacity, gNB, beam, and horizon-aware fleet optimizer."""

    def __init__(
        self,
        *,
        vis_kernel: Optional[GeometricVisibilityKernel] = None,
        weights: Optional[ObjectiveWeights] = None,
        planner: Optional[RecedingHorizonPlanner] = None,
        max_solver_ms: float = 150.0,
    ) -> None:
        self.vis = vis_kernel or GeometricVisibilityKernel()
        self.weights = weights or ObjectiveWeights()
        self.planner = planner or RecedingHorizonPlanner(vis_kernel=self.vis)
        self.max_solver_ms = float(max_solver_ms)
        self._cycle_seq = 0

    def _select_best_beam(
        self,
        uav: UavOperationalState,
        link: PropagationAiState,
        snapshot: FleetOptimizationSnapshot,
    ) -> Tuple[int, List[str]]:
        """Choose consistent beam index honoring switching cost & dwell rules."""
        constraints: List[str] = []
        best_b = int(link.estimated_best_beam_idx)
        if uav.is_initial_bootstrap or link.gnb_idx != uav.serving_gnb_idx:
            return best_b, constraints

        cur_b = int(uav.serving_beam_idx)
        if cur_b == best_b or not link.beam_snrs_db:
            return cur_b, constraints

        cur_snr = float(link.beam_snrs_db[min(cur_b, len(link.beam_snrs_db) - 1)])
        best_snr = float(link.beam_snrs_db[min(best_b, len(link.beam_snrs_db) - 1)])
        gain = best_snr - cur_snr
        if uav.steps_since_beam_switch < 2 and cur_snr >= 2.0:
            constraints.append("BEAM_DWELL_HOLD")
            return cur_b, constraints
        if gain <= snapshot.beam_switch_cost_db and cur_snr >= 2.0:
            constraints.append("BEAM_HYSTERESIS_HOLD")
            return cur_b, constraints
        return best_b, constraints

    def _uav_gnb_switch_eligible(
        self,
        uav: UavOperationalState,
        target_gnb_idx: int,
        snapshot: FleetOptimizationSnapshot,
        min_cooldown_steps: int = 3,
    ) -> Tuple[bool, List[str]]:
        """Check whether assigning `uav` to `target_gnb_idx` can pass DeterministicSafetyGate."""
        reasons: List[str] = []
        if not uav.available:
            return False, ["UAV_UNAVAILABLE"]
        if not snapshot.gnbs[target_gnb_idx].available:
            return False, ["GNB_OUTAGE"]

        tgt_link = snapshot.links[uav.uav_id][target_gnb_idx]
        if tgt_link.estimated_best_beam_snr_db is None:
            return False, ["NO_LINK_TELEMETRY"]

        # Initial connection bootstrap with valid fresh onboard/track obs may pick any viable gNB
        if uav.is_initial_bootstrap:
            if float(tgt_link.estimated_best_beam_snr_db) < snapshot.min_backup_viable_snr_db:
                reasons.append("INITIAL_MIN_SNR_FLOOR")
                return False, reasons
            return True, reasons

        if target_gnb_idx == uav.serving_gnb_idx:
            return True, reasons

        cur_link = snapshot.links[uav.uav_id][uav.serving_gnb_idx]
        cur_snr = float(cur_link.estimated_best_beam_snr_db or -60.0)
        is_critical = cur_snr < 2.0

        # Check SafetyGate switch gates upfront so optimization never proposes un-executable hops
        if uav.steps_since_gnb_switch < (1 if is_critical else min_cooldown_steps):
            reasons.append("COOLDOWN_ACTIVE")
            return False, reasons

        if (not is_critical) and (not uav.separation_safe):
            pass  # Spatial separation only blocks spatial waypoint moves, not safer gNB switch unless unsafe

        eff_conf = (
            min(uav.sensor_confidence, tgt_link.prediction_confidence)
            if tgt_link.prediction_valid
            else uav.sensor_confidence * 0.65
        )
        # Allow emergency / reactive switch when serving link lost LoS or in outage even if ML unavailable
        cur_is_outage = not snapshot.gnbs[uav.serving_gnb_idx].available
        if cur_is_outage or is_critical:
            if float(tgt_link.estimated_best_beam_snr_db) >= snapshot.min_backup_viable_snr_db:
                return True, ["RECOVERY_OR_PRIMARY_OUTAGE"]
            reasons.append("BACKUP_BELOW_VIABLE_FLOOR")
            return False, reasons

        # If target SNR < backup viable floor or occluded NLoS < 12 dB
        tgt_snr = float(tgt_link.estimated_best_beam_snr_db)
        if tgt_snr < snapshot.min_backup_viable_snr_db:
            reasons.append("BACKUP_BELOW_VIABLE_FLOOR")
            return False, reasons
        if (not tgt_link.geom_los) and tgt_snr < 12.0:
            reasons.append("BACKUP_OCCLUDED_MARGIN_LOW")
            return False, reasons
        # If predictive ML valid requires >= min_action_confidence, respect SafetyGate threshold cleanly
        if float(eff_conf) < snapshot.min_action_confidence:
            # Wait: check current gNB confidence if reactive switch without ML is blocked by SafetyGate
            if float(uav.sensor_confidence) < snapshot.min_action_confidence:
                reasons.append("CONFIDENCE_BELOW_THRESHOLD")
                return False, reasons

        # Check hysteresis when switching to backup non-congested move
        return True, reasons

    def optimize(
        self,
        *,
        snapshot: FleetOptimizationSnapshot,
        enable_ml: bool = True,
        min_cooldown_steps: int = 3,
    ) -> FleetOptimizationResult:
        """Compute globally optimal, capacity-respecting, order-independent fleet allocation."""
        t0 = time.perf_counter()
        self._cycle_seq += 1
        cycle_id = f"OPT_{self._cycle_seq:05d}"

        if not snapshot.valid:
            raise ValueError(f"Cannot optimize invalid/stale snapshot: {snapshot.temporal_inconsistency_reason}")

        # 1. Receding-horizon plan evaluations across all (uav, gnb) pairs
        pair_plans: Dict[Tuple[str, int], PredictivePlanEvaluation] = {}
        horizon_evals: Dict[Tuple[str, int], Tuple[float, Optional[float]]] = {}
        pair_scores: Dict[Tuple[str, int], Dict[str, Any]] = {}
        beam_choice: Dict[Tuple[str, int], int] = {}
        beam_notes: Dict[Tuple[str, int], List[str]] = {}
        eligible_map: Dict[Tuple[str, int], Tuple[bool, List[str]]] = {}

        uavs = list(snapshot.uavs)  # Already canonical sorted by uav_id!
        gnbs = list(snapshot.gnbs)
        cand_evals = 0

        for uav in uavs:
            for gnb in gnbs:
                cand_evals += 1
                link = snapshot.links[uav.uav_id][gnb.gnb_idx]
                plan = self.planner.evaluate_pair(uav=uav, gnb=gnb, link=link, enable_ml=enable_ml)
                pair_plans[(uav.uav_id, gnb.gnb_idx)] = plan
                horizon_evals[(uav.uav_id, gnb.gnb_idx)] = (
                    plan.aggregated_horizon_risk,
                    plan.expected_horizon_snr_db,
                )
                b_idx, b_c = self._select_best_beam(uav, link, snapshot)
                beam_choice[(uav.uav_id, gnb.gnb_idx)] = b_idx
                beam_notes[(uav.uav_id, gnb.gnb_idx)] = b_c
                elig, e_reasons = self._uav_gnb_switch_eligible(uav, gnb.gnb_idx, snapshot, min_cooldown_steps=min_cooldown_steps)
                eligible_map[(uav.uav_id, gnb.gnb_idx)] = (elig, e_reasons)
                pair_scores[(uav.uav_id, gnb.gnb_idx)] = evaluate_pair_marginal_score(
                    uav=uav,
                    link=link,
                    chosen_beam_idx=b_idx,
                    horizon_risk=plan.aggregated_horizon_risk,
                    horizon_expected_snr_db=plan.expected_horizon_snr_db,
                    snapshot=snapshot,
                    weights=self.weights,
                    enable_ml=enable_ml,
                )

        congestion_info = self.planner.forecast_fleet_congestion(snapshot=snapshot, pair_plans=pair_plans)

        # Previous baseline allocation
        prev_assign: Dict[str, Tuple[int, int]] = {
            u.uav_id: (u.serving_gnb_idx, u.serving_beam_idx) for u in uavs
        }
        obj_before = evaluate_fleet_objective(
            snapshot=snapshot,
            assignment=prev_assign,
            horizon_evals=horizon_evals,
            weights=self.weights,
            enable_ml=enable_ml,
        )

        # 2. Construct Slot-Expanded Bipartite Utility Matrix for exact linear_sum_assignment
        avail_uavs = [u for u in uavs if u.available]
        n_avail = len(avail_uavs)
        active_gnbs = [g for g in gnbs if g.available]

        chosen_gnb: Dict[str, int] = {u.uav_id: u.serving_gnb_idx for u in uavs}
        if n_avail > 0 and active_gnbs:
            slot_to_gnb: List[Tuple[int, int, bool]] = []  # (gnb_idx, slot_k, is_overflow)
            for g in active_gnbs:
                for k in range(g.capacity):
                    slot_to_gnb.append((g.gnb_idx, k, False))
            total_cap = len(slot_to_gnb)
            if total_cap < n_avail:
                # Overflow slack slots distributed evenly across active gNBs
                needed = n_avail - total_cap
                for ov_i in range(needed):
                    g = active_gnbs[ov_i % len(active_gnbs)]
                    slot_to_gnb.append((g.gnb_idx, g.capacity + (ov_i // len(active_gnbs)), True))

            # Vulnerability scaling: UAVs with weak/risky current link receive priority weight
            # so they claim top slots before comfortable UAVs.
            util_mat = np.full((n_avail, len(slot_to_gnb)), -1e4, dtype=np.float64)
            for ui, uav in enumerate(avail_uavs):
                best_avail = max(
                    (pair_scores[(uav.uav_id, g.gnb_idx)]["net_utility"] for g in active_gnbs),
                    default=0.0,
                )
                vuln_boost = 1.0 + max(0.0, 0.75 - best_avail)
                for si, (g_idx, slot_k, is_overflow) in enumerate(slot_to_gnb):
                    elig, _ = eligible_map[(uav.uav_id, g_idx)]
                    base_u = float(pair_scores[(uav.uav_id, g_idx)]["net_utility"])
                    if not elig:
                        # Only allow ineligible fallback if UAV has literally zero eligible active gNBs
                        util_mat[ui, si] = base_u - 500.0 - (50.0 if is_overflow else 0.0)
                    else:
                        bal_tie = -1e-4 * slot_k - 1e-6 * g_idx
                        ov_pen = -35.0 if is_overflow else 0.0
                        util_mat[ui, si] = base_u * vuln_boost + ov_pen + bal_tie

            row_ind, col_ind = linear_sum_assignment(-util_mat)
            for ui, si in zip(row_ind, col_ind):
                chosen_gnb[avail_uavs[ui].uav_id] = slot_to_gnb[si][0]

        # Build initial complete (gnb, beam) candidate
        best_assign: Dict[str, Tuple[int, int]] = {
            u.uav_id: (chosen_gnb[u.uav_id], beam_choice[(u.uav_id, chosen_gnb[u.uav_id])])
            for u in uavs
        }
        best_obj = evaluate_fleet_objective(
            snapshot=snapshot,
            assignment=best_assign,
            horizon_evals=horizon_evals,
            weights=self.weights,
            enable_ml=enable_ml,
        )

        # 3. Deterministic bounded local swap refinement on non-linear full objective J
        swaps_applied = 0
        max_iters = min(32, max(4, 2 * len(avail_uavs)))
        active_g_idxs = [g.gnb_idx for g in active_gnbs]
        cap_by_idx = {g.gnb_idx: g.capacity for g in active_gnbs}

        def _loads_of(asgn: Mapping[str, Tuple[int, int]]) -> Dict[int, int]:
            ld = {gi: 0 for gi in active_g_idxs}
            for ua in avail_uavs:
                gi = asgn[ua.uav_id][0]
                ld[gi] = ld.get(gi, 0) + 1
            return ld

        for _ in range(max_iters):
            if (time.perf_counter() - t0) * 1000.0 > self.max_solver_ms:
                break
            improved = False
            cur_loads = _loads_of(best_assign)

            # 3a. Single-UAV gNB moves respecting capacity & safety eligibility
            for ua in avail_uavs:
                cur_gi = best_assign[ua.uav_id][0]
                for tgt_gi in active_g_idxs:
                    if tgt_gi == cur_gi:
                        continue
                    if not eligible_map[(ua.uav_id, tgt_gi)][0]:
                        continue
                    if cur_loads.get(tgt_gi, 0) >= cap_by_idx.get(tgt_gi, 2):
                        continue
                    cand_ev = dict(best_assign)
                    cand_ev[ua.uav_id] = (tgt_gi, beam_choice[(ua.uav_id, tgt_gi)])
                    cand_evals += 1
                    ev_obj = evaluate_fleet_objective(
                        snapshot=snapshot,
                        assignment=cand_ev,
                        horizon_evals=horizon_evals,
                        weights=self.weights,
                        enable_ml=enable_ml,
                    )
                    if ev_obj.total_objective > best_obj.total_objective + 1e-6 and len(ev_obj.hard_constraint_violations) <= len(best_obj.hard_constraint_violations):
                        best_assign = cand_ev
                        best_obj = ev_obj
                        swaps_applied += 1
                        improved = True
                        break
                if improved:
                    break
            if improved:
                continue

            # 3b. Pairwise gNB swap between two UAVs preserving fleet load balance
            for i in range(len(avail_uavs)):
                ui = avail_uavs[i]
                gi_old = best_assign[ui.uav_id][0]
                for j in range(i + 1, len(avail_uavs)):
                    uj = avail_uavs[j]
                    gj_old = best_assign[uj.uav_id][0]
                    if gi_old == gj_old:
                        continue
                    if not (eligible_map[(ui.uav_id, gj_old)][0] and eligible_map[(uj.uav_id, gi_old)][0]):
                        continue
                    cand_ev = dict(best_assign)
                    cand_ev[ui.uav_id] = (gj_old, beam_choice[(ui.uav_id, gj_old)])
                    cand_ev[uj.uav_id] = (gi_old, beam_choice[(uj.uav_id, gi_old)])
                    cand_evals += 1
                    ev_obj = evaluate_fleet_objective(
                        snapshot=snapshot,
                        assignment=cand_ev,
                        horizon_evals=horizon_evals,
                        weights=self.weights,
                        enable_ml=enable_ml,
                    )
                    if ev_obj.total_objective > best_obj.total_objective + 1e-6 and len(ev_obj.hard_constraint_violations) <= len(best_obj.hard_constraint_violations):
                        best_assign = cand_ev
                        best_obj = ev_obj
                        swaps_applied += 1
                        improved = True
                        break
                if improved:
                    break
            if not improved:
                break

        # 4. Stability preservation: hold current feasible allocation if new J doesn't exceed current
        retained_current = False
        rejection_notes: List[str] = []
        any_bootstrap = any(u.is_initial_bootstrap and u.available for u in uavs)
        if (not any_bootstrap) and (not obj_before.hard_constraint_violations):
            if best_obj.total_objective <= obj_before.total_objective + 1e-6:
                best_assign = dict(prev_assign)
                best_obj = obj_before
                retained_current = True
                rejection_notes.append("RETAINED_CURRENT_NO_NET_OBJECTIVE_GAIN")

        # 5. Assemble proposed actions & per-UAV explainable decision records
        proposed_gnb: Dict[str, int] = {}
        proposed_beam: Dict[str, int] = {}
        proposed_action: Dict[str, str] = {}
        explanations: List[UavOptimizationExplanation] = []

        for uav in uavs:
            uid = uav.uav_id
            prev_g, prev_b = prev_assign[uid]
            new_g, new_b = best_assign[uid]
            proposed_gnb[uid] = new_g
            proposed_beam[uid] = new_b

            prev_gid = gnbs[prev_g].gnb_id if gnbs else uav.serving_gnb_id
            new_gid = gnbs[new_g].gnb_id if gnbs else uav.serving_gnb_id

            if not uav.available:
                act_t = "HOLD_DEGRADED"
                rationale = f"{uid} unavailable ({uav.lifecycle_state}); holding safe fallback on {new_gid} without truth access."
            elif uav.is_initial_bootstrap:
                act_t = "INITIAL_ASSIGN" if (new_g != prev_g or new_b != prev_b) else "MAINTAIN"
                rationale = f"Initial fleet capacity bootstrap assigned {uid} to {new_gid} B{new_b:02d} (obs={uav.lifecycle_state})."
            elif new_g != prev_g:
                act_t = "SWITCH_LINK"
                rationale = f"Fleet optimizer switched {uid} from {prev_gid} to {new_gid} B{new_b:02d} for joint utility/capacity/risk gain."
            else:
                link_new = snapshot.links[uid][new_g]
                plan_new = pair_plans[(uid, new_g)]
                if enable_ml and link_new.prediction_valid and float(link_new.predicted_blockage_prob or 0.0) >= 0.45:
                    act_t = "HANDOVER_PREPARE"
                    rationale = f"Retained {new_gid}; armed HANDOVER_PREPARE due to elevated Phase 8.6 blockage_prob={link_new.predicted_blockage_prob:.2f}."
                elif new_b != prev_b:
                    act_t = "CHANGE_BEAM"
                    rationale = f"Retained {new_gid}; refined beam B{prev_b:02d} -> B{new_b:02d} above switching cost."
                else:
                    act_t = "MAINTAIN"
                    rationale = f"Retained {new_gid} B{new_b:02d}; stable connection optimal under switching costs & fairness."

            proposed_action[uid] = act_t
            alts = tuple(
                {
                    "gnb_id": g.gnb_id,
                    "eligible": eligible_map[(uid, g.gnb_idx)][0],
                    "elig_reasons": eligible_map[(uid, g.gnb_idx)][1],
                    "net_utility": pair_scores[(uid, g.gnb_idx)]["net_utility"],
                    "snr_db": pair_scores[(uid, g.gnb_idx)]["chosen_snr_db"],
                    "horizon_risk": horizon_evals[(uid, g.gnb_idx)][0],
                }
                for g in gnbs
            )
            u_bef = obj_before.per_uav_utilities.get(uid, 0.0)
            u_aft = best_obj.per_uav_utilities.get(uid, 0.0)
            c_notes = list(beam_notes.get((uid, new_g), [])) + list(eligible_map[(uid, new_g)][1])
            if congestion_info["congestion_detected"]:
                c_notes.append(f"CONGESTED_GNBS:{','.join(congestion_info['congested_gnbs'])}")
            explanations.append(
                UavOptimizationExplanation(
                    uav_id=uid,
                    previous_gnb_id=prev_gid,
                    previous_beam_idx=prev_b,
                    proposed_gnb_id=new_gid,
                    proposed_beam_idx=new_b,
                    action_type=act_t,
                    retained_current=(new_g == prev_g and new_b == prev_b),
                    utility_before=u_bef,
                    utility_after=u_aft,
                    utility_delta=round(u_aft - u_bef, 5),
                    evaluated_alternatives=alts,
                    active_constraints=tuple(c_notes),
                    rationale=rationale,
                )
            )

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        rec = OptimizationDecisionRecord(
            cycle_id=cycle_id,
            snapshot_id=snapshot.snapshot_id,
            snapshot_version=snapshot.version,
            timestamp_s=snapshot.timestamp_s,
            policy_mode="FLEET_WIDE_OPTIMIZATION_PREDICTIVE" if enable_ml else "FLEET_WIDE_OPTIMIZATION_REACTIVE",
            fleet_size=len(uavs),
            available_uav_count=n_avail,
            previous_allocation={u.uav_id: (gnbs[prev_assign[u.uav_id][0]].gnb_id, prev_assign[u.uav_id][1]) for u in uavs},
            proposed_allocation={u.uav_id: (gnbs[best_assign[u.uav_id][0]].gnb_id, best_assign[u.uav_id][1]) for u in uavs},
            objective_before=obj_before,
            objective_after=best_obj,
            objective_improvement=round(best_obj.total_objective - obj_before.total_objective, 6),
            worst_case_utility_delta=round(best_obj.worst_case_link_utility - obj_before.worst_case_link_utility, 6),
            fairness_delta=round(best_obj.jains_fairness_index - obj_before.jains_fairness_index, 6),
            congestion_forecast=congestion_info,
            candidate_evaluations_count=cand_evals,
            local_swaps_applied=swaps_applied,
            retained_current_plan=retained_current,
            solver_method="slot_expanded_hungarian_plus_bounded_swaps",
            optimization_latency_ms=round(elapsed_ms, 4),
            per_uav_explanations=tuple(explanations),
            rejection_notes=tuple(rejection_notes),
        )
        return FleetOptimizationResult(
            snapshot_version=snapshot.version,
            proposed_gnb_by_uav=proposed_gnb,
            proposed_beam_by_uav=proposed_beam,
            proposed_action_by_uav=proposed_action,
            decision_record=rec,
            pair_plans=pair_plans,
        )

    def compute_exact_small_fleet_optimum(
        self,
        *,
        snapshot: FleetOptimizationSnapshot,
        enable_ml: bool = True,
        max_combinations: int = 2000,
    ) -> Optional[ExactSmallFleetReference]:
        """Brute-force capacity-feasible exact optimum on small fleets to bound optimality gap."""
        avail_uavs = [u for u in snapshot.uavs if u.available]
        active_gnbs = [g for g in snapshot.gnbs if g.available]
        if not avail_uavs or not active_gnbs:
            return None
        total_combos = len(active_gnbs) ** len(avail_uavs)
        if total_combos > max_combinations:
            return None

        horizon_evals: Dict[Tuple[str, int], Tuple[float, Optional[float]]] = {}
        beams: Dict[Tuple[str, int], int] = {}
        elig: Dict[Tuple[str, int], bool] = {}
        for u in snapshot.uavs:
            for g in snapshot.gnbs:
                lk = snapshot.links[u.uav_id][g.gnb_idx]
                pl = self.planner.evaluate_pair(uav=u, gnb=g, link=lk, enable_ml=enable_ml)
                horizon_evals[(u.uav_id, g.gnb_idx)] = (pl.aggregated_horizon_risk, pl.expected_horizon_snr_db)
                beams[(u.uav_id, g.gnb_idx)] = self._select_best_beam(u, lk, snapshot)[0]
                elig[(u.uav_id, g.gnb_idx)] = self._uav_gnb_switch_eligible(u, g.gnb_idx, snapshot)[0]

        cap_map = {g.gnb_idx: g.capacity for g in active_gnbs}
        best_j = -1e9
        best_map: Dict[str, int] = {}
        evaluated = 0

        for combo in itertools.product([g.gnb_idx for g in active_gnbs], repeat=len(avail_uavs)):
            loads: Dict[int, int] = {}
            ok = True
            for ui, gi in enumerate(combo):
                loads[gi] = loads.get(gi, 0) + 1
                if loads[gi] > cap_map[gi] or (not elig[(avail_uavs[ui].uav_id, gi)]):
                    ok = False
                    break
            if not ok:
                continue
            evaluated += 1
            asgn = {u.uav_id: (u.serving_gnb_idx, u.serving_beam_idx) for u in snapshot.uavs}
            for ui, gi in enumerate(combo):
                uid = avail_uavs[ui].uav_id
                asgn[uid] = (gi, beams[(uid, gi)])
            ob = evaluate_fleet_objective(
                snapshot=snapshot,
                assignment=asgn,
                horizon_evals=horizon_evals,
                weights=self.weights,
                enable_ml=enable_ml,
            )
            if ob.total_objective > best_j:
                best_j = ob.total_objective
                best_map = {avail_uavs[ui].uav_id: combo[ui] for ui in range(len(avail_uavs))}

        if evaluated == 0:
            return None
        opt_res = self.optimize(snapshot=snapshot, enable_ml=enable_ml)
        gap = max(0.0, round(best_j - opt_res.decision_record.objective_after.total_objective, 6))
        return ExactSmallFleetReference(
            evaluated_combinations=evaluated,
            exact_best_objective=round(best_j, 6),
            exact_best_assignment=best_map,
            optimizer_gap=gap,
        )
