"""Strictly causal indoor CSI movement detector & multi-object 2D EKF tracker."""

from __future__ import annotations

from collections import deque
import math
from typing import Deque, Dict, List, Optional, Sequence, Tuple

import numpy as np

from indoor_wifi.contracts import (
    CsiFrame,
    DetectedDisturbance,
    HumanActor,
    IndoorTrack,
    RoomLayout,
    SensorDetection,
)


class CsiMovementDetector:
    """Detects dynamic movement disturbances strictly from past CSI amplitude/phase/RSSI history."""

    def __init__(
        self,
        window_size: int = 4,
        threshold: float = 0.55,
        amp_var_scale: float = 0.14,
        phase_var_scale: float = 0.25,
        rssi_delta_scale_db: float = 2.8,
    ) -> None:
        self.window_size = max(2, window_size)
        self.threshold = float(threshold)
        self.amp_var_scale = float(amp_var_scale)
        self.phase_var_scale = float(phase_var_scale)
        self.rssi_delta_scale_db = float(rssi_delta_scale_db)
        self._history: Dict[Tuple[str, str], Deque[CsiFrame]] = {}

    def reset(self) -> None:
        self._history.clear()

    def process_frame(self, frame: CsiFrame) -> DetectedDisturbance:
        """Process one incoming CSI frame (missing frames safely yield low-confidence false)."""
        key = (frame.ap_id, frame.client_id)
        if frame.is_missing or not math.isfinite(frame.rssi_dbm):
            return DetectedDisturbance(
                timestamp_s=frame.timestamp_s,
                ap_id=frame.ap_id,
                client_id=frame.client_id,
                disturbance_detected=False,
                amplitude_var_score=0.0,
                phase_var_score=0.0,
                rssi_delta_db=0.0,
                combined_score=0.0,
                confidence=0.0,
            )

        hist = self._history.setdefault(key, deque(maxlen=self.window_size))
        hist.append(frame)
        if len(hist) < 2:
            return DetectedDisturbance(
                timestamp_s=frame.timestamp_s,
                ap_id=frame.ap_id,
                client_id=frame.client_id,
                disturbance_detected=False,
                amplitude_var_score=0.0,
                phase_var_score=0.0,
                rssi_delta_db=0.0,
                combined_score=0.0,
                confidence=0.25,
            )

        amps = np.asarray([f.amplitudes for f in hist], dtype=np.float64)
        # Normalize per-subcarrier amplitude relative to mean to isolate dynamic variation
        mean_amp = np.maximum(np.mean(amps, axis=0, keepdims=True), 1e-6)
        amp_rel_std = float(np.mean(np.std(amps / mean_amp, axis=0)))
        amp_score = min(1.0, amp_rel_std / max(self.amp_var_scale, 1e-6))

        # Differential subcarrier phase removes bulk CFO rotation before measuring variance
        phases = np.asarray([f.phases_rad for f in hist], dtype=np.float64)
        phase_diff = np.diff(phases, axis=1)
        phase_std = float(np.mean(np.std(phase_diff, axis=0)))
        phase_score = min(1.0, phase_std / max(self.phase_var_scale, 1e-6))

        rssis = np.asarray([f.rssi_dbm for f in hist], dtype=np.float64)
        rssi_delta = float(np.max(rssis) - np.min(rssis))
        rssi_score = min(1.0, rssi_delta / max(self.rssi_delta_scale_db, 1e-6))

        combined = 0.45 * amp_score + 0.25 * phase_score + 0.30 * rssi_score
        detected = combined >= self.threshold
        conf = float(min(0.99, max(0.30, 0.5 + 0.5 * abs(combined - self.threshold))))

        return DetectedDisturbance(
            timestamp_s=frame.timestamp_s,
            ap_id=frame.ap_id,
            client_id=frame.client_id,
            disturbance_detected=bool(detected),
            amplitude_var_score=round(amp_score, 4),
            phase_var_score=round(phase_score, 4),
            rssi_delta_db=round(rssi_delta, 4),
            combined_score=round(combined, 4),
            confidence=round(conf, 4),
        )


def synthesize_indoor_sensor_detections(
    *,
    timestamp_s: float,
    actors: Sequence[HumanActor],
    layout: RoomLayout,
    rng: np.random.Generator,
    position_noise_std_m: float = 0.30,
    dropout_prob: float = 0.05,
    clutter_prob: float = 0.08,
) -> List[SensorDetection]:
    """Generate noisy 2D positioning detections + optional dropouts & clutter ghosts."""
    dets: List[SensorDetection] = []
    for actor in actors:
        if rng.random() < dropout_prob:
            continue
        nx = float(actor.position_m[0] + rng.normal(0.0, position_noise_std_m))
        ny = float(actor.position_m[1] + rng.normal(0.0, position_noise_std_m))
        dets.append(
            SensorDetection(
                timestamp_s=timestamp_s,
                sensor_id="SIM_ISAC_ARRAY",
                position_m=(nx, ny),
                std_m=position_noise_std_m,
                is_clutter=False,
            )
        )
    if rng.random() < clutter_prob:
        dets.append(
            SensorDetection(
                timestamp_s=timestamp_s,
                sensor_id="SIM_CLUTTER",
                position_m=(
                    float(rng.uniform(0.5, layout.width_m - 0.5)),
                    float(rng.uniform(0.5, layout.depth_m - 0.5)),
                ),
                std_m=position_noise_std_m * 1.4,
                is_clutter=True,
            )
        )
    return dets


class _EkfTrackState:
    def __init__(self, track_id: str, x: float, y: float, pos_std: float, t_s: float) -> None:
        self.track_id = track_id
        self.x = np.asarray([x, y, 0.0, 0.0], dtype=np.float64)
        self.P = np.diag([pos_std ** 2, pos_std ** 2, 1.0, 1.0]).astype(np.float64)
        self.last_timestamp_s = t_s
        self.hits = 1
        self.missed = 0
        self.age = 1
        self.state = "TENTATIVE"

    def predict(self, dt_s: float, process_accel_std: float = 0.9) -> None:
        F = np.array(
            [
                [1.0, 0.0, dt_s, 0.0],
                [0.0, 1.0, 0.0, dt_s],
                [0.0, 0.0, 1.0, 0.0],
                [0.0, 0.0, 0.0, 1.0],
            ],
            dtype=np.float64,
        )
        q = process_accel_std ** 2
        dt2, dt3, dt4 = dt_s ** 2, dt_s ** 3, dt_s ** 4
        Q = q * np.array(
            [
                [dt4 / 4.0, 0.0, dt3 / 2.0, 0.0],
                [0.0, dt4 / 4.0, 0.0, dt3 / 2.0],
                [dt3 / 2.0, 0.0, dt2, 0.0],
                [0.0, dt3 / 2.0, 0.0, dt2],
            ],
            dtype=np.float64,
        )
        self.x = F @ self.x
        self.P = F @ self.P @ F.T + Q
        self.age += 1

    def update(self, meas_xy: Tuple[float, float], meas_std: float) -> None:
        H = np.array([[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]], dtype=np.float64)
        R = np.diag([meas_std ** 2, meas_std ** 2]).astype(np.float64)
        z = np.asarray(meas_xy, dtype=np.float64)
        y = z - H @ self.x
        S = H @ self.P @ H.T + R
        K = self.P @ H.T @ np.linalg.inv(S)
        self.x = self.x + K @ y
        I = np.eye(4, dtype=np.float64)
        self.P = (I - K @ H) @ self.P
        self.hits += 1
        self.missed = 0
        if self.hits >= 2:
            self.state = "CONFIRMED"

    def mahalanobis_dist(self, meas_xy: Tuple[float, float], meas_std: float) -> float:
        H = np.array([[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]], dtype=np.float64)
        R = np.diag([meas_std ** 2, meas_std ** 2]).astype(np.float64)
        z = np.asarray(meas_xy, dtype=np.float64)
        y = z - H @ self.x
        S = H @ self.P @ H.T + R
        return float(math.sqrt(max(0.0, float(y.T @ np.linalg.inv(S) @ y))))


class MultiObjectEkfTracker:
    """Constant-velocity 2D multi-object EKF tracker with Mahalanobis gating & coasting."""

    def __init__(
        self,
        gate_threshold: float = 3.8,
        max_missed_steps: int = 4,
        process_accel_std: float = 0.9,
    ) -> None:
        self.gate_threshold = float(gate_threshold)
        self.max_missed_steps = int(max_missed_steps)
        self.process_accel_std = float(process_accel_std)
        self._tracks: List[_EkfTrackState] = []
        self._next_id: int = 1
        self._last_time_s: Optional[float] = None

    def reset(self) -> None:
        self._tracks.clear()
        self._next_id = 1
        self._last_time_s = None

    def step(
        self,
        timestamp_s: float,
        detections: Sequence[SensorDetection],
    ) -> List[IndoorTrack]:
        """Advance EKF tracks by one timestamp using strictly current/past detections."""
        dt_s = 0.25 if self._last_time_s is None else max(0.01, timestamp_s - self._last_time_s)
        self._last_time_s = timestamp_s

        for tr in self._tracks:
            tr.predict(dt_s, self.process_accel_std)

        matched_tracks: set[int] = set()
        matched_dets: set[int] = set()

        pairs: List[Tuple[float, int, int]] = []
        for ti, tr in enumerate(self._tracks):
            for di, det in enumerate(detections):
                d_m = tr.mahalanobis_dist(det.position_m, det.std_m)
                if d_m <= self.gate_threshold:
                    pairs.append((d_m, ti, di))
        pairs.sort(key=lambda item: item[0])

        for _, ti, di in pairs:
            if ti in matched_tracks or di in matched_dets:
                continue
            self._tracks[ti].update(detections[di].position_m, detections[di].std_m)
            self._tracks[ti].last_timestamp_s = timestamp_s
            matched_tracks.add(ti)
            matched_dets.add(di)

        alive: List[_EkfTrackState] = []
        for ti, tr in enumerate(self._tracks):
            if ti not in matched_tracks:
                tr.missed += 1
                tr.state = "COASTING" if tr.hits >= 2 else "TENTATIVE"
            if tr.missed <= self.max_missed_steps:
                alive.append(tr)
        self._tracks = alive

        for di, det in enumerate(detections):
            if di not in matched_dets:
                tid = f"ITRK_{self._next_id:03d}"
                self._next_id += 1
                self._tracks.append(
                    _EkfTrackState(tid, det.position_m[0], det.position_m[1], det.std_m, timestamp_s)
                )

        return [
            IndoorTrack(
                track_id=tr.track_id,
                timestamp_s=timestamp_s,
                position_m=(float(tr.x[0]), float(tr.x[1])),
                velocity_mps=(float(tr.x[2]), float(tr.x[3])),
                position_std_m=float(math.sqrt(max(tr.P[0, 0] + tr.P[1, 1], 1e-6))),
                lifecycle_state=tr.state,
                missed_updates=tr.missed,
                age_steps=tr.age,
            )
            for tr in self._tracks
        ]


def evaluate_tracking_against_truth(
    tracked_seq: Sequence[Sequence[IndoorTrack]],
    truth_seq: Sequence[Sequence[HumanActor]],
    match_radius_m: float = 2.0,
) -> Dict[str, float]:
    """Offline evaluation of EKF tracks vs. isolated ground-truth actors."""
    errors: List[float] = []
    matched = 0
    total_truth = 0
    false_tracks = 0

    for tracks, actors in zip(tracked_seq, truth_seq):
        confirmed = [t for t in tracks if t.lifecycle_state in ("CONFIRMED", "COASTING")]
        used_t: set[int] = set()
        total_truth += len(actors)

        for actor in actors:
            best_d = 1e9
            best_i = -1
            for i, tr in enumerate(confirmed):
                if i in used_t:
                    continue
                d = math.hypot(tr.position_m[0] - actor.position_m[0], tr.position_m[1] - actor.position_m[1])
                if d < best_d:
                    best_d = d
                    best_i = i
            if best_i >= 0 and best_d <= match_radius_m:
                used_t.add(best_i)
                errors.append(best_d)
                matched += 1
        false_tracks += max(0, len(confirmed) - len(used_t))

    rmse = float(math.sqrt(np.mean(np.square(errors)))) if errors else float("nan")
    mae = float(np.mean(errors)) if errors else float("nan")
    recall = float(matched / total_truth) if total_truth > 0 else 1.0
    return {
        "position_rmse_m": round(rmse, 4) if math.isfinite(rmse) else 0.0,
        "position_mae_m": round(mae, 4) if math.isfinite(mae) else 0.0,
        "match_recall": round(recall, 4),
        "false_confirmed_tracks": float(false_tracks),
        "matched_samples": float(matched),
        "total_truth_samples": float(total_truth),
    }
