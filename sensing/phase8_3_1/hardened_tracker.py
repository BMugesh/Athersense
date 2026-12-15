"""Phase 8.3.1 hardened M/N track lifecycle, kinematic sanity checks, EKF & CI fusion."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

from sensing.bistatic.bistatic_geometry import bistatic_h_and_jacobian
from sensing.bistatic.bistatic_observation_models import BistaticDetectionRecord
from sensing.detection.detection_models import DetectionRecord
from sensing.fusion.track_fusion import FusedTrackSnapshot, covariance_intersection_fuse
from sensing.phase8_3_1.hardened_cfar import AnnotatedDetection
from sensing.tracking.ekf_tracker import RadarEkf6State, wrap_angle_rad


@dataclass
class HardenedTrackerConfig:
    """Configurable ghost-suppression and lifecycle parameters."""

    confirm_m: int = 4
    confirm_n: int = 5
    max_missed_tentative: int = 1
    max_missed_confirmed: int = 4          # internal re-acquisition memory
    publish_lost_max_frames: int = 2       # stop broadcasting dead COASTING ghosts after 2 misses
    min_birth_snr_db: float = 5.2
    confirm_min_mean_snr_db: float = 5.6
    min_birth_z_m: float = -0.5            # physical above-ground lower bound for UAVs
    max_speed_mps: float = 38.0            # generous upper bound preserving high-speed drones
    max_accel_mps2: float = 22.0           # generous maneuvering bound blocking erratic noise jumps
    coast_velocity_decay: float = 0.85     # gentle coasting damping when missed_streak >= 2
    mahalanobis_gate_mono_sq: float = 24.0
    mahalanobis_gate_bi_sq: float = 28.0
    base_cartesian_gate_m: float = 16.0
    max_cartesian_gate_m: float = 26.0
    reacquire_min_snr_db: float = 6.0      # prevent weak noise from hijacking coasting tracks
    aoa_only_gate_deg: float = 12.0
    aoa_only_d2_sq: float = 12.0


@dataclass
class _TrackEntry:
    track_id: str
    status: str  # "TENTATIVE" | "CONFIRMED" | "LOST" | "DELETED"
    x: np.ndarray
    P: np.ndarray
    age_frames: int = 1
    hits: int = 1
    missed_streak: int = 0
    recent_hits: List[int] = field(default_factory=lambda: [1])
    snr_history: List[float] = field(default_factory=list)
    last_sensor_contribution: str = "PRIMARY_ONLY"
    last_snr_db: float = 0.0
    last_timestamp_s: float = 0.0
    last_velocity: np.ndarray = field(default_factory=lambda: np.zeros(3, dtype=np.float64))


def _meas_cov_from_annotated(adet: AnnotatedDetection, is_bistatic: bool = False) -> np.ndarray:
    sr = adet.meas_std_range_m * (1.2 if is_bistatic else 1.0)
    sa = np.deg2rad(adet.meas_std_angle_deg)
    sv = adet.meas_std_vr_mps * (1.2 if is_bistatic else 1.0)
    return np.diag([sr ** 2, sa ** 2, sa ** 2, sv ** 2])


def _joseph_update(x_p: np.ndarray, P_p: np.ndarray, y: np.ndarray, H: np.ndarray, R: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    S = H @ P_p @ H.T + R
    K = np.linalg.solve(S.T, (P_p @ H.T).T).T
    x_u = x_p + K @ y
    I_KH = np.eye(len(x_p)) - K @ H
    P_u = I_KH @ P_p @ I_KH.T + K @ R @ K.T
    return x_u, P_u


class HardenedMultiSensorTracker:
    """Sequential EKF dual-node tracker with strict tentative/confirmed isolation and ghost suppression."""

    def __init__(
        self,
        tx_pos: Sequence[float],
        mono_rx_pos: Sequence[float],
        bi_rx_pos: Sequence[float],
        cfg: Optional[HardenedTrackerConfig] = None,
    ) -> None:
        self.tx_pos = np.asarray(tx_pos, dtype=np.float64)
        self.mono_rx_pos = np.asarray(mono_rx_pos, dtype=np.float64)
        self.bi_rx_pos = np.asarray(bi_rx_pos, dtype=np.float64)
        self.cfg = cfg or HardenedTrackerConfig()
        self.mono_ekf = RadarEkf6State(sensor_pos=self.mono_rx_pos, process_accel_std=2.8)

        self._tentative: Dict[str, _TrackEntry] = {}
        self._confirmed: Dict[str, _TrackEntry] = {}
        self._deleted: List[_TrackEntry] = []
        self._next_id = 1
        self._last_ts: Optional[float] = None

    def _new_id(self) -> str:
        tid = f"HFUS_{self._next_id:03d}"
        self._next_id += 1
        return tid

    @property
    def confirmed_tracks(self) -> Dict[str, _TrackEntry]:
        return dict(self._confirmed)

    def _is_birth_valid_mono(self, adet: AnnotatedDetection) -> bool:
        d: DetectionRecord = adet.record  # type: ignore[assignment]
        if d.snr_db < self.cfg.min_birth_snr_db:
            return False
        if d.est_z_m < self.cfg.min_birth_z_m or d.est_z_m > 160.0:
            return False
        if abs(d.est_radial_velocity_mps) > self.cfg.max_speed_mps:
            return False
        return True

    def _is_birth_valid_bi(self, adet: AnnotatedDetection) -> bool:
        d: BistaticDetectionRecord = adet.record  # type: ignore[assignment]
        if d.snr_db < self.cfg.min_birth_snr_db:
            return False
        if d.est_x_m is None or d.est_y_m is None or d.est_z_m is None:
            return False
        if d.est_z_m < self.cfg.min_birth_z_m or d.est_z_m > 160.0:
            return False
        if abs(0.5 * d.est_bistatic_range_rate_mps) > self.cfg.max_speed_mps:
            return False
        return True

    def _check_kinematics(self, x_new: np.ndarray, trk: _TrackEntry, dt_s: float) -> bool:
        if x_new[2] < -2.0 or x_new[2] > 180.0:
            return False
        spd = float(np.linalg.norm(x_new[3:6]))
        if spd > self.cfg.max_speed_mps:
            return False
        if trk.hits >= 2 and dt_s > 1e-3:
            acc = float(np.linalg.norm(x_new[3:6] - trk.last_velocity) / dt_s)
            if trk.status == "TENTATIVE" and acc > self.cfg.max_accel_mps2:
                return False
        return True

    def _associate_mono(
        self,
        preds: Dict[str, Tuple[np.ndarray, np.ndarray]],
        tracks_ref: Dict[str, _TrackEntry],
        mono_adets: List[AnnotatedDetection],
        avail_idx: List[int],
    ) -> Tuple[List[Tuple[str, int]], List[int]]:
        tids = list(preds.keys())
        if not tids or not avail_idx:
            return [], avail_idx

        large = 1e6
        cost = np.full((len(tids), len(avail_idx)), large, dtype=np.float64)
        for i, tid in enumerate(tids):
            xp, Pp = preds[tid]
            trk = tracks_ref[tid]
            pos_std = float(np.sqrt(np.trace(Pp[:3, :3])))
            cart_gate = float(np.clip(self.cfg.base_cartesian_gate_m + 1.2 * pos_std, 12.0, self.cfg.max_cartesian_gate_m))
            for col_j, det_idx in enumerate(avail_idx):
                adet = mono_adets[det_idx]
                det: DetectionRecord = adet.record  # type: ignore[assignment]
                if trk.status == "LOST" and det.snr_db < self.cfg.reacquire_min_snr_db:
                    continue
                if det.est_z_m < -2.5:
                    continue
                cdist = float(np.linalg.norm(xp[:3] - np.array([det.est_x_m, det.est_y_m, det.est_z_m])))
                if cdist > cart_gate:
                    continue
                R = _meas_cov_from_annotated(adet, is_bistatic=False)
                zp, H = self.mono_ekf.h_and_jacobian(xp)
                z = self.mono_ekf.detection_to_meas(det)
                y = z - zp
                y[1] = wrap_angle_rad(y[1])
                y[2] = wrap_angle_rad(y[2])
                S = H @ Pp @ H.T + R
                try:
                    d2 = float(y.T @ np.linalg.solve(S, y))
                except np.linalg.LinAlgError:
                    d2 = 1e9
                if d2 <= self.cfg.mahalanobis_gate_mono_sq:
                    cost[i, col_j] = d2

        r_ind, c_ind = linear_sum_assignment(cost)
        matches, used_dets = [], set()
        for r, c in zip(r_ind, c_ind):
            if cost[r, c] < large * 0.5:
                d_idx = avail_idx[int(c)]
                matches.append((tids[int(r)], d_idx))
                used_dets.add(d_idx)
        return matches, [idx for idx in avail_idx if idx not in used_dets]

    def _associate_bistatic(
        self,
        preds: Dict[str, Tuple[np.ndarray, np.ndarray]],
        tracks_ref: Dict[str, _TrackEntry],
        bi_adets: List[AnnotatedDetection],
        avail_idx: List[int],
    ) -> Tuple[List[Tuple[str, int, str]], List[int]]:
        tids = list(preds.keys())
        if not tids or not avail_idx:
            return [], avail_idx

        large = 1e6
        cost = np.full((len(tids), len(avail_idx)), large, dtype=np.float64)
        modes: Dict[Tuple[int, int], str] = {}

        for i, tid in enumerate(tids):
            xp, Pp = preds[tid]
            trk = tracks_ref[tid]
            zp, H = bistatic_h_and_jacobian(xp, self.tx_pos, self.bi_rx_pos)
            for col_j, det_idx in enumerate(avail_idx):
                adet = bi_adets[det_idx]
                det: BistaticDetectionRecord = adet.record  # type: ignore[assignment]
                if trk.status == "LOST" and det.snr_db < self.cfg.reacquire_min_snr_db:
                    continue
                R = _meas_cov_from_annotated(adet, is_bistatic=True)
                S = H @ Pp @ H.T + R
                z = np.array([det.est_bistatic_path_length_m, np.deg2rad(det.est_zenith_theta_deg),
                              np.deg2rad(det.est_azimuth_phi_deg), det.est_bistatic_range_rate_mps], dtype=np.float64)
                y = z - zp
                y[1] = wrap_angle_rad(y[1])
                y[2] = wrap_angle_rad(y[2])
                ang_err = float(np.rad2deg(np.hypot(y[1], y[2])))
                if ang_err > self.cfg.aoa_only_gate_deg:
                    continue
                try:
                    d2 = float(y.T @ np.linalg.solve(S, y))
                except np.linalg.LinAlgError:
                    d2 = 1e9

                if d2 <= self.cfg.mahalanobis_gate_bi_sq and (det.est_z_m is None or det.est_z_m >= -2.5):
                    cost[i, col_j] = d2
                    modes[(i, col_j)] = "full_bistatic"
                elif trk.status in ("CONFIRMED", "LOST") and det.snr_db >= 5.5:
                    # Bearing-only NLoS fallback ONLY for already confirmed tracks (never confirms noise!)
                    y_ang = y[1:3]
                    S_ang = S[1:3, 1:3]
                    try:
                        d2_ang = float(y_ang.T @ np.linalg.solve(S_ang, y_ang))
                    except np.linalg.LinAlgError:
                        d2_ang = 1e9
                    if d2_ang <= self.cfg.aoa_only_d2_sq:
                        cost[i, col_j] = 30.0 + d2_ang
                        modes[(i, col_j)] = "aoa_only"

        r_ind, c_ind = linear_sum_assignment(cost)
        matches, used = [], set()
        for r, c in zip(r_ind, c_ind):
            if cost[r, c] < large * 0.5:
                d_idx = avail_idx[int(c)]
                matches.append((tids[int(r)], d_idx, modes[(int(r), int(c))]))
                used.add(d_idx)
        return matches, [idx for idx in avail_idx if idx not in used]

    def _pair_cross_sensor_births(
        self,
        mono_adets: List[AnnotatedDetection],
        bi_adets: List[AnnotatedDetection],
        m_avail: List[int],
        b_avail: List[int],
    ) -> Tuple[List[Tuple[int, int]], List[int], List[int]]:
        valid_m = [i for i in m_avail if self._is_birth_valid_mono(mono_adets[i])]
        valid_b = [j for j in b_avail if self._is_birth_valid_bi(bi_adets[j])]
        if not valid_m or not valid_b:
            return [], valid_m, valid_b

        large = 1e6
        cost = np.full((len(valid_m), len(valid_b)), large, dtype=np.float64)
        for ri, mi in enumerate(valid_m):
            dm: DetectionRecord = mono_adets[mi].record  # type: ignore[assignment]
            pm = np.array([dm.est_x_m, dm.est_y_m, dm.est_z_m], dtype=np.float64)
            l_pred = float(np.linalg.norm(pm - self.tx_pos) + np.linalg.norm(pm - self.bi_rx_pos))
            for ci, bi in enumerate(valid_b):
                db: BistaticDetectionRecord = bi_adets[bi].record  # type: ignore[assignment]
                if abs(dm.timestamp_s - db.timestamp_s) > 0.05:
                    continue
                l_diff = abs(l_pred - db.est_bistatic_path_length_m)
                if l_diff > 10.0:
                    continue
                pb = np.array([db.est_x_m, db.est_y_m, db.est_z_m], dtype=np.float64)
                cdist = float(np.linalg.norm(pm - pb))
                if cdist <= 12.0:
                    cost[ri, ci] = cdist + 0.5 * l_diff

        r_ind, c_ind = linear_sum_assignment(cost)
        pairs, um, ub = [], set(), set()
        for r, c in zip(r_ind, c_ind):
            if cost[r, c] < large * 0.5:
                pairs.append((valid_m[int(r)], valid_b[int(c)]))
                um.add(valid_m[int(r)])
                ub.add(valid_b[int(c)])
        return pairs, [i for i in valid_m if i not in um], [j for j in valid_b if j not in ub]

    def _apply_bistatic_update(
        self, xp: np.ndarray, Pp: np.ndarray, adet: AnnotatedDetection, mode: str
    ) -> Tuple[np.ndarray, np.ndarray]:
        det: BistaticDetectionRecord = adet.record  # type: ignore[assignment]
        zp, H_full = bistatic_h_and_jacobian(xp, self.tx_pos, self.bi_rx_pos)
        R_full = _meas_cov_from_annotated(adet, is_bistatic=True)
        z = np.array([det.est_bistatic_path_length_m, np.deg2rad(det.est_zenith_theta_deg),
                      np.deg2rad(det.est_azimuth_phi_deg), det.est_bistatic_range_rate_mps], dtype=np.float64)
        if mode == "aoa_only":
            y = z[1:3] - zp[1:3]
            y[0] = wrap_angle_rad(y[0])
            y[1] = wrap_angle_rad(y[1])
            return _joseph_update(xp, Pp, y, H_full[1:3, :], R_full[1:3, 1:3])
        y = z - zp
        y[1] = wrap_angle_rad(y[1])
        y[2] = wrap_angle_rad(y[2])
        return _joseph_update(xp, Pp, y, H_full, R_full)

    def _step_pool(
        self,
        pool: Dict[str, _TrackEntry],
        mono_adets: List[AnnotatedDetection],
        bi_adets: List[AnnotatedDetection],
        m_avail: List[int],
        b_avail: List[int],
        dt_s: float,
    ) -> Tuple[List[int], List[int]]:
        preds: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}
        for tid, trk in pool.items():
            xp, Pp = self.mono_ekf.predict(trk.x, trk.P, dt_s)
            preds[tid] = (xp, Pp)

        m_matches, m_rem = self._associate_mono(preds, pool, mono_adets, m_avail)
        m_hit: Dict[str, float] = {}
        for tid, d_idx in m_matches:
            xp, Pp = preds[tid]
            adet = mono_adets[d_idx]
            det: DetectionRecord = adet.record  # type: ignore[assignment]
            R = _meas_cov_from_annotated(adet, is_bistatic=False)
            zp, H = self.mono_ekf.h_and_jacobian(xp)
            y = self.mono_ekf.detection_to_meas(det) - zp
            y[1] = wrap_angle_rad(y[1])
            y[2] = wrap_angle_rad(y[2])
            xu, Pu = _joseph_update(xp, Pp, y, H, R)
            if self._check_kinematics(xu, pool[tid], dt_s):
                preds[tid] = (xu, Pu)
                m_hit[tid] = det.snr_db
            else:
                m_rem.append(d_idx)

        b_matches, b_rem = self._associate_bistatic(preds, pool, bi_adets, b_avail)
        b_hit: Dict[str, float] = {}
        for tid, d_idx, mode in b_matches:
            xp, Pp = preds[tid]
            adet = bi_adets[d_idx]
            det_b: BistaticDetectionRecord = adet.record  # type: ignore[assignment]
            xu, Pu = self._apply_bistatic_update(xp, Pp, adet, mode)
            if self._check_kinematics(xu, pool[tid], dt_s):
                preds[tid] = (xu, Pu)
                b_hit[tid] = det_b.snr_db
            else:
                b_rem.append(d_idx)

        # Lifecycle transitions inside this pool
        to_del = []
        for tid, trk in pool.items():
            xp, Pp = preds[tid]
            hm = tid in m_hit
            hb = tid in b_hit
            trk.age_frames += 1

            if hm or hb:
                trk.last_velocity = trk.x[3:6].copy()
                trk.x, trk.P = xp, Pp
                trk.hits += 1
                trk.missed_streak = 0
                trk.recent_hits = (trk.recent_hits + [1])[-self.cfg.confirm_n :]
                snr_best = max(m_hit.get(tid, -30.0), b_hit.get(tid, -30.0))
                trk.snr_history.append(snr_best)
                trk.last_snr_db = snr_best
                trk.last_sensor_contribution = "BOTH" if (hm and hb) else ("PRIMARY_ONLY" if hm else "BACKUP_ONLY")
                if trk.status == "LOST":
                    trk.status = "CONFIRMED"
            else:
                trk.missed_streak += 1
                # Gentle coasting damping after consecutive misses avoids blind linear runaway
                if trk.missed_streak >= 2:
                    xp[3:6] *= self.cfg.coast_velocity_decay
                trk.x, trk.P = xp, Pp
                trk.recent_hits = (trk.recent_hits + [0])[-self.cfg.confirm_n :]
                trk.last_sensor_contribution = "COASTING"
                if trk.status == "TENTATIVE" and trk.missed_streak > self.cfg.max_missed_tentative:
                    trk.status = "DELETED"
                    to_del.append(tid)
                elif trk.status in ("CONFIRMED", "LOST"):
                    if trk.missed_streak > self.cfg.max_missed_confirmed:
                        trk.status = "DELETED"
                        to_del.append(tid)
                    else:
                        trk.status = "LOST"

        for tid in to_del:
            self._deleted.append(pool.pop(tid))
        return m_rem, b_rem

    def step(
        self,
        frame_id: int,
        timestamp_s: float,
        mono_adets: List[AnnotatedDetection],
        bi_adets: List[AnnotatedDetection],
    ) -> List[FusedTrackSnapshot]:
        if self._last_ts is None:
            dt_s = 0.25
        else:
            raw_dt = float(timestamp_s - self._last_ts)
            if raw_dt < 0.0:
                # Delayed out-of-sequence frame guard: skip backward prediction
                return []
            dt_s = max(raw_dt, 1e-3)
        self._last_ts = float(timestamp_s)

        m_avail = list(range(len(mono_adets)))
        b_avail = list(range(len(bi_adets)))

        # 1. Update CONFIRMED tracks first (confirmed priority protects real tracks from tentative theft)
        m_avail, b_avail = self._step_pool(self._confirmed, mono_adets, bi_adets, m_avail, b_avail, dt_s)

        # 2. Update TENTATIVE tracks with remaining detections & promote only qualified M/N tracks
        m_avail, b_avail = self._step_pool(self._tentative, mono_adets, bi_adets, m_avail, b_avail, dt_s)
        promoted = []
        for tid, trk in self._tentative.items():
            mean_snr = float(np.mean(trk.snr_history)) if trk.snr_history else 0.0
            if sum(trk.recent_hits) >= self.cfg.confirm_m and mean_snr >= self.cfg.confirm_min_mean_snr_db:
                trk.status = "CONFIRMED"
                promoted.append(tid)
        for tid in promoted:
            self._confirmed[tid] = self._tentative.pop(tid)

        # 3. Birth new TENTATIVE tracks (paired dual-node births OR legitimate single-sensor births)
        pairs, rem_m, rem_b = self._pair_cross_sensor_births(mono_adets, bi_adets, m_avail, b_avail)
        for mi, bi in pairs:
            am, ab = mono_adets[mi], bi_adets[bi]
            dm: DetectionRecord = am.record  # type: ignore[assignment]
            db: BistaticDetectionRecord = ab.record  # type: ignore[assignment]
            x0, p0 = self.mono_ekf.init_from_detection(dm)
            x0, p0 = self._apply_bistatic_update(x0, p0, ab, mode="full_bistatic")
            tid = self._new_id()
            self._tentative[tid] = _TrackEntry(
                tid, "TENTATIVE", x0, p0, snr_history=[max(dm.snr_db, db.snr_db)],
                last_sensor_contribution="BOTH", last_snr_db=max(dm.snr_db, db.snr_db),
                last_timestamp_s=timestamp_s, last_velocity=x0[3:6].copy(),
            )

        for mi in rem_m:
            am = mono_adets[mi]
            dm = am.record  # type: ignore[assignment]
            x0, p0 = self.mono_ekf.init_from_detection(dm)
            tid = self._new_id()
            self._tentative[tid] = _TrackEntry(
                tid, "TENTATIVE", x0, p0, snr_history=[dm.snr_db],
                last_sensor_contribution="PRIMARY_ONLY", last_snr_db=dm.snr_db,
                last_timestamp_s=timestamp_s, last_velocity=x0[3:6].copy(),
            )

        for bi in rem_b:
            ab = bi_adets[bi]
            db = ab.record  # type: ignore[assignment]
            pos = np.array([db.est_x_m, db.est_y_m, db.est_z_m], dtype=np.float64)
            u_r = (pos - self.bi_rx_pos) / max(float(np.linalg.norm(pos - self.bi_rx_pos)), 1e-6)
            v0 = 0.5 * db.est_bistatic_range_rate_mps * u_r
            x0 = np.concatenate([pos, v0])
            p0 = np.diag([9.0, 9.0, 12.0, 14.0 ** 2, 14.0 ** 2, 8.0 ** 2])
            tid = self._new_id()
            self._tentative[tid] = _TrackEntry(
                tid, "TENTATIVE", x0, p0, snr_history=[db.snr_db],
                last_sensor_contribution="BACKUP_ONLY", last_snr_db=db.snr_db,
                last_timestamp_s=timestamp_s, last_velocity=x0[3:6].copy(),
            )

        # 4. Publish strictly CONFIRMED tracks & bounded coasting snapshots (NEVER TENTATIVE!)
        out: List[FusedTrackSnapshot] = []
        for tid, trk in self._confirmed.items():
            if trk.status == "LOST" and trk.missed_streak > self.cfg.publish_lost_max_frames:
                continue
            vx, vy, vz = float(trk.x[3]), float(trk.x[4]), float(trk.x[5])
            spd = float(np.linalg.norm(trk.x[3:6]))
            hdg = float(np.arctan2(vy, vx)) if np.hypot(vx, vy) > 1e-4 else 0.0
            cov_tr = float(np.trace(trk.P))
            pos_std = float(np.sqrt(np.trace(trk.P[:3, :3])))
            conf = float(np.clip(1.0 / (1.0 + 0.1 * pos_std) * (0.55 if trk.status == "LOST" else 1.0), 0.1, 0.99))
            out.append(
                FusedTrackSnapshot(
                    frame_id=int(frame_id), timestamp_s=float(timestamp_s),
                    track_id=tid, status=trk.status,
                    est_x_m=float(trk.x[0]), est_y_m=float(trk.x[1]), est_z_m=float(trk.x[2]),
                    est_vx_mps=vx, est_vy_mps=vy, est_vz_mps=vz,
                    est_speed_mps=spd, est_heading_rad=hdg,
                    pos_std_m=pos_std, cov_trace=cov_tr, confidence=conf,
                    sensor_contribution=trk.last_sensor_contribution,
                    age_frames=trk.age_frames, hits=trk.hits, missed_streak=trk.missed_streak,
                )
            )
        return out


class CovarianceIntersectionFusionRunner:
    """Track-to-track Covariance Intersection (CI) avoiding independence assumption across sensors."""

    def __init__(self, tx_pos: Sequence[float], mono_rx_pos: Sequence[float], bi_rx_pos: Sequence[float], cfg: Optional[HardenedTrackerConfig] = None) -> None:
        self.mono_only = HardenedMultiSensorTracker(tx_pos, mono_rx_pos, bi_rx_pos, cfg)
        self.bi_only = HardenedMultiSensorTracker(tx_pos, mono_rx_pos, bi_rx_pos, cfg)
        self._pair_to_cid: Dict[Tuple[Optional[str], Optional[str]], str] = {}
        self._next_cid = 1

    def step(
        self,
        frame_id: int,
        timestamp_s: float,
        mono_adets: List[AnnotatedDetection],
        bi_adets: List[AnnotatedDetection],
    ) -> Tuple[List[FusedTrackSnapshot], List[float]]:
        m_snaps = self.mono_only.step(frame_id, timestamp_s, mono_adets, [])
        b_snaps = self.bi_only.step(frame_id, timestamp_s, [], bi_adets)
        m_map = self.mono_only.confirmed_tracks
        b_map = self.bi_only.confirmed_tracks

        fused: List[FusedTrackSnapshot] = []
        ci_traces: List[float] = []
        used_b = set()

        for ms in m_snaps:
            tm = m_map.get(ms.track_id)
            if tm is None:
                continue
            best_bs = None
            best_d = 12.0
            for bs in b_snaps:
                if bs.track_id in used_b or bs.track_id not in b_map:
                    continue
                dist = float(np.linalg.norm([ms.est_x_m - bs.est_x_m, ms.est_y_m - bs.est_y_m, ms.est_z_m - bs.est_z_m]))
                if dist < best_d:
                    best_d = dist
                    best_bs = bs

            if best_bs is not None:
                tb = b_map[best_bs.track_id]
                used_b.add(best_bs.track_id)
                x_ci, P_ci, _ = covariance_intersection_fuse(tm.x, tm.P, tb.x, tb.P)
                key = (ms.track_id, best_bs.track_id)
                if key not in self._pair_to_cid:
                    # Inherit single-sensor identity key if primary already seen
                    existing = [v for (km, _), v in self._pair_to_cid.items() if km == ms.track_id]
                    if existing:
                        self._pair_to_cid[key] = existing[0]
                    else:
                        self._pair_to_cid[key] = f"CI_{self._next_cid:03d}"
                        self._next_cid += 1
                cid = self._pair_to_cid[key]
                tr_p = float(np.trace(P_ci))
                ci_traces.append(tr_p)
                pstd = float(np.sqrt(np.trace(P_ci[:3, :3])))
                spd = float(np.linalg.norm(x_ci[3:6]))
                fused.append(
                    FusedTrackSnapshot(
                        frame_id, timestamp_s, cid, ms.status,
                        float(x_ci[0]), float(x_ci[1]), float(x_ci[2]),
                        float(x_ci[3]), float(x_ci[4]), float(x_ci[5]),
                        spd, float(np.arctan2(x_ci[4], x_ci[3])), pstd, tr_p,
                        float(np.clip(1.0 / (1.0 + 0.1 * pstd), 0.1, 0.99)),
                        "BOTH", ms.age_frames, ms.hits, min(ms.missed_streak, best_bs.missed_streak),
                    )
                )
            else:
                key = (ms.track_id, None)
                if key not in self._pair_to_cid:
                    existing = [v for (km, _), v in self._pair_to_cid.items() if km == ms.track_id]
                    self._pair_to_cid[key] = existing[0] if existing else f"CI_{self._next_cid:03d}"
                    if not existing:
                        self._next_cid += 1
                ms_c = FusedTrackSnapshot(**{**ms.__dict__, "track_id": self._pair_to_cid[key]})
                fused.append(ms_c)

        for bs in b_snaps:
            if bs.track_id in used_b:
                continue
            key = (None, bs.track_id)
            if key not in self._pair_to_cid:
                existing = [v for (_, kb), v in self._pair_to_cid.items() if kb == bs.track_id]
                self._pair_to_cid[key] = existing[0] if existing else f"CI_{self._next_cid:03d}"
                if not existing:
                    self._next_cid += 1
            bs_c = FusedTrackSnapshot(**{**bs.__dict__, "track_id": self._pair_to_cid[key]})
            fused.append(bs_c)
        return fused, ci_traces


def evaluate_stage_b_tracking_purity(
    per_frame_tracks: Dict[int, List[FusedTrackSnapshot]],
    gt_df: pd.DataFrame,
    gate_radius_m: float = 12.0,
) -> Dict[str, Any]:
    """Compute MOTA, MOTP, IDF1, IDSW, continuity, unique false tracks & false-track duration."""
    from sensing.evaluation.tracking_metrics import compute_tracking_metrics

    base = compute_tracking_metrics(per_frame_tracks, gt_df, gate_radius_m=gate_radius_m)

    # Identify per-track GT matches vs false tracks
    frame_ids = sorted(gt_df["frame_id"].unique())
    trk_total_frames: Dict[str, int] = {}
    trk_matched_frames: Dict[str, int] = {}
    matched_dists: List[float] = []

    for fid in frame_ids:
        fdf = gt_df[gt_df["frame_id"] == fid].reset_index(drop=True)
        snaps = per_frame_tracks.get(int(fid), [])
        for s in snaps:
            trk_total_frames[s.track_id] = trk_total_frames.get(s.track_id, 0) + 1
        if not snaps or fdf.empty:
            continue
        t_pts = np.array([[s.est_x_m, s.est_y_m, s.est_z_m] for s in snaps], dtype=np.float64)
        g_pts = fdf[["pos_x_m", "pos_y_m", "pos_z_m"]].to_numpy(dtype=np.float64)
        dists = np.linalg.norm(t_pts[:, None, :] - g_pts[None, :, :], axis=-1)
        large = 1e6
        cost = np.where(dists <= gate_radius_m, dists, large)
        ri, ci = linear_sum_assignment(cost)
        for r, c in zip(ri, ci):
            if cost[r, c] < large * 0.5:
                tid = snaps[int(r)].track_id
                trk_matched_frames[tid] = trk_matched_frames.get(tid, 0) + 1
                matched_dists.append(float(dists[int(r), int(c)]))

    false_track_ids = [tid for tid in trk_total_frames if trk_matched_frames.get(tid, 0) == 0]
    false_durations = [trk_total_frames[tid] for tid in false_track_ids]
    n_gt_targets = int(gt_df["target_id"].nunique())

    base["unique_gt_targets"] = n_gt_targets
    base["unique_confirmed_tracks_count"] = len(trk_total_frames)
    base["false_confirmed_tracks_count"] = len(false_track_ids)
    base["false_confirmed_track_ids"] = sorted(false_track_ids)
    base["mean_false_track_duration_frames"] = round(float(np.mean(false_durations)), 2) if false_durations else 0.0
    base["motp_m"] = round(float(np.mean(matched_dists)), 4) if matched_dists else None
    return base
