"""Phase 9.3 immutable Fleet-Wide Network State Model with strict truth isolation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from controller.link_manager import LinkState
from network_intelligence.phase8_5.propagation.geometric_link_estimator import GeometricLinkEstimate
from network_intelligence.phase9_2.cooperative_coordinator import _assert_no_truth_leakage


@dataclass(frozen=True)
class PropagationAiState:
    """Explicit propagation estimate + Phase 8.6 causal forecast for one (UAV, gNB) pair."""

    uav_id: str
    gnb_id: str
    gnb_idx: int
    geom_los: bool
    vis_status: str
    path_distance_m: float
    estimated_snr_db: Optional[float]
    estimated_best_beam_idx: int
    estimated_best_beam_snr_db: Optional[float]
    active_beam_snr_db: Optional[float]
    beam_snrs_db: Tuple[float, ...]
    estimated_link_quality: float
    predicted_blockage_prob: Optional[float] = None
    predicted_degradation_prob: Optional[float] = None
    predicted_outage_prob: Optional[float] = None
    predicted_snr_1s_db: Optional[float] = None
    prediction_horizon_s: float = 1.0
    prediction_timestamp_s: Optional[float] = None
    prediction_valid: bool = False
    prediction_confidence: float = 0.0
    prediction_invalid_reason: Optional[str] = None
    provenance: str = "geometric_estimate_and_phase86"


@dataclass(frozen=True)
class UavOperationalState:
    """Versioned, sensor-derived UAV operational & link state (never simulation truth)."""

    uav_id: str
    available: bool
    stale: bool
    is_initial_bootstrap: bool
    position_m: Optional[Tuple[float, float, float]]
    velocity_mps: Optional[Tuple[float, float, float]]
    velocity_known: bool
    position_std_m: float
    track_id: Optional[str]
    lifecycle_state: str  # "CONFIRMED" | "TENTATIVE" | "COASTING" | "ONBOARD_ONLY" | "UNAVAILABLE"
    telemetry_age_s: float
    sensor_confidence: float
    serving_gnb_idx: int
    serving_gnb_id: str
    serving_beam_idx: int
    steps_since_gnb_switch: int
    steps_since_beam_switch: int
    gnb_switch_count: int
    in_recovery_mode: bool
    priority_weight: float
    separation_safe: bool = True
    min_peer_effective_sep_m: Optional[float] = None
    provenance: str = "sensor_derived_operational_state"


@dataclass(frozen=True)
class GnbResourceState:
    """Current gNB availability, capacity, load, and geometric coordinates."""

    gnb_idx: int
    gnb_id: str
    position_m: Tuple[float, float, float]
    available: bool
    health: str
    capacity: int
    current_assigned_count: int
    provenance: str = "network_topology_state"


@dataclass(frozen=True)
class FleetOptimizationSnapshot:
    """Immutable, version-checked operational snapshot consumed by Phase 9.3 optimizer."""

    snapshot_id: str
    version: int
    timestamp_s: float
    dt_s: float
    uavs: Tuple[UavOperationalState, ...]
    gnbs: Tuple[GnbResourceState, ...]
    links: Dict[str, Tuple[PropagationAiState, ...]]  # uav_id -> tuple indexed by gnb_idx
    gnb_switch_cost_db: float
    beam_switch_cost_db: float
    handover_hysteresis_db: float
    min_action_confidence: float
    min_backup_viable_snr_db: float
    min_drones_per_gnb_default: int = 2
    valid: bool = True
    temporal_inconsistency_reason: Optional[str] = None
    provenance: str = "phase9_3_operational_snapshot"

    def to_summary_dict(self) -> Dict[str, Any]:
        return {
            "snapshot_id": self.snapshot_id,
            "version": int(self.version),
            "timestamp_s": round(float(self.timestamp_s), 4),
            "fleet_size": len(self.uavs),
            "available_uavs": sum(1 for u in self.uavs if u.available),
            "active_gnbs": sum(1 for g in self.gnbs if g.available),
            "valid": bool(self.valid),
            "temporal_inconsistency_reason": self.temporal_inconsistency_reason,
            "uavs": [asdict(u) for u in self.uavs],
            "gnbs": [asdict(g) for g in self.gnbs],
        }


def build_fleet_optimization_snapshot(
    *,
    snapshot_id: str,
    version: int,
    timestamp_s: float,
    dt_s: float,
    uav_ids: Sequence[str],
    uav_estimates: Dict[str, Dict[str, Any]],
    uav_link_states: Dict[str, LinkState],
    gnb_configs: Sequence[Dict[str, Any]],
    per_uav_links: Dict[str, Sequence[GeometricLinkEstimate]],
    per_uav_preds: Dict[str, Sequence[Dict[str, Any]]],
    priorities: Dict[str, float],
    min_peer_sep_by_uav: Dict[str, Optional[float]],
    unsafe_sep_uavs: Sequence[str],
    gnb_switch_cost_db: float = 4.0,
    beam_switch_cost_db: float = 1.5,
    handover_hysteresis_db: float = 2.0,
    min_action_confidence: float = 0.60,
    min_backup_viable_snr_db: float = 8.0,
    max_telemetry_skew_s: float = 1.5,
) -> FleetOptimizationSnapshot:
    """Assemble an immutable operational snapshot sorted canonically by uav_id."""
    _assert_no_truth_leakage(uav_estimates, "uav_estimates")

    canonical_ids = sorted(str(uid) for uid in uav_ids)
    gnb_ids = [str(g["gnb_id"]) for g in gnb_configs]
    current_loads = {gid: 0 for gid in gnb_ids}
    temporal_reason: Optional[str] = None

    uav_states_out: List[UavOperationalState] = []
    for uid in canonical_ids:
        est = uav_estimates.get(uid, {})
        ls = uav_link_states[uid]
        trk = est.get("track")
        avail = bool(est.get("available", False))
        stale = bool(est.get("stale", not avail))
        obs_ts = float(trk.last_observation_timestamp_s) if trk is not None else float(est.get("observation_timestamp_s", timestamp_s))
        age_s = max(0.0, float(timestamp_s) - obs_ts) if avail else float("inf")
        if avail and obs_ts > float(timestamp_s) + 0.05:
            temporal_reason = f"future_observation_timestamp_for_{uid}"

        is_initial = (len(ls.history) == 0) and (ls.steps_since_gnb_switch >= 100)
        srv_idx = min(int(ls.serving_gnb_idx), max(0, len(gnb_ids) - 1))
        srv_id = gnb_ids[srv_idx] if gnb_ids else ls.serving_gnb_id
        if avail and srv_id in current_loads and not is_initial:
            current_loads[srv_id] += 1

        uav_states_out.append(
            UavOperationalState(
                uav_id=uid,
                available=avail,
                stale=stale,
                is_initial_bootstrap=is_initial,
                position_m=tuple(float(x) for x in est["position_m"][:3]) if est.get("position_m") is not None else None,
                velocity_mps=tuple(float(x) for x in est["velocity_mps"][:3]) if est.get("velocity_mps") is not None else None,
                velocity_known=bool(est.get("velocity_known", False)),
                position_std_m=float(est.get("pos_std_m", float("inf"))),
                track_id=trk.track_id if trk is not None else est.get("track_id"),
                lifecycle_state=str(est.get("lifecycle_state", "UNAVAILABLE")),
                telemetry_age_s=round(age_s, 4) if math.isfinite(age_s) else float("inf"),
                sensor_confidence=float(est.get("confidence", 0.0)),
                serving_gnb_idx=srv_idx,
                serving_gnb_id=srv_id,
                serving_beam_idx=int(ls.serving_beam_idx),
                steps_since_gnb_switch=int(ls.steps_since_gnb_switch),
                steps_since_beam_switch=int(ls.steps_since_beam_switch),
                gnb_switch_count=int(ls.gnb_switch_count),
                in_recovery_mode=bool(ls.in_recovery_mode),
                priority_weight=float(priorities.get(uid, 1.0)),
                separation_safe=uid not in unsafe_sep_uavs,
                min_peer_effective_sep_m=min_peer_sep_by_uav.get(uid),
                provenance="onboard_or_fused_track_estimate" if avail else "unavailable",
            )
        )

    gnb_states_out: List[GnbResourceState] = []
    for gi, g in enumerate(gnb_configs):
        gid = str(g["gnb_id"])
        health = str(g.get("health", "ACTIVE"))
        avail = bool(g.get("available", True)) and health != "OUTAGE"
        gnb_states_out.append(
            GnbResourceState(
                gnb_idx=gi,
                gnb_id=gid,
                position_m=tuple(float(x) for x in g["position"][:3]),
                available=avail,
                health=health,
                capacity=max(1, int(g.get("max_drones", 2))),
                current_assigned_count=current_loads.get(gid, 0),
            )
        )

    links_out: Dict[str, Tuple[PropagationAiState, ...]] = {}
    for uid in canonical_ids:
        ls = uav_link_states[uid]
        geom_list = per_uav_links.get(uid, ())
        pred_list = per_uav_preds.get(uid, ())
        pair_states: List[PropagationAiState] = []
        for gi, g in enumerate(gnb_states_out):
            lk = geom_list[gi] if gi < len(geom_list) else None
            pr = pred_list[gi] if gi < len(pred_list) else {}
            if lk is None or not g.available:
                pair_states.append(
                    PropagationAiState(
                        uav_id=uid,
                        gnb_id=g.gnb_id,
                        gnb_idx=gi,
                        geom_los=False,
                        vis_status="OUTAGE" if not g.available else "UNAVAILABLE",
                        path_distance_m=9999.0,
                        estimated_snr_db=None,
                        estimated_best_beam_idx=0,
                        estimated_best_beam_snr_db=None,
                        active_beam_snr_db=None,
                        beam_snrs_db=(),
                        estimated_link_quality=0.0,
                        provenance="unavailable",
                    )
                )
                continue

            b_snrs = tuple(float(x) for x in lk.beam_snrs_db) if lk.beam_snrs_db is not None else ()
            act_b = min(int(ls.serving_beam_idx), max(0, len(b_snrs) - 1))
            act_snr = float(b_snrs[act_b]) if b_snrs else float(lk.estimated_best_beam_snr_db)
            pred_ok = bool(pr.get("valid", False))
            pair_states.append(
                PropagationAiState(
                    uav_id=uid,
                    gnb_id=g.gnb_id,
                    gnb_idx=gi,
                    geom_los=bool(lk.geom_los),
                    vis_status=str(lk.vis_status),
                    path_distance_m=float(lk.path_distance_m),
                    estimated_snr_db=float(lk.estimated_iso_snr_db),
                    estimated_best_beam_idx=int(lk.estimated_best_beam_idx),
                    estimated_best_beam_snr_db=float(lk.estimated_best_beam_snr_db),
                    active_beam_snr_db=act_snr,
                    beam_snrs_db=b_snrs,
                    estimated_link_quality=float(lk.estimated_link_quality),
                    predicted_blockage_prob=pr.get("blockage_prob") if pred_ok else None,
                    predicted_degradation_prob=pr.get("degradation_prob") if pred_ok else None,
                    predicted_outage_prob=pr.get("outage_prob") if pred_ok else None,
                    predicted_snr_1s_db=pr.get("predicted_snr_db") if pred_ok else None,
                    prediction_horizon_s=float(pr.get("horizon_s", 1.0)),
                    prediction_timestamp_s=pr.get("prediction_timestamp_s"),
                    prediction_valid=pred_ok,
                    prediction_confidence=float(pr.get("confidence", 0.0)) if pred_ok else 0.0,
                    prediction_invalid_reason=pr.get("invalid_reason"),
                )
            )
        links_out[uid] = tuple(pair_states)

    return FleetOptimizationSnapshot(
        snapshot_id=snapshot_id,
        version=int(version),
        timestamp_s=float(timestamp_s),
        dt_s=float(dt_s),
        uavs=tuple(uav_states_out),
        gnbs=tuple(gnb_states_out),
        links=links_out,
        gnb_switch_cost_db=float(gnb_switch_cost_db),
        beam_switch_cost_db=float(beam_switch_cost_db),
        handover_hysteresis_db=float(handover_hysteresis_db),
        min_action_confidence=float(min_action_confidence),
        min_backup_viable_snr_db=float(min_backup_viable_snr_db),
        valid=temporal_reason is None,
        temporal_inconsistency_reason=temporal_reason,
    )
