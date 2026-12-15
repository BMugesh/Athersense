"""Unit tests for Phase 8.2 AoA estimation, 3D localization, EKF, and multi-target tracking."""

from __future__ import annotations

import numpy as np

from sensing.config import load_sensing_config
from sensing.detection.detection_models import DetectionRecord
from sensing.localization.aoa_estimator import (
    ArrayAoaEstimator,
    build_sionna_4x4_world_positions_wavelengths,
)
from sensing.tracking.ekf_tracker import RadarEkf6State, wrap_angle_rad
from sensing.tracking.track_manager import MultiTargetTracker
from sensing.utils.coordinate_utils import cartesian_to_spherical, spherical_to_cartesian


def test_bartlett_and_music_on_known_rotated_array_directions():
    cfg = load_sensing_config()
    pos_lam = build_sionna_4x4_world_positions_wavelengths(cfg.sensing_gnb.position, cfg.sensing_gnb.look_at)
    aoa = ArrayAoaEstimator(pos_lam)

    for th_true, ph_true in ((104.0, 74.0), (96.0, 48.0)):
        th_r, ph_r = np.deg2rad(th_true), np.deg2rad(ph_true)
        u = np.array([np.sin(th_r) * np.cos(ph_r), np.sin(th_r) * np.sin(ph_r), np.cos(th_r)])
        snap = np.exp(1j * 2.0 * np.pi * (pos_lam @ u))
        est_b = aoa.estimate_bartlett(snap)
        est_m = aoa.estimate_music_2d(snap)
        assert abs(est_b.theta_deg - th_true) <= 2.5
        assert abs(est_b.phi_deg - ph_true) <= 2.5
        assert abs(est_m.theta_deg - th_true) <= 2.5
        assert abs(est_m.phi_deg - ph_true) <= 2.5


def test_ekf_6state_angle_wrapping_and_track_lifecycle():
    sensor = [0.0, 0.0, 0.0]
    ekf = RadarEkf6State(sensor_pos=sensor)
    assert np.isclose(wrap_angle_rad(np.deg2rad(179.0) - np.deg2rad(-179.0)), np.deg2rad(-2.0))

    tracker = MultiTargetTracker(sensor_pos=sensor, ekf=ekf, confirm_m=3, confirm_n=4, max_missed_confirmed=2)

    # Simulate 6 frames of a linear target moving across [-X, +Y]
    snaps_all = []
    for fid in range(6):
        ts = fid * 0.25
        pos = [40.0 - 2.0 * fid, 50.0 + 1.5 * fid, 10.0]
        rng, th, ph = cartesian_to_spherical(sensor, pos)
        det = DetectionRecord(
            detection_id=f"d_{fid}", frame_id=fid, timestamp_s=ts,
            est_range_m=rng, est_doppler_hz=0.0, est_radial_velocity_mps=0.0,
            est_zenith_theta_deg=th, est_azimuth_phi_deg=ph, est_elevation_deg=90.0 - th,
            est_x_m=pos[0], est_y_m=pos[1], est_z_m=pos[2],
            snr_db=15.0, confidence=0.8, aoa_method="bartlett",
        )
        # Ensure DetectionRecord never carries ground-truth target_id
        assert not hasattr(det, "target_id")
        snaps = tracker.step(fid, ts, [det])
        snaps_all.extend(snaps)

    confirmed_ids = {s.track_id for s in snaps_all}
    assert len(confirmed_ids) == 1

    # Verify coasting (LOST) and deletion after max_missed_confirmed=2 misses
    s_miss1 = tracker.step(6, 1.50, [])
    assert s_miss1[0].status == "LOST"
    tracker.step(7, 1.75, [])
    s_del = tracker.step(8, 2.00, [])
    assert len(s_del) == 0
    assert len(tracker.deleted_tracks) == 1


def test_phase8_2_evaluation_artifacts_and_gate7_metrics():
    import json
    from pathlib import Path
    import pandas as pd

    out_dir = Path(__file__).resolve().parent.parent.parent / "simulation" / "outputs" / "phase8_2"
    rep_p = out_dir / "phase8_2_evaluation_report.json"
    csv_p = out_dir / "phase8_2_scenario_metrics.csv"
    assert rep_p.exists() and csv_p.exists()

    rep = json.loads(rep_p.read_text(encoding="utf-8"))
    df = pd.read_csv(csv_p)
    assert len(df) == 6
    assert rep["controlled_experiments"]["empirical_pfa_target_1e4"]["empirical_pfa"] < 5e-4
    # Multi-target crossing test (p8_traj_06) identity preservation
    t6 = rep["per_episode_baseline"]["p8_traj_06_multi_drone_crossing"]["tracking"]
    assert t6["id_switches"] == 0
    assert t6["idf1"] >= 0.85
    assert t6["mota"] >= 0.80
