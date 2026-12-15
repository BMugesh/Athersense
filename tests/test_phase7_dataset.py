"""Phase 7 expanded dataset integrity, trajectory separation, and validation tests."""

from __future__ import annotations

from pathlib import Path
import json
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent.parent


def test_phase7_expanded_dataset_exists_and_valid():
    csv_p = ROOT / "datasets" / "phase7" / "expanded_dynamic_dataset.csv"
    npz_p = ROOT / "datasets" / "phase7" / "expanded_dynamic_dataset.npz"
    rep_p = ROOT / "datasets" / "phase7" / "expanded_dataset_quality_report.json"
    assert csv_p.exists() and npz_p.exists() and rep_p.exists()

    df = pd.read_csv(csv_p)
    npz = np.load(npz_p, allow_pickle=False)
    rep = json.loads(rep_p.read_text(encoding="utf-8"))

    assert rep["validation_passed"] is True
    assert rep["duplicate_timestamps"] == 0
    assert rep["ordering_errors"] == 0
    assert rep["invalid_coordinates"] == 0
    assert rep["infinite_numeric_values"] == 0
    assert rep["label_inconsistencies"] == 0
    assert len(df) == len(npz["beam_snrs_db"]) == 616
    assert df["trajectory_id"].nunique() == 16
    assert df["scenario_id"].nunique() == 8


def test_phase7_train_val_test_trajectory_disjointness():
    df = pd.read_csv(ROOT / "datasets" / "phase7" / "expanded_dynamic_dataset.csv")
    tr = set(df[df["split"] == "train"]["trajectory_id"])
    va = set(df[df["split"] == "val"]["trajectory_id"])
    te = set(df[df["split"] == "test"]["trajectory_id"])
    assert tr.isdisjoint(va) and tr.isdisjoint(te) and va.isdisjoint(te)
