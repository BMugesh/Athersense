"""Unit tests for Phase 2 discrepancy audit, Phase 3 trajectories, and dataset validation."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from simulation.channel_feature_extractor import channel_gain_to_snr
from simulation.dataset_generator import validate_dynamic_dataset
from simulation.simulation_config import LinkBudgetConfig, PROJECT_ROOT
from simulation.trajectory_generator import build_default_trajectory_suite, sample_trajectory


def test_trajectory_generator_modes() -> None:
    specs = build_default_trajectory_suite()
    assert len(specs) >= 6
    splits = {s.split for s in specs}
    assert {"train", "val", "test"}.issubset(splits)

    for spec in specs:
        df = sample_trajectory(spec, dt_s=0.25)
        assert not df.empty
        assert np.all(np.diff(df["timestamp_s"].to_numpy()) > 0)
        assert np.all(np.isfinite(df[["drone_x", "drone_y", "drone_z", "speed_mps"]].to_numpy()))
        assert (df["speed_mps"] >= 0).all()
        assert (df["speed_mps"] < 40.0).all()


def test_link_budget_missing_and_valid() -> None:
    lb = LinkBudgetConfig()
    rx_p, snr, lq = channel_gain_to_snr(0.0, lb)
    assert np.isnan(rx_p)
    assert np.isnan(snr)
    assert lq == 0.0

    rx_p2, snr2, lq2 = channel_gain_to_snr(1e-10, lb)
    assert np.isfinite(rx_p2) and np.isfinite(snr2)
    assert 0.0 <= lq2 <= 1.0


def test_historical_datasets_preserved() -> None:
    expected = [
        "static_channel_baseline.csv",
        "multiposition_channel_dataset.csv",
        "multiposition_channel_dataset_diffraction.csv",
        "final_nlos_interaction_power_analysis.csv",
        "final_nlos_receiver_comparison.csv",
    ]
    for name in expected:
        assert (PROJECT_ROOT / "datasets" / name).exists(), f"Missing historical dataset {name}"


def test_phase2_audit_exists() -> None:
    audit_path = PROJECT_ROOT / "simulation" / "outputs" / "phase2_discrepancy_audit.json"
    assert audit_path.exists()
    data = json.loads(audit_path.read_text(encoding="utf-8"))
    assert data["target"] == "UE_0032"
    assert data["sionna_direct_los_detected"] is False
    assert data["mitsuba_ray_obstructed"] is True
    assert data["interaction_enum_verified"]["DIFFRACTION"] == 8


def test_dynamic_dataset_passes_validation() -> None:
    csv_path = PROJECT_ROOT / "datasets" / "dynamic_drone_channel_dataset.csv"
    npz_path = PROJECT_ROOT / "datasets" / "dynamic_drone_channel_dataset.npz"
    assert csv_path.exists() and npz_path.exists()
    df = pd.read_csv(csv_path)
    rep = validate_dynamic_dataset(df)
    assert rep["validation_passed"] is True, f"Validation issues: {rep['issues']}"
    assert rep["duplicate_timestamps"] == 0
    assert rep["ordering_errors"] == 0
    assert rep["infinite_numeric_values"] == 0
