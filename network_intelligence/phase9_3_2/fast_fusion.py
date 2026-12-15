"""Phase 9.3.2 Accelerated Cooperative Multi-Drone EKF & Track Fusion Engine (Stages D, F, G).

Preserves the exact 6-state constant-velocity EKF mathematics, M/N confirmation
and 5-state lifecycle semantics (TENTATIVE, CONFIRMED, COASTING, STALE, EXPIRED),
Covariance Intersection on conflicting measurements, and physics-only ghost gating,
while eliminating repeated per-tick allocations via batched EKF prediction,
solve-based Kalman updates, vectorized clustering/association, and bounded history.
"""

from __future__ import annotations

from collections import deque
import math
from typing import Any, Deque, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry import (
    GeometricVisibilityKernel,
    GhostEvidenceLabel,
    ReflectionKernel,
)
from network_intelligence.phase9_2.cooperative_fusion import (
    CooperativeTrackFusionEngine,
    FusedEnvironmentalTrack,
    TrackLifecycleState,
    _InternalTrack,
)
from network_intelligence.phase9_2.observation_schema import UavSensorObservation
from network_intelligence.phase9_3_2.ci_accel import fast_covariance_intersection_fuse
from network_intelligence.phase9_3_2.fast_geometry import AcceleratedGeometryEngine
from sensing.fusion.track_fusion import covariance_intersection_fuse

_I6 = np.eye(6, dtype=np.float64)
_I3 = np.eye(3, dtype=np.float64)
_J6 = 1e-6 * _I6
_J3 = 1e-6 * _I3
_DEFAULT_VEL_R_DIAG = np.array([1.5 ** 2, 1.5 ** 2, 1.5 ** 2], dtype=np.float64)
_ZERO_F6 = np.eye(6, dtype=np.float64)


class AcceleratedCooperativeFusionEngine(CooperativeTrackFusionEngine):
    """Drop-in accelerated subclass of ``CooperativeTrackFusionEngine``."""

    def __init__(
        self,
        *,
        vis_kernel: Optional[GeometricVisibilityKernel] = None,
        refl_kernel: Optional[ReflectionKernel] = None,
        geom_engine: Optional[AcceleratedGeometryEngine] = None,
        confirm_m: int = 2,
        confirm_n: int = 3,
        max_missed_tentative: int = 2,
        max_coast_frames: int = 3,
        max_stale_frames: int = 6,
        association_gate_m: float = 12.0,
        conflict_discrepancy_m: float = 6.5,
        process_accel_std: float = 3.0,
        max_expired_history: int = 64,
        ci_grid_steps: int = 21,
        use_fast_ekf: bool = True,
        use_fast_ci: bool = True,
        use_fast_assoc: bool = True,
    ) -> None:
        super().__init__(
            vis_kernel=vis_kernel,
            refl_kernel=refl_kernel,
            confirm_m=confirm_m,
            confirm_n=confirm_n,
            max_missed_tentative=max_missed_tentative,
            max_coast_frames=max_coast_frames,
            max_stale_frames=max_stale_frames,
            association_gate_m=association_gate_m,
            conflict_discrepancy_m=conflict_discrepancy_m,
            process_accel_std=process_accel_std,
        )
        self.geom = geom_engine or AcceleratedGeometryEngine(vis_kernel=self.vis, refl_kernel=self.refl)
        self.max_expired_history = max(8, int(max_expired_history))
        self.ci_grid_steps = max(3, int(ci_grid_steps))
        self.use_fast_ekf = bool(use_fast_ekf)
        self.use_fast_ci = bool(use_fast_ci)
        self.use_fast_assoc = bool(use_fast_assoc)
        # Bounded ring buffer instead of unbounded List growth (Stage H)
        self._expired_history: Deque[FusedEnvironmentalTrack] = deque(maxlen=self.max_expired_history)  # type: ignore[assignment]
        self._fq_cache: Dict[float, Tuple[np.ndarray, np.ndarray]] = {}

    def reset(self) -> None:
        super().reset()
        self._fq_cache.clear()

    def _get_fq_matrices(self, dt_s: float) -> Tuple[np.ndarray, np.ndarray]:
        """Return reused constant-velocity (F, Q) matrices keyed by rounded dt_s."""
        dt_key = round(float(dt_s), 6)
        cached = self._fq_cache.get(dt_key)
        if cached is not None:
            return cached

        dt = float(dt_s)
        F = _ZERO_F6.copy()
        F[0, 3] = dt
        F[1, 4] = dt
        F[2, 5] = dt

        q = self.sigma_a ** 2
        q_pp = 0.25 * (dt ** 4) * q + 0.08 * dt
        q_pv = 0.5 * (dt ** 3) * q
        q_vv = (dt ** 2) * q + 0.15 * dt

        Q = np.zeros((6, 6), dtype=np.float64)
        idx = np.arange(3)
        Q[idx, idx] = q_pp
        Q[idx, idx + 3] = q_pv
        Q[idx + 3, idx] = q_pv
        Q[idx + 3, idx + 3] = q_vv

        if len(self._fq_cache) >= 32:
            self._fq_cache.clear()
        self._fq_cache[dt_key] = (F, Q)
        return F, Q

    def _predict_all_tracks_batch(self, dt_s: float) -> None:
        """Vectorized batched EKF prediction across all active 6-state tracks."""
        if not self._tracks:
            return
        if dt_s > 0.0:
            F, Q = self._get_fq_matrices(dt_s)
            X = np.stack([trk.x for trk in self._tracks], axis=0)  # (T, 6)
            P = np.stack([trk.P for trk in self._tracks], axis=0)  # (T, 6, 6)
            X_pred = X @ F.T
            # C-level broadcast (6,6) @ (T,6,6) @ (6,6) + (6,6)
            FP = np.einsum("ab,tbc->tac", F, P)
            P_pred = np.einsum("tab,cb->tac", FP, F) + Q
            P_pred = 0.5 * (P_pred + np.swapaxes(P_pred, 1, 2))
            for i, trk in enumerate(self._tracks):
                trk.x = X_pred[i]
                trk.P = P_pred[i]

        for trk in self._tracks:
            trk.conflict_detected = False
            trk.conflict_spread_m = 0.0
            trk.supporting_obs_ids = []

    def _kf_update_state(
        self,
        x_in: np.ndarray,
        P_in: np.ndarray,
        obs: UavSensorObservation,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Solve-based Joseph-form Kalman measurement update (avoids sparse H / inv)."""
        pos = np.asarray(obs.estimated_position_m, dtype=np.float64)
        p_std = np.asarray(obs.position_std_m or (3.0, 3.0, 3.0), dtype=np.float64)
        p_var = p_std * p_std

        if obs.estimated_velocity_mps is not None:
            v_arr = np.asarray(obs.estimated_velocity_mps, dtype=np.float64)
            v_var = (
                np.asarray(obs.velocity_std_mps, dtype=np.float64) ** 2
                if obs.velocity_std_mps is not None
                else _DEFAULT_VEL_R_DIAG
            )
            z6 = np.concatenate((pos, v_arr))
            r_diag = np.concatenate((p_var, v_var))
            S = P_in + _J6
            S[np.arange(6), np.arange(6)] += r_diag
            # Symmetrize S for stable solve; K = P S^-1 = solve(S, P)^T
            S = 0.5 * (S + S.T)
            try:
                K = np.linalg.solve(S, P_in).T
            except np.linalg.LinAlgError:
                K = P_in @ np.linalg.pinv(S)
            x_new = x_in + K @ (z6 - x_in)
            IK = _I6 - K
            P_new = IK @ P_in @ IK.T + (K * r_diag) @ K.T
        else:
            # 3-DOF position-only H = [I3 | 0]: exploit block slices directly
            S = P_in[:3, :3] + _J3
            S[0, 0] += p_var[0]
            S[1, 1] += p_var[1]
            S[2, 2] += p_var[2]
            S = 0.5 * (S + S.T)
            HP = P_in[:3, :]  # (3, 6)
            try:
                K = np.linalg.solve(S, HP).T  # (6, 3)
            except np.linalg.LinAlgError:
                K = HP.T @ np.linalg.pinv(S)
            x_new = x_in + K @ (pos - x_in[:3])
            IKH = _I6.copy()
            IKH[:, :3] -= K
            P_new = IKH @ P_in @ IKH.T + (K * p_var) @ K.T

        return x_new, 0.5 * (P_new + P_new.T)

    def _kf_update_obs(self, trk: _InternalTrack, obs: UavSensorObservation) -> Tuple[np.ndarray, np.ndarray]:
        """Override preserving exact subclass/caller API using fast solve-based update."""
        if not self.use_fast_ekf:
            return super()._kf_update_obs(trk, obs)
        return self._kf_update_state(trk.x, trk.P, obs)

    def _cluster_observations(self, observations: Sequence[UavSensorObservation]) -> List[List[UavSensorObservation]]:
        """Vectorized pairwise distance clustering preserving exact greedy connectivity."""
        if not self.use_fast_assoc:
            return super()._cluster_observations(observations)
        m = len(observations)
        if m == 0:
            return []
        if m == 1:
            return [[observations[0]]]

        pos_mat = np.asarray([o.estimated_position_m for o in observations], dtype=np.float64)
        diff = pos_mat[:, None, :] - pos_mat[None, :, :]
        dist_mat = np.sqrt(np.einsum("ijk,ijk->ij", diff, diff))
        gate = max(6.0, self.association_gate_m * 0.85)
        within_gate = dist_mat <= gate
        subj_ids = [o.subject_uav_id for o in observations]

        clusters: List[List[UavSensorObservation]] = []
        used = [False] * m
        for i in range(m):
            if used[i]:
                continue
            used[i] = True
            oi = observations[i]
            si = subj_ids[i]
            cluster = [oi]
            row = within_gate[i]
            for j in range(i + 1, m):
                if used[j] or not row[j]:
                    continue
                sj = subj_ids[j]
                if si and sj and si != sj:
                    continue
                used[j] = True
                cluster.append(observations[j])
            clusters.append(cluster)
        return clusters

    def step(
        self,
        *,
        timestamp_s: float,
        observations: Sequence[UavSensorObservation],
        sensor_positions: Optional[Dict[str, Sequence[float]]] = None,
    ) -> Dict[str, Any]:
        """Advance track states with batched prediction, fast association, fast CI, and ghost gating."""
        now_s = float(timestamp_s)
        dt_s = max(0.0, now_s - self._last_step_ts_s) if self._last_step_ts_s is not None else 0.0
        self._last_step_ts_s = now_s

        # 1. Batched vectorized prediction (or scalar when use_fast_ekf=False)
        if self.use_fast_ekf:
            self._predict_all_tracks_batch(dt_s)
        else:
            for trk in self._tracks:
                self._predict_track(trk, dt_s)
                trk.conflict_detected = False
                trk.conflict_spread_m = 0.0
                trk.supporting_obs_ids = []

        # Reject non-finite / invalid observations defensively (Stage I)
        valid_obs: List[UavSensorObservation] = []
        for o in observations:
            if not o.valid or o.estimated_position_m is None:
                continue
            p = o.estimated_position_m
            if not (math.isfinite(p[0]) and math.isfinite(p[1]) and math.isfinite(p[2])):
                continue
            if o.estimated_velocity_mps is not None:
                v = o.estimated_velocity_mps
                if not (math.isfinite(v[0]) and math.isfinite(v[1]) and math.isfinite(v[2])):
                    continue
            valid_obs.append(o)

        clusters = self._cluster_observations(valid_obs)

        # 2. Vectorized pairwise cluster-to-track association distances
        matched_tracks: Dict[int, List[UavSensorObservation]] = {}
        unmatched_clusters: List[List[UavSensorObservation]] = []

        if self._tracks and clusters:
            pairs: List[Tuple[float, int, int]] = []
            if self.use_fast_assoc:
                n_c = len(clusters)
                n_t = len(self._tracks)
                c_pos = np.empty((n_c, 3), dtype=np.float64)
                c_uav_sets: List[Set[str]] = []
                for ci, cl in enumerate(clusters):
                    if len(cl) == 1:
                        c_pos[ci] = cl[0].estimated_position_m
                    else:
                        pts = np.asarray([o.estimated_position_m for o in cl], dtype=np.float64)
                        c_pos[ci] = np.mean(pts, axis=0)
                    c_uav_sets.append({o.subject_uav_id for o in cl if o.subject_uav_id})

                t_pos = np.asarray([trk.x[:3] for trk in self._tracks], dtype=np.float64)
                t_gates = np.asarray(
                    [
                        self.association_gate_m
                        * (1.35 if trk.state in (TrackLifecycleState.COASTING, TrackLifecycleState.STALE) else 1.0)
                        for trk in self._tracks
                    ],
                    dtype=np.float64,
                )

                diff_ct = c_pos[:, None, :] - t_pos[None, :, :]  # (C, T, 3)
                dist_ct = np.sqrt(np.einsum("ctk,ctk->ct", diff_ct, diff_ct))

                for ci in range(n_c):
                    cu = c_uav_sets[ci]
                    row_d = dist_ct[ci]
                    for ti in range(n_t):
                        trk = self._tracks[ti]
                        if cu and trk.associated_uav_label and (trk.associated_uav_label not in cu):
                            continue
                        d = float(row_d[ti])
                        if d <= float(t_gates[ti]):
                            pairs.append((d, ti, ci))
            else:
                for ci, cl in enumerate(clusters):
                    c_pos_s = np.mean([np.asarray(o.estimated_position_m, dtype=np.float64) for o in cl], axis=0)
                    c_uav_ids = {o.subject_uav_id for o in cl if o.subject_uav_id}
                    for ti, trk in enumerate(self._tracks):
                        if c_uav_ids and trk.associated_uav_label and (trk.associated_uav_label not in c_uav_ids):
                            continue
                        dist = float(np.linalg.norm(c_pos_s - trk.x[:3]))
                        gate = self.association_gate_m * (1.35 if trk.state in (TrackLifecycleState.COASTING, TrackLifecycleState.STALE) else 1.0)
                        if dist <= gate:
                            pairs.append((dist, ti, ci))

            pairs.sort(key=lambda item: item[0])
            used_t: Set[int] = set()
            used_c: Set[int] = set()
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

        # 3. Update matched tracks using solve-based EKF + accelerated CI on conflict
        for ti, cl in matched_tracks.items():
            trk = self._tracks[ti]
            cl_ordered = sorted(cl, key=lambda o: (float(o.timestamp_s), o.source_id))
            positions = np.asarray([o.estimated_position_m for o in cl_ordered], dtype=np.float64)
            n_obs = len(positions)
            if n_obs > 1:
                p_diff = positions[:, None, :] - positions[None, :, :]
                pairwise_max = float(np.sqrt(np.max(np.einsum("ijk,ijk->ij", p_diff, p_diff))))
            else:
                pairwise_max = 0.0

            prior_x = trk.x.copy()
            prior_dists = np.sqrt(np.sum((positions - prior_x[:3]) ** 2, axis=1))
            max_prior_dist = float(np.max(prior_dists))
            conflict_vs_prior = (max_prior_dist > self.conflict_discrepancy_m) and trk.hits >= 2

            if n_obs == 1:
                trk.x, trk.P = self._kf_update_obs(trk, cl_ordered[0])
            elif pairwise_max > self.conflict_discrepancy_m:
                # Conflicting detections -> compute independent posteriors from prior and fuse via CI
                obs_posteriors = (
                    [self._kf_update_state(prior_x, trk.P, o) for o in cl_ordered]
                    if self.use_fast_ekf
                    else [super(AcceleratedCooperativeFusionEngine, self)._kf_update_obs(trk, o) for o in cl_ordered]
                )
                x_f, P_f = obs_posteriors[0]
                for x_k, P_k in obs_posteriors[1:]:
                    if self.use_fast_ci:
                        x_f, P_f, _ = fast_covariance_intersection_fuse(
                            x_f, P_f, x_k, P_k, grid_steps=self.ci_grid_steps
                        )
                    else:
                        x_f, P_f, _ = covariance_intersection_fuse(
                            x_f, P_f, x_k, P_k, grid_steps=self.ci_grid_steps
                        )
                spread_var = (0.65 * pairwise_max) ** 2
                P_f[0, 0] += spread_var
                P_f[1, 1] += spread_var
                P_f[2, 2] += spread_var * 0.5
                trk.x, trk.P = x_f, P_f
                trk.conflict_detected = True
                trk.conflict_spread_m = round(pairwise_max, 3)
            else:
                # Sequential compatible updates
                for o in cl_ordered:
                    trk.x, trk.P = self._kf_update_obs(trk, o)

            if conflict_vs_prior and not trk.conflict_detected:
                trk.conflict_detected = True
                trk.conflict_spread_m = round(max_prior_dist, 3)
                delta = (0.5 * trk.conflict_spread_m) ** 2
                trk.P[0, 0] += delta
                trk.P[1, 1] += delta
                trk.P[2, 2] += delta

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
            if len(trk.recent_hits) > self.confirm_n:
                trk.recent_hits = trk.recent_hits[-self.confirm_n :]
            trk.supporting_obs_ids = [o.observation_id for o in cl_ordered]

            # Deduplicated source metadata prevents unbounded per-tick list growth (Stage H)
            uav_set = set(trk.source_uav_ids)
            gnb_set = set(trk.source_gnb_ids)
            uav_cands: Set[str] = set()
            snrs: List[float] = []
            best_g: Optional[UavSensorObservation] = None
            best_g_snr = -999.0
            for o in cl_ordered:
                if o.source_role == "uav":
                    uav_set.add(o.source_id)
                    uav_cands.add(o.source_id)
                elif o.source_role == "gnb":
                    gnb_set.add(o.source_id)
                    g_snr = float(o.snr_db if o.snr_db is not None else -999.0)
                    if best_g is None or g_snr > best_g_snr:
                        best_g = o
                        best_g_snr = g_snr
                if o.subject_uav_id:
                    uav_set.add(o.subject_uav_id)
                    uav_cands.add(o.subject_uav_id)
                if o.snr_db is not None:
                    snrs.append(o.snr_db)

            trk.source_uav_ids = sorted(uav_set)
            trk.source_gnb_ids = sorted(gnb_set)
            if trk.associated_uav_label is None and len(uav_cands) == 1:
                trk.associated_uav_label = next(iter(uav_cands))
            if snrs:
                trk.last_snr_db = max(snrs)
            if best_g is not None:
                trk.owner_gnb_id = best_g.source_id

            if trk.state in (TrackLifecycleState.TENTATIVE, TrackLifecycleState.COASTING, TrackLifecycleState.STALE):
                if (sum(trk.recent_hits) >= self.confirm_m or trk.state in (TrackLifecycleState.COASTING, TrackLifecycleState.STALE)) and trk.hits >= self.confirm_m:
                    trk.state = TrackLifecycleState.CONFIRMED

        # 4. Advance missed tracks -> COASTING -> STALE -> EXPIRED
        surviving: List[_InternalTrack] = []
        newly_expired: List[FusedEnvironmentalTrack] = []
        for ti, trk in enumerate(self._tracks):
            if ti not in matched_tracks:
                trk.missed_streak += 1
                trk.recent_hits.append(0)
                if len(trk.recent_hits) > self.confirm_n:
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
        tentative_n = 0
        confirmed_n = 0
        coasting_n = 0
        stale_n = 0
        for t in snapshots:
            if t.lifecycle_state == TrackLifecycleState.TENTATIVE:
                tentative_n += 1
            elif t.lifecycle_state == TrackLifecycleState.CONFIRMED:
                confirmed_n += 1
            elif t.lifecycle_state == TrackLifecycleState.COASTING:
                coasting_n += 1
            elif t.lifecycle_state == TrackLifecycleState.STALE:
                stale_n += 1

        return {
            "timestamp_s": round(now_s, 4),
            "tracks": snapshots,
            "expired_tracks": newly_expired,
            "suppressed_ghost_tracks": suppressed_ghosts,
            "counts": {
                "active_total": len(snapshots),
                "tentative": tentative_n,
                "confirmed": confirmed_n,
                "coasting": coasting_n,
                "stale": stale_n,
                "expired": len(newly_expired),
                "suppressed_ghosts": len(suppressed_ghosts),
            },
        }
