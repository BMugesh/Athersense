"""Model registry for saving and loading trained Phase 4 predictors, preprocessors, and metadata."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Tuple
import warnings

import joblib
import torch

from models.degradation_predictor import PyTorchGRUWrapper
from models.feature_engineering import CausalPreprocessor


SAVED_DIR = Path(__file__).resolve().parent / "saved"

# Explicit lifecycle registry for legacy Phase 4 artifacts (frozen files preserved for SHA-256 integrity).
LEGACY_MODEL_STATUS: Dict[str, Dict[str, str]] = {
    "future_delay_spread_ns": {
        "status": "RETIRED",
        "replacement": "None (Phase 8.6 uses geometric/RF features directly; delay-spread regression deferred)",
        "reason": "Negative R^2 on held-out Phase 3 (-0.474) and Phase 7 (-0.69) tests; worse than mean baseline.",
    },
    "los_to_nlos": {
        "status": "DEPRECATED_SUPERSEDED",
        "replacement": "phase8_6_predictors.joblib:blockage_1s",
        "reason": "Low precision (0.200 Phase 3, 0.108 Phase 7) and 15.6% FPR; superseded by Phase 8.6 blockage_1s (F1 0.9838).",
    },
    "future_snr_db": {
        "status": "LEGACY_CLIPPED_ONLY",
        "replacement": "phase8_6_predictors.joblib:future_snr_1s + DomainSnrCalibrator",
        "reason": "Linear Ridge can extrapolate outside physical bounds on OOD inputs; clip to [-35, 45] dB if used.",
    },
    "link_quality": {
        "status": "LEGACY_CLIPPED_ONLY",
        "replacement": "phase8_6_predictors.joblib:link_quality_1s",
        "reason": "Linear Ridge can extrapolate outside [0, 1] on OOD inputs; clip to [0, 1] if used.",
    },
    "degradation": {
        "status": "LEGACY_BASELINE",
        "replacement": "phase8_6_predictors.joblib:rf_degradation_1s",
        "reason": "0.25 s horizon RF classifier had 0.0 pre-event recall; retained for historical Phase 4/7 replay only.",
    },
    "outage": {
        "status": "LEGACY_BASELINE",
        "replacement": "phase8_6_predictors.joblib:rf_outage_1s",
        "reason": "0.25 s horizon RF classifier retained for historical Phase 4/7 replay only.",
    },
}


def get_legacy_model_status(task_name: str) -> Dict[str, str]:
    """Return lifecycle status metadata for a legacy Phase 4 task."""
    return dict(
        LEGACY_MODEL_STATUS.get(
            task_name,
            {"status": "UNKNOWN", "replacement": "Unknown", "reason": "No registry entry."},
        )
    )


def save_model_artifact(
    task_name: str,
    model_name: str,
    candidate: Dict[str, Any],
    preprocessor: CausalPreprocessor,
    save_dir: Path = SAVED_DIR,
) -> str:
    """Persist a trained model (joblib for sklearn/baseline, .pt for PyTorch GRU) and return filename."""
    save_dir.mkdir(parents=True, exist_ok=True)
    kind = candidate["kind"]
    model = candidate["model"]

    if kind == "sequence" and isinstance(model, PyTorchGRUWrapper):
        fname = f"{task_name}_{model_name}.pt"
        torch.save(
            {
                "state_dict": model.model.state_dict(),
                "task_type": model.task_type,
                "input_dim": model.input_dim,
                "hidden_dim": model.hidden_dim,
                "epochs": model.epochs,
                "seed": model.seed,
                "constant_value": model.constant_value,
            },
            save_dir / fname,
        )
    else:
        fname = f"{task_name}_{model_name}.joblib"
        joblib.dump(model, save_dir / fname)

    pre_path = save_dir / "preprocessor.json"
    with pre_path.open("w", encoding="utf-8") as f:
        json.dump(preprocessor.to_dict(), f, indent=2)

    return fname


def load_saved_predictor(
    task_name: str,
    save_dir: Path = SAVED_DIR,
    allow_retired: bool = True,
) -> Tuple[Dict[str, Any], CausalPreprocessor, Dict[str, Any]]:
    """Load the selected best model for `task_name`, its preprocessor, and model metadata.

    Frozen legacy artifacts are preserved for reproducibility. If `task_name` is
    marked `RETIRED` or `DEPRECATED_SUPERSEDED`, callers receive a warning (or
    `RuntimeError` when `allow_retired=False`).
    """
    status_info = get_legacy_model_status(task_name)
    if status_info["status"] in ("RETIRED", "DEPRECATED_SUPERSEDED"):
        msg = (
            f"Legacy Phase 4 model '{task_name}' has status {status_info['status']}: "
            f"{status_info['reason']} Replacement: {status_info['replacement']}."
        )
        if not allow_retired:
            raise RuntimeError(msg)
        warnings.warn(msg, DeprecationWarning, stacklevel=2)

    meta_path = save_dir / "model_metadata.json"
    with meta_path.open("r", encoding="utf-8") as f:
        metadata = json.load(f)

    with (save_dir / "preprocessor.json").open("r", encoding="utf-8") as f:
        preprocessor = CausalPreprocessor.from_dict(json.load(f))

    task_info = metadata["tasks"][task_name]
    artifact_file = save_dir / task_info["artifact_file"]
    kind = task_info["model_kind"]

    if kind == "sequence":
        ckpt = torch.load(artifact_file, map_location="cpu", weights_only=True)
        wrapper = PyTorchGRUWrapper(
            task_type=ckpt["task_type"],
            input_dim=int(ckpt["input_dim"]),
            hidden_dim=int(ckpt["hidden_dim"]),
            epochs=int(ckpt["epochs"]),
            seed=int(ckpt["seed"]),
        )
        wrapper.model.load_state_dict(ckpt["state_dict"])
        wrapper.constant_value = ckpt.get("constant_value")
        model = wrapper
    else:
        model = joblib.load(artifact_file)

    return {"kind": kind, "model": model}, preprocessor, task_info
