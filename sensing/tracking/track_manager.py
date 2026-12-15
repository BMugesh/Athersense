"""Multi-target track lifecycle manager (birth, M/N confirmation, coasting, deletion)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

import numpy as np

from sensing.detection.detection_models import DetectionRecord
from sensing.tracking.data_association import associate_detections_gnn
from sensing.tracking.ekf_tracker import RadarEkf6State


@dataclass
class TrackState:
    track_id: str
    status: str  # "TENTATIVE" | "CONFIRMED" | "LOST" | "DELETED"
    x: np.ndarray
    P: np.ndarray
    age_frames: int = 1
    hits: int = 1
    missed_streak: int = 0
    recent_hit_history: List[int] = field(default_factory=lambda: [1])
    last_snr_db: float = 0.0
    last_detection_id: Optional[str] = None


@dataclass
class TrackFrameSnapshot:
    """Published per-frame track state for confirmed/active tracks."""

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
    age_frames: int
    hits: int
    missed_streak: int
    last_snr_db: float
    pos_std_m: float


class MultiTargetTracker:
    """Manages persistent 3D EKF tracks across frames with M/N confirmation & occlusion coasting."""

    def __init__(
        self,
        sensor_pos: Sequence[float],
        ekf: RadarEkf6State | None = None,
        confirm_m: int = 3,
        confirm_n: int = 4,
        max_missed_tentative: int = 2,
        max_missed_confirmed: int = 6,
        mahalanobis_gate_sq: float = 30.0,
        max_cartesian_gate_m: float = 20.0,
        min_birth_snr_db: float = 4.5,
    ) -> None:
        self.ekf = ekf or RadarEkf6State(sensor_pos=sensor_pos)
        self.confirm_m = int(confirm_m)
        self.confirm_n = int(confirm_n)
        self.max_missed_tentative = int(max_missed_tentative)
        self.max_missed_confirmed = int(max_missed_confirmed)
        self.mahalanobis_gate_sq = float(mahalanobis_gate_sq)
        self.max_cartesian_gate_m = float(max_cartesian_gate_m)
        self.min_birth_snr_db = float(min_birth_snr_db)

        self._tracks: Dict[str, TrackState] = {}
        self._deleted_tracks: List[TrackState] = []
        self._next_id_num: int = 1
        self._last_timestamp_s: Optional[float] = None

    @property
    def active_tracks(self) -> Dict[str, TrackState]:
        return dict(self._tracks)

    @property
    def deleted_tracks(self) -> List[TrackState]:
        return list(self._deleted_tracks)

    def _new_track_id(self) -> str:
        tid = f"TRK_{self._next_id_num:03d}"
        self._next_id_num += 1
        return tid

    def step(
        self,
        frame_id: int,
        timestamp_s: float,
        detections: List[DetectionRecord],
    ) -> List[TrackFrameSnapshot]:
        """Predict existing tracks, associate detections via GNN, update EKF, and manage lifecycle."""
        dt_s = 0.25 if self._last_timestamp_s is None else max(float(timestamp_s - self._last_timestamp_s), 1e-3)
        self._last_timestamp_s = float(timestamp_s)

        # 1. Predict all active tracks
        preds: List[tuple] = []
        pred_map: Dict[str, tuple] = {}
        for tid, trk in self._tracks.items():
            x_p, P_p = self.ekf.predict(trk.x, trk.P, dt_s)
            preds.append((tid, x_p, P_p))
            pred_map[tid] = (x_p, P_p)

        # 2. Associate predictions to detections
        matched, unmatched_tids, unmatched_d_idx = associate_detections_gnn(
            preds, detections, self.ekf,
            mahalanobis_gate_sq=self.mahalanobis_gate_sq,
            max_cartesian_gate_m=self.max_cartesian_gate_m,
        )

        # 3. Update matched tracks
        for tid, d_idx in matched:
            trk = self._tracks[tid]
            det = detections[d_idx]
            x_p, P_p = pred_map[tid]
            x_u, P_u = self.ekf.update(x_p, P_p, det)
            trk.x = x_u
            trk.P = P_u
            trk.age_frames += 1
            trk.hits += 1
            trk.missed_streak = 0
            trk.recent_hit_history = (trk.recent_hit_history + [1])[-self.confirm_n :]
            trk.last_snr_db = det.snr_db
            trk.last_detection_id = det.detection_id
            if trk.status == "TENTATIVE" and sum(trk.recent_hit_history) >= self.confirm_m:
                trk.status = "CONFIRMED"
            elif trk.status == "LOST":
                trk.status = "CONFIRMED"

        # 4. Handle missed detections (coasting / deletion)
        to_delete: List[str] = []
        for tid in unmatched_tids:
            trk = self._tracks[tid]
            x_p, P_p = pred_map[tid]
            trk.x = x_p
            trk.P = P_p
            trk.age_frames += 1
            trk.missed_streak += 1
            trk.recent_hit_history = (trk.recent_hit_history + [0])[-self.confirm_n :]
            trk.last_detection_id = None

            if trk.status == "TENTATIVE" and trk.missed_streak > self.max_missed_tentative:
                trk.status = "DELETED"
                to_delete.append(tid)
            elif trk.status in ("CONFIRMED", "LOST"):
                if trk.missed_streak > self.max_missed_confirmed:
                    trk.status = "DELETED"
                    to_delete.append(tid)
                else:
                    trk.status = "LOST"

        for tid in to_delete:
            self._deleted_tracks.append(self._tracks.pop(tid))

        # 5. Spawn tentative tracks from unmatched detections (filtering weak noise spikes)
        for d_idx in unmatched_d_idx:
            det = detections[d_idx]
            if det.snr_db < self.min_birth_snr_db:
                continue
            tid = self._new_track_id()
            x0, p0 = self.ekf.init_from_detection(det)
            self._tracks[tid] = TrackState(
                track_id=tid,
                status="TENTATIVE",
                x=x0,
                P=p0,
                last_snr_db=det.snr_db,
                last_detection_id=det.detection_id,
            )

        # 6. Publish snapshots of CONFIRMED and coasting LOST tracks
        snapshots: List[TrackFrameSnapshot] = []
        for tid, trk in self._tracks.items():
            if trk.status not in ("CONFIRMED", "LOST"):
                continue
            vx, vy, vz = float(trk.x[3]), float(trk.x[4]), float(trk.x[5])
            spd = float(np.linalg.norm(trk.x[3:6]))
            hdg = float(np.arctan2(vy, vx)) if np.hypot(vx, vy) > 1e-4 else 0.0
            pos_std = float(np.sqrt(np.trace(trk.P[:3, :3])))
            snapshots.append(
                TrackFrameSnapshot(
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
                    age_frames=trk.age_frames,
                    hits=trk.hits,
                    missed_streak=trk.missed_streak,
                    last_snr_db=trk.last_snr_db,
                    pos_std_m=pos_std,
                )
            )
        return snapshots
