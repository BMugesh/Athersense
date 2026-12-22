"""Non-destructive domain SNR calibration adapter for frozen Phase 8.6 predictors.

The frozen Phase 8.6 regressor (`phase8_6_predictors.joblib`) predicts 1.0 s future
SNR on the Sionna RT channel-power scale (~17 dB typical LoS), whereas the interactive
geometric 16-beam beamforming mode operates on a higher link-budget scale (~29 dB
typical LoS), causing an ~11 dB scalar offset documented in Phase 9.4.

This module leaves `phase8_6_predictors.joblib` untouched and fits an interpretable,
out-of-sample validated affine domain adapter strictly on disjoint seed blocks.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy import stats
from sklearn.linear_model import Ridge

from network_intelligence.phase9_4.policies import SharedPhase94Kernels, run_phase94_episode
from network_intelligence.phase9_4.scenarios import ALL_SCENARIOS_D1_D8
from simulation.simulation_config import PROJECT_ROOT

DEFAULT_CALIBRATION_PATH = (
    PROJECT_ROOT / "simulation" / "outputs" / "phase11" / "phase8_6_geometric_snr_calibration.json"
)
DEFAULT_TRAIN_SEEDS: Tuple[int, ...] = (5001, 5002, 5003)
DEFAULT_TEST_SEEDS: Tuple[int, ...] = (6001, 6002, 6003)
FEATURE_NAMES: Tuple[str, ...] = ("raw_pred_snr_db", "cur_geom_snr_db", "cur_geom_los")


@dataclass(frozen=True)
class DomainCalibrationArtifact:
    """Immutable fitted parameters and out-of-sample evidence for SNR domain calibration."""

    version: str
    source_domain: str
    target_domain: str
    horizon_s: float
    alpha: float
    coefficients: Tuple[float, float, float]
    intercept: float
    additive_offset_db: float
    clip_min_db: float
    clip_max_db: float
    train_seeds: Tuple[int, ...]
    test_seeds: Tuple[int, ...]
    n_train: int
    n_test: int
    evaluation: Dict[str, Any]
    provenance: str = "SIMULATED_CALIBRATION_FROZEN_BASE_MODEL"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DomainCalibrationArtifact":
        return cls(
            version=str(data["version"]),
            source_domain=str(data["source_domain"]),
            target_domain=str(data["target_domain"]),
            horizon_s=float(data["horizon_s"]),
            alpha=float(data["alpha"]),
            coefficients=tuple(float(v) for v in data["coefficients"]),  # type: ignore[arg-type]
            intercept=float(data["intercept"]),
            additive_offset_db=float(data["additive_offset_db"]),
            clip_min_db=float(data["clip_min_db"]),
            clip_max_db=float(data["clip_max_db"]),
            train_seeds=tuple(int(v) for v in data["train_seeds"]),
            test_seeds=tuple(int(v) for v in data["test_seeds"]),
            n_train=int(data["n_train"]),
            n_test=int(data["n_test"]),
            evaluation=dict(data["evaluation"]),
            provenance=str(data.get("provenance", "SIMULATED_CALIBRATION_FROZEN_BASE_MODEL")),
        )


class DomainSnrCalibrator:
    """Non-destructive affine calibrator mapping frozen Phase 8.6 SNR to geometric RF scale."""

    def __init__(self, artifact: Optional[DomainCalibrationArtifact] = None) -> None:
        self.artifact = artifact

    @classmethod
    def load(cls, path: Path = DEFAULT_CALIBRATION_PATH) -> "DomainSnrCalibrator":
        with Path(path).open("r", encoding="utf-8") as f:
            return cls(DomainCalibrationArtifact.from_dict(json.load(f)))

    def save(self, path: Path = DEFAULT_CALIBRATION_PATH) -> Path:
        if self.artifact is None:
            raise ValueError("Cannot save an unfitted DomainSnrCalibrator.")
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(self.artifact.to_dict(), indent=2), encoding="utf-8")
        return out

    def calibrate_snr(
        self,
        *,
        raw_predicted_snr_db: Optional[float],
        cur_geom_snr_db: Optional[float],
        cur_geom_los: bool,
        mode: str = "affine",
    ) -> Optional[float]:
        """Return calibrated future 1.0 s SNR (dB), clipped to physical bounds."""
        if self.artifact is None:
            raise RuntimeError("DomainSnrCalibrator is not fitted or loaded.")
        if raw_predicted_snr_db is None or cur_geom_snr_db is None:
            return None
        r = float(raw_predicted_snr_db)
        c = float(cur_geom_snr_db)
        if not (math.isfinite(r) and math.isfinite(c)):
            return None
        if mode == "additive":
            val = r + self.artifact.additive_offset_db
        elif mode == "affine":
            w0, w1, w2 = self.artifact.coefficients
            val = w0 * r + w1 * c + w2 * (1.0 if cur_geom_los else 0.0) + self.artifact.intercept
        else:
            raise ValueError(f"Unsupported calibration mode: {mode}")
        return float(np.clip(val, self.artifact.clip_min_db, self.artifact.clip_max_db))

    def wrap_prediction(
        self,
        prediction: Dict[str, Any],
        *,
        cur_geom_snr_db: Optional[float],
        cur_geom_los: bool,
    ) -> Dict[str, Any]:
        """Return a copy of a Phase 8.6 prediction dict preserving raw & calibrated SNR."""
        out = dict(prediction)
        raw_val = prediction.get("predicted_snr_db")
        out["raw_predicted_snr_db"] = raw_val
        if not prediction.get("valid", False) or raw_val is None or cur_geom_snr_db is None:
            out["calibrated_predicted_snr_db"] = None
            out["calibration_applied"] = False
            out["calibration_domain"] = "uncalibrated"
            return out
        cal_val = self.calibrate_snr(
            raw_predicted_snr_db=float(raw_val),
            cur_geom_snr_db=float(cur_geom_snr_db),
            cur_geom_los=cur_geom_los,
        )
        out["calibrated_predicted_snr_db"] = round(cal_val, 3) if cal_val is not None else None
        out["predicted_snr_db"] = out["calibrated_predicted_snr_db"]
        out["calibration_applied"] = cal_val is not None
        out["calibration_domain"] = self.artifact.target_domain if self.artifact else "unknown"
        return out


def _regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    err = y_pred - y_true
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(np.mean(err ** 2)))
    bias = float(np.mean(err))
    ss_res = float(np.sum(err ** 2))
    ss_tot = float(np.sum((y_true - float(np.mean(y_true))) ** 2))
    r2 = float(1.0 - ss_res / ss_tot) if ss_tot > 1e-9 else 0.0
    return {
        "mae_db": round(mae, 4),
        "rmse_db": round(rmse, 4),
        "bias_db": round(bias, 4),
        "r2": round(r2, 4),
    }


def _paired_abs_err_stats(
    y_true: np.ndarray,
    pred_a: np.ndarray,
    pred_b: np.ndarray,
    seed: int = 42,
    n_boot: int = 2000,
) -> Dict[str, Any]:
    """Compare |pred_b - y| minus |pred_a - y| (negative means B improves MAE over A)."""
    diff = np.abs(pred_b - y_true) - np.abs(pred_a - y_true)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(diff), size=(n_boot, len(diff)))
    boot_means = np.mean(diff[idx], axis=1)
    ci_lo, ci_hi = float(np.percentile(boot_means, 2.5)), float(np.percentile(boot_means, 97.5))
    if np.allclose(diff, 0.0):
        p_val = 1.0
    else:
        _, p_raw = stats.wilcoxon(diff)
        p_val = float(p_raw)
    std = float(np.std(diff, ddof=1)) if len(diff) > 1 else 0.0
    cohen_d = float(np.mean(diff) / std) if std > 1e-9 else 0.0
    return {
        "mae_delta_b_minus_a_db": round(float(np.mean(diff)), 4),
        "ci95_low_db": round(ci_lo, 4),
        "ci95_high_db": round(ci_hi, 4),
        "wilcoxon_p": p_val,
        "paired_cohens_d": round(cohen_d, 4),
        "improved_fraction": round(float(np.mean(diff < 0.0)), 4),
    }


def collect_paired_calibration_samples(
    *,
    scenarios: Sequence[str] = ALL_SCENARIOS_D1_D8,
    seeds: Sequence[int],
    fleet_size: int = 4,
    steps: int = 20,
    horizon_ticks: int = 4,
    kernels: Optional[SharedPhase94Kernels] = None,
) -> List[Dict[str, Any]]:
    """Collect causal (t -> t + horizon_ticks) paired SNR samples from real UAV episodes."""
    ks = kernels or SharedPhase94Kernels.create_default()
    samples: List[Dict[str, Any]] = []

    for sc in scenarios:
        for sd in seeds:
            ep = run_phase94_episode(
                policy="FULL_AETHERSENSE",
                scenario_id=sc,
                fleet_size=fleet_size,
                seed=int(sd),
                steps=steps,
                dt_s=0.25,
                kernels=ks,
                capture_traces=True,
            )
            traces = ep.get("decision_traces", ep.get("sample_traces", []))
            # Index realized SNR by (tick, uav_id) strictly for offline calibration target.
            realized_by_tick: Dict[Tuple[int, str], float] = {}
            for tr in traces:
                tk = int(tr.get("tick", -1))
                uid = str(tr.get("uav_id", ""))
                cur_est = tr.get("current_link_estimate") or {}
                est = cur_est.get("estimated_snr_db")
                if est is not None and math.isfinite(float(est)):
                    realized_by_tick[(tk, uid)] = float(est)

            for tr in traces:
                tk = int(tr.get("tick", -1))
                fut_tk = tk + int(horizon_ticks)
                uid = str(tr.get("uav_id", ""))
                pred_info = tr.get("predicted_future_link") or {}
                if not pred_info.get("valid", False):
                    continue
                cur_est = tr.get("current_link_estimate") or {}
                raw_pred = pred_info.get("predicted_snr_1s_db")
                cur_snr = cur_est.get("estimated_snr_db")
                fut_snr = realized_by_tick.get((fut_tk, uid))
                if raw_pred is None or cur_snr is None or fut_snr is None:
                    continue
                rf = float(raw_pred)
                cf = float(cur_snr)
                ff = float(fut_snr)
                if not (math.isfinite(rf) and math.isfinite(cf) and math.isfinite(ff)):
                    continue
                blk_prob = float(pred_info.get("predicted_blockage_prob") or 0.0)
                samples.append(
                    {
                        "scenario": sc,
                        "seed": int(sd),
                        "tick": tk,
                        "uav_id": uid,
                        "raw_pred_snr_db": rf,
                        "cur_geom_snr_db": cf,
                        "cur_geom_los": 1.0 if (cf >= 12.0 and blk_prob < 0.5) else 0.0,
                        "realized_future_snr_1s_db": ff,
                    }
                )
    return samples


def fit_and_evaluate_domain_calibration(
    *,
    train_seeds: Sequence[int] = DEFAULT_TRAIN_SEEDS,
    test_seeds: Sequence[int] = DEFAULT_TEST_SEEDS,
    scenarios: Sequence[str] = ALL_SCENARIOS_D1_D8,
    alpha: float = 10.0,
    clip_min_db: float = -35.0,
    clip_max_db: float = 45.0,
    output_path: Path = DEFAULT_CALIBRATION_PATH,
) -> DomainSnrCalibrator:
    """Fit calibrator on `train_seeds` and evaluate strictly on disjoint `test_seeds`."""
    overlap = set(train_seeds).intersection(set(test_seeds))
    if overlap:
        raise ValueError(f"Train/test seed leakage detected: {sorted(overlap)}")

    kernels = SharedPhase94Kernels.create_default()
    train_rows = collect_paired_calibration_samples(
        scenarios=scenarios, seeds=train_seeds, kernels=kernels
    )
    test_rows = collect_paired_calibration_samples(
        scenarios=scenarios, seeds=test_seeds, kernels=kernels
    )
    if len(train_rows) < 20 or len(test_rows) < 20:
        raise RuntimeError(
            f"Insufficient paired calibration samples: train={len(train_rows)}, test={len(test_rows)}"
        )

    def _to_arrays(rows: Sequence[Dict[str, Any]]) -> Tuple[np.ndarray, np.ndarray]:
        X = np.asarray(
            [[r["raw_pred_snr_db"], r["cur_geom_snr_db"], r["cur_geom_los"]] for r in rows],
            dtype=np.float64,
        )
        y = np.asarray([r["realized_future_snr_1s_db"] for r in rows], dtype=np.float64)
        return X, y

    X_tr, y_tr = _to_arrays(train_rows)
    X_te, y_te = _to_arrays(test_rows)

    additive_offset = float(np.mean(y_tr - X_tr[:, 0]))
    model = Ridge(alpha=float(alpha))
    model.fit(X_tr, y_tr)

    raw_te = np.clip(X_te[:, 0], clip_min_db, clip_max_db)
    add_te = np.clip(X_te[:, 0] + additive_offset, clip_min_db, clip_max_db)
    aff_te = np.clip(model.predict(X_te), clip_min_db, clip_max_db)
    pers_te = np.clip(X_te[:, 1], clip_min_db, clip_max_db)

    evaluation: Dict[str, Any] = {
        "train_metrics": {
            "raw_frozen_phase8_6": _regression_metrics(y_tr, np.clip(X_tr[:, 0], clip_min_db, clip_max_db)),
            "additive_offset": _regression_metrics(y_tr, np.clip(X_tr[:, 0] + additive_offset, clip_min_db, clip_max_db)),
            "affine_ridge": _regression_metrics(y_tr, np.clip(model.predict(X_tr), clip_min_db, clip_max_db)),
            "persistence": _regression_metrics(y_tr, np.clip(X_tr[:, 1], clip_min_db, clip_max_db)),
        },
        "heldout_test_metrics": {
            "raw_frozen_phase8_6": _regression_metrics(y_te, raw_te),
            "additive_offset": _regression_metrics(y_te, add_te),
            "affine_ridge": _regression_metrics(y_te, aff_te),
            "persistence": _regression_metrics(y_te, pers_te),
        },
        "paired_tests_heldout": {
            "additive_vs_raw": _paired_abs_err_stats(y_te, raw_te, add_te),
            "affine_vs_raw": _paired_abs_err_stats(y_te, raw_te, aff_te),
            "affine_vs_additive": _paired_abs_err_stats(y_te, add_te, aff_te),
            "affine_vs_persistence": _paired_abs_err_stats(y_te, pers_te, aff_te),
        },
        "by_scenario_heldout": {},
    }

    for sc in scenarios:
        mask = np.asarray([r["scenario"] == sc for r in test_rows], dtype=bool)
        if not np.any(mask):
            continue
        evaluation["by_scenario_heldout"][sc] = {
            "n": int(np.sum(mask)),
            "raw_mae_db": _regression_metrics(y_te[mask], raw_te[mask])["mae_db"],
            "additive_mae_db": _regression_metrics(y_te[mask], add_te[mask])["mae_db"],
            "affine_mae_db": _regression_metrics(y_te[mask], aff_te[mask])["mae_db"],
            "persistence_mae_db": _regression_metrics(y_te[mask], pers_te[mask])["mae_db"],
        }

    artifact = DomainCalibrationArtifact(
        version="phase8_6_geometric_snr_cal_v1",
        source_domain="sionna_rt_channel_power_db",
        target_domain="geometric_16beam_snr_db",
        horizon_s=1.0,
        alpha=float(alpha),
        coefficients=(float(model.coef_[0]), float(model.coef_[1]), float(model.coef_[2])),
        intercept=float(model.intercept_),
        additive_offset_db=round(additive_offset, 4),
        clip_min_db=float(clip_min_db),
        clip_max_db=float(clip_max_db),
        train_seeds=tuple(int(s) for s in train_seeds),
        test_seeds=tuple(int(s) for s in test_seeds),
        n_train=len(train_rows),
        n_test=len(test_rows),
        evaluation=evaluation,
    )
    cal = DomainSnrCalibrator(artifact)
    cal.save(output_path)
    return cal


if __name__ == "__main__":
    calibrator = fit_and_evaluate_domain_calibration()
    art = calibrator.artifact
    assert art is not None
    print(json.dumps(
        {
            "output": str(DEFAULT_CALIBRATION_PATH),
            "n_train": art.n_train,
            "n_test": art.n_test,
            "additive_offset_db": art.additive_offset_db,
            "heldout_test_metrics": art.evaluation["heldout_test_metrics"],
            "paired_tests_heldout": art.evaluation["paired_tests_heldout"],
        },
        indent=2,
    ))
