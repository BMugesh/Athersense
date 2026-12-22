"""Phase 9.2 Authoritative Cooperative Multi-UAV Network Coordinator.

Consumes strictly sensor-derived fused tracks, UAV onboard estimates, geometric link
estimates, Phase 8.6 predictions, and deterministic safety constraints. Never consumes
simulation `truth_entities`.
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
from simulation.simulation_config import LinkBudgetConfig
from network_intelligence.phase9_2.cooperative_fusion import (
    FusedEnvironmentalTrack,
    TrackLifecycleState,
)
from network_intelligence.phase9_2.observation_schema import UavSensorObservation


def _assert_no_truth_leakage(obj: Any, path: str = "root") -> None:
    """Explicit runtime guard rejecting simulator ground-truth fields inside operational path."""
    forbidden_tokens = ("truth_entities", "ground_truth", "truth_pos", "oracle")
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            if any(tok in kl for tok in forbidden_tokens) or (
                kl == "provenance" and isinstance(v, str) and "ground_truth" in v.lower()
            ):
                raise ValueError(f"ground_truth_leakage_detected at {path}.{k}")
            _assert_no_truth_leakage(v, f"{path}.{k}")
    elif isinstance(obj, (list, tuple)):
        for idx, item in enumerate(obj[:64]):
            _assert_no_truth_leakage(item, f"{path}[{idx}]")


@dataclass(frozen=True)
class UavAllocationAction:
    uav_id: str
    track_id: Optional[str]
    lifecycle_state: str
    serving_gnb_id: str
    serving_beam_idx: int
    proposed_action: str
    approved_action: str
    safety_approved: bool
    safety_rejections: Tuple[str, ...]
    estimated_snr_db: Optional[float]
    predicted_snr_1s_db: Optional[float]
    predicted_blockage_prob: Optional[float]
    predicted_degradation_prob: Optional[float]
    prediction_valid: bool
    prediction_confidence: float
    utility_score: float
    priority_weight: float
    action_applied: bool
    degraded_reason: Optional[str] = None
    separation_safe: bool = True
    min_peer_effective_sep_m: Optional[float] = None
    provenance: str = "sensor_derived_cooperative_allocation"

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["safety_rejections"] = list(self.safety_rejections)
        return d


@dataclass
class CooperativeAllocationDecision:
    timestamp_s: float
    policy_mode: str
    actions: List[UavAllocationAction]
    gnb_loads: Dict[str, int]
    resource_conflicts_resolved: int
    separation_warnings: List[Dict[str, Any]]
    degraded_uavs: List[str]
    counterfactual_results: List[CounterfactualVerificationResult] = field(default_factory=list)
    fusion_latency_ms: float = 0.0
    allocation_latency_ms: float = 0.0
    committed_to_simulation: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp_s": round(float(self.timestamp_s), 4),
            "policy_mode": self.policy_mode,
            "actions": [a.to_dict() for a in self.actions],
            "gnb_loads": dict(self.gnb_loads),
            "resource_conflicts_resolved": int(self.resource_conflicts_resolved),
            "separation_warnings": list(self.separation_warnings),
            "degraded_uavs": list(self.degraded_uavs),
            "counterfactual_results": [c.to_dict() for c in self.counterfactual_results],
            "fusion_latency_ms": round(float(self.fusion_latency_ms), 4),
            "allocation_latency_ms": round(float(self.allocation_latency_ms), 4),
            "committed_to_simulation": bool(self.committed_to_simulation),
        }


@dataclass
class _UavControllerState:
    uav_id: str
    link_manager: LinkManager
    link_state: LinkState
    past_vis: List[bool] = field(default_factory=list)
    past_snr: List[float] = field(default_factory=list)
    prev_vel_mps: Optional[Tuple[float, float, float]] = None
    prev_obs: Optional[Dict[str, Any]] = None
    last_gnb_id: Optional[str] = None
    recovery_started_s: Optional[float] = None
    pending_cf_action: Optional[Dict[str, Any]] = None


class CooperativeNetworkCoordinator:
    """Authoritative multi-UAV cooperative coordinator using Phase 8.6 predictions & SafetyGate."""

    def __init__(
        self,
        *,
        gnb_configs: Sequence[Dict[str, Any]],
        vis_kernel: Optional[GeometricVisibilityKernel] = None,
        refl_kernel: Optional[ReflectionKernel] = None,
        codebook: Optional[BeamCodebook] = None,
        predictor: Optional[CausalPropagationPredictor] = None,
        safety_policy: Optional[SafetyPolicyConfig] = None,
        freq_hz: float = 28e9,
        min_uav_separation_m: float = 8.0,
        uncertainty_sep_sigma: float = 2.0,
        max_telemetry_age_s: float = 1.5,
    ) -> None:
        self._lock = threading.RLock()
        self.vis = vis_kernel or GeometricVisibilityKernel()
        self.refl = refl_kernel or ReflectionKernel(self.vis)
        self.codebook = codebook or BeamCodebook()
        self.predictor = predictor or CausalPropagationPredictor()
        self.safety_policy = safety_policy or SafetyPolicyConfig()
        self.verifier = CounterfactualVerifier()
        self.freq_hz = float(freq_hz)
        self.min_uav_separation_m = float(min_uav_separation_m)
        self.uncertainty_sep_sigma = float(uncertainty_sep_sigma)
        self.max_telemetry_age_s = float(max_telemetry_age_s)

        self._gnb_ids: List[str] = [str(g["gnb_id"]) for g in gnb_configs]
        self.safety_gate = DeterministicSafetyGate(self._gnb_ids, policy=self.safety_policy)
        self.link_budget = LinkBudgetConfig()
        self._uav_states: Dict[str, _UavControllerState] = {}

    def reset(self) -> None:
        with self._lock:
            self._uav_states.clear()

    def _get_or_init_uav_state(self, uav_id: str, gnb_configs: Sequence[Dict[str, Any]]) -> _UavControllerState:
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
        st = _UavControllerState(uav_id=uav_id, link_manager=lm, link_state=ls, last_gnb_id=ls.serving_gnb_id)
        self._uav_states[uav_id] = st
        return st

    def get_committed_assignment(self, uav_id: str) -> Optional[Tuple[str, int]]:
        with self._lock:
            st = self._uav_states.get(uav_id)
            if st is None:
                return None
            return st.link_state.serving_gnb_id, int(st.link_state.serving_beam_idx)

    @staticmethod
    def _track_matches_uav(trk: FusedEnvironmentalTrack, uav_id: str) -> bool:
        if trk.associated_uav_label == uav_id:
            return True
        if uav_id in trk.source_uav_ids:
            return True
        if trk.track_id == f"TRK_{uav_id}":
            return True
        return False

    def _resolve_operational_uav_states(
        self,
        *,
        registered_uav_ids: Sequence[str],
        fused_tracks: Sequence[FusedEnvironmentalTrack],
        recent_uav_observations: Sequence[UavSensorObservation],
        current_time_s: float,
    ) -> Dict[str, Dict[str, Any]]:
        """Map each UAV ID exclusively to sensor-derived track / onboard estimate (zero truth access)."""
        usable_tracks = [
            t
            for t in fused_tracks
            if t.valid and t.lifecycle_state in (TrackLifecycleState.CONFIRMED, TrackLifecycleState.COASTING, TrackLifecycleState.TENTATIVE)
        ]
        # Prefer CONFIRMED > COASTING > TENTATIVE
        state_rank = {
            TrackLifecycleState.CONFIRMED: 0,
            TrackLifecycleState.COASTING: 1,
            TrackLifecycleState.TENTATIVE: 2,
        }
        usable_tracks.sort(key=lambda t: (state_rank.get(t.lifecycle_state, 9), -t.confidence, t.position_std_m))

        resolved: Dict[str, Dict[str, Any]] = {}
        assigned_track_ids: Set[str] = set()

        # Pass 1: explicit UAV identity from cooperative fusion / onboard association
        for uid in registered_uav_ids:
            for trk in usable_tracks:
                if trk.track_id in assigned_track_ids:
                    continue
                if self._track_matches_uav(trk, uid):
                    assigned_track_ids.add(trk.track_id)
                    age_s = float(current_time_s) - float(trk.last_observation_timestamp_s)
                    resolved[uid] = {
                        "available": age_s <= self.max_telemetry_age_s,
                        "stale": age_s > self.max_telemetry_age_s,
                        "track": trk,
                        "position_m": trk.estimated_position_m,
                        "velocity_mps": trk.estimated_velocity_mps or (0.0, 0.0, 0.0),
                        "velocity_known": trk.estimated_velocity_mps is not None,
                        "pos_std_m": trk.position_std_m,
                        "confidence": trk.confidence,
                        "lifecycle_state": trk.lifecycle_state.value,
                    }
                    break

        # Pass 2: associate remaining unassigned registered UAVs ONLY using their previous estimated position
        for uid in registered_uav_ids:
            if uid in resolved:
                continue
            obs_match = [
                o
                for o in recent_uav_observations
                if o.valid
                and (o.source_id == uid or o.subject_uav_id == uid)
                and o.estimated_position_m is not None
                and (float(current_time_s) - float(o.timestamp_s)) <= self.max_telemetry_age_s
            ]
            if obs_match:
                latest = max(obs_match, key=lambda o: float(o.timestamp_s))
                p_est = np.asarray(latest.estimated_position_m, dtype=np.float64)
                best_trk = min(
                    (t for t in usable_tracks if t.track_id not in assigned_track_ids),
                    key=lambda t: float(np.linalg.norm(np.asarray(t.estimated_position_m) - p_est)),
                    default=None,
                )
                if best_trk is not None and float(np.linalg.norm(np.asarray(best_trk.estimated_position_m) - p_est)) <= 15.0:
                    assigned_track_ids.add(best_trk.track_id)
                    resolved[uid] = {
                        "available": True,
                        "stale": False,
                        "track": best_trk,
                        "position_m": best_trk.estimated_position_m,
                        "velocity_mps": best_trk.estimated_velocity_mps or latest.estimated_velocity_mps or (0.0, 0.0, 0.0),
                        "velocity_known": best_trk.estimated_velocity_mps is not None or latest.estimated_velocity_mps is not None,
                        "pos_std_m": best_trk.position_std_m,
                        "confidence": best_trk.confidence,
                        "lifecycle_state": best_trk.lifecycle_state.value,
                    }
                    continue
                # Valid onboard observation without fused multi-sensor track yet
                p_std = math.sqrt(sum(float(s) ** 2 for s in (latest.position_std_m or (2.0, 2.0, 2.0))) / 3.0)
                resolved[uid] = {
                    "available": True,
                    "stale": False,
                    "track": None,
                    "position_m": latest.estimated_position_m,
                    "velocity_mps": latest.estimated_velocity_mps or (0.0, 0.0, 0.0),
                    "velocity_known": latest.estimated_velocity_mps is not None,
                    "pos_std_m": p_std,
                    "confidence": float(latest.confidence or 0.45),
                    "lifecycle_state": "ONBOARD_ONLY",
                }
                continue

            # Explicit unavailable state — NEVER falls back to ground truth!
            resolved[uid] = {
                "available": False,
                "stale": True,
                "track": None,
                "position_m": None,
                "velocity_mps": None,
                "velocity_known": False,
                "pos_std_m": float("inf"),
                "confidence": 0.0,
                "lifecycle_state": "UNAVAILABLE",
            }
        return resolved

    def step(
        self,
        *,
        timestamp_s: float,
        dt_s: float,
        registered_uav_ids: Sequence[str],
        fused_tracks: Sequence[FusedEnvironmentalTrack],
        gnb_configs: Sequence[Dict[str, Any]],
        recent_uav_observations: Sequence[UavSensorObservation] = (),
        priorities: Optional[Dict[str, Dict[str, Any]]] = None,
        enable_ml: bool = True,
        cooperative: bool = True,
        proposed_waypoints_m: Optional[Dict[str, Tuple[float, float, float]]] = None,
        override_feature_rows: Optional[Dict[str, Dict[str, Any]]] = None,
        commit_to_simulation: bool = True,
    ) -> CooperativeAllocationDecision:
        """Execute one deterministic, zero-truth-leakage cooperative allocation tick."""
        _assert_no_truth_leakage(priorities or {}, "priorities")
        _assert_no_truth_leakage(override_feature_rows or {}, "override_feature_rows")

        t0 = time.perf_counter()
        now_s = float(timestamp_s)

        with self._lock:
            uav_estimates = self._resolve_operational_uav_states(
                registered_uav_ids=registered_uav_ids,
                fused_tracks=fused_tracks,
                recent_uav_observations=recent_uav_observations,
                current_time_s=now_s,
            )

            # Active gNB index map & capacity
            gnb_list = list(gnb_configs)
            g_id_to_idx = {str(g["gnb_id"]): i for i, g in enumerate(gnb_list)}
            g_caps = [max(1, int(g.get("max_drones", 2))) for g in gnb_list]
            g_active = [str(g.get("health", "ACTIVE")) != "OUTAGE" for g in gnb_list]

            # 1. Pairwise uncertainty-aware inter-UAV separation assessment
            sep_warnings: List[Dict[str, Any]] = []
            min_sep_by_uav: Dict[str, Optional[float]] = {uid: None for uid in registered_uav_ids}
            unsafe_sep_uavs: Set[str] = set()
            active_est_ids = [uid for uid in registered_uav_ids if uav_estimates[uid]["available"]]

            for i in range(len(active_est_ids)):
                ui = active_est_ids[i]
                pi = np.asarray(
                    (proposed_waypoints_m or {}).get(ui, uav_estimates[ui]["position_m"]),
                    dtype=np.float64,
                )
                si = float(uav_estimates[ui]["pos_std_m"])
                for j in range(i + 1, len(active_est_ids)):
                    uj = active_est_ids[j]
                    pj = np.asarray(
                        (proposed_waypoints_m or {}).get(uj, uav_estimates[uj]["position_m"]),
                        dtype=np.float64,
                    )
                    sj = float(uav_estimates[uj]["pos_std_m"])
                    raw_dist = float(np.linalg.norm(pi - pj))
                    eff_sep = raw_dist - self.uncertainty_sep_sigma * (si + sj)
                    for u_key in (ui, uj):
                        cur_min = min_sep_by_uav[u_key]
                        if cur_min is None or eff_sep < cur_min:
                            min_sep_by_uav[u_key] = round(eff_sep, 3)
                    if eff_sep < self.min_uav_separation_m:
                        sep_warnings.append(
                            {
                                "uav_a": ui,
                                "uav_b": uj,
                                "raw_distance_m": round(raw_dist, 3),
                                "effective_separation_m": round(eff_sep, 3),
                                "required_min_m": self.min_uav_separation_m,
                                "advisory": "DECONFLICT_ALTITUDE_OR_HOLD",
                            }
                        )
                        unsafe_sep_uavs.add(ui)
                        unsafe_sep_uavs.add(uj)

            # 2. Compute per-UAV link estimates & Phase 8.6 causal predictions across gNBs
            per_uav_eval: Dict[str, Dict[str, Any]] = {}
            degraded_uavs: List[str] = []
            cf_results: List[CounterfactualVerificationResult] = []

            for uid in registered_uav_ids:
                est = uav_estimates[uid]
                u_st = self._get_or_init_uav_state(uid, gnb_list)
                prio_info = (priorities or {}).get(uid, {})
                prio_w = float(prio_info.get("priority_weight", 1.0))

                if not est["available"] or est["position_m"] is None:
                    degraded_uavs.append(uid)
                    per_uav_eval[uid] = {
                        "available": False,
                        "priority_weight": prio_w,
                        "degraded_reason": "no_valid_fused_track_or_observation",
                    }
                    continue

                pos = tuple(float(x) for x in est["position_m"][:3])
                vel = tuple(float(x) for x in est["velocity_mps"][:3])
                pos_std = float(est["pos_std_m"])

                links: List[GeometricLinkEstimate] = []
                for g in gnb_list:
                    gid_s = str(g["gnb_id"])
                    if str(g.get("health", "ACTIVE")) == "OUTAGE":
                        links.append(
                            GeometricLinkEstimate(
                                gnb_id=gid_s,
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
                        g_pos = g["position"]
                        vis_r = self.vis.check_visibility(gid_s, g_pos, uid, pos)
                        refl_cands = (
                            self.refl.generate_candidates(gid_s, g_pos, uid, pos, max_candidates=2)
                            if str(vis_r.status.value) != "LOS"
                            else ()
                        )
                        links.append(
                            estimate_geometric_link_for_gnb(
                                gnb_id=gid_s,
                                gnb_pos=g_pos,
                                gnb_look_at=g.get("look_at", pos),
                                tx_power_dbm=float(g.get("tx_power_dbm", 30.0)),
                                target_id=uid,
                                target_pos=pos,
                                target_vel=vel,
                                vis_res=vis_r,
                                reflection_candidates=refl_cands,
                                codebook=self.codebook,
                                link_budget=self.link_budget,
                                freq_hz=self.freq_hz,
                            )
                        )

                cur_g_idx = min(int(u_st.link_state.serving_gnb_idx), len(gnb_list) - 1)
                cur_link = links[cur_g_idx]
                backup_candidates = [lk for idx, lk in enumerate(links) if idx != cur_g_idx and g_active[idx]]
                best_bk = max(backup_candidates, key=lambda l: l.estimated_best_beam_snr_db, default=None)

                # Advance counterfactual verification for prior committed action
                if u_st.pending_cf_action is not None:
                    pend = u_st.pending_cf_action
                    cf_gnb_idx = int(pend["pre_gnb_idx"])
                    cf_snr = links[cf_gnb_idx].estimated_best_beam_snr_db if cf_gnb_idx < len(links) else None
                    cf_res = self.verifier.verify(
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
                    cf_results.append(cf_res)
                    u_st.pending_cf_action = None

                # Update strictly causal history BEFORE prediction (never leaks future label!)
                u_st.past_vis.append(bool(cur_link.geom_los))
                u_st.past_snr.append(float(cur_link.estimated_best_beam_snr_db))
                u_st.past_vis = u_st.past_vis[-12:]
                u_st.past_snr = u_st.past_snr[-12:]

                feat_dt_s = float(dt_s) if float(dt_s) > 1e-4 else 0.25
                feat_prev_vel = u_st.prev_vel_mps if float(dt_s) > 1e-6 else None
                feat_row, _ = build_phase8_6_causal_feature_row(
                    entity_id=uid,
                    primary_gnb_id=str(gnb_list[cur_g_idx]["gnb_id"]),
                    primary_gnb_pos=gnb_list[cur_g_idx]["position"],
                    position_m=pos,
                    velocity_mps=vel,
                    prev_velocity_mps=feat_prev_vel,
                    dt_s=feat_dt_s,
                    vis_kernel=self.vis,
                    refl_kernel=self.refl,
                    past_visibility_history=u_st.past_vis[:-1] if len(u_st.past_vis) > 1 else u_st.past_vis,
                    past_snr_history=u_st.past_snr[:-1] if len(u_st.past_snr) > 1 else u_st.past_snr,
                    prev_obs=u_st.prev_obs,
                    freq_hz=self.freq_hz,
                    telemetry_available=True,
                )
                if override_feature_rows and uid in override_feature_rows:
                    feat_row = dict(override_feature_rows[uid])

                if enable_ml:
                    pred = self.predictor.predict_step(
                        feat_row,
                        observation_timestamp_s=now_s,
                        prediction_timestamp_s=round(now_s + 1.0, 4),
                    )
                else:
                    pred = {
                        "valid": False,
                        "invalid_reason": "ml_disabled_by_policy",
                        "blockage_prob": None,
                        "degradation_prob": None,
                        "outage_prob": None,
                        "predicted_snr_db": None,
                        "predicted_link_quality": None,
                        "confidence": 0.0,
                    }

                u_st.prev_vel_mps = vel if est["velocity_known"] else u_st.prev_vel_mps
                u_st.prev_obs = {
                    "timestamp_s": now_s,
                    "snr_db": cur_link.estimated_best_beam_snr_db,
                    "los_available": cur_link.geom_los,
                    "delay_spread_ns": 18.0 if cur_link.geom_los else 52.0,
                    "doppler_hz": cur_link.estimated_doppler_hz,
                    "backup_snr_db": best_bk.estimated_best_beam_snr_db if best_bk else None,
                    "backup_los_available": best_bk.geom_los if best_bk else None,
                    "source": "geometric_estimate_from_fused_track",
                }

                # Compute per-gNB cooperative utilities factoring uncertainty & predictions
                unc_penalty_db = min(6.0, 0.35 * pos_std)
                pred_valid = bool(pred.get("valid", False))
                blk_p = float(pred["blockage_prob"]) if (pred_valid and pred.get("blockage_prob") is not None) else 0.0
                deg_p = float(pred["degradation_prob"]) if (pred_valid and pred.get("degradation_prob") is not None) else 0.0
                conf = float(pred.get("confidence", 0.0)) if pred_valid else float(est["confidence"]) * 0.65

                cand_scores: List[float] = []
                for gi, lk in enumerate(links):
                    if not g_active[gi]:
                        cand_scores.append(-1e6)
                        continue
                    score = float(lk.estimated_best_beam_snr_db) - unc_penalty_db
                    if gi == cur_g_idx:
                        # Penalize staying on current link if Phase 8.6 validly predicts upcoming blockage/degradation
                        score += self.safety_policy.handover_hysteresis_db
                        if enable_ml and pred_valid:
                            score -= 10.0 * max(0.0, blk_p - 0.35) + 6.0 * max(0.0, deg_p - 0.45)
                    if gi != cur_g_idx:
                        score -= self.safety_policy.gnb_switch_cost_db
                        # Demote candidates that fail deterministic SafetyGate viability when primary isn't critical
                        if lk.estimated_best_beam_snr_db < self.safety_policy.min_backup_viable_snr_db or (
                            self.safety_policy.require_backup_visibility_or_rf
                            and (not lk.geom_los)
                            and lk.estimated_best_beam_snr_db < (self.safety_policy.reactive_snr_threshold_db + 2.0)
                        ):
                            score -= 100.0
                    cand_scores.append(score)

                per_uav_eval[uid] = {
                    "available": True,
                    "priority_weight": prio_w,
                    "links": links,
                    "cur_g_idx": cur_g_idx,
                    "pred": pred,
                    "pred_valid": pred_valid,
                    "effective_confidence": round(min(float(est["confidence"]), conf) if pred_valid else float(est["confidence"]) * 0.65, 4),
                    "cand_scores": cand_scores,
                    "track": est["track"],
                    "lifecycle_state": est["lifecycle_state"],
                }

            # 3. Cooperative gNB capacity-respecting assignment vs independent
            active_uavs = [uid for uid in registered_uav_ids if per_uav_eval[uid]["available"]]
            loads = [0 for _ in gnb_list]
            chosen_gnb: Dict[str, int] = {}
            conflicts_resolved = 0

            if cooperative and active_uavs:
                # Assign safety-constrained (low-conf / cooldown-locked) UAVs on active serving gNB first
                # so high-confidence switch-eligible UAVs handle capacity offloading cleanly.
                def _can_offload(u: str) -> bool:
                    e = per_uav_eval[u]
                    st_u = self._uav_states[u]
                    c_snr = e["links"][e["cur_g_idx"]].estimated_best_beam_snr_db
                    crit = c_snr < self.safety_policy.critical_snr_db
                    conf_ok = crit or (e["effective_confidence"] >= self.safety_policy.min_action_confidence)
                    return conf_ok and st_u.link_manager.can_switch_gnb(st_u.link_state, emergency=crit)

                ordered_uavs = sorted(
                    active_uavs,
                    key=lambda u: (
                        0 if (not _can_offload(u) and g_active[per_uav_eval[u]["cur_g_idx"]]) else 1,
                        -per_uav_eval[u]["priority_weight"],
                        per_uav_eval[u]["links"][per_uav_eval[u]["cur_g_idx"]].estimated_best_beam_snr_db,
                    ),
                )
                for uid in ordered_uavs:
                    scores = per_uav_eval[uid]["cand_scores"]
                    cur_gi = per_uav_eval[uid]["cur_g_idx"]
                    can_sw = _can_offload(uid)
                    ranked = sorted(range(len(gnb_list)), key=lambda gi: scores[gi], reverse=True)
                    best_unconstrained = ranked[0]
                    picked = None
                    if not can_sw and g_active[cur_gi] and loads[cur_gi] < g_caps[cur_gi]:
                        picked = cur_gi
                    if picked is None:
                        for gi in ranked:
                            if not g_active[gi]:
                                continue
                            if gi != cur_gi and not can_sw:
                                continue
                            if loads[gi] < g_caps[gi]:
                                picked = gi
                                break
                    if picked is None:
                        picked = cur_gi if (not can_sw and g_active[cur_gi]) else next((gi for gi in ranked if g_active[gi]), 0)
                    if picked != best_unconstrained:
                        conflicts_resolved += 1
                    chosen_gnb[uid] = picked
                    loads[picked] += 1
            else:
                for uid in active_uavs:
                    scores = per_uav_eval[uid]["cand_scores"]
                    picked = max((gi for gi in range(len(gnb_list)) if g_active[gi]), key=lambda gi: scores[gi], default=0)
                    chosen_gnb[uid] = picked
                    loads[picked] += 1

            # 4. Validate every proposal through DeterministicSafetyGate + collision gate + apply
            actions_out: List[UavAllocationAction] = []
            final_gnb_loads: Dict[str, int] = {gid: 0 for gid in self._gnb_ids}

            for uid in registered_uav_ids:
                ev = per_uav_eval[uid]
                u_st = self._get_or_init_uav_state(uid, gnb_list)

                if not ev["available"]:
                    cur_g_id = self._gnb_ids[u_st.link_state.serving_gnb_idx]
                    final_gnb_loads[cur_g_id] = final_gnb_loads.get(cur_g_id, 0) + 1
                    actions_out.append(
                        UavAllocationAction(
                            uav_id=uid,
                            track_id=None,
                            lifecycle_state="UNAVAILABLE",
                            serving_gnb_id=cur_g_id,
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
                            priority_weight=ev["priority_weight"],
                            action_applied=False,
                            degraded_reason=ev.get("degraded_reason"),
                            separation_safe=True,
                            min_peer_effective_sep_m=min_sep_by_uav.get(uid),
                        )
                    )
                    continue

                links = ev["links"]
                cur_g_idx = ev["cur_g_idx"]
                tgt_g_idx = chosen_gnb[uid]
                cur_link = links[cur_g_idx]
                tgt_link = links[tgt_g_idx]
                pred = ev["pred"]
                pred_valid = ev["pred_valid"]

                cur_beam_idx = min(int(u_st.link_state.serving_beam_idx), max(0, len(cur_link.beam_snrs_db) - 1))
                cur_beam_snr = float(cur_link.beam_snrs_db[cur_beam_idx]) if len(cur_link.beam_snrs_db) > 0 else float(cur_link.estimated_best_beam_snr_db)
                beam_gain_db = float(tgt_link.estimated_best_beam_snr_db) - cur_beam_snr

                if tgt_g_idx != cur_g_idx:
                    proposed_action = "SWITCH_LINK"
                elif enable_ml and pred_valid and float(pred.get("blockage_prob") or 0.0) >= 0.45:
                    proposed_action = "HANDOVER_PREPARE"
                elif (
                    tgt_link.estimated_best_beam_idx != u_st.link_state.serving_beam_idx
                    and beam_gain_db > self.safety_policy.beam_switch_cost_db
                    and u_st.link_manager.can_switch_beam(u_st.link_state)
                ):
                    proposed_action = "CHANGE_BEAM"
                else:
                    proposed_action = "MAINTAIN"

                # Enforce uncertainty-aware separation constraint on proposed spatial coordination moves
                sep_safe = uid not in unsafe_sep_uavs
                spatial_proposal = bool(proposed_waypoints_m and uid in proposed_waypoints_m)
                if spatial_proposal and not sep_safe:
                    sd = SafetyDecision(
                        approved=False,
                        approved_action="HOLD_DECONFLICT",
                        target_gnb_idx=cur_g_idx,
                        target_beam_idx=int(u_st.link_state.serving_beam_idx),
                        rejections=[
                            SafetyRejection(
                                action="COOPERATIVE_MANEUVER",
                                gate_name="UNCERTAINTY_SEPARATION_GATE",
                                reason=f"Effective inter-UAV separation {min_sep_by_uav[uid]}m < {self.min_uav_separation_m}m.",
                            )
                        ],
                    )
                else:
                    rec_elapsed = (now_s - u_st.recovery_started_s) if u_st.recovery_started_s is not None else 0.0
                    cur_beam_idx = min(int(u_st.link_state.serving_beam_idx), max(0, len(cur_link.beam_snrs_db) - 1))
                    active_cur_snr = (
                        float(cur_link.beam_snrs_db[cur_beam_idx])
                        if proposed_action == "CHANGE_BEAM" and len(cur_link.beam_snrs_db) > 0
                        else float(cur_link.estimated_best_beam_snr_db)
                    )
                    sd = self.safety_gate.evaluate(
                        proposed_action=proposed_action,
                        target_gnb_idx=tgt_g_idx,
                        target_beam_idx=int(tgt_link.estimated_best_beam_idx),
                        link_state=u_st.link_state,
                        link_manager=u_st.link_manager,
                        cur_snr_db=active_cur_snr,
                        target_snr_db=float(tgt_link.estimated_best_beam_snr_db),
                        prediction_confidence=float(ev["effective_confidence"]),
                        backup_los_viable=bool(tgt_link.geom_los),
                        primary_los_viable=bool(links[0].geom_los),
                        primary_best_snr_db=float(links[0].estimated_best_beam_snr_db),
                        recovery_elapsed_s=rec_elapsed,
                        comm_stale=False,
                        beam_snrs_available=True,
                        prediction_valid=pred_valid or (proposed_action in ("MAINTAIN", "CHANGE_BEAM") or not enable_ml),
                    )

                final_g = int(sd.target_gnb_idx)
                final_b = int(sd.target_beam_idx)
                if commit_to_simulation:
                    switched_gnb = final_g != u_st.link_state.serving_gnb_idx
                    switched_beam = final_b != u_st.link_state.serving_beam_idx
                    if switched_gnb and sd.approved_action in ("SWITCH_LINK", "RETURN_TO_PREFERRED", "RECOVERY_MODE"):
                        u_st.pending_cf_action = {
                            "action_id": f"{uid}_{int(now_s * 1000)}",
                            "action_type": sd.approved_action,
                            "issued_at_s": now_s,
                            "pre_gnb_idx": cur_g_idx,
                            "pre_snr_db": cur_link.estimated_best_beam_snr_db,
                            "expected_snr_db": links[final_g].estimated_best_beam_snr_db,
                            "switch_cost_db": self.safety_policy.gnb_switch_cost_db,
                        }
                        lm_action = "RECOVERY_MODE" if sd.approved_action == "RECOVERY_MODE" else "SWITCH_LINK"
                        u_st.link_manager.apply_action(
                            u_st.link_state,
                            action=lm_action,
                            target_gnb_idx=final_g,
                            target_beam_idx=final_b,
                            reason="; ".join(sd.audit_notes) if sd.audit_notes else sd.approved_action,
                            step_idx=max(len(u_st.link_state.history), getattr(u_st.link_state, "total_steps", 0)) + 1,
                            timestamp_s=now_s,
                            measured_snr_db=float(links[final_g].estimated_best_beam_snr_db),
                        )
                        u_st.link_state.in_recovery_mode = final_g != 0
                        if final_g != 0 and u_st.recovery_started_s is None:
                            u_st.recovery_started_s = now_s
                        elif final_g == 0:
                            u_st.recovery_started_s = None
                    else:
                        lm_action = "CHANGE_BEAM" if (switched_beam and sd.approved) else "MAINTAIN"
                        u_st.link_manager.apply_action(
                            u_st.link_state,
                            action=lm_action,
                            target_gnb_idx=u_st.link_state.serving_gnb_idx,
                            target_beam_idx=final_b if (switched_beam and sd.approved) else u_st.link_state.serving_beam_idx,
                            reason="; ".join(sd.audit_notes) if sd.audit_notes else sd.approved_action,
                            step_idx=max(len(u_st.link_state.history), getattr(u_st.link_state, "total_steps", 0)) + 1,
                            timestamp_s=now_s,
                            measured_snr_db=float(links[u_st.link_state.serving_gnb_idx].estimated_best_beam_snr_db),
                        )

                final_g_id = self._gnb_ids[final_g]
                final_gnb_loads[final_g_id] = final_gnb_loads.get(final_g_id, 0) + 1
                trk_obj = ev["track"]
                actions_out.append(
                    UavAllocationAction(
                        uav_id=uid,
                        track_id=trk_obj.track_id if trk_obj else None,
                        lifecycle_state=str(ev["lifecycle_state"]),
                        serving_gnb_id=final_g_id,
                        serving_beam_idx=final_b,
                        proposed_action=proposed_action,
                        approved_action=sd.approved_action,
                        safety_approved=bool(sd.approved),
                        safety_rejections=tuple(r.reason for r in sd.rejections),
                        estimated_snr_db=round(float(links[final_g].estimated_best_beam_snr_db), 3),
                        predicted_snr_1s_db=pred.get("predicted_snr_db"),
                        predicted_blockage_prob=pred.get("blockage_prob"),
                        predicted_degradation_prob=pred.get("degradation_prob"),
                        prediction_valid=bool(pred_valid),
                        prediction_confidence=float(ev["effective_confidence"]),
                        utility_score=round(float(ev["cand_scores"][final_g]), 3),
                        priority_weight=float(ev["priority_weight"]),
                        action_applied=bool(commit_to_simulation and sd.approved),
                        degraded_reason=None if sep_safe else "inter_uav_separation_below_threshold",
                        separation_safe=sep_safe,
                        min_peer_effective_sep_m=min_sep_by_uav.get(uid),
                    )
                )

            alloc_ms = (time.perf_counter() - t0) * 1000.0
            return CooperativeAllocationDecision(
                timestamp_s=now_s,
                policy_mode=("COOP_PREDICTIVE_ML" if (cooperative and enable_ml) else ("COOP_NO_ML" if cooperative else ("INDEP_ML" if enable_ml else "INDEP_REACTIVE"))),
                actions=actions_out,
                gnb_loads=final_gnb_loads,
                resource_conflicts_resolved=conflicts_resolved,
                separation_warnings=sep_warnings,
                degraded_uavs=degraded_uavs,
                counterfactual_results=cf_results,
                allocation_latency_ms=round(alloc_ms, 4),
                committed_to_simulation=bool(commit_to_simulation),
            )
