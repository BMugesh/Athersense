"""Phase 14 AI generalization, split-conformal uncertainty, calibration & robustness evaluation.

Strictly non-destructive: leaves all frozen Phase 4, Phase 8.6, Phase 9.4, and Phase 11
model artifacts untouched. Re-evaluates Indoor Wi-Fi forecasting after fixing the
`snr_delta_1` leakage bug in `indoor_wifi/prediction.py` and audits UAV Phase 8.6
calibration & split integrity.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys
import time
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import (
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from indoor_wifi.environments import list_heldout_layout_ids, list_train_layout_ids
from indoor_wifi.prediction import (
    _compute_ece,
    _reg_metrics,
    _train_predict_gru,
    build_indoor_forecasting_dataset,
)


def _reliability_bins(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> List[Dict[str, Any]]:
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    bins: List[Dict[str, Any]] = []
    for i in range(n_bins):
        lo, hi = float(edges[i]), float(edges[i + 1])
        mask = (y_prob >= lo) & (y_prob < hi if i < n_bins - 1 else y_prob <= hi)
        cnt = int(np.sum(mask))
        if cnt == 0:
            bins.append({"bin": f"[{lo:.1f},{hi:.1f}]", "count": 0, "mean_prob": None, "empirical_rate": None})
        else:
            bins.append(
                {
                    "bin": f"[{lo:.1f},{hi:.1f}]",
                    "count": cnt,
                    "mean_prob": round(float(np.mean(y_prob[mask])), 4),
                    "empirical_rate": round(float(np.mean(y_true[mask])), 4),
                }
            )
    return bins


def _full_binary_metrics(y_true: np.ndarray, y_prob: np.ndarray, thr: float = 0.5) -> Dict[str, Any]:
    y_pred = (y_prob >= thr).astype(np.int64)
    p_clip = np.clip(y_prob, 0.0, 1.0)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    fpr = float(fp / max(1, fp + tn))
    fnr = float(fn / max(1, fn + tp))
    auc = float(roc_auc_score(y_true, p_clip)) if len(np.unique(y_true)) >= 2 else None
    return {
        "n": int(len(y_true)),
        "pos_rate": round(float(np.mean(y_true)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "fpr": round(fpr, 4),
        "fnr": round(fnr, 4),
        "roc_auc": round(auc, 4) if auc is not None else None,
        "brier": round(float(brier_score_loss(y_true, p_clip)), 4),
        "ece": round(_compute_ece(y_true, p_clip, n_bins=10), 4),
        "tp": int(tp),
        "fp": int(fp),
        "tn": int(tn),
        "fn": int(fn),
    }


def _conformal_interval_metrics(
    y_cal: np.ndarray,
    pred_cal: np.ndarray,
    y_eval: np.ndarray,
    pred_eval: np.ndarray,
    alpha: float = 0.10,
) -> Dict[str, float]:
    """Split-conformal symmetric prediction interval with target coverage `1 - alpha`."""
    scores = np.abs(y_cal - pred_cal)
    n_cal = len(scores)
    q_level = min(1.0, math.ceil((n_cal + 1) * (1.0 - alpha)) / max(1, n_cal))
    q_hat = float(np.quantile(scores, q_level))
    covered = (y_eval >= pred_eval - q_hat) & (y_eval <= pred_eval + q_hat)
    res = y_eval - pred_eval
    return {
        "target_coverage": round(1.0 - alpha, 3),
        "empirical_coverage": round(float(np.mean(covered)), 4),
        "half_width_db": round(q_hat, 4),
        "mean_interval_width_db": round(2.0 * q_hat, 4),
        "residual_mean_db": round(float(np.mean(res)), 4),
        "residual_std_db": round(float(np.std(res)), 4),
    }


def _pack(recs: Sequence[Dict[str, Any]]) -> Tuple[np.ndarray, np.ndarray]:
    return (
        np.asarray([r["tab_features"] for r in recs], dtype=np.float64),
        np.asarray([r["seq_window"] for r in recs], dtype=np.float64),
    )


def run_phase14() -> Tuple[Dict[str, Any], Dict[str, Any]]:
    t0 = time.perf_counter()
    train_layouts = list_train_layout_ids()
    heldout_layouts = list_heldout_layout_ids()

    train_recs = build_indoor_forecasting_dataset(layout_ids=train_layouts, seeds=(11, 12, 13, 14))
    cal_recs = build_indoor_forecasting_dataset(layout_ids=train_layouts, seeds=(15,))
    ut_recs = build_indoor_forecasting_dataset(layout_ids=train_layouts, seeds=(21, 22, 23))
    ul_recs = build_indoor_forecasting_dataset(layout_ids=heldout_layouts, seeds=(31, 32, 33))

    # Robustness stress sets on held-out unseen layouts
    rob_noise_recs = build_indoor_forecasting_dataset(
        layout_ids=heldout_layouts, seeds=(31, 32, 33), noise_std_db=2.5, packet_drop_prob=0.04
    )
    rob_drop_recs = build_indoor_forecasting_dataset(
        layout_ids=heldout_layouts, seeds=(31, 32, 33), noise_std_db=0.8, packet_drop_prob=0.25
    )
    rob_intf_recs = build_indoor_forecasting_dataset(
        layout_ids=heldout_layouts, seeds=(31, 32, 33), noise_std_db=0.8, packet_drop_prob=0.04, interference_dbm=-82.0
    )

    X_tr_tab, X_tr_seq = _pack(train_recs)
    X_cal_tab, _ = _pack(cal_recs)
    X_ut_tab, X_ut_seq = _pack(ut_recs)
    X_ul_tab, X_ul_seq = _pack(ul_recs)
    X_rn_tab, _ = _pack(rob_noise_recs)
    X_rd_tab, _ = _pack(rob_drop_recs)
    X_ri_tab, _ = _pack(rob_intf_recs)

    indoor_horizons: Dict[str, Any] = {}
    indoor_calibration: Dict[str, Any] = {}
    indoor_robustness: Dict[str, Any] = {}

    for h_name in ("250ms", "500ms", "1000ms"):
        y_tr_o = np.asarray([r[f"y_obs_{h_name}"] for r in train_recs], dtype=np.int64)
        y_ut_o = np.asarray([r[f"y_obs_{h_name}"] for r in ut_recs], dtype=np.int64)
        y_ul_o = np.asarray([r[f"y_obs_{h_name}"] for r in ul_recs], dtype=np.int64)

        y_tr_s = np.asarray([r[f"y_snr_{h_name}"] for r in train_recs], dtype=np.float64)
        y_cal_s = np.asarray([r[f"y_snr_{h_name}"] for r in cal_recs], dtype=np.float64)
        y_ut_s = np.asarray([r[f"y_snr_{h_name}"] for r in ut_recs], dtype=np.float64)
        y_ul_s = np.asarray([r[f"y_snr_{h_name}"] for r in ul_recs], dtype=np.float64)

        p_ut_o = np.asarray([r["cur_obstructed"] for r in ut_recs], dtype=np.float64)
        p_ul_o = np.asarray([r["cur_obstructed"] for r in ul_recs], dtype=np.float64)
        p_ut_s = np.asarray([r["cur_obs_snr_db"] for r in ut_recs], dtype=np.float64)
        p_ul_s = np.asarray([r["cur_obs_snr_db"] for r in ul_recs], dtype=np.float64)

        rf_clf = RandomForestClassifier(
            n_estimators=120, max_depth=8, min_samples_leaf=3, class_weight="balanced", random_state=42
        )
        rf_clf.fit(X_tr_tab, y_tr_o)
        rf_ut_o = rf_clf.predict_proba(X_ut_tab)[:, 1]
        rf_ul_o = rf_clf.predict_proba(X_ul_tab)[:, 1]

        rf_reg = RandomForestRegressor(n_estimators=120, max_depth=10, min_samples_leaf=3, random_state=42)
        rf_reg.fit(X_tr_tab, y_tr_s)
        rf_cal_s = rf_reg.predict(X_cal_tab)
        rf_ut_s = rf_reg.predict(X_ut_tab)
        rf_ul_s = rf_reg.predict(X_ul_tab)

        gru_ut_o, gru_ul_o = _train_predict_gru(X_tr_seq, y_tr_o, [X_ut_seq, X_ul_seq], task="clf", seed=42)
        gru_ut_s, gru_ul_s = _train_predict_gru(X_tr_seq, y_tr_s, [X_ut_seq, X_ul_seq], task="reg", seed=42)

        indoor_horizons[h_name] = {
            "unseen_trajectories": {
                "obstruction_classification": {
                    "persistence_gt_cur": _full_binary_metrics(y_ut_o, p_ut_o),
                    "random_forest": _full_binary_metrics(y_ut_o, rf_ut_o),
                    "pytorch_gru": _full_binary_metrics(y_ut_o, gru_ut_o),
                },
                "snr_regression": {
                    "persistence_observed_snr": _reg_metrics(y_ut_s, p_ut_s),
                    "random_forest": _reg_metrics(y_ut_s, rf_ut_s),
                    "pytorch_gru": _reg_metrics(y_ut_s, gru_ut_s),
                },
            },
            "unseen_layouts": {
                "obstruction_classification": {
                    "persistence_gt_cur": _full_binary_metrics(y_ul_o, p_ul_o),
                    "random_forest": _full_binary_metrics(y_ul_o, rf_ul_o),
                    "pytorch_gru": _full_binary_metrics(y_ul_o, gru_ul_o),
                },
                "snr_regression": {
                    "persistence_observed_snr": _reg_metrics(y_ul_s, p_ul_s),
                    "random_forest": _reg_metrics(y_ul_s, rf_ul_s),
                    "pytorch_gru": _reg_metrics(y_ul_s, gru_ul_s),
                },
            },
        }

        indoor_calibration[h_name] = {
            "rf_unseen_trajectories_reliability": _reliability_bins(y_ut_o, rf_ut_o),
            "rf_unseen_layouts_reliability": _reliability_bins(y_ul_o, rf_ul_o),
            "gru_unseen_layouts_reliability": _reliability_bins(y_ul_o, gru_ul_o),
            "rf_conformal_90pct_unseen_trajectories": _conformal_interval_metrics(
                y_cal_s, rf_cal_s, y_ut_s, rf_ut_s, alpha=0.10
            ),
            "rf_conformal_90pct_unseen_layouts": _conformal_interval_metrics(
                y_cal_s, rf_cal_s, y_ul_s, rf_ul_s, alpha=0.10
            ),
        }

        if h_name in ("500ms", "1000ms"):
            stress_out: Dict[str, Any] = {}
            for label, recs, X_tab in (
                ("clean_baseline", ul_recs, X_ul_tab),
                ("high_noise_2.5dB", rob_noise_recs, X_rn_tab),
                ("high_packet_drop_25pct", rob_drop_recs, X_rd_tab),
                ("interference_shift_-82dBm", rob_intf_recs, X_ri_tab),
            ):
                yo = np.asarray([r[f"y_obs_{h_name}"] for r in recs], dtype=np.int64)
                ys = np.asarray([r[f"y_snr_{h_name}"] for r in recs], dtype=np.float64)
                po = rf_clf.predict_proba(X_tab)[:, 1]
                ps = rf_reg.predict(X_tab)
                stress_out[label] = {
                    "obstruction_rf": _full_binary_metrics(yo, po),
                    "snr_rf": _reg_metrics(ys, ps),
                }
            indoor_robustness[h_name] = stress_out

    # Read-only audit of frozen UAV Phase 8.6 & standalone Phase 11 calibrator
    p86_path = PROJECT_ROOT / "simulation" / "outputs" / "phase8_6" / "predictive_models_benchmark.json"
    p11_path = PROJECT_ROOT / "simulation" / "outputs" / "phase11" / "phase8_6_geometric_snr_calibration.json"
    p86 = json.loads(p86_path.read_text(encoding="utf-8"))
    p11 = json.loads(p11_path.read_text(encoding="utf-8"))

    uav_summary = {
        "provenance": "FROZEN_PHASE_8_6_AND_STANDALONE_PHASE_11_AUDIT",
        "models_modified": False,
        "dataset_manifest": p86.get("dataset_manifest"),
        "phase8_6_selected_models": {
            "blockage_1s": {
                "selected": p86["blockage_1s_benchmark"]["selected_model"],
                "dyn_test": next(
                    m for m in p86["blockage_1s_benchmark"]["models"] if m["model"] == p86["blockage_1s_benchmark"]["selected_model"]
                ),
            },
            "rf_degradation_1s": {
                "selected": p86["rf_degradation_1s_benchmark"]["selected_model"],
                "dyn_test": next(
                    m for m in p86["rf_degradation_1s_benchmark"]["models"] if m["model"] == p86["rf_degradation_1s_benchmark"]["selected_model"]
                ),
            },
            "rf_outage_1s": {
                "selected": p86["rf_outage_1s_benchmark"]["selected_model"],
                "dyn_test": next(
                    m for m in p86["rf_outage_1s_benchmark"]["models"] if m["model"] == p86["rf_outage_1s_benchmark"]["selected_model"]
                ),
            },
            "future_snr_1s": {
                "selected": p86["future_snr_1s_benchmark"]["selected_model"],
                "dyn_test": next(
                    m for m in p86["future_snr_1s_benchmark"]["models"] if m["model"] == p86["future_snr_1s_benchmark"]["selected_model"]
                ),
            },
        },
        "phase11_standalone_snr_calibrator": {
            "promoted_to_live_default": False,
            "n_train": p11["n_train"],
            "n_test": p11["n_test"],
            "heldout_test_metrics": p11["evaluation"]["heldout_test_metrics"],
        },
        "caveats": [
            "Phase 8.6 heldout_test contains only 17 rows (16 complete for RF targets; 0 outage positives), limiting statistical precision on that subset.",
            "Phase 11 DomainSnrCalibrator reduces geometric-domain SNR MAE from 10.67 dB to 2.27 dB (n=1,450 held-out), but remains a separate adapter rather than modifying frozen Phase 8.6 weights.",
        ],
    }

    runtime_s = round(time.perf_counter() - t0, 3)
    model_comparison = {
        "phase": "PHASE_14_AI_GENERALIZATION",
        "provenance": "SIMULATION_ONLY",
        "real_hardware": False,
        "runtime_seconds": runtime_s,
        "leakage_fix_applied": "indoor_wifi/prediction.py snr_delta_1 now uses previous observed noisy SNR (obs_snr_hist[-1]) rather than ground-truth SNR.",
        "indoor": {
            "train_layouts": train_layouts,
            "heldout_unseen_layouts": heldout_layouts,
            "split_sizes": {
                "train": len(train_recs),
                "calibration": len(cal_recs),
                "unseen_trajectories": len(ut_recs),
                "unseen_layouts": len(ul_recs),
            },
            "horizons": indoor_horizons,
            "robustness_unseen_layouts_rf": indoor_robustness,
        },
        "uav": uav_summary,
    }
    calibration_report = {
        "phase": "PHASE_14_CALIBRATION_AND_UNCERTAINTY",
        "provenance": "SIMULATION_ONLY",
        "real_hardware": False,
        "indoor_calibration_and_conformal": indoor_calibration,
        "uav_calibration_summary": {
            "blockage_1s_hgb_brier": uav_summary["phase8_6_selected_models"]["blockage_1s"]["dyn_test"]["brier_score"],
            "blockage_1s_hgb_ece": uav_summary["phase8_6_selected_models"]["blockage_1s"]["dyn_test"]["ece"],
            "rf_degradation_1s_crf_brier": uav_summary["phase8_6_selected_models"]["rf_degradation_1s"]["dyn_test"]["brier_score"],
            "rf_degradation_1s_crf_ece": uav_summary["phase8_6_selected_models"]["rf_degradation_1s"]["dyn_test"]["ece"],
            "rf_outage_1s_crf_brier": uav_summary["phase8_6_selected_models"]["rf_outage_1s"]["dyn_test"]["brier_score"],
            "rf_outage_1s_crf_ece": uav_summary["phase8_6_selected_models"]["rf_outage_1s"]["dyn_test"]["ece"],
            "phase11_domain_snr_calibrator_heldout_mae_db": p11["evaluation"]["heldout_test_metrics"]["affine_ridge"]["mae_db"],
            "phase11_raw_phase8_6_heldout_mae_db": p11["evaluation"]["heldout_test_metrics"]["raw_frozen_phase8_6"]["mae_db"],
        },
    }

    (PROJECT_ROOT / "PHASE_14_MODEL_COMPARISON.json").write_text(json.dumps(model_comparison, indent=2), encoding="utf-8")
    (PROJECT_ROOT / "PHASE_14_PREDICTION_CALIBRATION.json").write_text(json.dumps(calibration_report, indent=2), encoding="utf-8")
    return model_comparison, calibration_report


if __name__ == "__main__":
    mc, cr = run_phase14()
    print(
        json.dumps(
            {
                "runtime_seconds": mc["runtime_seconds"],
                "split_sizes": mc["indoor"]["split_sizes"],
                "indoor_1000ms_unseen_layouts": mc["indoor"]["horizons"]["1000ms"]["unseen_layouts"],
                "conformal_90pct_1000ms": cr["indoor_calibration_and_conformal"]["1000ms"]["rf_conformal_90pct_unseen_layouts"],
                "robustness_1000ms": {
                    k: {"f1": v["obstruction_rf"]["f1"], "snr_mae": v["snr_rf"]["mae_db"]}
                    for k, v in mc["indoor"]["robustness_unseen_layouts_rf"]["1000ms"].items()
                },
            },
            indent=2,
        )
    )
