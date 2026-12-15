"""Multi-sensor sequential EKF fusion and Covariance Intersection track fusion."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from sensing.bistatic.bistatic_geometry import bistatic_h_and_jacobian
from sensing.bistatic.bistatic_observation_models import BistaticDetectionRecord
from sensing.detection.detection_models import DetectionRecord
from sensing.fusion.multi_sensor_association import (
    associate_bistatic_to_tracks,
    associate_mono_to_bistatic_detections,
)
from sensing.tracking.data_association import associate_detections_gnn
from sensing.tracking.ekf_tracker import RadarEkf6State, wrap_angle_rad


@dataclass
class FusedTrackSnapshot:
    frame_id: int
    timestamp_s: float
    track_id: str
    status: str
    est_x_m: float
    est_y_m: float
    est_z_m: float
    est_vx_mps: float
    est_vy_mps: float
    est_vz_mps: float
    est_speed_mps: float
    est_heading_rad: float
    pos_std_m: float
    cov_trace: float
    confidence: float
    sensor_contribution: str  # "BOTH" | "PRIMARY_ONLY" | "BACKUP_ONLY" | "COASTING"
    age_frames: int
    hits: int
    missed_streak: int


@dataclass
class _FusedTrackState:
    track_id: str
    status: str
    x: np.ndarray
    P: np.ndarray
    age_frames: int = 1
    hits: int = 1
    missed_streak: int = 0
    recent_hits: List[int] = field(default_factory=lambda: [1])
    last_sensor_contribution: str = "PRIMARY_ONLY"
    last_snr_db: float = 0.0


def covariance_intersection_fuse(
    x1: np.ndarray,
    P1: np.ndarray,
    x2: np.ndarray,
    P2: np.ndarray,
    grid_steps: int = 21,
) -> Tuple[np.ndarray, np.ndarray, float]:
    """Track-level Covariance Intersection (CI) avoiding double-counting under unknown cross-correlation.

    Minimizes trace(P_ci(w)) over w in [0, 1].
    """
    p1_inv = np.linalg.inv(P1)
    p2_inv = np.linalg.inv(P2)
    best_tr = np.inf
    best_x = x1
    best_P = P1
    best_w = 0.5

    for w in np.linspace(0.0, 1.0, grid_steps):
        p_inv = w * p1_inv + (1.0 - w) * p2_inv
        P_ci = np.linalg.inv(p_inv)
        tr = float(np.trace(P_ci))
        if tr < best_tr:
            best_tr = tr
            best_w = float(w)
            best_P = P_ci
            best_x = P_ci @ (w * p1_inv @ x1 + (1.0 - w) * p2_inv @ x2)

    return best_x, best_P, best_w


class MultiSensorFusionTracker:
    """Sequential measurement-level EKF fusion across primary monostatic & backup bistatic sensors."""

    def __init__(
        self,
        tx_pos: Sequence[float],
        mono_rx_pos: Sequence[float],
        bi_rx_pos: Sequence[float],
        confirm_m: int = 3,
        confirm_n: int = 4,
        max_missed_tentative: int = 2,
        max_missed_confirmed: int = 8,
        min_birth_snr_db: float = 4.5,
    ) -> None:
        self.tx_pos = np.asarray(tx_pos, dtype=np.float64)
        self.mono_rx_pos = np.asarray(mono_rx_pos, dtype=np.float64)
        self.bi_rx_pos = np.asarray(bi_rx_pos, dtype=np.float64)

        self.mono_ekf = RadarEkf6State(sensor_pos=self.mono_rx_pos)
        self.R_bi_cov = np.diag(
            [
                1.5 ** 2,                 # bistatic path sum L_bi std (m)
                np.deg2rad(6.0) ** 2,     # zenith theta std
                np.deg2rad(6.0) ** 2,     # azimuth phi std
                0.8 ** 2,                 # bistatic range rate std (m/s)
            ]
        )

        self.confirm_m = confirm_m
        self.confirm_n = confirm_n
        self.max_missed_tentative = max_missed_tentative
        self.max_missed_confirmed = max_missed_confirmed
        self.min_birth_snr_db = min_birth_snr_db

        self._tracks: Dict[str, _FusedTrackState] = {}
        self._deleted: List[_FusedTrackState] = []
        self._next_id = 1
        self._last_ts: Optional[float] = None

    def _new_id(self) -> str:
        tid = f"FUS_{self._next_id:03d}"
        self._next_id += 1
        return tid

    def _bistatic_update(
        self,
        x_pred: np.ndarray,
        P_pred: np.ndarray,
        det: BistaticDetectionRecord,
        mode: str = "full_bistatic",
    ) -> Tuple[np.ndarray, np.ndarray]:
        z_pred, H_full = bistatic_h_and_jacobian(x_pred, self.tx_pos, self.bi_rx_pos)
        z_full = np.array(
            [
                det.est_bistatic_path_length_m,
                np.deg2rad(det.est_zenith_theta_deg),
                np.deg2rad(det.est_azimuth_phi_deg),
                det.est_bistatic_range_rate_mps,
            ],
            dtype=np.float64,
        )
        if mode == "aoa_only":
            y = z_full[1:3] - z_pred[1:3]
            y[0] = wrap_angle_rad(y[0])
            y[1] = wrap_angle_rad(y[1])
            H = H_full[1:3, :]
            R = self.R_bi_cov[1:3, 1:3]
        else:
            y = z_full - z_pred
            y[1] = wrap_angle_rad(y[1])
            y[2] = wrap_angle_rad(y[2])
            H = H_full
            R = self.R_bi_cov

        S = H @ P_pred @ H.T + R
        K = np.linalg.solve(S.T, (P_pred @ H.T).T).T
        x_u = x_pred + K @ y
        I_KH = np.eye(6) - K @ H
        P_u = I_KH @ P_pred @ I_KH.T + K @ R @ K.T
        return x_u, P_u

    def _init_from_bistatic(self, det: BistaticDetectionRecord) -> Optional[Tuple[np.ndarray, np.ndarray]]:
        if det.est_x_m is None or det.est_y_m is None or det.est_z_m is None:
            return None
        if det.est_z_m < -2.0:
            return None
        pos = np.array([det.est_x_m, det.est_y_m, det.est_z_m], dtype=np.float64)
        u_r = (pos - self.bi_rx_pos) / max(float(np.linalg.norm(pos - self.bi_rx_pos)), 1e-6)
        v_init = 0.5 * det.est_bistatic_range_rate_mps * u_r
        x0 = np.concatenate([pos, v_init])
        p0 = np.diag([9.0, 9.0, 12.0, 14.0 ** 2, 14.0 ** 2, 8.0 ** 2])
        return x0, p0

    def step(
        self,
        frame_id: int,
        timestamp_s: float,
        mono_dets: List[DetectionRecord],
        bi_dets: List[BistaticDetectionRecord],
    ) -> List[FusedTrackSnapshot]:
        dt = 0.25 if self._last_ts is None else max(float(timestamp_s - self._last_ts), 1e-3)
        self._last_ts = float(timestamp_s)

        # 1. Predict all active tracks
        preds: List[Tuple[str, np.ndarray, np.ndarray]] = []
        state_work: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}
        for tid, trk in self._tracks.items():
            xp, Pp = self.mono_ekf.predict(trk.x, trk.P, dt)
            preds.append((tid, xp, Pp))
            state_work[tid] = (xp, Pp)

        # 2. Associate & sequentially update with Primary Monostatic detections
        m_matches, _, un_m_idx = associate_detections_gnn(
            preds, mono_dets, self.mono_ekf, mahalanobis_gate_sq=30.0, max_cartesian_gate_m=20.0
        )
        m_updated = set()
        m_snrs: Dict[str, float] = {}
        for tid, d_i in m_matches:
            xp, Pp = state_work[tid]
            xu, Pu = self.mono_ekf.update(xp, Pp, mono_dets[d_i])
            state_work[tid] = (xu, Pu)
            m_updated.add(tid)
            m_snrs[tid] = mono_dets[d_i].snr_db

        # 3. Associate & sequentially update with Backup Bistatic detections (using updated state_work!)
        preds_post_m = [(tid, state_work[tid][0], state_work[tid][1]) for tid in self._tracks]
        b_matches, _, un_b_idx = associate_bistatic_to_tracks(
            preds_post_m, bi_dets, self.tx_pos, self.bi_rx_pos, self.R_bi_cov
        )
        b_updated = set()
        b_snrs: Dict[str, float] = {}
        for tid, d_j, upd_mode in b_matches:
            xp, Pp = state_work[tid]
            xu, Pu = self._bistatic_update(xp, Pp, bi_dets[d_j], mode=upd_mode)
            state_work[tid] = (xu, Pu)
            b_updated.add(tid)
            b_snrs[tid] = bi_dets[d_j].snr_db

        # 4. Lifecycle update
        to_del = []
        for tid, trk in self._tracks.items():
            trk.x, trk.P = state_work[tid]
            trk.age_frames += 1
            hit_m = tid in m_updated
            hit_b = tid in b_updated
            if hit_m and hit_b:
                contrib = "BOTH"
            elif hit_m:
                contrib = "PRIMARY_ONLY"
            elif hit_b:
                contrib = "BACKUP_ONLY"
            else:
                contrib = "COASTING"
            trk.last_sensor_contribution = contrib

            if hit_m or hit_b:
                trk.hits += 1
                trk.missed_streak = 0
                trk.recent_hits = (trk.recent_hits + [1])[-self.confirm_n :]
                trk.last_snr_db = max(m_snrs.get(tid, -30.0), b_snrs.get(tid, -30.0))
                if trk.status in ("TENTATIVE", "LOST") and (trk.status == "LOST" or sum(trk.recent_hits) >= self.confirm_m):
                    trk.status = "CONFIRMED"
            else:
                trk.missed_streak += 1
                trk.recent_hits = (trk.recent_hits + [0])[-self.confirm_n :]
                if trk.status == "TENTATIVE" and trk.missed_streak > self.max_missed_tentative:
                    trk.status = "DELETED"
                    to_del.append(tid)
                elif trk.status in ("CONFIRMED", "LOST"):
                    if trk.missed_streak > self.max_missed_confirmed:
                        trk.status = "DELETED"
                        to_del.append(tid)
                    else:
                        trk.status = "LOST"

        for tid in to_del:
            self._deleted.append(self._tracks.pop(tid))

        # 5. Cross-sensor pairing of unmatched detections to spawn new tentative tracks without duplication
        un_m_dets = [mono_dets[i] for i in un_m_idx if mono_dets[i].snr_db >= self.min_birth_snr_db]
        un_b_dets = [bi_dets[j] for j in un_b_idx if bi_dets[j].snr_db >= self.min_birth_snr_db]
        pairs, rem_m, rem_b = associate_mono_to_bistatic_detections(
            un_m_dets, un_b_dets, self.tx_pos, self.bi_rx_pos
        )

        for mi_idx, bi_idx in pairs:
            md, bd = un_m_dets[mi_idx], un_b_dets[bi_idx]
            x0, p0 = self.mono_ekf.init_from_detection(md)
            x0, p0 = self._bistatic_update(x0, p0, bd, mode="full_bistatic")
            tid = self._new_id()
            self._tracks[tid] = _FusedTrackState(
                track_id=tid, status="TENTATIVE", x=x0, P=p0,
                last_sensor_contribution="BOTH", last_snr_db=max(md.snr_db, bd.snr_db),
            )

        for mi_idx in rem_m:
            md = un_m_dets[mi_idx]
            x0, p0 = self.mono_ekf.init_from_detection(md)
            tid = self._new_id()
            self._tracks[tid] = _FusedTrackState(
                track_id=tid, status="TENTATIVE", x=x0, P=p0,
                last_sensor_contribution="PRIMARY_ONLY", last_snr_db=md.snr_db,
            )

        for bi_idx in rem_b:
            bd = un_b_dets[bi_idx]
            init_b = self._init_from_bistatic(bd)
            if init_b is None:
                continue
            tid = self._new_id()
            self._tracks[tid] = _FusedTrackState(
                track_id=tid, status="TENTATIVE", x=init_b[0], P=init_b[1],
                last_sensor_contribution="BACKUP_ONLY", last_snr_db=bd.snr_db,
            )

        # 6. Publish confirmed & coasting fused tracks
        out: List[FusedTrackSnapshot] = []
        for tid, trk in self._tracks.items():
            if trk.status not in ("CONFIRMED", "LOST"):
                continue
            vx, vy, vz = float(trk.x[3]), float(trk.x[4]), float(trk.x[5])
            spd = float(np.linalg.norm(trk.x[3:6]))
            hdg = float(np.arctan2(vy, vx)) if np.hypot(vx, vy) > 1e-4 else 0.0
            cov_tr = float(np.trace(trk.P))
            pos_std = float(np.sqrt(np.trace(trk.P[:3, :3])))
            conf = float(np.clip(1.0 / (1.0 + 0.1 * pos_std) * (0.5 if trk.status == "LOST" else 1.0), 0.1, 0.99))
            out.append(
                FusedTrackSnapshot(
                    frame_id=int(frame_id),
                    timestamp_s=float(timestamp_s),
                    track_id=tid,
                    status=trk.status,
                    est_x_m=float(trk.x[0]),
                    est_y_m=float(trk.x[1]),
                    est_z_m=float(trk.x[2]),
                    est_vx_mps=vx,
                    est_vy_mps=vy,
                    est_vz_mps=vz,
                    est_speed_mps=spd,
                    est_heading_rad=hdg,
                    pos_std_m=pos_std,
                    cov_trace=cov_tr,
                    confidence=conf,
                    sensor_contribution=trk.last_sensor_contribution,
                    age_frames=trk.age_frames,
                    hits=trk.hits,
                    missed_streak=trk.missed_streak,
                )
            )
        return out
