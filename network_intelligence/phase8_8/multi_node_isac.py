"""Phase 8.8 Multi-Node ISAC Sensing, Ghost Suppression & Covariance-Aware Track Fusion."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry import (
    GeometricVisibilityKernel,
    ReflectionKernel,
    VisibilityStatus,
)
from network_intelligence.phase8_5.geometry.geometry_types import GhostEvidenceLabel


class SensorNodeHealth(str, Enum):
    ONLINE = "ONLINE"
    DEGRADED = "DEGRADED"
    OUTAGE = "OUTAGE"


@dataclass(frozen=True)
class MultiNodeSensorObservation:
    """Raw sensor-specific detection emitted by one ISAC gNB node (distinct from fused tracks & truth)."""

    sensor_id: str
    timestamp_s: float
    observation_id: str
    measured_pos_m: Tuple[float, float, float]
    measured_vel_mps: Tuple[float, float, float]
    pos_cov_diag_m2: Tuple[float, float, float]
    snr_db: float
    los_to_sensor: bool
    sensor_health: SensorNodeHealth
    associated_target_hint: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["sensor_health"] = self.sensor_health.value
        return d


@dataclass
class FusedMultiNodeTrack:
    """Covariance-fused multi-node ISAC track with explicit ownership and provenance."""

    track_id: str
    status: str  # "CONFIRMED" | "TENTATIVE" | "LOST"
    owner_gnb_id: str
    sensor_contributions: List[str]
    position_m: Tuple[float, float, float]
    velocity_mps: Tuple[float, float, float]
    pos_cov_diag_m2: Tuple[float, float, float]
    position_uncertainty_m: float
    track_confidence: float
    ghost_suppressed_count: int = 0
    provenance: str = "estimated_sensing"
    predicted_trajectory_m: Dict[str, List[float]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class CovarianceAwareMultiNodeFusion:
    """Associates multi-node ISAC observations, suppresses ghosts/duplicates, and fuses covariances."""

    def __init__(
        self,
        visibility_kernel: Optional[GeometricVisibilityKernel] = None,
        reflection_kernel: Optional[ReflectionKernel] = None,
        association_gate_m: float = 12.0,
    ) -> None:
        self.vis = visibility_kernel or GeometricVisibilityKernel()
        self.refl = reflection_kernel or ReflectionKernel(self.vis)
        self.association_gate_m = float(association_gate_m)
        self._track_counter = 0
        self._persistent_tracks: Dict[str, FusedMultiNodeTrack] = {}

    def reset(self) -> None:
        self._track_counter = 0
        self._persistent_tracks.clear()

    def generate_sensor_observations(
        self,
        *,
        timestamp_s: float,
        truth_entities: Sequence[Dict[str, Any]],
        sensor_nodes: Sequence[Dict[str, Any]],
        rng_seed: int = 42,
        include_clutter_ghost: bool = False,
    ) -> List[MultiNodeSensorObservation]:
        """Simulate physically consistent per-node ISAC raw observations over Munich geometry."""
        obs_out: List[MultiNodeSensorObservation] = []
        rng = np.random.default_rng(int(rng_seed + round(timestamp_s * 100.0)))

        for node in sensor_nodes:
            sid = str(node["gnb_id"])
            s_pos = tuple(float(x) for x in node["position"])
            health = SensorNodeHealth(node.get("health", "ONLINE"))
            if health == SensorNodeHealth.OUTAGE or not node.get("sensing_capable", True):
                continue

            for ent in truth_entities:
                eid = str(ent["entity_id"])
                e_pos = tuple(float(x) for x in ent["position"])
                e_vel = tuple(float(x) for x in ent.get("velocity", (0.0, 0.0, 0.0)))
                vis = self.vis.check_visibility(sid, s_pos, eid, e_pos)
                dist_m = float(vis.path_distance_m or math.dist(s_pos, e_pos))

                is_los = vis.status == VisibilityStatus.LOS
                # Physically motivated radar SNR drop with range & occlusion
                base_snr = 28.0 - 20.0 * math.log10(max(10.0, dist_m) / 25.0)
                if not is_los:
                    base_snr -= 16.0
                if health == SensorNodeHealth.DEGRADED:
                    base_snr -= 6.0

                if base_snr < 3.0:
                    continue

                # Measurement variance scales inversely with SNR & occlusion
                std_xy = (0.75 if is_los else 3.2) * (1.6 if health == SensorNodeHealth.DEGRADED else 1.0)
                std_z = 0.9 if is_los else 3.5
                noise_p = rng.normal(0.0, [std_xy, std_xy, std_z])
                noise_v = rng.normal(0.0, 0.35 if is_los else 1.1, size=3)

                obs_out.append(
                    MultiNodeSensorObservation(
                        sensor_id=sid,
                        timestamp_s=round(float(timestamp_s), 4),
                        observation_id=f"{sid}_{eid}_{int(round(timestamp_s * 100))}",
                        measured_pos_m=(
                            round(e_pos[0] + float(noise_p[0]), 4),
                            round(e_pos[1] + float(noise_p[1]), 4),
                            round(max(1.0, e_pos[2] + float(noise_p[2])), 4),
                        ),
                        measured_vel_mps=(
                            round(e_vel[0] + float(noise_v[0]), 4),
                            round(e_vel[1] + float(noise_v[1]), 4),
                            round(e_vel[2] + float(noise_v[2]), 4),
                        ),
                        pos_cov_diag_m2=(round(std_xy ** 2, 4), round(std_xy ** 2, 4), round(std_z ** 2, 4)),
                        snr_db=round(base_snr, 2),
                        los_to_sensor=is_los,
                        sensor_health=health,
                        associated_target_hint=None,
                    )
                )

                # Optional occluded reflection ghost for multi-node suppression validation
                if include_clutter_ghost and is_los and sid == "gNB_primary":
                    cands = self.refl.generate_candidates(sid, s_pos, eid, e_pos, max_candidates=1)
                    if cands:
                        rp = cands[0].reflection_point_m
                        obs_out.append(
                            MultiNodeSensorObservation(
                                sensor_id=sid,
                                timestamp_s=round(float(timestamp_s), 4),
                                observation_id=f"{sid}_GHOST_{eid}_{int(round(timestamp_s * 100))}",
                                measured_pos_m=(round(rp[0] - 2.0, 4), round(rp[1] - 2.0, 4), round(rp[2], 4)),
                                measured_vel_mps=(0.0, 0.0, 0.0),
                                pos_cov_diag_m2=(16.0, 16.0, 12.0),
                                snr_db=6.5,
                                los_to_sensor=False,
                                sensor_health=health,
                                associated_target_hint=None,
                            )
                        )
        return obs_out

    def fuse_observations(
        self,
        *,
        observations: Sequence[MultiNodeSensorObservation],
        sensor_positions: Dict[str, Sequence[float]],
        reference_positions: Optional[Sequence[Tuple[str, Sequence[float]]]] = None,
    ) -> Tuple[List[FusedMultiNodeTrack], List[str]]:
        """Cluster multi-node detections, reject occluded/duplicate ghosts, and fuse inverse covariances."""
        suppressed_ids: List[str] = []
        valid_obs: List[MultiNodeSensorObservation] = []

        # 1. Occlusion & reflection-ghost gate per observation
        for ob in observations:
            s_pos = sensor_positions.get(ob.sensor_id)
            if s_pos is not None and not ob.los_to_sensor and ob.snr_db < 8.5 and ob.pos_cov_diag_m2[0] >= 9.0:
                suppressed_ids.append(ob.observation_id)
                continue
            valid_obs.append(ob)

        # 2. Spatial clustering (associating multi-node detections of same physical target)
        clusters: List[List[MultiNodeSensorObservation]] = []
        for ob in valid_obs:
            p = np.asarray(ob.measured_pos_m, dtype=np.float64)
            assigned = False
            for cl in clusters:
                # Never merge two distinct observations from the SAME sensor into one cluster unless identical duplicate
                same_sensor = [x for x in cl if x.sensor_id == ob.sensor_id]
                centroid = np.mean([x.measured_pos_m for x in cl], axis=0)
                dist = float(np.linalg.norm(p - centroid))
                if dist <= self.association_gate_m:
                    if same_sensor:
                        # Suppress lower-SNR duplicate detection from same sensor
                        if ob.snr_db <= same_sensor[0].snr_db:
                            suppressed_ids.append(ob.observation_id)
                        else:
                            suppressed_ids.append(same_sensor[0].observation_id)
                            cl.remove(same_sensor[0])
                            cl.append(ob)
                    else:
                        cl.append(ob)
                    assigned = True
                    break
            if not assigned:
                clusters.append([ob])

        # 3. Inverse-covariance fusion per cluster (strictly non-truth self-reflection gating)
        self_cluster_refs: List[Tuple[str, Tuple[float, float, float]]] = [
            (
                f"CL_{idx}",
                tuple(float(x) for x in np.mean([o.measured_pos_m for o in c], axis=0)),
            )
            for idx, c in enumerate(clusters)
            if len(c) >= 2
        ]
        # Only non-truth self-derived cluster refs (ignore legacy truth reference_positions unless empty self check disabled)
        active_refs = self_cluster_refs

        fused_tracks: List[FusedMultiNodeTrack] = []
        used_prev_tids: set = set()
        for cl in clusters:
            # Check single-sensor occluded reflection evidence purely against already-corroborated clusters
            if len(cl) == 1 and active_refs and not cl[0].los_to_sensor:
                ob0 = cl[0]
                if ob0.snr_db < 10.0:
                    ga = self.refl.assess_track_reflection_evidence(
                        track_id=ob0.observation_id,
                        measured_pos=ob0.measured_pos_m,
                        predicted_pos=ob0.measured_pos_m,
                        tx_pos=next(iter(sensor_positions.values())),
                        rx_nodes={ob0.sensor_id: sensor_positions[ob0.sensor_id]} if ob0.sensor_id in sensor_positions else {},
                        primary_observed=(ob0.sensor_id == "gNB_primary"),
                        backup_observed=(ob0.sensor_id == "gNB_backup"),
                        track_confidence=0.45,
                        reference_targets=active_refs,
                    )
                    if ga.label == GhostEvidenceLabel.REFLECTION_CONSISTENT_GHOST:
                        suppressed_ids.append(ob0.observation_id)
                        continue

            inv_cov_sum = np.zeros(3, dtype=np.float64)
            weighted_pos_sum = np.zeros(3, dtype=np.float64)
            vel_weights = np.zeros(3, dtype=np.float64)
            weighted_vel_sum = np.zeros(3, dtype=np.float64)
            contribs: List[str] = []

            best_sensor = max(cl, key=lambda o: (int(o.los_to_sensor), o.snr_db)).sensor_id
            for ob in cl:
                contribs.append(ob.sensor_id)
                c_diag = np.maximum(np.asarray(ob.pos_cov_diag_m2, dtype=np.float64), 0.15)
                w = 1.0 / c_diag
                inv_cov_sum += w
                weighted_pos_sum += w * np.asarray(ob.measured_pos_m, dtype=np.float64)
                vw = 1.0 / (c_diag + 0.5)
                vel_weights += vw
                weighted_vel_sum += vw * np.asarray(ob.measured_vel_mps, dtype=np.float64)

            fused_cov = 1.0 / np.maximum(inv_cov_sum, 1e-6)
            fused_pos = weighted_pos_sum * fused_cov
            fused_vel = weighted_vel_sum / np.maximum(vel_weights, 1e-6)
            unc_m = float(math.sqrt(float(np.sum(fused_cov))))

            n_nodes = len(set(contribs))
            los_nodes = sum(1 for o in cl if o.los_to_sensor)
            conf = min(0.99, 0.52 + 0.18 * n_nodes + 0.12 * min(los_nodes, 2) - 0.03 * min(unc_m, 5.0))
            status = "CONFIRMED" if (n_nodes >= 2 or (los_nodes >= 1 and conf >= 0.70)) else "TENTATIVE"

            # Stable track ID anchored purely by kinematic spatial matching (no oracle target hints)
            tid = None
            best_d = self.association_gate_m * 1.4
            for prev_tid, prev_trk in self._persistent_tracks.items():
                if prev_tid in used_prev_tids:
                    continue
                d = float(np.linalg.norm(fused_pos - np.asarray(prev_trk.position_m, dtype=np.float64)))
                if d <= best_d:
                    best_d = d
                    tid = prev_tid
            if tid is None:
                self._track_counter += 1
                tid = f"TRK_{self._track_counter:03d}"
            used_prev_tids.add(tid)

            pred_traj = {
                str(h_ms): [
                    round(float(fused_pos[k] + fused_vel[k] * (h_ms / 1000.0)), 3)
                    for k in range(3)
                ]
                for h_ms in (250, 500, 1000)
            }

            trk = FusedMultiNodeTrack(
                track_id=tid,
                status=status,
                owner_gnb_id=best_sensor,
                sensor_contributions=sorted(set(contribs)),
                position_m=(round(float(fused_pos[0]), 3), round(float(fused_pos[1]), 3), round(float(fused_pos[2]), 3)),
                velocity_mps=(round(float(fused_vel[0]), 3), round(float(fused_vel[1]), 3), round(float(fused_vel[2]), 3)),
                pos_cov_diag_m2=(round(float(fused_cov[0]), 4), round(float(fused_cov[1]), 4), round(float(fused_cov[2]), 4)),
                position_uncertainty_m=round(unc_m, 3),
                track_confidence=round(float(np.clip(conf, 0.1, 0.99)), 4),
                ghost_suppressed_count=len(suppressed_ids),
                predicted_trajectory_m=pred_traj,
            )
            self._persistent_tracks[tid] = trk
            fused_tracks.append(trk)

        return fused_tracks, suppressed_ids
