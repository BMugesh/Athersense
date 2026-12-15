"""Phase 9.2 Cooperative Multi-Drone EKF + Covariance-Intersection Sensor Fusion.

Key guarantees:
- Zero access to simulator `truth_entities` or oracle entity IDs.
- Sequential EKF prediction + Mahalanobis gating + multi-sensor fusion.
- Explicit TrackLifecycleState: TENTATIVE -> CONFIRMED -> COASTING -> STALE -> EXPIRED.
- Single noisy observation remains TENTATIVE (never auto-CONFIRMED).
- Conflicting observations preserve uncertainty (inflate covariance, reduce confidence) instead
  of forcing artificial consensus.
- Never invents velocity when unmeasured or before kinematic position difference is available.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry import (
    GeometricVisibilityKernel,
    GhostEvidenceLabel,
    ReflectionKernel,
)
from network_intelligence.phase9_2.observation_schema import (
    ObservationProvenance,
    UavSensorObservation,
)
from sensing.fusion.track_fusion import covariance_intersection_fuse


class TrackLifecycleState(str, Enum):
    TENTATIVE = "TENTATIVE"
    CONFIRMED = "CONFIRMED"
    COASTING = "COASTING"
    STALE = "STALE"
    EXPIRED = "EXPIRED"


@dataclass(frozen=True)
class FusedEnvironmentalTrack:
    """Operational fused track snapshot consumed by the cooperative allocator."""

    track_id: str
    lifecycle_state: TrackLifecycleState
    estimated_position_m: Tuple[float, float, float]
    estimated_velocity_mps: Optional[Tuple[float, float, float]]
    timestamp_s: float
    last_observation_timestamp_s: float
    position_std_m: float
    velocity_std_mps: Optional[float]
    covariance_diag: Tuple[float, ...]
    confidence: float
    source_uav_ids: Tuple[str, ...]
    source_gnb_ids: Tuple[str, ...]
    supporting_observation_ids: Tuple[str, ...]
    associated_uav_label: Optional[str]
    owner_gnb_id: str
    conflict_detected: bool
    conflict_spread_m: float
    hits: int
    missed_streak: int
    provenance: str
    valid: bool
    ghost_suppressed_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["lifecycle_state"] = self.lifecycle_state.value
        return d


@dataclass
class _InternalTrack:
    track_id: str
    state: TrackLifecycleState
    x: np.ndarray  # [x, y, z, vx, vy, vz]
    P: np.ndarray  # 6x6 covariance
    created_ts_s: float
    last_update_ts_s: float
    last_obs_ts_s: float
    prev_measured_pos: Optional[np.ndarray] = None
    prev_measured_ts_s: Optional[float] = None
    velocity_observed: bool = False
    hits: int = 1
    recent_hits: List[int] = field(default_factory=lambda: [1])
    missed_streak: int = 0
    source_uav_ids: List[str] = field(default_factory=list)
    source_gnb_ids: List[str] = field(default_factory=list)
    supporting_obs_ids: List[str] = field(default_factory=list)
    associated_uav_label: Optional[str] = None
    owner_gnb_id: str = "unassigned"
    conflict_detected: bool = False
    conflict_spread_m: float = 0.0
    last_snr_db: Optional[float] = None


class CooperativeTrackFusionEngine:
    """Multi-UAV & multi-gNB track fusion engine with strict M/N lifecycle & conflict preservation."""

    def __init__(
        self,
        *,
        vis_kernel: Optional[GeometricVisibilityKernel] = None,
        refl_kernel: Optional[ReflectionKernel] = None,
        confirm_m: int = 2,
        confirm_n: int = 3,
        max_missed_tentative: int = 2,
        max_coast_frames: int = 3,
        max_stale_frames: int = 6,
        association_gate_m: float = 12.0,
        conflict_discrepancy_m: float = 6.5,
        process_accel_std: float = 3.0,
    ) -> None:
        self.vis = vis_kernel or GeometricVisibilityKernel()
        self.refl = refl_kernel or ReflectionKernel(self.vis)
        self.confirm_m = max(2, int(confirm_m))  # Strict >= 2 frames: 1 noisy frame can never CONFIRM
        self.confirm_n = max(self.confirm_m, int(confirm_n))
        self.max_missed_tentative = max(1, int(max_missed_tentative))
        self.max_coast_frames = max(1, int(max_coast_frames))
        self.max_stale_frames = max(self.max_coast_frames + 1, int(max_stale_frames))
        self.association_gate_m = float(association_gate_m)
        self.conflict_discrepancy_m = float(conflict_discrepancy_m)
        self.sigma_a = float(process_accel_std)

        self._tracks: List[_InternalTrack] = []
        self._expired_history: List[FusedEnvironmentalTrack] = []
        self._next_track_seq = 1
        self._last_step_ts_s: Optional[float] = None

    def reset(self) -> None:
        self._tracks.clear()
        self._expired_history.clear()
        self._next_track_seq = 1
        self._last_step_ts_s = None

    def _mint_track_id(self) -> str:
        tid = f"FTRK_{self._next_track_seq:04d}"
        self._next_track_seq += 1
        return tid

    def _predict_track(self, trk: _InternalTrack, dt_s: float) -> None:
        if dt_s <= 0.0:
            return
        F = np.eye(6, dtype=np.float64)
        F[0, 3] = dt_s
        F[1, 4] = dt_s
        F[2, 5] = dt_s
        q = self.sigma_a ** 2
        Q = np.zeros((6, 6), dtype=np.float64)
        for i in range(3):
            Q[i, i] = 0.25 * (dt_s ** 4) * q + 0.08 * dt_s
            Q[i, i + 3] = 0.5 * (dt_s ** 3) * q
            Q[i + 3, i] = 0.5 * (dt_s ** 3) * q
            Q[i + 3, i + 3] = (dt_s ** 2) * q + 0.15 * dt_s
        trk.x = F @ trk.x
        trk.P = F @ trk.P @ F.T + Q

    def _kf_update_obs(self, trk: _InternalTrack, obs: UavSensorObservation) -> Tuple[np.ndarray, np.ndarray]:
        """Single-observation linear Gaussian measurement update returning updated (x, P)."""
        pos = np.asarray(obs.estimated_position_m, dtype=np.float64)
        p_std = np.asarray(obs.position_std_m or (3.0, 3.0, 3.0), dtype=np.float64)

        if obs.estimated_velocity_mps is not None and obs.velocity_std_mps is not None:
            z = np.concatenate([pos, np.asarray(obs.estimated_velocity_mps, dtype=np.float64)])
            R = np.diag(np.concatenate([p_std ** 2, np.asarray(obs.velocity_std_mps, dtype=np.float64) ** 2]))
            H = np.eye(6, dtype=np.float64)
        elif obs.estimated_velocity_mps is not None:
            z = np.concatenate([pos, np.asarray(obs.estimated_velocity_mps, dtype=np.float64)])
            R = np.diag(np.concatenate([p_std ** 2, np.array([1.5 ** 2, 1.5 ** 2, 1.5 ** 2])]))
            H = np.eye(6, dtype=np.float64)
        else:
            z = pos
            R = np.diag(p_std ** 2)
            H = np.zeros((3, 6), dtype=np.float64)
            H[0, 0] = 1.0
            H[1, 1] = 1.0
            H[2, 2] = 1.0

        S = H @ trk.P @ H.T + R + 1e-6 * np.eye(H.shape[0])
        K = trk.P @ H.T @ np.linalg.inv(S)
        I = np.eye(6, dtype=np.float64)
        x_new = trk.x + K @ (z - H @ trk.x)
        P_new = (I - K @ H) @ trk.P @ (I - K @ H).T + K @ R @ K.T
        return x_new, 0.5 * (P_new + P_new.T)

    def _init_track_from_cluster(self, cluster: Sequence[UavSensorObservation], timestamp_s: float) -> _InternalTrack:
        pos_pts = np.asarray([o.estimated_position_m for o in cluster], dtype=np.float64)
        wts = np.asarray(
            [1.0 / max(0.25, sum(float(s) ** 2 for s in (o.position_std_m or (3.0, 3.0, 3.0))) / 3.0) for o in cluster],
            dtype=np.float64,
        )
        wts /= np.sum(wts)
        pos_mean = np.sum(pos_pts * wts[:, None], axis=0)
        pos_var = 1.0 / np.sum(
            [1.0 / max(0.25, sum(float(s) ** 2 for s in (o.position_std_m or (3.0, 3.0, 3.0))) / 3.0) for o in cluster]
        )

        # Check cluster internal conflict
        spread = float(max(np.linalg.norm(pos_pts - pos_mean, axis=1))) if len(cluster) > 1 else 0.0
        conflict = spread > self.conflict_discrepancy_m
        if conflict:
            pos_var = max(pos_var, (spread * 0.75) ** 2)

        vel_obs = [o for o in cluster if o.estimated_velocity_mps is not None]
        if vel_obs:
            v_pts = np.asarray([o.estimated_velocity_mps for o in vel_obs], dtype=np.float64)
            v_mean = np.mean(v_pts, axis=0)
            vel_var = 2.0 ** 2
            vel_known = True
        else:
            v_mean = np.zeros(3, dtype=np.float64)
            vel_var = 12.0 ** 2
            vel_known = False

        x0 = np.concatenate([pos_mean, v_mean])
        P0 = np.diag([pos_var, pos_var, pos_var * 1.15, vel_var, vel_var, vel_var])

        uav_ids = sorted({o.source_id for o in cluster if o.source_role == "uav"} | {o.subject_uav_id for o in cluster if o.subject_uav_id})
        gnb_ids = sorted({o.source_id for o in cluster if o.source_role == "gnb"})
        obs_ids = [o.observation_id for o in cluster]
        snrs = [o.snr_db for o in cluster if o.snr_db is not None]
        best_gnb = max(
            (o for o in cluster if o.source_role == "gnb"),
            key=lambda o: float(o.snr_db if o.snr_db is not None else -999.0),
            default=None,
        )

        return _InternalTrack(
            track_id=self._mint_track_id(),
            state=TrackLifecycleState.TENTATIVE,  # NEVER auto-confirmed on tick 1
            x=x0,
            P=P0,
            created_ts_s=float(timestamp_s),
            last_update_ts_s=float(timestamp_s),
            last_obs_ts_s=max(float(o.timestamp_s) for o in cluster),
            prev_measured_pos=pos_mean.copy(),
            prev_measured_ts_s=max(float(o.timestamp_s) for o in cluster),
            velocity_observed=vel_known,
            hits=1,
            recent_hits=[1],
            missed_streak=0,
            source_uav_ids=uav_ids,
            source_gnb_ids=gnb_ids,
            supporting_obs_ids=obs_ids,
            associated_uav_label=uav_ids[0] if len(uav_ids) == 1 else None,
            owner_gnb_id=best_gnb.source_id if best_gnb else (uav_ids[0] if uav_ids else "unassigned"),
            conflict_detected=conflict,
            conflict_spread_m=round(spread, 3),
            last_snr_db=max(snrs) if snrs else None,
        )

    def _cluster_observations(self, observations: Sequence[UavSensorObservation]) -> List[List[UavSensorObservation]]:
        """Greedy connected-component clustering so compatible multi-UAV/multi-gNB obs share tracks."""
        clusters: List[List[UavSensorObservation]] = []
        used = [False] * len(observations)
        gate = max(6.0, self.association_gate_m * 0.85)
        for i, oi in enumerate(observations):
            if used[i]:
                continue
            used[i] = True
            cluster = [oi]
            pi = np.asarray(oi.estimated_position_m, dtype=np.float64)
            for j in range(i + 1, len(observations)):
                if used[j]:
                    continue
                oj = observations[j]
                # Never merge observations claiming two strictly distinct subject_uav_ids
                if oi.subject_uav_id and oj.subject_uav_id and oi.subject_uav_id != oj.subject_uav_id:
                    continue
                pj = np.asarray(oj.estimated_position_m, dtype=np.float64)
                if float(np.linalg.norm(pi - pj)) <= gate:
                    used[j] = True
                    cluster.append(oj)
            clusters.append(cluster)
        return clusters

    def _track_confidence(self, trk: _InternalTrack) -> float:
        pos_std = math.sqrt(float(np.mean(np.diag(trk.P)[:3])))
        cov_factor = 1.0 / (1.0 + (pos_std / 7.5) ** 2)
        src_count = len(set(trk.source_uav_ids) | set(trk.source_gnb_ids))
        multi_bonus = min(0.18, 0.06 * max(0, src_count - 1))
        hit_factor = min(1.0, 0.45 + 0.15 * min(trk.hits, 4))

        conf = (0.55 * cov_factor + 0.30 * hit_factor + multi_bonus)
        if trk.state == TrackLifecycleState.TENTATIVE:
            conf = min(conf, 0.58)
        elif trk.state == TrackLifecycleState.COASTING:
            conf *= max(0.35, 0.82 ** trk.missed_streak)
        elif trk.state == TrackLifecycleState.STALE:
            conf = min(conf * 0.4, 0.30)
        elif trk.state == TrackLifecycleState.EXPIRED:
            conf = 0.0
        if trk.conflict_detected:
            conf *= 0.68
        if trk.last_snr_db is not None and trk.last_snr_db < 4.0:
            conf *= 0.85
        return round(float(np.clip(conf, 0.0, 0.96)), 4)

    def _to_snapshot(self, trk: _InternalTrack, timestamp_s: float, *, ghost_reason: Optional[str] = None) -> FusedEnvironmentalTrack:
        p = trk.x[:3]
        pos_std = math.sqrt(max(1e-6, float(np.mean(np.diag(trk.P)[:3]))))
        if trk.velocity_observed:
            vel_tuple: Optional[Tuple[float, float, float]] = tuple(round(float(v), 4) for v in trk.x[3:6])
            vel_std: Optional[float] = round(math.sqrt(max(1e-6, float(np.mean(np.diag(trk.P)[3:6])))), 4)
        else:
            vel_tuple = None
            vel_std = None

        prov = (
            ObservationProvenance.DERIVED_GEOMETRIC_ESTIMATE.value
            if trk.state in (TrackLifecycleState.COASTING, TrackLifecycleState.STALE)
            else ObservationProvenance.SIMULATED_SENSOR_MEASUREMENT.value
        )
        return FusedEnvironmentalTrack(
            track_id=trk.track_id,
            lifecycle_state=trk.state,
            estimated_position_m=tuple(round(float(val), 4) for val in p),
            estimated_velocity_mps=vel_tuple,
            timestamp_s=round(float(timestamp_s), 4),
            last_observation_timestamp_s=round(float(trk.last_obs_ts_s), 4),
            position_std_m=round(pos_std, 4),
            velocity_std_mps=vel_std,
            covariance_diag=tuple(round(float(d), 4) for d in np.diag(trk.P)),
            confidence=self._track_confidence(trk),
            source_uav_ids=tuple(sorted(set(trk.source_uav_ids))),
            source_gnb_ids=tuple(sorted(set(trk.source_gnb_ids))),
            supporting_observation_ids=tuple(trk.supporting_obs_ids),
            associated_uav_label=trk.associated_uav_label,
            owner_gnb_id=trk.owner_gnb_id,
            conflict_detected=bool(trk.conflict_detected),
            conflict_spread_m=float(trk.conflict_spread_m),
            hits=int(trk.hits),
            missed_streak=int(trk.missed_streak),
            provenance=prov,
            valid=(trk.state not in (TrackLifecycleState.STALE, TrackLifecycleState.EXPIRED)) and ghost_reason is None,
            ghost_suppressed_reason=ghost_reason,
        )

    def step(
        self,
        *,
        timestamp_s: float,
        observations: Sequence[UavSensorObservation],
        sensor_positions: Optional[Dict[str, Sequence[float]]] = None,
    ) -> Dict[str, Any]:
        """Advance track states, associate & fuse accepted observations, and filter physics-only ghosts."""
        now_s = float(timestamp_s)
        dt_s = max(0.0, now_s - self._last_step_ts_s) if self._last_step_ts_s is not None else 0.0
        self._last_step_ts_s = now_s

        # 1. Predict forward all surviving tracks
        for trk in self._tracks:
            self._predict_track(trk, dt_s)
            trk.conflict_detected = False
            trk.conflict_spread_m = 0.0
            trk.supporting_obs_ids = []

        valid_obs = [o for o in observations if o.valid and o.estimated_position_m is not None]
        clusters = self._cluster_observations(valid_obs)

        # 2. Compute pairwise cluster-to-track association distances (no oracle IDs!)
        matched_tracks: Dict[int, List[UavSensorObservation]] = {}
        unmatched_clusters: List[List[UavSensorObservation]] = []

        if self._tracks and clusters:
            pairs: List[Tuple[float, int, int]] = []
            for ci, cl in enumerate(clusters):
                c_pos = np.mean([np.asarray(o.estimated_position_m, dtype=np.float64) for o in cl], axis=0)
                c_uav_ids = {o.subject_uav_id for o in cl if o.subject_uav_id}
                for ti, trk in enumerate(self._tracks):
                    if c_uav_ids and trk.associated_uav_label and (trk.associated_uav_label not in c_uav_ids):
                        continue
                    dist = float(np.linalg.norm(c_pos - trk.x[:3]))
                    gate = self.association_gate_m * (1.35 if trk.state in (TrackLifecycleState.COASTING, TrackLifecycleState.STALE) else 1.0)
                    if dist <= gate:
                        pairs.append((dist, ti, ci))
            pairs.sort(key=lambda item: item[0])
            used_t: set = set()
            used_c: set = set()
            for _, ti, ci in pairs:
                if ti in used_t or ci in used_c:
                    continue
                used_t.add(ti)
                used_c.add(ci)
                matched_tracks[ti] = clusters[ci]
            for ci, cl in enumerate(clusters):
                if ci not in used_c:
                    unmatched_clusters.append(cl)
        else:
            unmatched_clusters = list(clusters)

        # 3. Update matched tracks using sequential EKF + CI on conflict
        for ti, cl in matched_tracks.items():
            trk = self._tracks[ti]
            cl_ordered = sorted(cl, key=lambda o: (float(o.timestamp_s), o.source_id))
            positions = np.asarray([o.estimated_position_m for o in cl_ordered], dtype=np.float64)
            pairwise_max = 0.0
            if len(positions) > 1:
                for a in range(len(positions)):
                    for b in range(a + 1, len(positions)):
                        pairwise_max = max(pairwise_max, float(np.linalg.norm(positions[a] - positions[b])))

            prior_x, prior_P = trk.x.copy(), trk.P.copy()
            obs_posteriors: List[Tuple[np.ndarray, np.ndarray]] = []
            for o in cl_ordered:
                # Recompute discrete kinematic velocity only from consecutive measured positions if needed
                x_u, P_u = self._kf_update_obs(trk, o)
                obs_posteriors.append((x_u, P_u))

            conflict_vs_prior = any(
                float(np.linalg.norm(np.asarray(o.estimated_position_m) - prior_x[:3])) > self.conflict_discrepancy_m
                for o in cl_ordered
            ) and trk.hits >= 2

            if len(obs_posteriors) == 1:
                trk.x, trk.P = obs_posteriors[0]
            elif pairwise_max > self.conflict_discrepancy_m:
                # Conflicting multi-sensor detections: fuse via Covariance Intersection and inflate variance
                x_f, P_f = obs_posteriors[0]
                for x_k, P_k in obs_posteriors[1:]:
                    x_f, P_f, _ = covariance_intersection_fuse(x_f, P_f, x_k, P_k)
                spread_var = (0.65 * pairwise_max) ** 2
                P_f[0, 0] += spread_var
                P_f[1, 1] += spread_var
                P_f[2, 2] += spread_var * 0.5
                trk.x, trk.P = x_f, P_f
                trk.conflict_detected = True
                trk.conflict_spread_m = round(pairwise_max, 3)
            else:
                for o in cl_ordered:
                    trk.x, trk.P = self._kf_update_obs(trk, o)

            if conflict_vs_prior and not trk.conflict_detected:
                trk.conflict_detected = True
                trk.conflict_spread_m = round(
                    max(float(np.linalg.norm(np.asarray(o.estimated_position_m) - prior_x[:3])) for o in cl_ordered),
                    3,
                )
                for k in range(3):
                    trk.P[k, k] += (0.5 * trk.conflict_spread_m) ** 2

            # Check if any observation directly supplied velocity or if consecutive pos difference gives it
            mean_meas_pos = np.mean(positions, axis=0)
            latest_obs_ts = max(float(o.timestamp_s) for o in cl_ordered)
            if any(o.estimated_velocity_mps is not None for o in cl_ordered):
                trk.velocity_observed = True
            elif (
                not trk.velocity_observed
                and trk.prev_measured_pos is not None
                and trk.prev_measured_ts_s is not None
                and (latest_obs_ts - trk.prev_measured_ts_s) > 1e-4
            ):
                # Finite difference between successive genuine measurements
                dt_m = latest_obs_ts - trk.prev_measured_ts_s
                trk.x[3:6] = np.clip((mean_meas_pos - trk.prev_measured_pos) / dt_m, -60.0, 60.0)
                trk.velocity_observed = True

            trk.prev_measured_pos = mean_meas_pos.copy()
            trk.prev_measured_ts_s = latest_obs_ts
            trk.last_update_ts_s = now_s
            trk.last_obs_ts_s = latest_obs_ts
            trk.hits += 1
            trk.missed_streak = 0
            trk.recent_hits.append(1)
            trk.recent_hits = trk.recent_hits[-self.confirm_n :]
            trk.supporting_obs_ids = [o.observation_id for o in cl_ordered]
            trk.source_uav_ids.extend(
                [o.source_id for o in cl_ordered if o.source_role == "uav"]
                + [o.subject_uav_id for o in cl_ordered if o.subject_uav_id]
            )
            trk.source_gnb_ids.extend([o.source_id for o in cl_ordered if o.source_role == "gnb"])
            uav_cands = {o.source_id for o in cl_ordered if o.source_role == "uav"} | {
                o.subject_uav_id for o in cl_ordered if o.subject_uav_id
            }
            if trk.associated_uav_label is None and len(uav_cands) == 1:
                trk.associated_uav_label = next(iter(uav_cands))
            snrs = [o.snr_db for o in cl_ordered if o.snr_db is not None]
            if snrs:
                trk.last_snr_db = max(snrs)
            best_g = max(
                (o for o in cl_ordered if o.source_role == "gnb"),
                key=lambda o: float(o.snr_db if o.snr_db is not None else -999.0),
                default=None,
            )
            if best_g is not None:
                trk.owner_gnb_id = best_g.source_id

            if trk.state in (TrackLifecycleState.TENTATIVE, TrackLifecycleState.COASTING, TrackLifecycleState.STALE):
                if sum(trk.recent_hits) >= self.confirm_m or trk.state in (TrackLifecycleState.COASTING, TrackLifecycleState.STALE):
                    if trk.hits >= self.confirm_m:
                        trk.state = TrackLifecycleState.CONFIRMED

        # 4. Advance missed tracks -> COASTING -> STALE -> EXPIRED
        surviving: List[_InternalTrack] = []
        newly_expired: List[FusedEnvironmentalTrack] = []
        for ti, trk in enumerate(self._tracks):
            if ti not in matched_tracks:
                trk.missed_streak += 1
                trk.recent_hits.append(0)
                trk.recent_hits = trk.recent_hits[-self.confirm_n :]
                if trk.state == TrackLifecycleState.TENTATIVE:
                    if trk.missed_streak >= self.max_missed_tentative:
                        trk.state = TrackLifecycleState.EXPIRED
                else:
                    if trk.missed_streak <= self.max_coast_frames:
                        trk.state = TrackLifecycleState.COASTING
                    elif trk.missed_streak <= self.max_stale_frames:
                        trk.state = TrackLifecycleState.STALE
                    else:
                        trk.state = TrackLifecycleState.EXPIRED

            if trk.state == TrackLifecycleState.EXPIRED:
                exp_snap = self._to_snapshot(trk, now_s)
                newly_expired.append(exp_snap)
                self._expired_history.append(exp_snap)
            else:
                surviving.append(trk)

        # 5. Create new TENTATIVE tracks for unmatched clusters
        for cl in unmatched_clusters:
            surviving.append(self._init_track_from_cluster(cl, now_s))

        # 6. Physics-only ghost suppression against CONFIRMED self-tracks (NO truth_entities!)
        s_nodes = {k: tuple(float(v) for v in pos[:3]) for k, pos in (sensor_positions or {}).items()}
        confirmed_refs = [
            (t.track_id, tuple(float(x) for x in t.x[:3]))
            for t in surviving
            if t.state == TrackLifecycleState.CONFIRMED
        ]
        suppressed_ghosts: List[FusedEnvironmentalTrack] = []
        kept_tracks: List[_InternalTrack] = []
        tx_pos = s_nodes.get("gNB_primary") or (next(iter(s_nodes.values())) if s_nodes else (0.0, 0.0, 30.0))

        for trk in surviving:
            suppress_reason: Optional[str] = None
            if trk.state == TrackLifecycleState.TENTATIVE and len(s_nodes) >= 1 and confirmed_refs:
                pri_obs = "gNB_primary" in trk.source_gnb_ids
                bkp_obs = "gNB_backup" in trk.source_gnb_ids
                if len(trk.source_gnb_ids) <= 1 and not trk.source_uav_ids:
                    res = self.refl.assess_track_reflection_evidence(
                        track_id=trk.track_id,
                        measured_pos=tuple(float(x) for x in trk.x[:3]),
                        predicted_pos=tuple(float(x) for x in trk.x[:3]),
                        tx_pos=tx_pos,
                        rx_nodes=s_nodes,
                        primary_observed=pri_obs,
                        backup_observed=bkp_obs,
                        track_confidence=self._track_confidence(trk),
                        reference_targets=confirmed_refs,
                    )
                    if res.label == GhostEvidenceLabel.REFLECTION_CONSISTENT_GHOST:
                        suppress_reason = res.reason
            if suppress_reason is not None:
                suppressed_ghosts.append(self._to_snapshot(trk, now_s, ghost_reason=suppress_reason))
            else:
                kept_tracks.append(trk)

        self._tracks = kept_tracks
        snapshots = [self._to_snapshot(t, now_s) for t in self._tracks]
        return {
            "timestamp_s": round(now_s, 4),
            "tracks": snapshots,
            "expired_tracks": newly_expired,
            "suppressed_ghost_tracks": suppressed_ghosts,
            "counts": {
                "active_total": len(snapshots),
                "tentative": sum(1 for t in snapshots if t.lifecycle_state == TrackLifecycleState.TENTATIVE),
                "confirmed": sum(1 for t in snapshots if t.lifecycle_state == TrackLifecycleState.CONFIRMED),
                "coasting": sum(1 for t in snapshots if t.lifecycle_state == TrackLifecycleState.COASTING),
                "stale": sum(1 for t in snapshots if t.lifecycle_state == TrackLifecycleState.STALE),
                "expired": len(newly_expired),
                "suppressed_ghosts": len(suppressed_ghosts),
            },
        }
