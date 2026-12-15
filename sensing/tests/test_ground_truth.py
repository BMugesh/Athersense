"""Unit tests for Phase 8.1 independent ground-truth coordinates, kinematics, and config."""

from __future__ import annotations

import numpy as np

from sensing.config import C_LIGHT, load_sensing_config
from sensing.ground_truth.trajectory_generator import MotionSegment, TargetMotionSpec, sample_target_motion
from sensing.utils.coordinate_utils import cartesian_to_spherical, compute_radial_velocity_and_doppler, spherical_to_cartesian


def test_waveform_ambiguity_math():
    cfg = load_sensing_config()
    wf = cfg.waveform
    assert np.isclose(wf.range_resolution_m, C_LIGHT / (2.0 * 100e6))
    assert np.isclose(wf.unambiguous_range_m, C_LIGHT / (2.0 * 240e3))
    assert wf.unambiguous_range_m > 500.0
    assert wf.unambiguous_velocity_mps > 40.0


def test_coordinate_and_radial_velocity_sign_conventions():
    sensor = [0.0, 0.0, 0.0]
    target = [30.0, 40.0, 0.0]  # range = 50 m, theta = 90 deg, phi = atan2(40,30)
    rng, th, ph = cartesian_to_spherical(sensor, target)
    assert np.isclose(rng, 50.0)
    assert np.isclose(th, 90.0)
    assert np.isclose(ph, np.rad2deg(np.arctan2(40.0, 30.0)))
    reconstructed = spherical_to_cartesian(sensor, rng, th, ph)
    assert np.allclose(reconstructed, target, atol=1e-6)

    # Approaching target: negative radial velocity, positive Doppler
    vr_app, fd_app = compute_radial_velocity_and_doppler(sensor, target, [-6.0, -8.0, 0.0], carrier_hz=28e9)
    assert np.isclose(vr_app, -10.0)
    assert fd_app > 0.0

    # Receding target: positive radial velocity, negative Doppler
    vr_rec, fd_rec = compute_radial_velocity_and_doppler(sensor, target, [6.0, 8.0, 0.0], carrier_hz=28e9)
    assert np.isclose(vr_rec, 10.0)
    assert fd_rec < 0.0


def test_ground_truth_motion_sampling_and_timestamps():
    motion = TargetMotionSpec(
        target_spec=__import__("sensing.config", fromlist=["SensingTargetSpec"]).SensingTargetSpec("uav_t", "uav-small-size"),
        start_pos=[40.0, 60.0, 10.0],
        segments=[
            MotionSegment([40.0, 60.0, 10.0], duration_s=1.0, mode="hover", label="hover"),
            MotionSegment([20.0, 60.0, 10.0], duration_s=2.0, mode="linear", label="approach"),
        ],
        trajectory_type="hovering_drone",
    )
    df = sample_target_motion(motion, dt_s=0.25, sensor_pos=[0.0, 60.0, 10.0])
    ts = df["timestamp_s"].to_numpy()
    assert len(ts) == len(np.unique(ts))
    assert np.all(np.diff(ts) > 0)
    # During hover (t <= 1.0), speed == 0
    assert np.allclose(df.loc[df["timestamp_s"] <= 1.0, "speed_mps"], 0.0)
    # During approach along -X toward sensor at x=0, speed == 10 m/s, radial_vel == -10 m/s
    assert np.allclose(df.loc[df["timestamp_s"] > 1.0, "speed_mps"], 10.0)
    assert np.allclose(df.loc[df["timestamp_s"] > 1.0, "gt_radial_vel_mps"], -10.0)


def test_phase8_1_dataset_artifacts_and_schema():
    import json
    from pathlib import Path
    import pandas as pd

    root = Path(__file__).resolve().parent.parent.parent / "datasets" / "phase8"
    gt_csv = root / "ground_truth" / "phase8_1_ground_truth.csv"
    obs_csv = root / "observations" / "phase8_1_observations_summary.csv"
    rep_json = root / "reports" / "phase8_1_quality_report.json"
    assert gt_csv.exists() and obs_csv.exists() and rep_json.exists()

    gt_df = pd.read_csv(gt_csv)
    rep = json.loads(rep_json.read_text(encoding="utf-8"))
    assert rep["ground_truth_validation"]["validation_passed"] is True
    assert rep["scene_loads_count"] == 1
    assert len(gt_df) == 149
    # Verify train/val/test trajectories are strictly disjoint
    tr = set(gt_df[gt_df["split"] == "train"]["trajectory_id"])
    va = set(gt_df[gt_df["split"] == "val"]["trajectory_id"])
    te = set(gt_df[gt_df["split"] == "test"]["trajectory_id"])
    assert tr.isdisjoint(va) and tr.isdisjoint(te) and va.isdisjoint(te)
