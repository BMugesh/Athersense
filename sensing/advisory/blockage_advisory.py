"""Uncertainty-aware geometric blockage advisory from fused sensing tracks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import numpy as np

from sensing.fusion.track_fusion import FusedTrackSnapshot
from sensing.ground_truth.visibility_checker import VisibilityChecker
from sensing.prediction.trajectory_predictor import KalmanRolloutPredictor


@dataclass
class SensingAdvisory:
    """Advisory passed from sensing intelligence to network control & supervisory agents."""

    timestamp_s: float
    track_id: str
    predicted_pos_m: List[float]
    horizon_s: float
    position_uncertainty_m: float
    potential_blockage_prob: float
    backup_los_prob: float
    confidence: float
    source_sensor_info: str
    recommended_caution: bool
    reason: str


class BlockageAdvisoryGenerator:
    """Projects fused EKF tracks forward and evaluates Munich building ray occlusion."""

    def __init__(
        self,
        primary_gnb_pos: Sequence[float],
        backup_gnb_pos: Sequence[float],
        visibility_checker: Optional[VisibilityChecker] = None,
        horizon_s: float = 0.5,
        min_confidence_gate: float = 0.55,
        max_uncertainty_m: float = 12.0,
    ) -> None:
        self.primary_pos = np.asarray(primary_gnb_pos, dtype=np.float64)
        self.backup_pos = np.asarray(backup_gnb_pos, dtype=np.float64)
        self.vis = visibility_checker or VisibilityChecker()
        self.rollout = KalmanRolloutPredictor(process_accel_std=2.5)
        self.horizon_s = float(horizon_s)
        self.min_confidence_gate = float(min_confidence_gate)
        self.max_uncertainty_m = float(max_uncertainty_m)

    def evaluate_track(
        self,
        track: FusedTrackSnapshot,
        state_cov: Optional[np.ndarray] = None,
    ) -> SensingAdvisory:
        """Compute predicted position, uncertainty, and sigma-point building blockage probability."""
        x_cur = np.array(
            [
                track.est_x_m, track.est_y_m, track.est_z_m,
                track.est_vx_mps, track.est_vy_mps, track.est_vz_mps,
            ],
            dtype=np.float64,
        )
        if state_cov is not None:
            P_cur = np.asarray(state_cov, dtype=np.float64)
        else:
            s_p = max(track.pos_std_m / np.sqrt(3.0), 1.0)
            P_cur = np.diag([s_p ** 2, s_p ** 2, s_p ** 2, 4.0, 4.0, 2.0])

        pred_pos, _, pos_unc = self.rollout.predict_with_uncertainty(x_cur, P_cur, self.horizon_s)
        # Keep altitude physically plausible (>= 0.5 m) when ray-casting
        pred_pos_safe = pred_pos.copy()
        pred_pos_safe[2] = max(pred_pos_safe[2], 0.5)

        # Generate 7-point sigma cloud around pred_pos for uncertainty-aware ray-cast
        sig_axis = min(pos_unc / np.sqrt(3.0), 8.0)
        offsets = np.array(
            [
                [0.0, 0.0, 0.0],
                [sig_axis, 0.0, 0.0], [-sig_axis, 0.0, 0.0],
                [0.0, sig_axis, 0.0], [0.0, -sig_axis, 0.0],
                [0.0, 0.0, 0.5 * sig_axis], [0.0, 0.0, -0.5 * sig_axis],
            ],
            dtype=np.float64,
        )
        pts = pred_pos_safe[None, :] + offsets
        pts[:, 2] = np.maximum(pts[:, 2], 0.5)

        p_vis = self.vis.check_visibility_batch(self.primary_pos, pts)
        b_vis = self.vis.check_visibility_batch(self.backup_pos, pts)

        block_prob = float(np.mean([0.0 if v["gt_los_visible"] else 1.0 for v in p_vis]))
        backup_los_prob = float(np.mean([1.0 if v["gt_los_visible"] else 0.0 for v in b_vis]))

        # Uncertainty-aware gating: never recommend action if track uncertainty is high or confidence is low
        trustworthy = (
            track.status == "CONFIRMED"
            and track.confidence >= self.min_confidence_gate
            and pos_unc <= self.max_uncertainty_m
        )
        caution = bool(trustworthy and block_prob >= 0.5)

        if not trustworthy:
            reason = (
                f"Track {track.track_id} uncertainty too high (unc={pos_unc:.1f}m, conf={track.confidence:.2f}); "
                "advisory suppressed to prevent false handover."
            )
        elif caution:
            reason = (
                f"Predicted +{self.horizon_s:.2f}s geometric blockage risk={block_prob:.2f} for {track.track_id} "
                f"(backup LoS={backup_los_prob:.2f}, sensor={track.sensor_contribution})."
            )
        else:
            reason = f"Predicted +{self.horizon_s:.2f}s path clear for {track.track_id} (block_prob={block_prob:.2f})."

        return SensingAdvisory(
            timestamp_s=track.timestamp_s,
            track_id=track.track_id,
            predicted_pos_m=[round(float(v), 3) for v in pred_pos],
            horizon_s=self.horizon_s,
            position_uncertainty_m=round(pos_unc, 3),
            potential_blockage_prob=round(block_prob, 3),
            backup_los_prob=round(backup_los_prob, 3),
            confidence=round(track.confidence, 3),
            source_sensor_info=track.sensor_contribution,
            recommended_caution=caution,
            reason=reason,
        )
