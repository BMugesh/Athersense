"""Calibration, classification, and regression metrics for propagation baselines."""

from __future__ import annotations

from typing import Any, Dict, Sequence

import numpy as np
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
)


def compute_ece(y_true: np.ndarray, probs: np.ndarray, n_bins: int = 8) -> float:
    """Expected Calibration Error across confidence bins."""
    if len(y_true) == 0:
        return 0.0
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        if i == n_bins - 1:
            mask = (probs >= lo) & (probs <= hi)
        else:
            mask = (probs >= lo) & (probs < hi)
        if not np.any(mask):
            continue
        acc = float(np.mean(y_true[mask]))
        conf = float(np.mean(probs[mask]))
        ece += (float(np.sum(mask)) / len(y_true)) * abs(acc - conf)
    return round(ece, 4)


def evaluate_binary_predictor(
    name: str,
    y_true: Sequence[int],
    probs: Sequence[float],
    threshold: float = 0.5,
) -> Dict[str, Any]:
    yt = np.asarray(y_true, dtype=int)
    pr = np.clip(np.asarray(probs, dtype=float), 0.0, 1.0)
    yp = (pr >= threshold).astype(int)

    n_pos = int(np.sum(yt == 1))
    n_neg = int(np.sum(yt == 0))
    fp = int(np.sum((yp == 1) & (yt == 0)))

    roc_auc = float(roc_auc_score(yt, pr)) if (n_pos > 0 and n_neg > 0) else None
    pr_auc = float(average_precision_score(yt, pr)) if n_pos > 0 else None

    return {
        "model": name,
        "samples": int(len(yt)),
        "positives": n_pos,
        "precision": round(float(precision_score(yt, yp, zero_division=0)), 4),
        "recall": round(float(recall_score(yt, yp, zero_division=0)), 4),
        "f1": round(float(f1_score(yt, yp, zero_division=0)), 4),
        "roc_auc": round(roc_auc, 4) if roc_auc is not None else None,
        "pr_auc": round(pr_auc, 4) if pr_auc is not None else None,
        "brier_score": round(float(brier_score_loss(yt, pr)), 4),
        "ece": compute_ece(yt, pr),
        "false_warning_rate": round(fp / max(1, n_neg), 4),
    }


def evaluate_continuous_predictor(
    name: str,
    y_true: Sequence[float],
    y_pred: Sequence[float],
) -> Dict[str, Any]:
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    return {
        "model": name,
        "samples": int(len(yt)),
        "mae_db": round(float(mean_absolute_error(yt, yp)), 4),
        "rmse_db": round(float(np.sqrt(mean_squared_error(yt, yp))), 4),
        "r2": round(float(r2_score(yt, yp)), 4) if len(yt) >= 2 and np.std(yt) > 1e-6 else None,
    }
