"""Model registry for saving and loading trained Phase 4 predictors, preprocessors, and metadata."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Tuple

import joblib
import torch

from models.degradation_predictor import PyTorchGRUWrapper
from models.feature_engineering import CausalPreprocessor


SAVED_DIR = Path(__file__).resolve().parent / "saved"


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
) -> Tuple[Dict[str, Any], CausalPreprocessor, Dict[str, Any]]:
    """Load the selected best model for `task_name`, its preprocessor, and model metadata."""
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
