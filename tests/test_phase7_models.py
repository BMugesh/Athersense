"""Phase 7 ML generalization, GRU regression standardization, and benchmark artifact tests."""

from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import pandas as pd

from models.degradation_predictor import PyTorchGRUWrapper

ROOT = Path(__file__).resolve().parent.parent


def test_phase7_ml_artifacts_and_metrics():
    p7 = ROOT / "models" / "phase7"
    assert (p7 / "evaluation_report.json").exists()
    assert (p7 / "model_comparison.csv").exists()
    assert (p7 / "robustness_report.json").exists()
    assert (p7 / "ablation_report.json").exists()
    assert (p7 / "selected_model_metadata.json").exists()

    rep = json.loads((p7 / "evaluation_report.json").read_text(encoding="utf-8"))
    assert "1" in rep["expanded_horizons"]
    assert "2" in rep["expanded_horizons"]
    assert "4" in rep["expanded_horizons"]
    assert len(rep["generalization_protocols"]) >= 6

    # Verify GRU +1000ms degradation beats persistence
    h4 = rep["expanded_horizons"]["4"]["tasks"]["degradation"]["models"]
    assert h4["pytorch_gru"]["default_threshold_metrics"]["f1_score"] > h4["persistence"]["default_threshold_metrics"]["f1_score"]


def test_gru_regressor_target_standardization():
    rng = np.random.default_rng(42)
    X = rng.normal(size=(40, 4, 6)).astype(np.float32)
    y = (100.0 + 25.0 * X[:, -1, 0]).astype(np.float32)
    gru = PyTorchGRUWrapper(task_type="regression", input_dim=6, hidden_dim=16, epochs=25, seed=42)
    gru.fit(X, y)
    preds = gru.predict(X)
    assert np.isfinite(preds).all()
    assert np.mean(np.abs(preds - y)) < 20.0
