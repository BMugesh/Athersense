"""Phase 9.4 Controlled Policy Runners, Ablations & Audit Tracing (Stages C, F, G, I).

Provides fair, side-by-side policy and ablation execution using the authoritative
Phase 8.6-9.3.3 modules while enforcing strict ground-truth separation.
"""

from __future__ import annotations

from dataclasses import dataclass, replace as dc_replace
import math
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from controller.beam_manager import BeamCodebook
from controller.link_manager import VALID_ACTIONS, LinkManager
from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, ReflectionKernel
from network_intelligence.phase8_5.propagation.geometric_link_estimator import (
    estimate_geometric_link_for_gnb,
)
from network_intelligence.phase8_5.session.entity_controller import InteractiveEntityController
from network_intelligence.phase8_6.predictive_models import CausalPropagationPredictor
from network_intelligence.phase8_6.safety_gate import DeterministicSafetyGate, SafetyPolicyConfig
from network_intelligence.phase8_8.multi_drone_network import MultiDroneNetworkSession  # avoid phase9_2<->8_8 cycle
from network_intelligence.phase8_8.multi_node_isac import CovarianceAwareMultiNodeFusion
from network_intelligence.phase9_2.cooperative_coordinator import (
    CooperativeAllocationDecision,
    UavAllocationAction,
)
from network_intelligence.phase9_2.cooperative_fusion import (
    CooperativeTrackFusionEngine,
    TrackLifecycleState,
)
from network_intelligence.phase9_2.evaluation_harness import (
    OracleReferenceAllocator,
    evaluate_fusion_and_network_against_truth,
)
from network_intelligence.phase9_2.sensor_to_track import SensorToTrackPipeline
from network_intelligence.phase9_3.fleet_optimizer import (
    FleetOptimizationResult,
    FleetWideOptimizer,
    OptimizationDecisionRecord,
    UavOptimizationExplanation,
)
from network_intelligence.phase9_3.objective import (
    ObjectiveWeights,
    compute_jains_fairness_index,
    evaluate_fleet_objective,
    snr_to_normalized_utility,
)
from network_intelligence.phase9_3.orchestrator import Phase93NetworkOrchestrator
from network_intelligence.phase9_3.predictive_planner import PredictivePlanEvaluation, RecedingHorizonPlanner
from network_intelligence.phase9_3.state_model import FleetOptimizationSnapshot
from network_intelligence.phase9_3_1.accelerated_orchestrator import AcceleratedPhase93Orchestrator
from network_intelligence.phase9_3_2.fast_geometry import AcceleratedGeometryEngine
from network_intelligence.phase9_3_2.phase9_3_2_pipeline import Phase932RealTimePipeline
from network_intelligence.phase9_4.metrics import (
    Phase94DecisionTraceRecord,
    evaluate_causal_prediction_accuracy,
)
from network_intelligence.phase9_4.scenarios import (
    DynamicObstacleVisibilityKernel,
    Phase94ScenarioSpec,
    build_scenario_spec,
)
from simulation.simulation_config import LinkBudgetConfig

COMPARISON_POLICIES: Tuple[str, ...] = (
    "STATIC_ALLOCATION",
    "REACTIVE_SELECTION",
    "GREEDY_ALLOCATION",
    "COOPERATIVE_REACTIVE",
    "PREDICTIVE_NON_COOPERATIVE",
    "FULL_AETHERSENSE",
)

ABLATION_VARIANTS: Tuple[str, ...] = (
    "FULL_AETHERSENSE",
    "ABL_NO_COOP_FUSION",
    "ABL_NO_ML_PREDICTION",
    "ABL_NO_GLOBAL_OPT",
    "ABL_NO_HORIZON",
    "ABL_NO_UNCERTAINTY_PENALTY",
    "ABL_NO_COUNTERFACTUAL_VERIFIER",
    "ABL_UNACCELERATED",
)

ALL_POLICY_AND_ABLATION_IDS: Tuple[str, ...] = tuple(
    dict.fromkeys([*COMPARISON_POLICIES, *ABLATION_VARIANTS])
)


class _GeomEngineVisProxy:
    """Bit-exact cached GeometricVisibilityKernel proxy using AcceleratedGeometryEngine."""

    def __init__(self, geom_engine: AcceleratedGeometryEngine) -> None:
        self._geom = geom_engine

    @property
    def model(self) -> Any:
        return self._geom.vis.model

    @property
    def geometry_version(self) -> str:
        return self._geom.vis.geometry_version

    def check_visibility(
        self,
        source_id: str,
        source_pos: Optional[Sequence[float]],
        target_id: str,
        target_pos: Optional[Sequence[float]],
        ignore_building_id: Optional[str] = None,
    ) -> Any:
        if ignore_building_id is not None or source_pos is None or target_pos is None:
            return self._geom.vis.check_visibility(
                source_id, source_pos, target_id, target_pos, ignore_building_id=ignore_building_id
            )
        return self._geom.check_visibility_fast(source_id, source_pos, target_id, target_pos)


class _MyopicSequentialOptimizer(FleetWideOptimizer):
    """Fair local/sequential optimizer for non-global-optimization comparison policies.

    Shares identical beam selection, safety-gate eligibility, and evaluation telemetry,
    but selects per-UAV assignments myopically without Hungarian matching, local swaps,
    receding-horizon lookahead, or worst-case/Jain fleet fairness optimization.
    """

    def __init__(
        self,
        *,
        vis_kernel: GeometricVisibilityKernel,
        weights: ObjectiveWeights,
        planner: RecedingHorizonPlanner,
        capacity_aware: bool,
        use_ml_risk: bool,
        policy_label: str,
    ) -> None:
        super().__init__(vis_kernel=vis_kernel, weights=weights, planner=planner)
        self.capacity_aware = bool(capacity_aware)
        self.use_ml_risk = bool(use_ml_risk)
        self.policy_label = str(policy_label)

    def optimize(
        self,
        *,
        snapshot: FleetOptimizationSnapshot,
        enable_ml: bool = True,
        min_cooldown_steps: int = 3,
    ) -> FleetOptimizationResult:
        t0 = time.perf_counter()
        self._cycle_seq += 1
        cycle_id = f"MYOP_{self._cycle_seq:05d}"
        uavs = list(snapshot.uavs)
        gnbs = list(snapshot.gnbs)
        n_avail = sum(1 for u in uavs if u.available)
        prev_assign: Dict[str, Tuple[int, int]] = {u.uav_id: (u.serving_gnb_idx, u.serving_beam_idx) for u in uavs}
        horizon_evals: Dict[Tuple[str, int], Tuple[float, Optional[float]]] = {}
        pair_plans: Dict[Tuple[str, int], PredictivePlanEvaluation] = {}
        beam_choice: Dict[Tuple[str, int], int] = {}
        eligible_map: Dict[Tuple[str, int], Tuple[bool, List[str]]] = {}
        local_scores: Dict[Tuple[str, int], float] = {}

        for uav in uavs:
            for gnb in gnbs:
                link = snapshot.links[uav.uav_id][gnb.gnb_idx]
                b_idx, _ = self._select_best_beam(uav, link, snapshot)
                beam_choice[(uav.uav_id, gnb.gnb_idx)] = b_idx
                elig, e_reasons = self._uav_gnb_switch_eligible(uav, gnb.gnb_idx, snapshot, min_cooldown_steps=min_cooldown_steps)
                eligible_map[(uav.uav_id, gnb.gnb_idx)] = (elig, e_reasons)

                snr_db = float(link.estimated_best_beam_snr_db if link.estimated_best_beam_snr_db is not None else -60.0)
                score = snr_db
                if gnb.gnb_idx == uav.serving_gnb_idx:
                    score += snapshot.handover_hysteresis_db
                else:
                    score -= snapshot.gnb_switch_cost_db
                blk = float(link.predicted_blockage_prob or 0.0) if (self.use_ml_risk and enable_ml and link.prediction_valid) else 0.0
                deg = float(link.predicted_degradation_prob or 0.0) if (self.use_ml_risk and enable_ml and link.prediction_valid) else 0.0
                if self.use_ml_risk and enable_ml and link.prediction_valid:
                    score -= 10.0 * max(0.0, blk - 0.35) + 6.0 * max(0.0, deg - 0.45)

                local_scores[(uav.uav_id, gnb.gnb_idx)] = score
                horizon_evals[(uav.uav_id, gnb.gnb_idx)] = (0.60 * blk + 0.40 * deg, link.predicted_snr_1s_db)

        obj_before = evaluate_fleet_objective(
            snapshot=snapshot,
            assignment=prev_assign,
            horizon_evals=horizon_evals,
            weights=self.weights,
            enable_ml=(self.use_ml_risk and enable_ml),
        )

        loads = {g.gnb_idx: 0 for g in gnbs}
        caps = {g.gnb_idx: max(1, int(g.capacity)) for g in gnbs}
        active_idxs = [g.gnb_idx for g in gnbs if g.available]
        chosen_assign: Dict[str, Tuple[int, int]] = {}

        for uav in uavs:
            if not uav.available or not active_idxs:
                chosen_assign[uav.uav_id] = prev_assign[uav.uav_id]
                loads[chosen_assign[uav.uav_id][0]] = loads.get(chosen_assign[uav.uav_id][0], 0) + 1
                continue

            cands = sorted(active_idxs, key=lambda gi: local_scores[(uav.uav_id, gi)], reverse=True)
            picked = None
            for gi in cands:
                elig, _ = eligible_map[(uav.uav_id, gi)]
                if not elig:
                    continue
                if self.capacity_aware and loads.get(gi, 0) >= caps.get(gi, 2):
                    continue
                picked = gi
                break
            if picked is None:
                elig_any = [gi for gi in cands if eligible_map[(uav.uav_id, gi)][0]]
                picked = elig_any[0] if elig_any else (uav.serving_gnb_idx if uav.serving_gnb_idx in active_idxs else active_idxs[0])

            loads[picked] = loads.get(picked, 0) + 1
            chosen_assign[uav.uav_id] = (picked, beam_choice[(uav.uav_id, picked)])

        obj_after = evaluate_fleet_objective(
            snapshot=snapshot,
            assignment=chosen_assign,
            horizon_evals=horizon_evals,
            weights=self.weights,
            enable_ml=(self.use_ml_risk and enable_ml),
        )

        proposed_gnb = {u.uav_id: chosen_assign[u.uav_id][0] for u in uavs}
        proposed_beam = {u.uav_id: chosen_assign[u.uav_id][1] for u in uavs}
        proposed_action: Dict[str, str] = {}
        explanations: List[UavOptimizationExplanation] = []

        for uav in uavs:
            uid = uav.uav_id
            prev_g, prev_b = prev_assign[uid]
            new_g, new_b = chosen_assign[uid]
            prev_gid = gnbs[prev_g].gnb_id if gnbs else uav.serving_gnb_id
            new_gid = gnbs[new_g].gnb_id if gnbs else uav.serving_gnb_id
            if not uav.available:
                act_t = "HOLD_DEGRADED"
            elif uav.is_initial_bootstrap:
                act_t = "INITIAL_ASSIGN" if (new_g != prev_g or new_b != prev_b) else "MAINTAIN"
            elif new_g != prev_g:
                act_t = "SWITCH_LINK"
            elif new_b != prev_b:
                act_t = "CHANGE_BEAM"
            else:
                act_t = "MAINTAIN"
            proposed_action[uid] = act_t
            u_bef = obj_before.per_uav_utilities.get(uid, 0.0)
            u_aft = obj_after.per_uav_utilities.get(uid, 0.0)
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
                    evaluated_alternatives=tuple(
                        {
                            "gnb_id": g.gnb_id,
                            "eligible": eligible_map[(uid, g.gnb_idx)][0],
                            "local_score": round(local_scores[(uid, g.gnb_idx)], 3),
                        }
                        for g in gnbs
                    ),
                    active_constraints=tuple(eligible_map[(uid, new_g)][1]),
                    rationale=f"{self.policy_label}: {act_t} -> {new_gid} B{new_b:02d}",
                )
            )

        rec = OptimizationDecisionRecord(
            cycle_id=cycle_id,
            snapshot_id=snapshot.snapshot_id,
            snapshot_version=snapshot.version,
            timestamp_s=snapshot.timestamp_s,
            policy_mode=self.policy_label,
            fleet_size=len(uavs),
            available_uav_count=n_avail,
            previous_allocation={u.uav_id: (gnbs[prev_assign[u.uav_id][0]].gnb_id, prev_assign[u.uav_id][1]) for u in uavs},
            proposed_allocation={u.uav_id: (gnbs[chosen_assign[u.uav_id][0]].gnb_id, chosen_assign[u.uav_id][1]) for u in uavs},
            objective_before=obj_before,
            objective_after=obj_after,
            objective_improvement=round(obj_after.total_objective - obj_before.total_objective, 6),
            worst_case_utility_delta=round(obj_after.worst_case_link_utility - obj_before.worst_case_link_utility, 6),
            fairness_delta=round(obj_after.jains_fairness_index - obj_before.jains_fairness_index, 6),
            congestion_forecast={"congestion_detected": False, "congested_gnbs": []},
            candidate_evaluations_count=len(uavs) * len(gnbs),
            local_swaps_applied=0,
            retained_current_plan=(chosen_assign == prev_assign),
            solver_method=self.policy_label.lower(),
            optimization_latency_ms=round((time.perf_counter() - t0) * 1000.0, 4),
            per_uav_explanations=tuple(explanations),
        )
        return FleetOptimizationResult(
            snapshot_version=snapshot.version,
            proposed_gnb_by_uav=proposed_gnb,
            proposed_beam_by_uav=proposed_beam,
            proposed_action_by_uav=proposed_action,
            decision_record=rec,
            pair_plans=pair_plans,
        )


@dataclass
class SharedPhase94Kernels:
    """Reusable immutable/stateless kernels shared safely across episodes in a process."""

    base_vis: GeometricVisibilityKernel
    base_refl: ReflectionKernel
    codebook: BeamCodebook
    predictor: CausalPropagationPredictor
    link_budget: LinkBudgetConfig
    eval_geom: AcceleratedGeometryEngine  # Strictly offline evaluation cache (static geometry)

    @classmethod
    def create_default(cls) -> "SharedPhase94Kernels":
        vis = GeometricVisibilityKernel()
        refl = ReflectionKernel(vis)
        return cls(
            base_vis=vis,
            base_refl=refl,
            codebook=BeamCodebook(),
            predictor=CausalPropagationPredictor(),
            link_budget=LinkBudgetConfig(),
            eval_geom=AcceleratedGeometryEngine(vis_kernel=vis, refl_kernel=refl, max_vis_cache=2048, max_refl_cache=512),
        )


def _step_static_allocation(
    *,
    timestamp_s: float,
    registered_uav_ids: Sequence[str],
    uav_states_map: Dict[str, Any],
    gnb_list: Sequence[Dict[str, Any]],
    vis: GeometricVisibilityKernel,
    refl: ReflectionKernel,
    codebook: BeamCodebook,
    link_budget: LinkBudgetConfig,
    static_link_mgrs: Dict[str, Tuple[LinkManager, Any]],
    safety_gate: DeterministicSafetyGate,
    step_idx: int,
) -> CooperativeAllocationDecision:
    """Policy 1: Fixed gNB assignment (gNB_primary, idx=0) with local beam alignment only."""
    actions: List[UavAllocationAction] = []
    loads: Dict[str, int] = {str(g["gnb_id"]): 0 for g in gnb_list}
    gid0 = str(gnb_list[0]["gnb_id"])
    g0_pos = gnb_list[0]["position"]
    g0_active = str(gnb_list[0].get("health", "ONLINE")) != "OUTAGE" and bool(gnb_list[0].get("available", True))

    for uid in registered_uav_ids:
        lm, ls = static_link_mgrs[uid]
        est = uav_states_map.get(uid)
        pos = est["position_m"] if est and est.get("available") else None
        vel = est["velocity_mps"] if est and est.get("available") else (0.0, 0.0, 0.0)
        conf = float(est.get("confidence", 0.0)) if est and est.get("available") else 0.0

        if not g0_active or pos is None:
            best_b = int(ls.serving_beam_idx)
            est_snr = -60.0 if not g0_active else None
            dec = safety_gate.evaluate(
                proposed_action="MAINTAIN",
                target_gnb_idx=0,
                target_beam_idx=best_b,
                link_state=ls,
                link_manager=lm,
                cur_snr_db=est_snr if est_snr is not None else -30.0,
                target_snr_db=est_snr if est_snr is not None else -30.0,
                prediction_confidence=max(conf, 0.70) if pos is not None else 0.0,
                backup_los_viable=True,
                primary_los_viable=False,
                primary_best_snr_db=est_snr,
                comm_stale=(pos is None),
                prediction_valid=True,
            )
            action_name = dec.approved_action if dec.approved_action in VALID_ACTIONS else "MAINTAIN"
        else:
            vr = vis.check_visibility(gid0, g0_pos, uid, pos)
            refls = refl.generate_candidates(gid0, g0_pos, uid, pos, max_candidates=2) if str(vr.status.value) != "LOS" else ()
            lk0 = estimate_geometric_link_for_gnb(
                gnb_id=gid0,
                gnb_pos=g0_pos,
                gnb_look_at=gnb_list[0].get("look_at", pos),
                tx_power_dbm=float(gnb_list[0].get("tx_power_dbm", 30.0)),
                target_id=uid,
                target_pos=pos,
                target_vel=vel,
                vis_res=vr,
                reflection_candidates=refls,
                codebook=codebook,
                link_budget=link_budget,
            )
            est_snr = float(lk0.estimated_best_beam_snr_db)
            best_b = int(lk0.estimated_best_beam_idx)
            prop = "CHANGE_BEAM" if (best_b != ls.serving_beam_idx and est_snr < 22.0) else "MAINTAIN"
            dec = safety_gate.evaluate(
                proposed_action=prop,
                target_gnb_idx=0,
                target_beam_idx=best_b if prop == "CHANGE_BEAM" else int(ls.serving_beam_idx),
                link_state=ls,
                link_manager=lm,
                cur_snr_db=est_snr,
                target_snr_db=est_snr,
                prediction_confidence=max(conf, 0.70),
                backup_los_viable=True,
                primary_los_viable=bool(lk0.geom_los),
                primary_best_snr_db=est_snr,
                prediction_valid=True,
            )
            action_name = dec.approved_action if dec.approved_action in VALID_ACTIONS else "MAINTAIN"
            lm.apply_action(
                ls,
                action=action_name,
                target_gnb_idx=0,
                target_beam_idx=dec.target_beam_idx,
                reason="static_fixed_gnb",
                step_idx=step_idx,
                timestamp_s=timestamp_s,
                measured_snr_db=est_snr,
            )

        loads[gid0] += 1
        actions.append(
            UavAllocationAction(
                uav_id=uid,
                track_id=est["track_id"] if est else None,
                lifecycle_state=est["lifecycle_state"] if est else "UNAVAILABLE",
                serving_gnb_id=gid0,
                serving_beam_idx=int(ls.serving_beam_idx),
                proposed_action=action_name,
                approved_action=action_name,
                safety_approved=bool(dec.approved),
                safety_rejections=tuple(r.reason for r in dec.rejections),
                estimated_snr_db=est_snr,
                predicted_snr_1s_db=None,
                predicted_blockage_prob=None,
                predicted_degradation_prob=None,
                prediction_valid=False,
                prediction_confidence=0.0,
                utility_score=round(snr_to_normalized_utility(est_snr), 4) if est_snr is not None else 0.0,
                priority_weight=1.0,
                action_applied=True,
                degraded_reason="fixed_gnb_outage" if not g0_active else None,
            )
        )

    return CooperativeAllocationDecision(
        timestamp_s=timestamp_s,
        policy_mode="STATIC_ALLOCATION",
        actions=actions,
        gnb_loads=loads,
        resource_conflicts_resolved=0,
        separation_warnings=[],
        degraded_uavs=[a.uav_id for a in actions if a.degraded_reason],
        counterfactual_results=[],
        allocation_latency_ms=0.0,
        committed_to_simulation=True,
    )


def run_phase94_episode(
    *,
    policy: str,
    scenario_id: str,
    fleet_size: int,
    seed: int,
    steps: int = 20,
    dt_s: float = 0.25,
    kernels: Optional[SharedPhase94Kernels] = None,
    capture_traces: bool = False,
) -> Dict[str, Any]:
    """Execute one complete end-to-end Phase 9.4 comparative or ablation episode."""
    if policy not in ALL_POLICY_AND_ABLATION_IDS:
        raise ValueError(f"Unknown policy '{policy}'. Expected one of {ALL_POLICY_AND_ABLATION_IDS}")

    k = kernels or SharedPhase94Kernels.create_default()
    spec: Phase94ScenarioSpec = build_scenario_spec(
        scenario_id,
        fleet_size=fleet_size,
        seed=seed,
        steps=steps,
        dt_s=dt_s,
    )
    rng = np.random.default_rng(int(seed))

    has_dyn = bool(spec.dynamic_obstacles)
    dyn_vis = DynamicObstacleVisibilityKernel(k.base_vis) if has_dyn else k.base_vis
    dyn_refl = ReflectionKernel(dyn_vis) if has_dyn else k.base_refl
    eval_geom = (
        AcceleratedGeometryEngine(vis_kernel=dyn_vis, refl_kernel=dyn_refl, max_vis_cache=1024, max_refl_cache=256)
        if has_dyn
        else k.eval_geom
    )
    eval_vis_proxy = _GeomEngineVisProxy(eval_geom)

    gnbs = [dict(g) for g in spec.gnb_configs]
    ctrl = InteractiveEntityController(spec.uav_specs)
    reg_ids = [s.entity_id for s in spec.uav_specs]
    sensor_pos = {str(g["gnb_id"]): tuple(float(x) for x in g["position"]) for g in gnbs}

    use_accel = (policy != "ABL_UNACCELERATED")
    p932_pipe: Optional[Phase932RealTimePipeline] = (
        Phase932RealTimePipeline(vis_kernel=dyn_vis, refl_kernel=dyn_refl) if use_accel else None
    )
    legacy_isac = None if use_accel else CovarianceAwareMultiNodeFusion(dyn_vis, dyn_refl)
    legacy_pipe = None if use_accel else SensorToTrackPipeline()
    legacy_fusion = None if use_accel else CooperativeTrackFusionEngine(vis_kernel=dyn_vis, refl_kernel=dyn_refl)
    oracle = OracleReferenceAllocator(vis_kernel=eval_vis_proxy, refl_kernel=dyn_refl, codebook=k.codebook)  # type: ignore[arg-type]

    use_coop_sensing = policy not in ("REACTIVE_SELECTION", "PREDICTIVE_NON_COOPERATIVE", "ABL_NO_COOP_FUSION")
    enable_ml = policy in (
        "PREDICTIVE_NON_COOPERATIVE",
        "FULL_AETHERSENSE",
        "ABL_NO_COOP_FUSION",
        "ABL_NO_GLOBAL_OPT",
        "ABL_NO_HORIZON",
        "ABL_NO_UNCERTAINTY_PENALTY",
        "ABL_NO_COUNTERFACTUAL_VERIFIER",
        "ABL_UNACCELERATED",
    )

    orch: Optional[Phase93NetworkOrchestrator] = None
    static_gate: Optional[DeterministicSafetyGate] = None
    static_mgrs: Dict[str, Tuple[LinkManager, Any]] = {}

    if policy == "STATIC_ALLOCATION":
        static_gate = DeterministicSafetyGate([str(g["gnb_id"]) for g in gnbs], policy=SafetyPolicyConfig())
        for uid in reg_ids:
            lm = LinkManager([str(g["gnb_id"]) for g in gnbs], min_dwell_steps=2, cooldown_steps=3, hysteresis_db=2.0)
            static_mgrs[uid] = (lm, lm.init_state(0, 0))
    else:
        weights = ObjectiveWeights(w8_uncertainty_penalty=0.0) if policy == "ABL_NO_UNCERTAINTY_PENALTY" else ObjectiveWeights()
        unc_sigma = 0.0 if policy == "ABL_NO_UNCERTAINTY_PENALTY" else 2.0
        if policy == "ABL_UNACCELERATED":
            orch = Phase93NetworkOrchestrator(
                gnb_configs=gnbs,
                vis_kernel=dyn_vis,
                refl_kernel=dyn_refl,
                codebook=k.codebook,
                predictor=k.predictor,
                weights=weights,
                uncertainty_sep_sigma=unc_sigma,
                ml_top_k_gnbs=2,
            )
        else:
            acc_orch = AcceleratedPhase93Orchestrator(
                gnb_configs=gnbs,
                vis_kernel=dyn_vis,
                refl_kernel=dyn_refl,
                codebook=k.codebook,
                predictor=k.predictor,
                weights=weights,
                uncertainty_sep_sigma=unc_sigma,
                ml_top_k_gnbs=2,
            )
            if policy in ("REACTIVE_SELECTION", "GREEDY_ALLOCATION", "COOPERATIVE_REACTIVE", "PREDICTIVE_NON_COOPERATIVE", "ABL_NO_GLOBAL_OPT"):
                acc_orch.optimizer = _MyopicSequentialOptimizer(
                    vis_kernel=acc_orch._vis_shim,  # type: ignore[arg-type]
                    weights=weights,
                    planner=acc_orch.planner,
                    capacity_aware=(policy in ("COOPERATIVE_REACTIVE", "ABL_NO_GLOBAL_OPT")),
                    use_ml_risk=(policy in ("PREDICTIVE_NON_COOPERATIVE", "ABL_NO_GLOBAL_OPT")),
                    policy_label=policy,
                )
            elif policy == "ABL_NO_HORIZON":
                acc_orch.planner = RecedingHorizonPlanner(vis_kernel=acc_orch._vis_shim, horizon_offsets_s=(0.0,))  # type: ignore[arg-type]
                acc_orch.optimizer.planner = acc_orch.planner
            if p932_pipe is not None:
                p932_pipe.attach_orchestrator(acc_orch)
            orch = acc_orch

    # Episode accumulators
    all_uav_snrs: List[float] = []
    worst_per_tick_snrs: List[float] = []
    agg_snr_per_tick: List[float] = []
    oracle_snrs_all: List[float] = []
    jains_per_tick: List[float] = []
    per_uav_outage_ticks: Dict[str, int] = {uid: 0 for uid in reg_ids}

    outage_entity_ticks = 0
    outage_events = 0
    degraded_entity_ticks = 0
    degradation_events = 0
    cap_violations = 0
    cap_util_ratios: List[float] = []
    conflicts_resolved = 0
    handover_count = 0
    unnecessary_handovers = 0
    beam_switches = 0

    decisions_proposed = 0
    decisions_accepted = 0
    safety_rejections = 0
    commits_succeeded = 0
    cf_verified_count = 0
    cf_helped_count = 0
    cf_errors_db: List[float] = []

    pos_rmses: List[float] = []
    vel_rmses: List[float] = []
    track_recalls: List[float] = []
    id_switches_total = 0
    ghost_track_ticks = 0
    first_confirm_tick: Optional[int] = None
    dropout_recovery_ticks: Optional[int] = None
    dropout_ended_tick: Optional[int] = None
    seen_dropout = False

    tick_latencies_ms: List[float] = []
    opt_latencies_ms: List[float] = []
    pred_log: List[Dict[str, Any]] = []
    truth_pair_snr_by_tick: Dict[Tuple[int, str, str], Tuple[float, bool]] = {}
    traces: List[Dict[str, Any]] = []

    prev_gnb: Dict[str, str] = {}
    prev_beam: Dict[str, int] = {}
    prev_in_outage: Dict[str, bool] = {uid: False for uid in reg_ids}
    prev_in_deg: Dict[str, bool] = {uid: False for uid in reg_ids}
    prev_matches: Dict[str, str] = {}
    uav_recovery_start: Optional[int] = None
    recovery_durations_s: List[float] = []
    pred_valid_count = 0
    pred_total_count = 0
    pred_uncertainties: List[float] = []

    try:
        for tick in range(1, steps + 1):
            t_op0 = time.perf_counter()
            ts = round(tick * dt_s, 4)

            if isinstance(dyn_vis, DynamicObstacleVisibilityKernel):
                dyn_vis.set_obstacles(tick, spec.dynamic_obstacles)
            if tick in spec.gnb_schedule:
                for g_idx, health_str, avail_bool in spec.gnb_schedule[tick]:
                    if 0 <= g_idx < len(gnbs):
                        gnbs[g_idx]["health"] = health_str
                        gnbs[g_idx]["available"] = avail_bool
                if orch is not None:
                    orch.bump_state_version()

            drop_ids = set(spec.sensor_dropout_schedule.get(tick, ()))
            if drop_ids:
                seen_dropout = True
            elif seen_dropout and dropout_ended_tick is None:
                dropout_ended_tick = tick

            truth_objs = ctrl.step_all(dt_s)
            truth_dicts = [s.to_dict() for s in truth_objs]
            include_ghost = (spec.clutter_ghost_interval > 0) and (tick % spec.clutter_ghost_interval == 0)

            if p932_pipe is not None:
                up = p932_pipe.step_upstream(
                    timestamp_s=ts,
                    sequence_id=tick,
                    truth_entities=truth_dicts,
                    gnb_list=gnbs,
                    sensor_positions=sensor_pos,
                    include_clutter_ghost=include_ghost,
                    dropout_uav_ids=drop_ids,
                )
                uav_obs = up.uav_onboard_obs
                accepted_obs = up.accepted_obs
                tracks = up.coop_res["tracks"]
            else:
                assert legacy_isac is not None and legacy_pipe is not None and legacy_fusion is not None
                raw_isac = legacy_isac.generate_sensor_observations(
                    timestamp_s=ts,
                    truth_entities=truth_dicts,
                    sensor_nodes=gnbs,
                    rng_seed=int(seed) * 1000 + tick,
                    include_clutter_ghost=include_ghost,
                )
                if drop_ids:
                    drop_pos = [
                        np.asarray(t["position"], dtype=np.float64)
                        for t in truth_dicts
                        if t["entity_id"] in drop_ids
                    ]
                    raw_isac = [
                        o for o in raw_isac
                        if all(float(np.linalg.norm(np.asarray(o.measured_pos_m) - p)) > 6.0 for p in drop_pos)
                    ]
                uav_obs = legacy_pipe.generate_uav_onboard_observations(
                    timestamp_s=ts,
                    uav_states=truth_dicts,
                    vis_kernel=dyn_vis,
                    gnbs=gnbs,
                    rng=rng,
                    dropout_uav_ids=drop_ids,
                    observation_seq=tick,
                )
                batch = legacy_pipe.ingest_batch(
                    [legacy_pipe.from_multi_node_observation(r) for r in raw_isac] + list(uav_obs),
                    current_time_s=ts,
                )
                accepted_obs = batch.accepted
                tracks = legacy_fusion.step(
                    timestamp_s=ts,
                    observations=accepted_obs,
                    sensor_positions=sensor_pos,
                )["tracks"]

            if first_confirm_tick is None and any(t.lifecycle_state == TrackLifecycleState.CONFIRMED for t in tracks):
                first_confirm_tick = tick
            if dropout_ended_tick is not None and dropout_recovery_ticks is None:
                confirmed_labels = {t.associated_uav_label for t in tracks if t.lifecycle_state == TrackLifecycleState.CONFIRMED}
                if len(confirmed_labels) >= max(1, len(reg_ids) - 1):
                    dropout_recovery_ticks = tick - dropout_ended_tick

            # Operational tracks passed to controller depend strictly on cooperative vs single-source setting
            if use_coop_sensing:
                op_tracks = tracks
                op_obs = accepted_obs
            else:
                op_tracks = []
                op_obs = [
                    dc_replace(o, confidence=0.95) if (o.confidence is not None and o.valid) else o
                    for o in uav_obs
                ]

            opt_rec = None
            commit_status = "COMMITTED"

            if policy == "STATIC_ALLOCATION":
                assert static_gate is not None
                t_opt0 = time.perf_counter()
                u_map = {}
                obs_by_u = {o.subject_uav_id: o for o in uav_obs if o.subject_uav_id and o.estimated_position_m is not None}
                for uid in reg_ids:
                    o = obs_by_u.get(uid)
                    u_map[uid] = {
                        "available": o is not None,
                        "position_m": o.estimated_position_m if o else None,
                        "velocity_mps": (o.estimated_velocity_mps or (0.0, 0.0, 0.0)) if o else (0.0, 0.0, 0.0),
                        "confidence": float(o.confidence or 0.7) if o else 0.0,
                        "track_id": o.observation_id if o else None,
                        "lifecycle_state": "ONBOARD_ONLY" if o else "UNAVAILABLE",
                    }
                static_vis = _GeomEngineVisProxy(p932_pipe.geom_engine) if p932_pipe is not None else dyn_vis
                dec = _step_static_allocation(
                    timestamp_s=ts,
                    registered_uav_ids=reg_ids,
                    uav_states_map=u_map,
                    gnb_list=gnbs,
                    vis=static_vis,  # type: ignore[arg-type]
                    refl=dyn_refl,
                    codebook=k.codebook,
                    link_budget=k.link_budget,
                    static_link_mgrs=static_mgrs,
                    safety_gate=static_gate,
                    step_idx=tick,
                )
                opt_latencies_ms.append((time.perf_counter() - t_opt0) * 1000.0)
            else:
                assert orch is not None
                dec, opt_res, _, commit_status = orch.step(
                    timestamp_s=ts,
                    dt_s=dt_s,
                    registered_uav_ids=reg_ids,
                    fused_tracks=op_tracks,
                    gnb_configs=gnbs,
                    recent_uav_observations=op_obs,
                    enable_ml=enable_ml,
                )
                opt_rec = opt_res.decision_record
                opt_latencies_ms.append(float(opt_rec.optimization_latency_ms))
                if policy == "ABL_NO_COUNTERFACTUAL_VERIFIER":
                    for st in orch._uav_states.values():
                        st.pending_cf_action = None
                    dec.counterfactual_results = []

            # Pure operational control-loop tick latency (excluding offline oracle/truth harness overhead)
            tick_latencies_ms.append((time.perf_counter() - t_op0) * 1000.0)

            caps_map = {str(g["gnb_id"]): max(1, int(g.get("max_drones", 2))) for g in gnbs}
            active_cap = sum(caps_map[str(g["gnb_id"])] for g in gnbs if str(g.get("health", "ONLINE")) != "OUTAGE" and bool(g.get("available", True)))
            cap_util_ratios.append(min(2.0, float(fleet_size) / max(1, active_cap)))
            cap_violations += sum(max(0, int(ld) - caps_map.get(gid, 2)) for gid, ld in dec.gnb_loads.items())
            conflicts_resolved += int(dec.resource_conflicts_resolved)

            for act in dec.actions:
                if act.proposed_action not in ("MAINTAIN", "INITIAL_ASSIGN"):
                    decisions_proposed += 1
                    if act.safety_approved:
                        decisions_accepted += 1
                if not act.safety_approved:
                    safety_rejections += len(act.safety_rejections) or 1
                if act.action_applied:
                    commits_succeeded += 1

                if enable_ml:
                    pred_total_count += 1
                    if act.prediction_valid:
                        pred_valid_count += 1
                        pred_uncertainties.append(max(0.0, 1.0 - float(act.prediction_confidence)))
                        pred_log.append(
                            {
                                "tick": tick,
                                "uav_id": act.uav_id,
                                "gnb_id": prev_gnb.get(act.uav_id, act.serving_gnb_id),
                                "predicted_snr_1s_db": act.predicted_snr_1s_db,
                                "blockage_prob": act.predicted_blockage_prob,
                                "degradation_prob": act.predicted_degradation_prob,
                                "valid": True,
                            }
                        )
                    else:
                        pred_log.append(
                            {
                                "tick": tick,
                                "uav_id": act.uav_id,
                                "gnb_id": act.serving_gnb_id,
                                "predicted_snr_1s_db": None,
                                "blockage_prob": None,
                                "degradation_prob": None,
                                "valid": False,
                            }
                        )

                if act.uav_id in prev_gnb and prev_gnb[act.uav_id] != act.serving_gnb_id:
                    handover_count += 1
                    if scenario_id == "D1_OPEN_ENVIRONMENT":
                        unnecessary_handovers += 1
                elif act.uav_id in prev_beam and prev_beam[act.uav_id] != act.serving_beam_idx and prev_gnb.get(act.uav_id) == act.serving_gnb_id:
                    beam_switches += 1
                prev_gnb[act.uav_id] = act.serving_gnb_id
                prev_beam[act.uav_id] = act.serving_beam_idx

            for cf in dec.counterfactual_results:
                cf_verified_count += 1
                if cf.helped:
                    cf_helped_count += 1
                if cf.expected_snr_db is not None and cf.actual_snr_db is not None:
                    cf_errors_db.append(abs(float(cf.expected_snr_db) - float(cf.actual_snr_db)))

            # Strictly isolated offline ground-truth evaluation
            op_map = {a.uav_id: a.serving_gnb_id for a in dec.actions}
            ev, prev_matches = evaluate_fusion_and_network_against_truth(
                timestamp_s=ts,
                truth_entities=truth_dicts,
                fused_tracks=tracks,
                operational_assignments=op_map,
                gnb_configs=gnbs,
                vis_kernel=eval_vis_proxy,  # type: ignore[arg-type]
                refl_kernel=dyn_refl,
                codebook=k.codebook,
                prev_entity_to_track=prev_matches,
            )
            if ev.position_rmse_m is not None:
                pos_rmses.append(float(ev.position_rmse_m))
            if ev.velocity_rmse_mps is not None:
                vel_rmses.append(float(ev.velocity_rmse_mps))
            track_recalls.append(float(ev.track_recall))
            id_switches_total += int(ev.identity_switch_count)
            if ev.track_precision < 1.0:
                ghost_track_ticks += 1

            ora_res = oracle.evaluate_upper_bound(truth_entities=truth_dicts, gnb_configs=gnbs)
            if ora_res["oracle_mean_snr_db"] is not None:
                oracle_snrs_all.append(float(ora_res["oracle_mean_snr_db"]))

            tick_snrs: List[float] = []
            for ent in truth_dicts:
                uid = str(ent["entity_id"])
                pos = ent["position"]
                vel = ent.get("velocity", (0.0, 0.0, 0.0))
                assigned_gid = op_map.get(uid)
                assigned_snr = -30.0
                for g_idx, g_obj in enumerate(gnbs):
                    gid = str(g_obj["gnb_id"])
                    active_g = str(g_obj.get("health", "ONLINE")) != "OUTAGE" and bool(g_obj.get("available", True))
                    if not active_g:
                        truth_pair_snr_by_tick[(tick, uid, gid)] = (-30.0, False)
                        continue
                    vr = eval_vis_proxy.check_visibility(gid, g_obj["position"], uid, pos)
                    est = estimate_geometric_link_for_gnb(
                        gnb_id=gid,
                        gnb_pos=g_obj["position"],
                        gnb_look_at=g_obj.get("look_at", pos),
                        tx_power_dbm=float(g_obj.get("tx_power_dbm", 30.0)),
                        target_id=uid,
                        target_pos=pos,
                        target_vel=vel,
                        vis_res=vr,
                        reflection_candidates=(),
                        codebook=k.codebook,
                        link_budget=k.link_budget,
                    )
                    snr_g = float(est.estimated_best_beam_snr_db) - float(spec.channel_shadow_db.get(tick, {}).get(g_idx, 0.0))
                    truth_pair_snr_by_tick[(tick, uid, gid)] = (snr_g, bool(est.geom_los))
                    if gid == assigned_gid:
                        assigned_snr = snr_g

                tick_snrs.append(assigned_snr)
                is_out = assigned_snr < spec.outage_threshold_db
                is_deg = assigned_snr < spec.degradation_threshold_db
                if is_out:
                    outage_entity_ticks += 1
                    per_uav_outage_ticks[uid] += 1
                    if not prev_in_outage[uid]:
                        outage_events += 1
                if is_deg:
                    degraded_entity_ticks += 1
                    if not prev_in_deg[uid]:
                        degradation_events += 1
                prev_in_outage[uid] = is_out
                prev_in_deg[uid] = is_deg

            all_uav_snrs.extend(tick_snrs)
            worst_per_tick_snrs.append(min(tick_snrs))
            agg_snr_per_tick.append(sum(tick_snrs))
            jains_per_tick.append(compute_jains_fairness_index([snr_to_normalized_utility(s) for s in tick_snrs]))

            if min(tick_snrs) < spec.degradation_threshold_db and uav_recovery_start is None:
                uav_recovery_start = tick
            elif uav_recovery_start is not None and min(tick_snrs) >= 8.0:
                recovery_durations_s.append((tick - uav_recovery_start) * dt_s)
                uav_recovery_start = None

            if capture_traces:
                dyn_obs_snap = dict(dyn_vis.active_obstacles) if isinstance(dyn_vis, DynamicObstacleVisibilityKernel) else {}
                for act, u_snr in zip(dec.actions, tick_snrs):
                    cf_match = next((c for c in dec.counterfactual_results), None)
                    expl = next((e for e in opt_rec.per_uav_explanations if e.uav_id == act.uav_id), None) if opt_rec else None
                    traces.append(
                        Phase94DecisionTraceRecord(
                            tick=tick,
                            timestamp_s=ts,
                            scenario_id=scenario_id,
                            policy_id=policy,
                            uav_id=act.uav_id,
                            estimated_env_state={
                                "dynamic_obstacles": dyn_obs_snap,
                                "gnb_loads": dict(dec.gnb_loads),
                            },
                            observation_confidence=float(act.prediction_confidence),
                            fused_track_info={"track_id": act.track_id, "lifecycle_state": act.lifecycle_state},
                            current_link_estimate={"estimated_snr_db": act.estimated_snr_db, "serving_gnb_id": act.serving_gnb_id, "serving_beam_idx": act.serving_beam_idx},
                            predicted_future_link={
                                "valid": act.prediction_valid,
                                "predicted_snr_1s_db": act.predicted_snr_1s_db,
                                "predicted_blockage_prob": act.predicted_blockage_prob,
                                "predicted_degradation_prob": act.predicted_degradation_prob,
                            },
                            prediction_uncertainty={"confidence": act.prediction_confidence, "uncertainty": round(1.0 - float(act.prediction_confidence), 4)},
                            candidate_alternatives=tuple(expl.evaluated_alternatives) if expl else (),
                            objective_contributions=opt_rec.objective_after.to_dict() if opt_rec else {},
                            selected_action={"proposed": act.proposed_action, "approved": act.approved_action, "gnb": act.serving_gnb_id, "beam": act.serving_beam_idx},
                            safety_gate_decision={"approved": act.safety_approved, "rejections": list(act.safety_rejections)},
                            commit_result=commit_status,
                            counterfactual_expected_improvement_db=cf_match.counterfactual_gain_db if cf_match else None,
                            measured_outcome={"true_snr_db": round(u_snr, 3), "degraded": u_snr < spec.degradation_threshold_db, "outage": u_snr < spec.outage_threshold_db},
                        ).to_dict()
                    )
    finally:
        if p932_pipe is not None:
            p932_pipe.close()

    total_entity_ticks = max(1, steps * fleet_size)
    snr_arr = np.asarray(all_uav_snrs, dtype=np.float64)
    q25, q75 = np.percentile(snr_arr, [25.0, 75.0])
    mean_snr = float(np.mean(snr_arr))
    oracle_mean = float(np.mean(oracle_snrs_all)) if oracle_snrs_all else mean_snr
    pred_metrics = evaluate_causal_prediction_accuracy(
        prediction_log=pred_log,
        truth_pair_snr_by_tick=truth_pair_snr_by_tick,
        dt_s=dt_s,
    )

    out: Dict[str, Any] = {
        "policy": policy,
        "scenario": scenario_id,
        "fleet_size": int(fleet_size),
        "seed": int(seed),
        "steps": int(steps),
        "dt_s": float(dt_s),
        "mean_snr_db": round(mean_snr, 4),
        "median_snr_db": round(float(np.median(snr_arr)), 4),
        "min_snr_db": round(float(np.min(snr_arr)), 4),
        "p10_snr_db": round(float(np.percentile(snr_arr, 10.0)), 4),
        "snr_std_db": round(float(np.std(snr_arr)), 4),
        "snr_iqr_db": round(float(q75 - q25), 4),
        "link_availability_pct": round(100.0 * (1.0 - outage_entity_ticks / total_entity_ticks), 3),
        "outage_entity_ticks": int(outage_entity_ticks),
        "outage_duration_s": round(outage_entity_ticks * dt_s, 3),
        "outage_frequency": int(outage_events),
        "degraded_entity_ticks": int(degraded_entity_ticks),
        "degradation_frequency": int(degradation_events),
        "recovery_time_mean_s": round(float(np.mean(recovery_durations_s)), 4) if recovery_durations_s else 0.0,
        "gnb_capacity_utilization_mean": round(float(np.mean(cap_util_ratios)), 4),
        "capacity_violations": int(cap_violations),
        "conflicts_resolved": int(conflicts_resolved),
        "resource_allocation_efficiency": round(mean_snr / oracle_mean, 4) if abs(oracle_mean) > 1e-6 else 1.0,
        "oracle_mean_snr_db": round(oracle_mean, 4),
        "handover_count": int(handover_count),
        "handover_rate": round(float(handover_count) / total_entity_ticks, 4),
        "unnecessary_handovers": int(unnecessary_handovers),
        "beam_switches": int(beam_switches),
        "allocation_stability": round(1.0 - float(handover_count) / total_entity_ticks, 4),
        "jains_fairness_mean": round(float(np.mean(jains_per_tick)), 4),
        "worst_case_uav_snr_mean_db": round(float(np.mean(worst_per_tick_snrs)), 4),
        "aggregate_snr_sum_mean_db": round(float(np.mean(agg_snr_per_tick)), 4),
        "per_uav_outage_exposure_max": int(max(per_uav_outage_ticks.values(), default=0)),
        "pred_validity_rate": round(float(pred_valid_count / max(1, pred_total_count)), 4) if pred_total_count else 0.0,
        "pred_uncertainty_mean": round(float(np.mean(pred_uncertainties)), 4) if pred_uncertainties else None,
        **pred_metrics,
        "tracking_pos_rmse_m": round(float(np.mean(pos_rmses)), 4) if pos_rmses else None,
        "tracking_vel_rmse_mps": round(float(np.mean(vel_rmses)), 4) if vel_rmses else None,
        "track_confirmation_ticks": first_confirm_tick,
        "id_switches": int(id_switches_total),
        "ghost_track_ticks": int(ghost_track_ticks),
        "track_availability": round(float(np.mean(track_recalls)), 4) if track_recalls else 0.0,
        "dropout_recovery_ticks": dropout_recovery_ticks,
        "decisions_proposed": int(decisions_proposed),
        "decisions_accepted": int(decisions_accepted),
        "safety_rejections": int(safety_rejections),
        "commits_succeeded": int(commits_succeeded),
        "cf_verified_count": int(cf_verified_count),
        "cf_improvement_rate": round(float(cf_helped_count / max(1, cf_verified_count)), 4) if cf_verified_count else None,
        "cf_pred_outcome_mae_db": round(float(np.mean(cf_errors_db)), 4) if cf_errors_db else None,
        "tick_latency_mean_ms": round(float(np.mean(tick_latencies_ms)), 3),
        "tick_latency_p50_ms": round(float(np.percentile(tick_latencies_ms, 50.0)), 3),
        "tick_latency_p95_ms": round(float(np.percentile(tick_latencies_ms, 95.0)), 3),
        "tick_latency_p99_ms": round(float(np.percentile(tick_latencies_ms, 99.0)), 3),
        "tick_latency_max_ms": round(float(np.max(tick_latencies_ms)), 3),
        "opt_latency_mean_ms": round(float(np.mean(opt_latencies_ms)), 3) if opt_latencies_ms else 0.0,
        "ground_truth_accessed": False,
        "excluded": False,
        "exclusion_reason": None,
    }
    if capture_traces:
        out["decision_traces"] = traces
    return out
