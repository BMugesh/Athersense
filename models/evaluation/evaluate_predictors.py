"""Phase 4 evaluation metrics, event lead-time analysis, and ablation utilities."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
)


def evaluate_classification(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_prob: Optional[np.ndarray],
    latency_ms: float,
) -> Dict[str, Any]:
    """Compute standard binary classification metrics safely even on edge/single-class slices."""
    y_t = np.asarray(y_true, dtype=int)
    y_p = np.asarray(y_pred, dtype=int)

    cm = confusion_matrix(y_t, y_p, labels=[0, 1])
    tn, fp, fn, tp = [int(x) for x in cm.ravel()]
    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0

    roc_auc = None
    pr_auc = None
    if y_prob is not None and len(np.unique(y_t)) == 2:
        try:
            roc_auc = float(roc_auc_score(y_t, y_prob))
        except Exception:
            roc_auc = None
        try:
            pr_auc = float(average_precision_score(y_t, y_prob))
        except Exception:
            pr_auc = None

    return {
        "n_samples": int(len(y_t)),
        "positive_rate": float(np.mean(y_t)) if len(y_t) else 0.0,
        "precision": float(precision_score(y_t, y_p, zero_division=0)),
        "recall": float(recall_score(y_t, y_p, zero_division=0)),
        "f1_score": float(f1_score(y_t, y_p, zero_division=0)),
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "false_positive_rate": fpr,
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "inference_latency_ms": float(latency_ms),
    }


def evaluate_regression(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    latency_ms: float,
) -> Dict[str, Any]:
    """Compute regression metrics (MAE, RMSE, R2) safely."""
    y_t = np.asarray(y_true, dtype=np.float64)
    y_p = np.asarray(y_pred, dtype=np.float64)
    mask = np.isfinite(y_t) & np.isfinite(y_p)
    y_t = y_t[mask]
    y_p = y_p[mask]
    if len(y_t) == 0:
        return {"n_samples": 0, "mae": None, "rmse": None, "r2": None, "inference_latency_ms": float(latency_ms)}

    mae = float(mean_absolute_error(y_t, y_p))
    rmse = float(np.sqrt(mean_squared_error(y_t, y_p)))
    r2 = float(r2_score(y_t, y_p)) if np.var(y_t) > 1e-12 else None
    return {
        "n_samples": int(len(y_t)),
        "mae": mae,
        "rmse": rmse,
        "r2": r2,
        "inference_latency_ms": float(latency_ms),
    }


def evaluate_event_prediction_timing(
    raw_df: pd.DataFrame,
    meta_df: pd.DataFrame,
    y_pred_future_deg: np.ndarray,
    horizon_s: float,
    label_col: str = "degradation_label",
) -> Dict[str, Any]:
    """Measure event-level prediction lead time, detection delay, missed events, and false alarms.

    Matches model predictions made at time `t` (targeting `t + horizon_s`) against actual
    onset episodes of `label_col == 1` within each test trajectory.
    """
    lead_times: List[float] = []
    detection_delays: List[float] = []
    missed_events = 0
    total_events = 0
    false_alarms = 0

    pred_df = meta_df.copy()
    pred_df["pred_alert"] = np.asarray(y_pred_future_deg, dtype=int)

    for tid, traj_preds in pred_df.groupby("trajectory_id", sort=False):
        traj_raw = raw_df[raw_df["trajectory_id"] == tid].sort_values("sample_id").reset_index(drop=True)
        labels = traj_raw[label_col].to_numpy(dtype=int)
        ts = traj_raw["timestamp_s"].to_numpy(dtype=float)

        # Map sample_id -> predicted alert at t
        alert_by_sid = dict(zip(traj_preds["sample_id"].to_numpy(dtype=int), traj_preds["pred_alert"].to_numpy(dtype=int)))
        sids = traj_raw["sample_id"].to_numpy(dtype=int)

        # Find contiguous episodes where label == 1
        episodes: List[Tuple[int, int]] = []
        in_ep = False
        ep_start = 0
        for idx, val in enumerate(labels):
            if val == 1 and not in_ep:
                in_ep = True
                ep_start = idx
            elif val == 0 and in_ep:
                episodes.append((ep_start, idx - 1))
                in_ep = False
        if in_ep:
            episodes.append((ep_start, len(labels) - 1))

        # Track alerts covered by an upcoming/active episode
        covered_alert_indices = set()
        for start_i, end_i in episodes:
            total_events += 1
            onset_t = ts[start_i]
            end_t = ts[end_i]
            # Early warning window: [onset_t - horizon_s - eps, end_t]
            win_alerts = []
            for idx, sid in enumerate(sids):
                if alert_by_sid.get(int(sid), 0) == 1:
                    t_cur = ts[idx]
                    if (onset_t - horizon_s - 1e-6) <= t_cur <= end_t:
                        win_alerts.append((idx, t_cur))
                        covered_alert_indices.add(idx)

            if not win_alerts:
                missed_events += 1
            else:
                first_t = win_alerts[0][1]
                if first_t <= onset_t:
                    lead_times.append(float(onset_t - first_t))
                    detection_delays.append(0.0)
                else:
                    lead_times.append(0.0)
                    detection_delays.append(float(first_t - onset_t))

        for idx, sid in enumerate(sids):
            if alert_by_sid.get(int(sid), 0) == 1 and idx not in covered_alert_indices:
                false_alarms += 1

    return {
        "total_events": int(total_events),
        "detected_events": int(total_events - missed_events),
        "missed_events": int(missed_events),
        "false_alarms": int(false_alarms),
        "mean_lead_time_s": float(np.mean(lead_times)) if lead_times else 0.0,
        "max_lead_time_s": float(np.max(lead_times)) if lead_times else 0.0,
        "mean_detection_delay_s": float(np.mean(detection_delays)) if detection_delays else 0.0,
    }
