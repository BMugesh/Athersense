"""Phase 8.3 automated tests: causal trajectory prediction, blockage advisory, comm integration & API."""

from __future__ import annotations

from typing import List

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from backend.main import app
from controller.predictive_controller import PredictiveController
from sensing.advisory.blockage_advisory import BlockageAdvisoryGenerator
from sensing.advisory.comm_integration import step_controller_with_sensing_advisory
from sensing.fusion.track_fusion import FusedTrackSnapshot
from sensing.prediction.trajectory_predictor import (
    ConstantAccelerationPredictor,
    ConstantVelocityPredictor,
    GruTrajectoryPredictor,
    KalmanRolloutPredictor,
    build_track_prediction_windows,
)
from simulation.simulation_config import load_config


class _StubVisibilityChecker:
    """Deterministic stub avoiding Sionna scene reload in lightweight unit tests."""

    def __init__(self, primary_visible: bool = True, backup_visible: bool = True) -> None:
        self.primary_visible = primary_visible
        self.backup_visible = backup_visible

    def check_visibility_batch(self, sensor_pos, points: np.ndarray):
        is_prim = float(sensor_pos[0]) > 0.0
        vis = self.primary_visible if is_prim else self.backup_visible
        return [{"gt_los_visible": vis} for _ in range(len(points))]


def _make_synthetic_track_df(n_steps: int = 20, dt: float = 0.25) -> pd.DataFrame:
    rows = []
    for tid_idx, vel in enumerate(([3.0, -1.5, 0.2], [-2.5, 2.0, -0.1])):
        vx, vy, vz = vel
        for k in range(n_steps):
            ts = k * dt
            rows.append(
                {
                    "track_id": f"TRK-{tid_idx+1:03d}",
                    "frame_id": k,
                    "timestamp_s": ts,
                    "est_x_m": 10.0 + vx * ts,
                    "est_y_m": 70.0 + vy * ts,
                    "est_z_m": 10.0 + vz * ts,
                    "est_vx_mps": vx,
                    "est_vy_mps": vy,
                    "est_vz_mps": vz,
                }
            )
    return pd.DataFrame(rows)


def test_causal_windows_and_trajectory_predictors() -> None:
    df = _make_synthetic_track_df(n_steps=20, dt=0.25)
    seq, cur, y_fut, metas = build_track_prediction_windows(df, history_steps=4, horizon_steps=2, dt_s=0.25)
    assert seq.shape[1:] == (4, 6)
    assert len(seq) == len(y_fut) == len(metas)
    # Causal invariant: target_frame_id strictly > current frame_id
    for m in metas:
        assert m["target_frame_id"] == m["frame_id"] + 2

    # CV & CA exact recovery on constant velocity linear tracks
    pred_cv = ConstantVelocityPredictor.predict(seq, cur, horizon_s=0.5)
    pred_ca = ConstantAccelerationPredictor.predict(seq, cur, horizon_s=0.5, dt_s=0.25)
    assert float(np.sqrt(np.mean(np.sum((pred_cv - y_fut) ** 2, axis=1)))) < 1e-6
    assert float(np.sqrt(np.mean(np.sum((pred_ca - y_fut) ** 2, axis=1)))) < 1e-6

    # Kalman rollout uncertainty grows with horizon
    kf = KalmanRolloutPredictor(process_accel_std=2.5)
    P0 = np.diag([1.0, 1.0, 1.0, 0.5, 0.5, 0.5])
    _, _, unc_short = kf.predict_with_uncertainty(cur[0], P0, horizon_s=0.25)
    _, _, unc_long = kf.predict_with_uncertainty(cur[0], P0, horizon_s=1.0)
    assert unc_long > unc_short

    # PyTorch GRU causal training and inference
    gru = GruTrajectoryPredictor(seed=42, epochs=60, lr=5e-3)
    gru.fit(seq, cur, y_fut)
    pred_gru = gru.predict(seq, cur)
    rmse_gru = float(np.sqrt(np.mean(np.sum((pred_gru - y_fut) ** 2, axis=1))))
    assert rmse_gru < 0.75


def test_uncertainty_gated_blockage_advisory_and_comm_integration() -> None:
    stub_vis = _StubVisibilityChecker(primary_visible=False, backup_visible=True)
    gen = BlockageAdvisoryGenerator(
        primary_gnb_pos=[8.5, 21.0, 27.0],
        backup_gnb_pos=[-45.0, 105.0, 28.0],
        visibility_checker=stub_vis,
        horizon_s=0.5,
        min_confidence_gate=0.55,
        max_uncertainty_m=12.0,
    )

    # High-confidence confirmed track approaching obstruction -> emits caution
    trk_good = FusedTrackSnapshot(
        frame_id=5, timestamp_s=1.25, track_id="TRK-001", status="CONFIRMED",
        est_x_m=0.0, est_y_m=66.0, est_z_m=8.0,
        est_vx_mps=-5.0, est_vy_mps=-1.0, est_vz_mps=0.0,
        est_speed_mps=5.1, est_heading_rad=3.0, pos_std_m=1.2, cov_trace=2.5,
        confidence=0.92, sensor_contribution="BOTH", age_frames=6, hits=6, missed_streak=0,
    )
    adv_good = gen.evaluate_track(trk_good)
    assert adv_good.potential_blockage_prob == 1.0
    assert adv_good.recommended_caution is True

    # Tentative / high-uncertainty track -> uncertainty gate MUST suppress caution
    trk_uncertain = FusedTrackSnapshot(
        frame_id=1, timestamp_s=0.25, track_id="TRK-002", status="TENTATIVE",
        est_x_m=0.0, est_y_m=66.0, est_z_m=8.0,
        est_vx_mps=-5.0, est_vy_mps=-1.0, est_vz_mps=0.0,
        est_speed_mps=5.1, est_heading_rad=3.0, pos_std_m=15.0, cov_trace=250.0,
        confidence=0.35, sensor_contribution="PRIMARY_ONLY", age_frames=1, hits=1, missed_streak=0,
    )
    adv_unc = gen.evaluate_track(trk_uncertain)
    assert adv_unc.recommended_caution is False

    # Comm controller wrapper remains safe and preserves existing baseline behavior
    cfg = load_config()
    ctrl_base = PredictiveController(["gNB_primary", "gNB_backup"], cfg.controller)
    ctrl_adv = PredictiveController(["gNB_primary", "gNB_backup"], cfg.controller)
    st_base = ctrl_base.link_manager.init_state(0, 0)
    st_adv = ctrl_adv.link_manager.init_state(0, 0)

    beam_snrs = np.full((2, 16), 8.0, dtype=np.float64)
    beam_snrs[1, :] = 16.0  # backup clearly stronger

    d_base = step_controller_with_sensing_advisory(
        ctrl_base, st_base, 10, 2.5, beam_snrs, None,
        pred_degradation_prob=0.1, pred_outage_prob=0.05, pred_link_quality=0.8,
        pred_los_to_nlos_prob=0.1, sensing_advisory=adv_unc,
    )
    d_adv = step_controller_with_sensing_advisory(
        ctrl_adv, st_adv, 10, 2.5, beam_snrs, None,
        pred_degradation_prob=0.1, pred_outage_prob=0.05, pred_link_quality=0.8,
        pred_los_to_nlos_prob=0.1, sensing_advisory=adv_good,
    )
    # Suppressed advisory yields identical action to baseline
    d_none = step_controller_with_sensing_advisory(
        PredictiveController(["gNB_primary", "gNB_backup"], cfg.controller),
        ctrl_base.link_manager.init_state(0, 0),
        10, 2.5, beam_snrs, None,
        pred_degradation_prob=0.1, pred_outage_prob=0.05, pred_link_quality=0.8,
        pred_los_to_nlos_prob=0.1, sensing_advisory=None,
    )
    assert d_base.action == d_none.action
    assert d_adv.action in ("HOLD", "CHANGE_BEAM", "SWITCH_LINK", "RECOVERY_MODE")


def test_backend_sensing_endpoints() -> None:
    with TestClient(app) as client:
        r = client.get("/api/sensing/status")
        assert r.status_code == 200
        body = r.json()
        assert "available" in body
        assert "tx_gnb" in body and "backup_gnb" in body
        assert "fused_tracks" in body

        snap = client.get("/api/snapshot")
        assert snap.status_code == 200
        assert "sensing" in snap.json()
