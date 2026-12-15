"""Interpretable persistence & ML baseline predictors (offline evaluation only; non-control)."""

from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from network_intelligence.phase8_5.propagation.propagation_dataset import (
    DEFAULT_PROP_OUT_DIR,
    build_propagation_dataset,
)
from network_intelligence.phase8_5.propagation.propagation_evaluation import (
    evaluate_binary_predictor,
    evaluate_continuous_predictor,
)

GEOM_FEATURE_COLS = [
    "altitude_m",
    "speed_mps",
    "accel_mps2",
    "distance_to_gnb_m",
    "elevation_angle_deg",
    "radial_vel_mps",
    "tangential_vel_mps",
    "nearest_building_dist_m",
    "nearest_facade_dist_m",
    "geom_los",
    "visibility_transition_rate_hz",
    "reflection_candidate_count",
]


def train_and_evaluate_baselines(
    df: Optional[pd.DataFrame] = None,
    out_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Train interpretable models on `train` split and evaluate on unseen `val` + `heldout_test`."""
    target_dir = Path(out_dir) if out_dir else DEFAULT_PROP_OUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    if df is None:
        df, manifest = build_propagation_dataset(target_dir)
    else:
        manifest = {"total_rows": int(len(df))}

    # Task 1: Geometric blockage in next 1s (target_geom_nlos_next_1s)
    train_df = df[df["split"] == "train"].copy()
    eval_df = df[df["split"].isin(["val", "heldout_test", "dyn_test"])].copy()
    held_df = df[df["split"] == "heldout_test"].copy()

    X_train = train_df[GEOM_FEATURE_COLS].astype(float)
    y_train = train_df["target_geom_nlos_next_1s"].astype(int).to_numpy()
    X_eval = eval_df[GEOM_FEATURE_COLS].astype(float)
    y_eval = eval_df["target_geom_nlos_next_1s"].astype(int).to_numpy()

    # Baseline 1: Persistence (current NLoS predicts next-1s NLoS)
    persist_probs_eval = (1.0 - eval_df["geom_los"].astype(float)).to_numpy()
    res_persist = evaluate_binary_predictor("Persistence (1 - current_geom_los)", y_eval, persist_probs_eval)

    def _mean_lead_time_s(df_sub: pd.DataFrame, probs: np.ndarray, thr: float = 0.5) -> Optional[float]:
        leads: List[float] = []
        sub = df_sub.reset_index(drop=True)
        for idx in range(len(sub)):
            if int(sub.loc[idx, "geom_los"]) == 1 and int(sub.loc[idx, "target_geom_nlos_next_1s"]) == 1:
                # Look back up to 4 steps inside same session for earliest warning
                sid = sub.loc[idx, "session_id"]
                t_evt = float(sub.loc[idx, "timestamp_s"])
                earliest = None
                for j in range(max(0, idx - 4), idx + 1):
                    if sub.loc[j, "session_id"] == sid and probs[j] >= thr:
                        earliest = float(sub.loc[j, "timestamp_s"])
                        break
                if earliest is not None:
                    leads.append(max(0.25, t_evt - earliest + 0.25))
        return round(float(np.mean(leads)), 4) if leads else None

    res_persist["mean_warning_lead_time_s"] = _mean_lead_time_s(eval_df, persist_probs_eval)

    # Baseline 2: Logistic Regression
    lr = Pipeline([
        ("imp", SimpleImputer(strategy="median")),
        ("sc", StandardScaler()),
        ("clf", LogisticRegression(max_iter=500, random_state=42)),
    ])
    lr.fit(X_train, y_train)
    t0 = time.perf_counter()
    lr_probs = lr.predict_proba(X_eval)[:, 1]
    lr_ms = (time.perf_counter() - t0) * 1000.0 / max(1, len(X_eval))
    res_lr = evaluate_binary_predictor("LogisticRegression", y_eval, lr_probs)
    res_lr["inference_ms_per_sample"] = round(lr_ms, 5)
    res_lr["mean_warning_lead_time_s"] = _mean_lead_time_s(eval_df, lr_probs)

    # Baseline 3: Random Forest + Sigmoid Calibration
    rf_base = Pipeline([
        ("imp", SimpleImputer(strategy="median")),
        ("clf", RandomForestClassifier(n_estimators=100, max_depth=5, random_state=42)),
    ])
    rf_cal = CalibratedClassifierCV(rf_base, method="sigmoid", cv=3)
    rf_cal.fit(X_train, y_train)
    t0 = time.perf_counter()
    rf_probs = rf_cal.predict_proba(X_eval)[:, 1]
    rf_ms = (time.perf_counter() - t0) * 1000.0 / max(1, len(X_eval))
    res_rf = evaluate_binary_predictor("CalibratedRandomForest", y_eval, rf_probs)
    res_rf["inference_ms_per_sample"] = round(rf_ms, 5)
    res_rf["mean_warning_lead_time_s"] = _mean_lead_time_s(eval_df, rf_probs)

    # Task 2: Verified RF Future SNR (strictly rows with verified Sionna SNR labels & past SNR)
    rf_rows = df[(~df["missing_rf_label"]) & (~df["missing_prev_rf"])].copy()
    tr_rf = rf_rows[rf_rows["split"] == "train"]
    ev_rf = rf_rows[rf_rows["split"].isin(["val", "heldout_test", "dyn_test"])]
    snr_cols = [*GEOM_FEATURE_COLS, "prev_verified_snr_db", "prev_verified_los"]

    persist_snr = evaluate_continuous_predictor(
        "Persistence (prev_verified_snr_db)",
        ev_rf["target_rf_snr_db_next"].astype(float).to_numpy(),
        ev_rf["prev_verified_snr_db"].astype(float).to_numpy(),
    )
    ridge = Pipeline([
        ("imp", SimpleImputer(strategy="median")),
        ("sc", StandardScaler()),
        ("reg", Ridge(alpha=5.0, random_state=42)),
    ])
    ridge.fit(tr_rf[snr_cols].astype(float), tr_rf["target_rf_snr_db_next"].astype(float).to_numpy())
    ridge_preds = ridge.predict(ev_rf[snr_cols].astype(float))
    ridge_res = evaluate_continuous_predictor(
        "Ridge (Geom + Past Verified SNR)",
        ev_rf["target_rf_snr_db_next"].astype(float).to_numpy(),
        ridge_preds,
    )

    # Separate untouched held-out scenario RF & geometry evaluation
    held_persist = evaluate_binary_predictor(
        "Heldout_Persistence",
        held_df["target_geom_nlos_next_1s"].astype(int).to_numpy(),
        (1.0 - held_df["geom_los"].astype(float)).to_numpy(),
    )
    held_lr = evaluate_binary_predictor(
        "Heldout_LogisticRegression",
        held_df["target_geom_nlos_next_1s"].astype(int).to_numpy(),
        lr.predict_proba(held_df[GEOM_FEATURE_COLS].astype(float))[:, 1],
    )

    out = {
        "runtime_control_injected": False,
        "dataset_summary": manifest,
        "visibility_blockage_1s_eval": [res_persist, res_lr, res_rf],
        "heldout_scenario_geom_eval": [held_persist, held_lr],
        "verified_rf_snr_1s_eval": [persist_snr, ridge_res],
    }
    (target_dir / "baseline_evaluation_results.json").write_text(
        json.dumps(out, indent=2), encoding="utf-8"
    )
    return out
