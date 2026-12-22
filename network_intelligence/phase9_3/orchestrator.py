"""Phase 9.3 Authoritative Predictive Network Orchestrator.

Integrates Phase 9.2 cooperative sensor fusion with Phase 9.3 fleet-wide
optimization, receding-horizon planning, DeterministicSafetyGate validation,
version-checked atomic commits, LinkManager execution, and CounterfactualVerifier.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
import threading
import time
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

from controller.beam_manager import BeamCodebook
from controller.link_manager import LinkManager, LinkState
from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, ReflectionKernel
from network_intelligence.phase8_5.propagation.geometric_link_estimator import (
    GeometricLinkEstimate,
    build_phase8_6_causal_feature_row,
    estimate_geometric_link_for_gnb,
)
from network_intelligence.phase8_6.counterfactual_verifier import (
    CounterfactualVerificationResult,
    CounterfactualVerifier,
)
from network_intelligence.phase8_6.predictive_models import CausalPropagationPredictor
from network_intelligence.phase8_6.safety_gate import (
    DeterministicSafetyGate,
    SafetyDecision,
    SafetyPolicyConfig,
    SafetyRejection,
)
from network_intelligence.phase9_2.cooperative_coordinator import (
    CooperativeAllocationDecision,
    UavAllocationAction,
    _assert_no_truth_leakage,
)
from network_intelligence.phase9_2.cooperative_fusion import (
    FusedEnvironmentalTrack,
    TrackLifecycleState,
)
from network_intelligence.phase9_2.observation_schema import UavSensorObservation
from network_intelligence.phase9_3.fleet_optimizer import (
    FleetOptimizationResult,
    FleetWideOptimizer,
    OptimizationDecisionRecord,
)
from network_intelligence.phase9_3.objective import ObjectiveWeights
from network_intelligence.phase9_3.predictive_planner import RecedingHorizonPlanner
from network_intelligence.phase9_3.state_model import (
    FleetOptimizationSnapshot,
    build_fleet_optimization_snapshot,
)
from simulation.simulation_config import LinkBudgetConfig


@dataclass
class _OrchestratedUavState:
    uav_id: str
    link_manager: LinkManager
    link_state: LinkState
    past_vis: List[bool] = field(default_factory=list)
    past_snr: List[float] = field(default_factory=list)
    prev_vel_mps: Optional[Tuple[float, float, float]] = None
    prev_obs: Optional[Dict[str, Any]] = None
    recovery_started_s: Optional[float] = None
    pending_cf_action: Optional[Dict[str, Any]] = None


class Phase93NetworkOrchestrator:
    """Single authoritative fleet-wide orchestrator running on sensor-derived state only."""

    def __init__(
        self,
        *,
        gnb_configs: Sequence[Dict[str, Any]],
        vis_kernel: Optional[GeometricVisibilityKernel] = None,
        refl_kernel: Optional[ReflectionKernel] = None,
        codebook: Optional[BeamCodebook] = None,
        predictor: Optional[CausalPropagationPredictor] = None,
        safety_policy: Optional[SafetyPolicyConfig] = None,
        weights: Optional[ObjectiveWeights] = None,
        freq_hz: float = 28e9,
        min_uav_separation_m: float = 8.0,
        uncertainty_sep_sigma: float = 2.0,
        max_telemetry_age_s: float = 1.5,
        ml_top_k_gnbs: int = 2,
    ) -> None:
        self._lock = threading.RLock()
        self.vis = vis_kernel or GeometricVisibilityKernel()
        self.refl = refl_kernel or ReflectionKernel(self.vis)
        self.codebook = codebook or BeamCodebook()
        self.predictor = predictor or CausalPropagationPredictor()
        self.safety_policy = safety_policy or SafetyPolicyConfig()
        self.weights = weights or ObjectiveWeights()
        self.planner = RecedingHorizonPlanner(vis_kernel=self.vis, freq_hz=freq_hz)
        self.optimizer = FleetWideOptimizer(vis_kernel=self.vis, weights=self.weights, planner=self.planner)
        self.verifier = CounterfactualVerifier()
        self.link_budget = LinkBudgetConfig()
        self.freq_hz = float(freq_hz)
        self.min_uav_separation_m = float(min_uav_separation_m)
        self.uncertainty_sep_sigma = float(uncertainty_sep_sigma)
        self.max_telemetry_age_s = float(max_telemetry_age_s)
        self.ml_top_k_gnbs = max(1, int(ml_top_k_gnbs))

        self._gnb_ids: List[str] = [str(g["gnb_id"]) for g in gnb_configs]
        self.safety_gate = DeterministicSafetyGate(self._gnb_ids, policy=self.safety_policy)
        self._uav_states: Dict[str, _OrchestratedUavState] = {}
        self._state_version: int = 0
        self._snapshot_seq: int = 0
        self._decision_history: List[OptimizationDecisionRecord] = []

    @property
    def state_version(self) -> int:
        with self._lock:
            return int(self._state_version)

    def bump_state_version(self) -> int:
        """Increment version when underlying fleet topology/commands mutate outside step."""
        with self._lock:
            self._state_version += 1
            return self._state_version

    def reset(self) -> None:
        with self._lock:
            self._uav_states.clear()
            self._decision_history.clear()
            self._state_version += 1
            self._snapshot_seq = 0

    def _get_or_init_uav_state(self, uav_id: str, gnb_configs: Sequence[Dict[str, Any]]) -> _OrchestratedUavState:
        st = self._uav_states.get(uav_id)
        if st is not None:
            return st
        g_ids = [str(g["gnb_id"]) for g in gnb_configs]
        lm = LinkManager(
            gnb_ids=g_ids,
            min_dwell_steps=self.safety_policy.min_dwell_steps,
            cooldown_steps=self.safety_policy.cooldown_steps,
            hysteresis_db=self.safety_policy.handover_hysteresis_db,
        )
        ls = lm.init_state(0, 0)
        st = _OrchestratedUavState(uav_id=uav_id, link_manager=lm, link_state=ls)
        self._uav_states[uav_id] = st
        return st

    def _resolve_uav_estimates(
        self,
        *,
        registered_uav_ids: Sequence[str],
        fused_tracks: Sequence[FusedEnvironmentalTrack],
        recent_uav_observations: Sequence[UavSensorObservation],
        current_time_s: float,
    ) -> Dict[str, Dict[str, Any]]:
        usable = [
            t
            for t in fused_tracks
            if t.valid and t.lifecycle_state in (TrackLifecycleState.CONFIRMED, TrackLifecycleState.COASTING, TrackLifecycleState.TENTATIVE)
        ]
        rank = {TrackLifecycleState.CONFIRMED: 0, TrackLifecycleState.COASTING: 1, TrackLifecycleState.TENTATIVE: 2}
        usable.sort(key=lambda t: (rank.get(t.lifecycle_state, 9), -t.confidence, t.position_std_m))

        resolved: Dict[str, Dict[str, Any]] = {}
        used_tracks: Set[str] = set()

        def _best_onboard_for(uid: str) -> Optional[UavSensorObservation]:
            cands = [
                o
                for o in recent_uav_observations
                if o.valid
                and (o.source_id == uid or o.subject_uav_id == uid)
                and o.estimated_position_m is not None
                and (float(current_time_s) - float(o.timestamp_s)) <= self.max_telemetry_age_s
            ]
            return max(cands, key=lambda o: float(o.timestamp_s)) if cands else None

        for uid in sorted(str(x) for x in registered_uav_ids):
            onboard = _best_onboard_for(uid)
            matched_trk = next(
                (t for t in usable if t.track_id not in used_tracks and (t.associated_uav_label == uid or uid in t.source_uav_ids)),
                None,
            )
            if matched_trk is None and onboard is not None:
                p_o = np.asarray(onboard.estimated_position_m, dtype=np.float64)
                matched_trk = min(
                    (t for t in usable if t.track_id not in used_tracks),
                    key=lambda t: float(np.linalg.norm(np.asarray(t.estimated_position_m) - p_o)),
                    default=None,
                )
                if matched_trk is not None and float(np.linalg.norm(np.asarray(matched_trk.estimated_position_m) - p_o)) > 15.0:
                    matched_trk = None

            if matched_trk is not None:
                used_tracks.add(matched_trk.track_id)
                age_s = float(current_time_s) - float(matched_trk.last_observation_timestamp_s)
                # Use calibrated onboard confidence for initial bootstrap only if valid & fresh
                conf_val = float(matched_trk.confidence)
                if onboard is not None and onboard.confidence is not None:
                    conf_val = max(conf_val, float(onboard.confidence) * 0.90)
                resolved[uid] = {
                    "available": age_s <= self.max_telemetry_age_s,
                    "stale": age_s > self.max_telemetry_age_s,
                    "track": matched_trk,
                    "track_id": matched_trk.track_id,
                    "observation_timestamp_s": matched_trk.last_observation_timestamp_s,
                    "position_m": matched_trk.estimated_position_m,
                    "velocity_mps": matched_trk.estimated_velocity_mps or (onboard.estimated_velocity_mps if onboard else None) or (0.0, 0.0, 0.0),
                    "velocity_known": matched_trk.estimated_velocity_mps is not None or (onboard is not None and onboard.estimated_velocity_mps is not None),
                    "pos_std_m": matched_trk.position_std_m,
                    "confidence": round(conf_val, 4),
                    "lifecycle_state": matched_trk.lifecycle_state.value,
                }
            elif onboard is not None:
                p_std = math.sqrt(sum(float(s) ** 2 for s in (onboard.position_std_m or (2.0, 2.0, 2.0))) / 3.0)
                resolved[uid] = {
                    "available": True,
                    "stale": False,
                    "track": None,
                    "track_id": onboard.observation_id,
                    "observation_timestamp_s": onboard.timestamp_s,
                    "position_m": onboard.estimated_position_m,
                    "velocity_mps": onboard.estimated_velocity_mps or (0.0, 0.0, 0.0),
                    "velocity_known": onboard.estimated_velocity_mps is not None,
                    "pos_std_m": p_std,
                    "confidence": float(onboard.confidence or 0.55),
                    "lifecycle_state": "ONBOARD_ONLY",
                }
            else:
                resolved[uid] = {
                    "available": False,
                    "stale": True,
                    "track": None,
                    "track_id": None,
                    "observation_timestamp_s": float("-inf"),
                    "position_m": None,
                    "velocity_mps": None,
                    "velocity_known": False,
                    "pos_std_m": float("inf"),
                    "confidence": 0.0,
                    "lifecycle_state": "UNAVAILABLE",
                }
        return resolved

    def prepare_snapshot(
        self,
        *,
        timestamp_s: float,
        dt_s: float,
        registered_uav_ids: Sequence[str],
        fused_tracks: Sequence[FusedEnvironmentalTrack],
        gnb_configs: Sequence[Dict[str, Any]],
        recent_uav_observations: Sequence[UavSensorObservation] = (),
        priorities: Optional[Dict[str, float]] = None,
        enable_ml: bool = True,
        override_feature_rows: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> Tuple[FleetOptimizationSnapshot, List[CounterfactualVerificationResult]]:
        """Assemble immutable FleetOptimizationSnapshot and advance prior counterfactual checks."""
        _assert_no_truth_leakage(priorities or {}, "priorities")
        _assert_no_truth_leakage(override_feature_rows or {}, "override_feature_rows")

        with self._lock:
            now_s = float(timestamp_s)
            self._snapshot_seq += 1
            snap_id = f"SNAP_{self._snapshot_seq:05d}"
            gnb_list = list(gnb_configs)

            uav_estimates = self._resolve_uav_estimates(
                registered_uav_ids=registered_uav_ids,
                fused_tracks=fused_tracks,
                recent_uav_observations=recent_uav_observations,
                current_time_s=now_s,
            )

            min_sep_by_uav: Dict[str, Optional[float]] = {uid: None for uid in registered_uav_ids}
            unsafe_sep: List[str] = []
            avail_ids = [uid for uid in sorted(registered_uav_ids) if uav_estimates[uid]["available"]]
            for i in range(len(avail_ids)):
                ui = avail_ids[i]
                pi = np.asarray(uav_estimates[ui]["position_m"], dtype=np.float64)
                si = float(uav_estimates[ui]["pos_std_m"])
                for j in range(i + 1, len(avail_ids)):
                    uj = avail_ids[j]
                    pj = np.asarray(uav_estimates[uj]["position_m"], dtype=np.float64)
                    sj = float(uav_estimates[uj]["pos_std_m"])
                    eff_sep = float(np.linalg.norm(pi - pj)) - self.uncertainty_sep_sigma * (si + sj)
                    for uk in (ui, uj):
                        cur = min_sep_by_uav[uk]
                        if cur is None or eff_sep < cur:
                            min_sep_by_uav[uk] = round(eff_sep, 3)
                    if eff_sep < self.min_uav_separation_m:
                        unsafe_sep.extend([ui, uj])

            per_uav_links: Dict[str, List[GeometricLinkEstimate]] = {}
            per_uav_preds: Dict[str, List[Dict[str, Any]]] = {}
            cf_results: List[CounterfactualVerificationResult] = []
            link_states: Dict[str, LinkState] = {}

            for uid in sorted(str(u) for u in registered_uav_ids):
                est = uav_estimates[uid]
                u_st = self._get_or_init_uav_state(uid, gnb_list)
                link_states[uid] = u_st.link_state
                if not est["available"] or est["position_m"] is None:
                    per_uav_links[uid] = []
                    per_uav_preds[uid] = []
                    continue

                pos = tuple(float(x) for x in est["position_m"][:3])
                vel = tuple(float(x) for x in est["velocity_mps"][:3])
                links: List[GeometricLinkEstimate] = []
                for g in gnb_list:
                    gid = str(g["gnb_id"])
                    if str(g.get("health", "ACTIVE")) == "OUTAGE" or not bool(g.get("available", True)):
                        links.append(
                            GeometricLinkEstimate(
                                gnb_id=gid,
                                geom_los=False,
                                vis_status="OUTAGE",
                                path_distance_m=9999.0,
                                fspl_db=160.0,
                                estimated_iso_snr_db=-60.0,
                                estimated_best_beam_idx=0,
                                estimated_best_beam_snr_db=-60.0,
                                estimated_link_quality=0.0,
                                estimated_doppler_hz=0.0,
                                estimated_delay_spread_ns=0.0,
                                beam_snrs_db=np.full(len(self.codebook.beams), -60.0, dtype=np.float64),
                                reflection_count=0,
                                obstruction_building_id="OUTAGE",
                                obstruction_distance_m=None,
                            )
                        )
                    else:
                        vis_r = self.vis.check_visibility(gid, g["position"], uid, pos)
                        refls = (
                            self.refl.generate_candidates(gid, g["position"], uid, pos, max_candidates=2)
                            if str(vis_r.status.value) != "LOS"
                            else ()
                        )
                        links.append(
                            estimate_geometric_link_for_gnb(
                                gnb_id=gid,
                                gnb_pos=g["position"],
                                gnb_look_at=g.get("look_at", pos),
                                tx_power_dbm=float(g.get("tx_power_dbm", 30.0)),
                                target_id=uid,
                                target_pos=pos,
                                target_vel=vel,
                                vis_res=vis_r,
                                reflection_candidates=refls,
                                codebook=self.codebook,
                                link_budget=self.link_budget,
                                freq_hz=self.freq_hz,
                            )
                        )
                per_uav_links[uid] = links

                cur_g_idx = min(int(u_st.link_state.serving_gnb_idx), max(0, len(links) - 1))
                cur_link = links[cur_g_idx]
                bk_cands = [lk for i, lk in enumerate(links) if i != cur_g_idx and lk.vis_status != "OUTAGE"]
                best_bk = max(bk_cands, key=lambda l: l.estimated_best_beam_snr_db, default=None)

                if u_st.pending_cf_action is not None:
                    pend = u_st.pending_cf_action
                    cf_gi = int(pend["pre_gnb_idx"])
                    cf_snr = links[cf_gi].estimated_best_beam_snr_db if cf_gi < len(links) else None
                    cf_results.append(
                        self.verifier.verify(
                            action_id=pend["action_id"],
                            action_type=pend["action_type"],
                            issued_at_s=pend["issued_at_s"],
                            verified_at_s=now_s,
                            pre_action_snr_db=pend["pre_snr_db"],
                            expected_snr_db=pend["expected_snr_db"],
                            actual_snr_db=cur_link.estimated_best_beam_snr_db,
                            counterfactual_snr_db=cf_snr,
                            switching_cost_db=float(pend["switch_cost_db"]),
                        )
                    )
                    u_st.pending_cf_action = None

                u_st.past_vis.append(bool(cur_link.geom_los))
                u_st.past_snr.append(float(cur_link.estimated_best_beam_snr_db))
                u_st.past_vis = u_st.past_vis[-12:]
                u_st.past_snr = u_st.past_snr[-12:]

                # Bounded causal Phase 8.6 predictions on serving gNB + strongest alternative(s)
                preds_for_uav: List[Dict[str, Any]] = [
                    {"valid": False, "invalid_reason": "ml_disabled_by_policy"} for _ in gnb_list
                ]
                if enable_ml:
                    # Rank gNBs so serving gNB and highest-SNR backup candidates get ML inference (bounded)
                    active_idxs = [i for i, lk in enumerate(links) if lk.vis_status != "OUTAGE"]
                    ranked_ml = sorted(
                        active_idxs,
                        key=lambda i: (0 if i == cur_g_idx else 1, -links[i].estimated_best_beam_snr_db),
                    )[: self.ml_top_k_gnbs]
                    feat_dt = float(dt_s) if float(dt_s) > 1e-4 else 0.25
                    feat_pv = u_st.prev_vel_mps if float(dt_s) > 1e-6 else None

                    for gi in ranked_ml:
                        if override_feature_rows and uid in override_feature_rows and gi == cur_g_idx:
                            feat_row = dict(override_feature_rows[uid])
                        else:
                            feat_row, _ = build_phase8_6_causal_feature_row(
                                entity_id=uid,
                                primary_gnb_id=str(gnb_list[gi]["gnb_id"]),
                                primary_gnb_pos=gnb_list[gi]["position"],
                                position_m=pos,
                                velocity_mps=vel,
                                prev_velocity_mps=feat_pv,
                                dt_s=feat_dt,
                                vis_kernel=self.vis,
                                refl_kernel=self.refl,
                                past_visibility_history=(u_st.past_vis[:-1] if len(u_st.past_vis) > 1 else u_st.past_vis) if gi == cur_g_idx else [bool(links[gi].geom_los)],
                                past_snr_history=(u_st.past_snr[:-1] if len(u_st.past_snr) > 1 else u_st.past_snr) if gi == cur_g_idx else [float(links[gi].estimated_best_beam_snr_db)],
                                prev_obs=u_st.prev_obs if gi == cur_g_idx else None,
                                freq_hz=self.freq_hz,
                                telemetry_available=True,
                            )
                        preds_for_uav[gi] = self.predictor.predict_step(
                            feat_row,
                            observation_timestamp_s=now_s,
                            prediction_timestamp_s=round(now_s + 1.0, 4),
                        )

                per_uav_preds[uid] = preds_for_uav
                u_st.prev_vel_mps = vel if est["velocity_known"] else u_st.prev_vel_mps
                u_st.prev_obs = {
                    "timestamp_s": now_s,
                    "snr_db": cur_link.estimated_best_beam_snr_db,
                    "los_available": cur_link.geom_los,
                    "delay_spread_ns": cur_link.estimated_delay_spread_ns,
                    "doppler_hz": cur_link.estimated_doppler_hz,
                    "backup_snr_db": best_bk.estimated_best_beam_snr_db if best_bk else None,
                    "backup_los_available": best_bk.geom_los if best_bk else None,
                    "source": "geometric_estimate_from_fused_track",
                }

            snap = build_fleet_optimization_snapshot(
                snapshot_id=snap_id,
                version=self._state_version,
                timestamp_s=now_s,
                dt_s=dt_s,
                uav_ids=registered_uav_ids,
                uav_estimates=uav_estimates,
                uav_link_states=link_states,
                gnb_configs=gnb_list,
                per_uav_links=per_uav_links,
                per_uav_preds=per_uav_preds,
                priorities=priorities or {},
                min_peer_sep_by_uav=min_sep_by_uav,
                unsafe_sep_uavs=unsafe_sep,
                gnb_switch_cost_db=self.safety_policy.gnb_switch_cost_db,
                beam_switch_cost_db=self.safety_policy.beam_switch_cost_db,
                handover_hysteresis_db=self.safety_policy.handover_hysteresis_db,
                min_action_confidence=self.safety_policy.min_action_confidence,
                min_backup_viable_snr_db=self.safety_policy.min_backup_viable_snr_db,
            )
            return snap, cf_results

    def validate_and_commit(
        self,
        *,
        snapshot: FleetOptimizationSnapshot,
        opt_result: FleetOptimizationResult,
        gnb_configs: Sequence[Dict[str, Any]],
        cf_results: Optional[List[CounterfactualVerificationResult]] = None,
        enable_ml: bool = True,
        proposed_waypoints_m: Optional[Dict[str, Tuple[float, float, float]]] = None,
        commit_to_simulation: bool = True,
    ) -> Tuple[CooperativeAllocationDecision, str]:
        """Atomically verify snapshot version, apply DeterministicSafetyGate, and commit."""
        t0 = time.perf_counter()
        with self._lock:
            if int(opt_result.snapshot_version) != int(self._state_version):
                # Concurrent mutation invalidated snapshot during optimization -> abort commit cleanly
                fallback_actions = []
                loads = {str(g["gnb_id"]): 0 for g in gnb_configs}
                for uav in snapshot.uavs:
                    st = self._get_or_init_uav_state(uav.uav_id, gnb_configs)
                    gid = self._gnb_ids[st.link_state.serving_gnb_idx]
                    loads[gid] = loads.get(gid, 0) + 1
                    fallback_actions.append(
                        UavAllocationAction(
                            uav_id=uav.uav_id,
                            track_id=uav.track_id,
                            lifecycle_state=uav.lifecycle_state,
                            serving_gnb_id=gid,
                            serving_beam_idx=int(st.link_state.serving_beam_idx),
                            proposed_action="ABORT_STALE_SNAPSHOT",
                            approved_action="MAINTAIN",
                            safety_approved=False,
                            safety_rejections=("ATOMIC_VERSION_MISMATCH_STALE_SNAPSHOT",),
                            estimated_snr_db=snapshot.links[uav.uav_id][uav.serving_gnb_idx].estimated_best_beam_snr_db,
                            predicted_snr_1s_db=None,
                            predicted_blockage_prob=None,
                            predicted_degradation_prob=None,
                            prediction_valid=False,
                            prediction_confidence=0.0,
                            utility_score=0.0,
                            priority_weight=uav.priority_weight,
                            action_applied=False,
                            degraded_reason="atomic_snapshot_version_mismatch",
                        )
                    )
                dec = CooperativeAllocationDecision(
                    timestamp_s=snapshot.timestamp_s,
                    policy_mode=opt_result.decision_record.policy_mode,
                    actions=fallback_actions,
                    gnb_loads=loads,
                    resource_conflicts_resolved=0,
                    separation_warnings=[],
                    degraded_uavs=[u.uav_id for u in snapshot.uavs],
                    counterfactual_results=list(cf_results or []),
                    allocation_latency_ms=round(opt_result.decision_record.optimization_latency_ms, 4),
                    committed_to_simulation=False,
                )
                return dec, "INVALIDATED_STALE_SNAPSHOT"

            actions_out: List[UavAllocationAction] = []
            loads: Dict[str, int] = {gid: 0 for gid in self._gnb_ids}
            sep_warnings: List[Dict[str, Any]] = []
            degraded: List[str] = []

            for uav in snapshot.uavs:
                uid = uav.uav_id
                u_st = self._get_or_init_uav_state(uid, gnb_configs)

                if not uav.available:
                    degraded.append(uid)
                    gid = self._gnb_ids[u_st.link_state.serving_gnb_idx]
                    loads[gid] = loads.get(gid, 0) + 1
                    actions_out.append(
                        UavAllocationAction(
                            uav_id=uid,
                            track_id=None,
                            lifecycle_state="UNAVAILABLE",
                            serving_gnb_id=gid,
                            serving_beam_idx=int(u_st.link_state.serving_beam_idx),
                            proposed_action="HOLD_MISSING_OBSERVATION",
                            approved_action="HOLD_DEGRADED",
                            safety_approved=False,
                            safety_rejections=("UNAVAILABLE_OBSERVATION_NO_TRUTH_FALLBACK",),
                            estimated_snr_db=None,
                            predicted_snr_1s_db=None,
                            predicted_blockage_prob=None,
                            predicted_degradation_prob=None,
                            prediction_valid=False,
                            prediction_confidence=0.0,
                            utility_score=-999.0,
                            priority_weight=uav.priority_weight,
                            action_applied=False,
                            degraded_reason="no_valid_fused_track_or_observation",
                            separation_safe=uav.separation_safe,
                            min_peer_effective_sep_m=uav.min_peer_effective_sep_m,
                        )
                    )
                    continue

                cur_g = int(u_st.link_state.serving_gnb_idx)
                tgt_g = int(opt_result.proposed_gnb_by_uav.get(uid, cur_g))
                tgt_b = int(opt_result.proposed_beam_by_uav.get(uid, u_st.link_state.serving_beam_idx))
                prop_act = str(opt_result.proposed_action_by_uav.get(uid, "MAINTAIN"))

                cur_link = snapshot.links[uid][cur_g]
                tgt_link = snapshot.links[uid][tgt_g]
                pri_link = snapshot.links[uid][0]

                spatial_prop = bool(proposed_waypoints_m and uid in proposed_waypoints_m)
                if spatial_prop and not uav.separation_safe:
                    sep_warnings.append(
                        {
                            "uav_id": uid,
                            "min_peer_effective_sep_m": uav.min_peer_effective_sep_m,
                            "required_min_m": self.min_uav_separation_m,
                        }
                    )
                    sd = SafetyDecision(
                        approved=False,
                        approved_action="HOLD_DECONFLICT",
                        target_gnb_idx=cur_g,
                        target_beam_idx=int(u_st.link_state.serving_beam_idx),
                        rejections=[
                            SafetyRejection(
                                action="COOPERATIVE_MANEUVER",
                                gate_name="UNCERTAINTY_SEPARATION_GATE",
                                reason=f"Effective separation {uav.min_peer_effective_sep_m}m < {self.min_uav_separation_m}m.",
                            )
                        ],
                    )
                else:
                    gate_action = "SWITCH_LINK" if prop_act == "INITIAL_ASSIGN" and tgt_g != cur_g else prop_act
                    if prop_act == "INITIAL_ASSIGN" and tgt_g == cur_g:
                        gate_action = "CHANGE_BEAM" if tgt_b != u_st.link_state.serving_beam_idx else "MAINTAIN"

                    eff_conf = (
                        min(uav.sensor_confidence, cur_link.prediction_confidence)
                        if cur_link.prediction_valid
                        else uav.sensor_confidence
                    )
                    if prop_act == "INITIAL_ASSIGN" and uav.is_initial_bootstrap:
                        eff_conf = uav.sensor_confidence

                    cur_snr = (
                        float(cur_link.active_beam_snr_db)
                        if gate_action == "CHANGE_BEAM" and cur_link.active_beam_snr_db is not None
                        else float(cur_link.estimated_best_beam_snr_db if cur_link.estimated_best_beam_snr_db is not None else -60.0)
                    )
                    tgt_snr = float(tgt_link.estimated_best_beam_snr_db if tgt_link.estimated_best_beam_snr_db is not None else -60.0)
                    rec_elapsed = (snapshot.timestamp_s - u_st.recovery_started_s) if u_st.recovery_started_s is not None else 0.0

                    # Initial connection bootstrap checks physical target viability + telemetry validity through SafetyGate
                    pred_ok_gate = bool(
                        cur_link.prediction_valid
                        or gate_action in ("MAINTAIN", "CHANGE_BEAM", "RECOVERY_MODE")
                        or (prop_act == "INITIAL_ASSIGN")
                        or (not enable_ml)
                    )
                    sd = self.safety_gate.evaluate(
                        proposed_action=gate_action,
                        target_gnb_idx=tgt_g,
                        target_beam_idx=tgt_b,
                        link_state=u_st.link_state,
                        link_manager=u_st.link_manager,
                        cur_snr_db=cur_snr,
                        target_snr_db=tgt_snr,
                        prediction_confidence=float(eff_conf),
                        backup_los_viable=bool(tgt_link.geom_los),
                        primary_los_viable=bool(pri_link.geom_los),
                        primary_best_snr_db=pri_link.estimated_best_beam_snr_db,
                        recovery_elapsed_s=rec_elapsed,
                        comm_stale=bool(uav.stale),
                        beam_snrs_available=bool(tgt_link.estimated_best_beam_snr_db is not None),
                        prediction_valid=pred_ok_gate,
                    )

                final_g = int(sd.target_gnb_idx)
                final_b = int(sd.target_beam_idx)
                if commit_to_simulation:
                    switched_g = final_g != u_st.link_state.serving_gnb_idx
                    switched_b = final_b != u_st.link_state.serving_beam_idx
                    if switched_g and sd.approved_action in ("SWITCH_LINK", "RETURN_TO_PREFERRED", "RECOVERY_MODE"):
                        u_st.pending_cf_action = {
                            "action_id": f"{uid}_{int(snapshot.timestamp_s * 1000)}",
                            "action_type": sd.approved_action,
                            "issued_at_s": snapshot.timestamp_s,
                            "pre_gnb_idx": cur_g,
                            "pre_snr_db": cur_link.estimated_best_beam_snr_db,
                            "expected_snr_db": snapshot.links[uid][final_g].estimated_best_beam_snr_db,
                            "switch_cost_db": self.safety_policy.gnb_switch_cost_db,
                        }
                        lm_act = "RECOVERY_MODE" if sd.approved_action == "RECOVERY_MODE" else "SWITCH_LINK"
                        u_st.link_manager.apply_action(
                            u_st.link_state,
                            action=lm_act,
                            target_gnb_idx=final_g,
                            target_beam_idx=final_b,
                            reason="; ".join(sd.audit_notes) if sd.audit_notes else sd.approved_action,
                            step_idx=max(len(u_st.link_state.history), getattr(u_st.link_state, "total_steps", 0)) + 1,
                            timestamp_s=snapshot.timestamp_s,
                            measured_snr_db=float(snapshot.links[uid][final_g].estimated_best_beam_snr_db or -60.0),
                        )
                        u_st.link_state.in_recovery_mode = final_g != 0
                        if final_g != 0 and u_st.recovery_started_s is None:
                            u_st.recovery_started_s = snapshot.timestamp_s
                        elif final_g == 0:
                            u_st.recovery_started_s = None
                    else:
                        lm_act = "CHANGE_BEAM" if (switched_b and sd.approved) else "MAINTAIN"
                        u_st.link_manager.apply_action(
                            u_st.link_state,
                            action=lm_act,
                            target_gnb_idx=u_st.link_state.serving_gnb_idx,
                            target_beam_idx=final_b if (switched_b and sd.approved) else u_st.link_state.serving_beam_idx,
                            reason="; ".join(sd.audit_notes) if sd.audit_notes else sd.approved_action,
                            step_idx=max(len(u_st.link_state.history), getattr(u_st.link_state, "total_steps", 0)) + 1,
                            timestamp_s=snapshot.timestamp_s,
                            measured_snr_db=float(snapshot.links[uid][u_st.link_state.serving_gnb_idx].estimated_best_beam_snr_db or -60.0),
                        )

                final_gid = self._gnb_ids[final_g]
                loads[final_gid] = loads.get(final_gid, 0) + 1
                final_link = snapshot.links[uid][final_g]
                actions_out.append(
                    UavAllocationAction(
                        uav_id=uid,
                        track_id=uav.track_id,
                        lifecycle_state=uav.lifecycle_state,
                        serving_gnb_id=final_gid,
                        serving_beam_idx=final_b,
                        proposed_action=prop_act,
                        approved_action=sd.approved_action,
                        safety_approved=bool(sd.approved),
                        safety_rejections=tuple(r.reason for r in sd.rejections),
                        estimated_snr_db=final_link.estimated_best_beam_snr_db,
                        predicted_snr_1s_db=final_link.predicted_snr_1s_db,
                        predicted_blockage_prob=final_link.predicted_blockage_prob,
                        predicted_degradation_prob=final_link.predicted_degradation_prob,
                        prediction_valid=final_link.prediction_valid,
                        prediction_confidence=round(float(final_link.prediction_confidence if final_link.prediction_valid else uav.sensor_confidence), 4),
                        utility_score=opt_result.decision_record.objective_after.per_uav_utilities.get(uid, 0.0),
                        priority_weight=uav.priority_weight,
                        action_applied=bool(commit_to_simulation and sd.approved),
                        degraded_reason=None if uav.separation_safe else "inter_uav_separation_below_threshold",
                        separation_safe=uav.separation_safe,
                        min_peer_effective_sep_m=uav.min_peer_effective_sep_m,
                    )
                )

            if commit_to_simulation:
                self._state_version += 1
                self._decision_history.append(opt_result.decision_record)
                self._decision_history = self._decision_history[-64:]

            # Honest count of active capacity contentions resolved (assigned gNB != unconstrained best gNB)
            unconstrained_best: Dict[str, str] = {}
            for uav in snapshot.uavs:
                if not uav.available:
                    continue
                best_lk = max(
                    (lk for lk in snapshot.links[uav.uav_id] if snapshot.gnbs[lk.gnb_idx].available and lk.estimated_best_beam_snr_db is not None),
                    key=lambda l: float(l.estimated_best_beam_snr_db or -999.0),
                    default=None,
                )
                if best_lk is not None:
                    unconstrained_best[uav.uav_id] = best_lk.gnb_id
            conflicts_resolved = sum(
                1 for a in actions_out if a.uav_id in unconstrained_best and a.serving_gnb_id != unconstrained_best[a.uav_id]
            )

            dec = CooperativeAllocationDecision(
                timestamp_s=snapshot.timestamp_s,
                policy_mode=opt_result.decision_record.policy_mode,
                actions=actions_out,
                gnb_loads=loads,
                resource_conflicts_resolved=conflicts_resolved,
                separation_warnings=sep_warnings,
                degraded_uavs=degraded,
                counterfactual_results=list(cf_results or []),
                allocation_latency_ms=round(opt_result.decision_record.optimization_latency_ms + (time.perf_counter() - t0) * 1000.0, 4),
                committed_to_simulation=bool(commit_to_simulation),
            )
            return dec, ("COMMITTED" if commit_to_simulation else "DRY_RUN_VALIDATED")

    def step(
        self,
        *,
        timestamp_s: float,
        dt_s: float,
        registered_uav_ids: Sequence[str],
        fused_tracks: Sequence[FusedEnvironmentalTrack],
        gnb_configs: Sequence[Dict[str, Any]],
        recent_uav_observations: Sequence[UavSensorObservation] = (),
        priorities: Optional[Dict[str, float]] = None,
        enable_ml: bool = True,
        min_cooldown_steps: int = 3,
        proposed_waypoints_m: Optional[Dict[str, Tuple[float, float, float]]] = None,
        override_feature_rows: Optional[Dict[str, Dict[str, Any]]] = None,
        commit_to_simulation: bool = True,
    ) -> Tuple[CooperativeAllocationDecision, FleetOptimizationResult, FleetOptimizationSnapshot, str]:
        """Execute full atomic Snapshot -> Receding Horizon Plan -> Optimize -> SafetyGate -> Commit."""
        with self._lock:
            snap, cf_results = self.prepare_snapshot(
                timestamp_s=timestamp_s,
                dt_s=dt_s,
                registered_uav_ids=registered_uav_ids,
                fused_tracks=fused_tracks,
                gnb_configs=gnb_configs,
                recent_uav_observations=recent_uav_observations,
                priorities=priorities,
                enable_ml=enable_ml,
                override_feature_rows=override_feature_rows,
            )
            opt_res = self.optimizer.optimize(
                snapshot=snap,
                enable_ml=enable_ml,
                min_cooldown_steps=min_cooldown_steps,
            )
            dec, commit_status = self.validate_and_commit(
                snapshot=snap,
                opt_result=opt_res,
                gnb_configs=gnb_configs,
                cf_results=cf_results,
                enable_ml=enable_ml,
                proposed_waypoints_m=proposed_waypoints_m,
                commit_to_simulation=commit_to_simulation,
            )
            return dec, opt_res, snap, commit_status
