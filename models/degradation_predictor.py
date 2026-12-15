"""Model wrappers for Phase 4 channel forecasting (Persistence, Linear, RF, GBDT, PyTorch GRU)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.linear_model import LogisticRegression, Ridge


class CompactChannelGRU(nn.Module):
    """Compact PyTorch GRU for sequential channel degradation/outage/regression forecasting."""

    def __init__(self, input_dim: int, hidden_dim: int = 32, dropout: float = 0.15) -> None:
        super().__init__()
        self.gru = nn.GRU(
            input_size=input_dim,
            hidden_size=hidden_dim,
            num_layers=1,
            batch_first=True,
        )
        self.norm = nn.LayerNorm(hidden_dim)
        self.drop = nn.Dropout(dropout)
        self.head = nn.Linear(hidden_dim, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out, _ = self.gru(x)
        last = self.norm(out[:, -1, :])
        last = self.drop(last)
        return self.head(last).squeeze(-1)


class PyTorchGRUWrapper:
    """Scikit-learn-compatible wrapper around CompactChannelGRU for classification & regression."""

    def __init__(
        self,
        task_type: str,
        input_dim: int,
        hidden_dim: int = 32,
        epochs: int = 40,
        lr: float = 2e-3,
        seed: int = 42,
    ) -> None:
        self.task_type = task_type  # "classification" or "regression"
        self.input_dim = input_dim
        self.hidden_dim = hidden_dim
        self.epochs = epochs
        self.lr = lr
        self.seed = seed
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model = CompactChannelGRU(input_dim=input_dim, hidden_dim=hidden_dim).to(self.device)
        self.constant_value: Optional[float] = None
        self.y_mean: float = 0.0
        self.y_std: float = 1.0

    def fit(self, X_seq: np.ndarray, y: np.ndarray) -> "PyTorchGRUWrapper":
        torch.manual_seed(self.seed)
        np.random.seed(self.seed)

        y_arr = np.asarray(y, dtype=np.float32)
        if self.task_type == "classification" and len(np.unique(y_arr)) < 2:
            self.constant_value = float(y_arr[0]) if len(y_arr) else 0.0
            return self
        self.constant_value = None

        if self.task_type == "regression":
            self.y_mean = float(np.mean(y_arr))
            std_val = float(np.std(y_arr))
            self.y_std = std_val if std_val > 1e-6 else 1.0
            y_train_arr = ((y_arr - self.y_mean) / self.y_std).astype(np.float32)
        else:
            self.y_mean = 0.0
            self.y_std = 1.0
            y_train_arr = y_arr

        X_t = torch.tensor(X_seq, dtype=torch.float32, device=self.device)
        y_t = torch.tensor(y_train_arr, dtype=torch.float32, device=self.device)

        if self.task_type == "classification":
            n_pos = float(np.sum(y_arr == 1))
            n_neg = float(np.sum(y_arr == 0))
            pos_weight = torch.tensor([min(max(n_neg / max(n_pos, 1.0), 1.0), 8.0)], device=self.device)
            criterion: nn.Module = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
        else:
            criterion = nn.MSELoss()

        optimizer = torch.optim.AdamW(self.model.parameters(), lr=self.lr, weight_decay=1e-4)
        self.model.train()
        batch_size = min(64, max(8, len(X_seq)))
        n = len(X_seq)

        for _ in range(self.epochs):
            perm = torch.randperm(n, device=self.device)
            for start in range(0, n, batch_size):
                idx = perm[start : start + batch_size]
                optimizer.zero_grad()
                preds = self.model(X_t[idx])
                loss = criterion(preds, y_t[idx])
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), 1.0)
                optimizer.step()

        return self

    def predict_proba(self, X_seq: np.ndarray) -> np.ndarray:
        if self.constant_value is not None:
            p1 = np.full((len(X_seq),), self.constant_value, dtype=np.float64)
            return np.column_stack([1.0 - p1, p1])

        self.model.eval()
        with torch.no_grad():
            X_t = torch.tensor(X_seq, dtype=torch.float32, device=self.device)
            logits = self.model(X_t)
            probs = torch.sigmoid(logits).cpu().numpy().astype(np.float64)
        return np.column_stack([1.0 - probs, probs])

    def predict(self, X_seq: np.ndarray) -> np.ndarray:
        if self.task_type == "classification":
            return (self.predict_proba(X_seq)[:, 1] >= 0.5).astype(np.int64)
        if self.constant_value is not None:
            return np.full((len(X_seq),), self.constant_value, dtype=np.float64)
        self.model.eval()
        with torch.no_grad():
            X_t = torch.tensor(X_seq, dtype=torch.float32, device=self.device)
            preds = self.model(X_t).cpu().numpy().astype(np.float64)
        return preds * getattr(self, "y_std", 1.0) + getattr(self, "y_mean", 0.0)


class PersistenceBaseline:
    """Naive persistence baseline predicting future target = current observed feature value."""

    def __init__(self, task_type: str, source_col_idx: int, threshold: float | None = None) -> None:
        self.task_type = task_type
        self.source_col_idx = source_col_idx
        self.threshold = threshold

    def fit(self, X_raw: np.ndarray, y: np.ndarray) -> "PersistenceBaseline":
        return self

    def predict_proba(self, X_raw: np.ndarray) -> np.ndarray:
        vals = X_raw[:, self.source_col_idx]
        probs = np.where(np.isfinite(vals), np.clip(vals, 0.0, 1.0), 0.5)
        return np.column_stack([1.0 - probs, probs])

    def predict(self, X_raw: np.ndarray) -> np.ndarray:
        vals = X_raw[:, self.source_col_idx]
        if self.task_type == "classification":
            return np.where(np.isfinite(vals) & (vals >= 0.5), 1, 0).astype(np.int64)
        return np.where(np.isfinite(vals), vals, 0.0).astype(np.float64)


class ConstantClassifierFallback:
    """Safe classifier fallback when training fold contains only one class."""

    def __init__(self, value: int) -> None:
        self.value = int(value)

    def fit(self, X: np.ndarray, y: np.ndarray) -> "ConstantClassifierFallback":
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        p1 = np.full(len(X), float(self.value), dtype=np.float64)
        return np.column_stack([1.0 - p1, p1])

    def predict(self, X: np.ndarray) -> np.ndarray:
        return np.full(len(X), self.value, dtype=np.int64)


def build_classifier_candidates(
    input_seq_dim: int,
    source_col_idx: int,
    seed: int = 42,
    gru_epochs: int = 40,
    gru_hidden: int = 32,
) -> Dict[str, Dict[str, Any]]:
    """Construct all classification benchmark models."""
    return {
        "persistence": {
            "kind": "persistence",
            "model": PersistenceBaseline("classification", source_col_idx=source_col_idx),
        },
        "logistic_regression": {
            "kind": "tabular",
            "model": LogisticRegression(
                max_iter=1000, class_weight="balanced", random_state=seed, C=1.0
            ),
        },
        "random_forest": {
            "kind": "tabular",
            "model": RandomForestClassifier(
                n_estimators=150, max_depth=8, min_samples_leaf=3,
                class_weight="balanced", random_state=seed, n_jobs=-1,
            ),
        },
        "hist_gradient_boosting": {
            "kind": "tabular",
            "model": HistGradientBoostingClassifier(
                max_iter=120, max_depth=5, learning_rate=0.06,
                min_samples_leaf=5, class_weight="balanced", random_state=seed,
            ),
        },
        "pytorch_gru": {
            "kind": "sequence",
            "model": PyTorchGRUWrapper(
                task_type="classification",
                input_dim=input_seq_dim,
                hidden_dim=gru_hidden,
                epochs=gru_epochs,
                seed=seed,
            ),
        },
    }


def build_regressor_candidates(
    input_seq_dim: int,
    source_col_idx: int,
    seed: int = 42,
    gru_epochs: int = 40,
    gru_hidden: int = 32,
) -> Dict[str, Dict[str, Any]]:
    """Construct all regression benchmark models."""
    return {
        "persistence": {
            "kind": "persistence",
            "model": PersistenceBaseline("regression", source_col_idx=source_col_idx),
        },
        "ridge_regression": {
            "kind": "tabular",
            "model": Ridge(alpha=5.0),
        },
        "random_forest": {
            "kind": "tabular",
            "model": RandomForestRegressor(
                n_estimators=150, max_depth=8, min_samples_leaf=3, random_state=seed, n_jobs=-1
            ),
        },
        "hist_gradient_boosting": {
            "kind": "tabular",
            "model": HistGradientBoostingRegressor(
                max_iter=120, max_depth=5, learning_rate=0.06, min_samples_leaf=5, random_state=seed
            ),
        },
        "pytorch_gru": {
            "kind": "sequence",
            "model": PyTorchGRUWrapper(
                task_type="regression",
                input_dim=input_seq_dim,
                hidden_dim=gru_hidden,
                epochs=gru_epochs,
                seed=seed,
            ),
        },
    }


def predict_with_candidate(
    candidate: Dict[str, Any],
    X_raw_tab: np.ndarray,
    X_scaled_tab: np.ndarray,
    X_scaled_seq: np.ndarray,
) -> Tuple[np.ndarray, Optional[np.ndarray], float]:
    """Run inference and measure per-sample latency in milliseconds."""
    kind = candidate["kind"]
    model = candidate["model"]
    t0 = time.perf_counter()

    X_in = X_raw_tab if kind == "persistence" else (X_scaled_seq if kind == "sequence" else X_scaled_tab)
    preds = model.predict(X_in)
    probs = None
    if hasattr(model, "predict_proba"):
        p = model.predict_proba(X_in)
        probs = p[:, 1] if p.shape[1] > 1 else p[:, 0]

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    per_sample_ms = elapsed_ms / max(len(X_in), 1)
    return preds, probs, float(per_sample_ms)
