"""Unit tests for Phase 4 causal feature engineering (anti-leakage) and model artifacts."""

from __future__ import annotations

import json
import numpy as np
import pandas as pd

from models.degradation_predictor import predict_with_candidate
from models.feature_engineering import CausalPreprocessor, build_causal_dataset
from models.model_registry import SAVED_DIR, load_saved_predictor
from simulation.simulation_config import PROJECT_ROOT


def test_strict_causal_feature_engineering_no_temporal_leakage() -> None:
    csv_path = PROJECT_ROOT / "datasets" / "dynamic_drone_channel_dataset.csv"
    df = pd.read_csv(csv_path)
    tid = str(df["trajectory_id"].iloc[0])
    sub = df[df["trajectory_id"] == tid].sort_values("sample_id").reset_index(drop=True)

    b_orig = build_causal_dataset(sub, history_steps=4, horizon_steps=1)

    # Corrupt ALL rows after sample index t0 = 6
    cutoff_sample_id = int(b_orig.meta_df.loc[2, "sample_id"])
    sub_mut = sub.copy()
    mask_future = sub_mut["sample_id"] > cutoff_sample_id
    sub_mut.loc[mask_future, "snr_proxy_db"] = -99.0
    sub_mut.loc[mask_future, "path_count"] = 999
    sub_mut.loc[mask_future, "los_available"] = False
    sub_mut.loc[mask_future, "rms_delay_spread_ns"] = 9999.0

    b_mut = build_causal_dataset(sub_mut, history_steps=4, horizon_steps=1)

    # Features for sample index <= cutoff_sample_id MUST be bit-for-bit identical
    np.testing.assert_allclose(b_orig.X_tabular[:3], b_mut.X_tabular[:3], equal_nan=True)
    np.testing.assert_allclose(b_orig.X_seq[:3], b_mut.X_seq[:3], equal_nan=True)


def test_trajectory_grouped_splits_and_saved_models() -> None:
    meta_path = SAVED_DIR / "model_metadata.json"
    eval_path = SAVED_DIR / "evaluation_report.json"
    assert meta_path.exists() and eval_path.exists()

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    splits = meta["splits"]
    tr = set(splits["train_trajectories"])
    va = set(splits["val_trajectories"])
    te = set(splits["test_trajectories"])
    assert tr.isdisjoint(te)
    assert tr.isdisjoint(va)

    df = pd.read_csv(PROJECT_ROOT / "datasets" / "dynamic_drone_channel_dataset.csv")
    test_df = df[df["split"] == "test"].copy()
    bundle = build_causal_dataset(test_df, history_steps=meta["history_steps"], horizon_steps=1)

    cand, prep, _ = load_saved_predictor("degradation")
    X_tab = prep.transform_tabular(bundle.X_tabular)
    X_seq = prep.transform_sequence(bundle.X_seq)
    preds, probs, lat_ms = predict_with_candidate(cand, bundle.X_tabular, X_tab, X_seq)
    assert len(preds) == len(bundle.X_tabular)
    assert probs is not None
    assert np.all((probs >= 0.0) & (probs <= 1.0))
    assert lat_ms >= 0.0
