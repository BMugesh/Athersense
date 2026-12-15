"""Audit 02: Complete AI Model Inventory, Generalization, Baselines, Leakage, and Edge-Case Verification."""

from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    f1_score,
    mean_absolute_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    root_mean_squared_error,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

OUT_DIR = Path(__file__).resolve().parent


def _ece(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> Optional[float]:
    if len(y_true) == 0:
        return None
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    for i in range(n_bins):
        mask = (y_prob >= bins[i]) & (y_prob < bins[i + 1] if i < n_bins - 1 else y_prob <= bins[i + 1])
        if np.any(mask):
            ece += (np.sum(mask) / n) * abs(float(np.mean(y_true[mask])) - float(np.mean(y_prob[mask])))
    return round(float(ece), 4)


def _cls_metrics(y_true: np.ndarray, probs: np.ndarray, thr: float = 0.5) -> Dict[str, Any]:
    y_true = np.asarray(y_true, dtype=int)
    probs = np.asarray(probs, dtype=float)
    preds = (probs >= thr).astype(int)
    auc = float(roc_auc_score(y_true, probs)) if len(np.unique(y_true)) >= 2 else None
    return {
        "n": int(len(y_true)),
        "positives": int(np.sum(y_true == 1)),
        "threshold": round(float(thr), 4),
        "accuracy": round(float(accuracy_score(y_true, preds)), 4),
        "precision": round(float(precision_score(y_true, preds, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, preds, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, preds, zero_division=0)), 4),
        "roc_auc": round(auc, 4) if auc is not None else None,
        "brier": round(float(brier_score_loss(y_true, np.clip(probs, 0.0, 1.0))), 4),
        "ece": _ece(y_true, np.clip(probs, 0.0, 1.0)),
    }


def _reg_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, Any]:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    return {
        "n": int(len(y_true)),
        "mae": round(float(mean_absolute_error(y_true, y_pred)), 4),
        "rmse": round(float(root_mean_squared_error(y_true, y_pred)), 4),
        "r2": round(float(r2_score(y_true, y_pred)), 4) if len(y_true) >= 2 and np.std(y_true) > 1e-9 else None,
    }


def _pre_event_transition_recall(
    cur_state: np.ndarray,
    fut_state: np.ndarray,
    probs: np.ndarray,
    thr: float,
) -> Dict[str, Any]:
    """Measure strictly whether warnings fire BEFORE the event has already occurred (cur=0, fut=1)."""
    mask_pre = (cur_state == 0) & (fut_state == 1)
    mask_in = (cur_state == 1) & (fut_state == 1)
    mask_clear = (cur_state == 0) & (fut_state == 0)
    n_pre = int(np.sum(mask_pre))
    n_in = int(np.sum(mask_in))
    n_clear = int(np.sum(mask_clear))
    return {
        "pre_event_total": n_pre,
        "pre_event_warned": int(np.sum(probs[mask_pre] >= thr)) if n_pre else 0,
        "pre_event_recall": round(float(np.mean(probs[mask_pre] >= thr)), 4) if n_pre else None,
        "in_event_recall": round(float(np.mean(probs[mask_in] >= thr)), 4) if n_in else None,
        "clear_false_alarm_rate": round(float(np.mean(probs[mask_clear] >= thr)), 4) if n_clear else None,
    }


def audit_phase4_saved_models() -> Dict[str, Any]:
    from models.degradation_predictor import predict_with_candidate
    from models.feature_engineering import build_causal_dataset
    from models.model_registry import SAVED_DIR, load_saved_predictor

    meta = json.loads((SAVED_DIR / "model_metadata.json").read_text(encoding="utf-8"))
    df_p3 = pd.read_csv(PROJECT_ROOT / "datasets/dynamic_drone_channel_dataset.csv")
    df_p7 = pd.read_csv(PROJECT_ROOT / "datasets/phase7/expanded_dynamic_dataset.csv")

    tasks = list(meta["tasks"].keys())
    loaded = {}
    prep = None
    for t in tasks:
        cand, p, info = load_saved_predictor(t)
        loaded[t] = (cand, info)
        prep = p

    assert prep is not None
    results: Dict[str, Any] = {"metadata_summary": {"history_steps": meta["history_steps"], "primary_horizon_ms": meta["primary_horizon_ms"], "tasks": {}}}
    for t, (cand, info) in loaded.items():
        m = cand["model"]
        results["metadata_summary"]["tasks"][t] = {
            "model_name": info["model_name"],
            "model_kind": info["model_kind"],
            "class": type(m).__name__,
            "artifact_file": info["artifact_file"],
            "horizon_ms": info["horizon_ms"],
        }

    # Evaluate on Phase 3 test (in-domain test) and Phase 7 test (completely unseen Phase 7 trajectories)
    eval_sets = {
        "phase3_test_h1_250ms": (df_p3[df_p3["split"] == "test"].copy(), 1),
        "phase7_unseen_test_h1_250ms": (df_p7[df_p7["split"] == "test"].copy(), 1),
        "phase7_unseen_all_h1_250ms": (df_p7.copy(), 1),
        "phase3_test_h4_1000ms_horizon_shift": (df_p3[df_p3["split"] == "test"].copy(), 4),
    }

    eval_out: Dict[str, Any] = {}
    for sname, (df_sub, h) in eval_sets.items():
        b = build_causal_dataset(df_sub, history_steps=meta["history_steps"], horizon_steps=h)
        X_tab_s = prep.transform_tabular(b.X_tabular)
        X_seq_s = prep.transform_sequence(b.X_seq)

        task_eval: Dict[str, Any] = {}
        for t in tasks:
            cand, info = loaded[t]
            y_true = b.targets[t]
            t0 = time.perf_counter()
            preds, probs, _ = predict_with_candidate(cand, b.X_tabular, X_tab_s, X_seq_s)
            lat_ms = (time.perf_counter() - t0) * 1000.0 / max(1, len(y_true))

            if info["task_type"] == "classification":
                assert probs is not None
                # Persistence baseline: current value at t
                if t == "degradation":
                    pcol = b.X_tabular[:, b.feature_names.index("degradation_label_t")]
                elif t == "outage":
                    pcol = b.X_tabular[:, b.feature_names.index("outage_label_t")]
                else:
                    # los_to_nlos persistence = current NLoS or 0
                    pcol = np.zeros_like(y_true, dtype=float)
                m_ai = _cls_metrics(y_true, probs, thr=0.5)
                m_ai["latency_ms_per_sample"] = round(lat_ms, 5)
                m_ai["transition_timing"] = _pre_event_transition_recall(pcol.astype(int), y_true, probs, 0.5)
                m_per = _cls_metrics(y_true, pcol, thr=0.5)
                task_eval[t] = {"ai": m_ai, "persistence": m_per}
            else:
                if t == "link_quality":
                    pcol = b.X_tabular[:, b.feature_names.index("link_quality_proxy_t")]
                elif t == "future_snr_db":
                    pcol = b.X_tabular[:, b.feature_names.index("snr_proxy_db_t")]
                else:
                    pcol = b.X_tabular[:, b.feature_names.index("rms_delay_spread_ns_t")]
                # Replace NaN persistence with median for fair comparison if any
                pcol_clean = np.where(np.isfinite(pcol), pcol, np.nanmedian(pcol))
                m_ai = _reg_metrics(y_true, preds)
                m_ai["latency_ms_per_sample"] = round(lat_ms, 5)
                m_per = _reg_metrics(y_true, pcol_clean)
                task_eval[t] = {
                    "ai": m_ai,
                    "persistence": m_per,
                    "pred_min": round(float(np.min(preds)), 3),
                    "pred_max": round(float(np.max(preds)), 3),
                }
        eval_out[sname] = task_eval

    # OOD / edge-case inference check
    ood_x_tab = np.full((3, len(meta["feature_names"])), np.nan, dtype=np.float32)
    ood_x_tab[1, :] = 1e6
    ood_x_tab[2, :] = -1e6
    ood_x_seq = np.full((3, meta["history_steps"], len(meta["sequence_feature_names"])), np.nan, dtype=np.float32)
    ood_x_tab_s = prep.transform_tabular(ood_x_tab)
    ood_x_seq_s = prep.transform_sequence(ood_x_seq)
    ood_out = {}
    for t, (cand, info) in loaded.items():
        pr, pb, _ = predict_with_candidate(cand, ood_x_tab, ood_x_tab_s, ood_x_seq_s)
        ood_out[t] = {
            "all_finite_preds": bool(np.all(np.isfinite(pr))),
            "preds": [round(float(x), 4) if np.isfinite(x) else str(x) for x in pr],
            "probs": [round(float(x), 4) if np.isfinite(x) else str(x) for x in pb] if pb is not None else None,
        }

    results["evaluations"] = eval_out
    results["ood_and_nan_inputs"] = ood_out
    return results


def audit_phase8_6_models() -> Dict[str, Any]:
    from network_intelligence.phase8_6.predictive_models import (
        CausalPropagationPredictor,
        RF_CAUSAL_FEATURE_COLS,
    )
    from network_intelligence.phase8_5.propagation.reliability_analysis import CAUSAL_ENHANCED_FEATURE_COLS

    bundle_path = PROJECT_ROOT / "simulation/outputs/phase8_6/phase8_6_predictors.joblib"
    bundle = joblib.load(bundle_path)
    df = pd.read_csv(PROJECT_ROOT / "simulation/outputs/phase8_6/propagation_phase8_6_dataset.csv")

    # Check trajectory overlap and spatial separation
    tr_df = df[df["split"] == "train"].copy()
    val_df = df[df["split"] == "val"].copy()
    dyn_test_df = df[df["split"] == "dyn_test"].copy()
    held_df = df[df["split"] == "heldout_test"].copy()
    eval_df = df[df["split"].isin(["val", "dyn_test", "heldout_test"])].copy()

    tr_tids = set(tr_df["trajectory_id"].unique())
    ev_tids = set(eval_df["trajectory_id"].unique())

    # Check dt consistency across trajectories
    dt_vals = []
    for _, grp in df.groupby("trajectory_id"):
        ts = np.sort(grp["timestamp_s"].to_numpy())
        if len(ts) > 1:
            dt_vals.extend(np.round(np.diff(ts), 4).tolist())

    # Evaluate each model per split (val, dyn_test, heldout_test, all_unseen)
    splits = {
        "val": val_df,
        "dyn_test": dyn_test_df,
        "heldout_test": held_df,
        "all_unseen": eval_df,
    }

    blk_m = bundle["blockage_model"]
    blk_thr = float(bundle["blockage_threshold"])
    deg_m = bundle["degradation_model"]
    deg_thr = float(bundle["degradation_threshold"])
    out_m = bundle["outage_model"]
    out_thr = float(bundle["outage_threshold"])
    snr_m = bundle["snr_model"]
    lq_m = bundle["lq_model"]

    split_eval: Dict[str, Any] = {}
    for sname, sdf in splits.items():
        Xb = sdf[CAUSAL_ENHANCED_FEATURE_COLS].astype(float)
        yb = sdf["target_geom_nlos_next_1s"].astype(int).to_numpy()
        pb = blk_m.predict_proba(Xb)[:, 1]
        pb_pers = (1.0 - sdf["geom_los"].astype(float)).to_numpy()
        cur_nlos = (1.0 - sdf["geom_los"].astype(float)).astype(int).to_numpy()

        # RF tasks
        rf_sdf = sdf[(~sdf["missing_rf_label"]) & (~sdf["missing_prev_rf"])].copy()
        Xrf = rf_sdf[RF_CAUSAL_FEATURE_COLS].astype(float)
        yd = rf_sdf["target_rf_degradation_next"].astype(int).to_numpy()
        yo = rf_sdf["target_rf_outage_next"].astype(int).to_numpy()
        ys = rf_sdf["target_rf_snr_db_next"].astype(float).to_numpy()
        prev_snr = rf_sdf["prev_verified_snr_db"].astype(float).to_numpy()
        cur_deg_pers = (prev_snr < 10.0).astype(int)
        cur_out_pers = (prev_snr < 0.0).astype(int)

        pd_prob = deg_m.predict_proba(Xrf)[:, 1]
        po_prob = out_m.predict_proba(Xrf)[:, 1]
        ps_pred = snr_m.predict(Xrf)

        lq_sdf = rf_sdf[rf_sdf["target_rf_lq_next"].notna()].copy()
        ylq = lq_sdf["target_rf_lq_next"].astype(float).to_numpy()
        plq = np.clip(lq_m.predict(lq_sdf[RF_CAUSAL_FEATURE_COLS].astype(float)), 0.0, 1.0)

        split_eval[sname] = {
            "blockage_1s": {
                "ai": {
                    **_cls_metrics(yb, pb, thr=blk_thr),
                    "transition_timing": _pre_event_transition_recall(cur_nlos, yb, pb, blk_thr),
                },
                "persistence": {
                    **_cls_metrics(yb, pb_pers, thr=0.5),
                    "transition_timing": _pre_event_transition_recall(cur_nlos, yb, pb_pers, 0.5),
                },
            },
            "rf_degradation_1s": {
                "ai": {
                    **_cls_metrics(yd, pd_prob, thr=deg_thr),
                    "transition_timing": _pre_event_transition_recall(cur_deg_pers, yd, pd_prob, deg_thr),
                },
                "persistence": _cls_metrics(yd, cur_deg_pers.astype(float), thr=0.5),
            },
            "rf_outage_1s": {
                "ai": {
                    **_cls_metrics(yo, po_prob, thr=out_thr),
                    "transition_timing": _pre_event_transition_recall(cur_out_pers, yo, po_prob, out_thr),
                },
                "persistence": _cls_metrics(yo, cur_out_pers.astype(float), thr=0.5),
            },
            "future_snr_1s": {
                "ai": _reg_metrics(ys, ps_pred),
                "persistence": _reg_metrics(ys, prev_snr),
            },
            "link_quality_1s": _reg_metrics(ylq, plq),
        }

    # Audit threshold selection leakage / in-sample vs OOF check
    from network_intelligence.phase8_5.propagation.reliability_analysis import select_cost_sensitive_threshold
    from sklearn.model_selection import GroupKFold
    from sklearn.base import clone

    Xb_tr = tr_df[CAUSAL_ENHANCED_FEATURE_COLS].astype(float)
    yb_tr = tr_df["target_geom_nlos_next_1s"].astype(int).to_numpy()
    insample_thr, _ = select_cost_sensitive_threshold(yb_tr, blk_m.predict_proba(Xb_tr)[:, 1], cost_fn=4.0, cost_fp=1.0)

    gkf = GroupKFold(n_splits=5)
    oof_b = np.zeros(len(tr_df))
    for tri, vai in gkf.split(Xb_tr, yb_tr, tr_df["trajectory_id"]):
        m_cv = clone(blk_m)
        m_cv.fit(Xb_tr.iloc[tri], yb_tr[tri])
        oof_b[vai] = m_cv.predict_proba(Xb_tr.iloc[vai])[:, 1]
    oof_thr, _ = select_cost_sensitive_threshold(yb_tr, oof_b, cost_fn=4.0, cost_fp=1.0)

    # Audit DigitalTwinSession hardcoded features (nearest_building_dist_m=15.0, etc.) & stress_and_benchmarks key mismatch
    pred_wrap = CausalPropagationPredictor()
    held_rows = held_df.reset_index(drop=True)
    exact_preds = []
    twin_mimic_preds = []
    bench_misspelled_preds = []
    for _, r in held_rows.iterrows():
        row_d = r.to_dict()
        exact_preds.append(pred_wrap.predict_step(row_d))

        mimic_d = dict(row_d)
        mimic_d["nearest_building_dist_m"] = 15.0
        mimic_d["nearest_facade_dist_m"] = 15.0
        mimic_d["accel_mps2"] = 0.0
        mimic_d["visibility_transition_rate_hz"] = 0.0
        mimic_d["prev_doppler_hz"] = None
        mimic_d["prev_backup_los"] = None
        twin_mimic_preds.append(pred_wrap.predict_step(mimic_d))

        # As called in stress_and_benchmarks.py lines 231-247
        bench_d = {
            "prev_verified_snr_db": row_d.get("prev_verified_snr_db"),
            "snr_proxy_db": row_d.get("prev_verified_snr_db"),
            "path_count": 3,
            "los_available": True,
            "geom_los": row_d.get("geom_los"),
            "geom_clearance_m": 4.0,
            "proj_geom_nlos_0_5s": row_d.get("proj_geom_nlos_0_5s"),
            "proj_geom_nlos_1_0s": row_d.get("proj_geom_nlos_1_0s"),
            "proj_obstruction_ratio": row_d.get("proj_obstruction_ratio"),
            "backup_snr_db": 18.0,
            "backup_los_available": True,
            "drone_speed_mps": row_d.get("speed_mps"),
            "drone_altitude_m": row_d.get("altitude_m"),
            "tx_dist_m": row_d.get("distance_to_gnb_m"),
        }
        bench_misspelled_preds.append(pred_wrap.predict_step(bench_d))

    max_blk_diff_twin = max(abs(a["blockage_prob"] - b["blockage_prob"]) for a, b in zip(exact_preds, twin_mimic_preds))
    max_deg_diff_twin = max(abs(a["degradation_prob"] - b["degradation_prob"]) for a, b in zip(exact_preds, twin_mimic_preds))
    max_snr_diff_twin = max(abs(a["predicted_snr_db"] - b["predicted_snr_db"]) for a, b in zip(exact_preds, twin_mimic_preds))
    max_snr_diff_bench = max(abs(a["predicted_snr_db"] - b["predicted_snr_db"]) for a, b in zip(exact_preds, bench_misspelled_preds))

    # Latency & OOD check
    t0 = time.perf_counter()
    for _ in range(20):
        pred_wrap.predict_step(held_rows.iloc[0].to_dict())
    single_step_ms = (time.perf_counter() - t0) * 1000.0 / 20.0

    ood_pred = pred_wrap.predict_step({"geom_los": False, "distance_to_gnb_m": 9999.0, "altitude_m": -50.0})
    empty_pred = pred_wrap.predict_step({})

    return {
        "bundle_models": {
            "blockage_model": type(blk_m).__name__,
            "blockage_threshold": blk_thr,
            "degradation_model": type(deg_m).__name__,
            "degradation_threshold": deg_thr,
            "outage_model": type(out_m).__name__,
            "outage_threshold": out_thr,
            "snr_model": type(snr_m).__name__,
            "lq_model": type(lq_m).__name__,
        },
        "dataset_audit": {
            "total_complete_rows": int(len(df)),
            "unique_trajectories": int(df["trajectory_id"].nunique()),
            "train_eval_overlap": sorted(tr_tids & ev_tids),
            "unique_dt_s_values": sorted(set(dt_vals)),
        },
        "threshold_selection_audit": {
            "saved_blockage_threshold": blk_thr,
            "insample_train_opt_threshold": insample_thr,
            "oof_5fold_opt_threshold": oof_thr,
        },
        "evaluations_by_split": split_eval,
        "runtime_feature_mismatch_audit": {
            "twin_hardcoded_15m_max_blockage_prob_diff": round(max_blk_diff_twin, 4),
            "twin_hardcoded_15m_max_deg_prob_diff": round(max_deg_diff_twin, 4),
            "twin_hardcoded_15m_max_snr_diff_db": round(max_snr_diff_twin, 4),
            "bench_misspelled_keys_max_snr_diff_db": round(max_snr_diff_bench, 4),
        },
        "single_step_latency_ms": round(single_step_ms, 3),
        "ood_extreme_input_pred": ood_pred,
        "empty_input_pred": empty_pred,
    }


def audit_trajectory_predictors() -> Dict[str, Any]:
    from sensing.prediction.trajectory_predictor import (
        ConstantAccelerationPredictor,
        ConstantVelocityPredictor,
        GruTrajectoryPredictor,
        build_track_prediction_windows,
    )

    # Train on p8_traj_01..04, test on p8_traj_05..06 ground truth
    gt_dir = PROJECT_ROOT / "datasets/phase8/ground_truth"
    train_dfs = [
        pd.read_csv(gt_dir / "p8_traj_01_single_approach_gt.csv"),
        pd.read_csv(gt_dir / "p8_traj_02_single_recession_gt.csv"),
        pd.read_csv(gt_dir / "p8_traj_03_lateral_crossing_gt.csv"),
        pd.read_csv(gt_dir / "p8_traj_04_hovering_drone_gt.csv"),
    ]
    test_dfs = [
        pd.read_csv(gt_dir / "p8_traj_05_los_to_nlos_gt.csv"),
        pd.read_csv(gt_dir / "p8_traj_06_multi_drone_crossing_gt.csv"),
    ]

    def _to_track_df(dfs: List[pd.DataFrame]) -> pd.DataFrame:
        out = []
        for idx, d in enumerate(dfs):
            c = d.copy()
            c["track_id"] = c["target_id"].astype(str) + f"_ep{idx}"
            c["est_x_m"] = c["pos_x_m"]
            c["est_y_m"] = c["pos_y_m"]
            c["est_z_m"] = c["pos_z_m"]
            c["est_vx_mps"] = c["vel_x_mps"]
            c["est_vy_mps"] = c["vel_y_mps"]
            c["est_vz_mps"] = c["vel_z_mps"]
            out.append(c)
        return pd.concat(out, ignore_index=True)

    tr_tdf = _to_track_df(train_dfs)
    te_tdf = _to_track_df(test_dfs)

    out: Dict[str, Any] = {}
    for h_steps in (1, 2, 4):
        h_s = h_steps * 0.25
        tr_seq, tr_cur, tr_fut, _ = build_track_prediction_windows(tr_tdf, history_steps=4, horizon_steps=h_steps)
        te_seq, te_cur, te_fut, _ = build_track_prediction_windows(te_tdf, history_steps=4, horizon_steps=h_steps)

        cv_pred = ConstantVelocityPredictor.predict(te_seq, te_cur, horizon_s=h_s)
        ca_pred = ConstantAccelerationPredictor.predict(te_seq, te_cur, horizon_s=h_s, dt_s=0.25)
        gru = GruTrajectoryPredictor(hidden_dim=32, epochs=60, seed=42).fit(tr_seq, tr_cur, tr_fut)
        gru_pred = gru.predict(te_seq, te_cur)

        out[f"h{h_steps}_{int(h_s*1000)}ms"] = {
            "n_test_windows": int(len(te_fut)),
            "cv_rmse_3d_m": round(float(np.sqrt(np.mean(np.sum((cv_pred - te_fut) ** 2, axis=1)))), 4),
            "ca_rmse_3d_m": round(float(np.sqrt(np.mean(np.sum((ca_pred - te_fut) ** 2, axis=1)))), 4),
            "gru_rmse_3d_m": round(float(np.sqrt(np.mean(np.sum((gru_pred - te_fut) ** 2, axis=1)))), 4),
        }

    # Check if any saved GruTrajectoryPredictor checkpoint exists in repo
    pt_files = [str(p.relative_to(PROJECT_ROOT)) for p in PROJECT_ROOT.rglob("*.pt")]
    return {
        "saved_pt_files_in_repo": pt_files,
        "gru_used_in_runtime": False,
        "horizon_eval": out,
    }


def main() -> None:
    report = {
        "phase4_saved_models": audit_phase4_saved_models(),
        "phase8_6_causal_models": audit_phase8_6_models(),
        "trajectory_predictors": audit_trajectory_predictors(),
    }
    out_p = OUT_DIR / "evidence_02_ai_models_and_prediction.json"
    out_p.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Saved:", out_p)

    # Print key headline findings
    p4_test = report["phase4_saved_models"]["evaluations"]["phase3_test_h1_250ms"]
    p7_test = report["phase4_saved_models"]["evaluations"]["phase7_unseen_test_h1_250ms"]
    print("Phase 4 future_snr_db (P3 test): AI RMSE=", p4_test["future_snr_db"]["ai"]["rmse"], "vs Persist=", p4_test["future_snr_db"]["persistence"]["rmse"])
    print("Phase 4 future_snr_db (P7 unseen): AI RMSE=", p7_test["future_snr_db"]["ai"]["rmse"], "vs Persist=", p7_test["future_snr_db"]["persistence"]["rmse"])
    print("Phase 4 degradation pre-event recall (P3 test):", p4_test["degradation"]["ai"]["transition_timing"])
    print("Phase 4 degradation pre-event recall (P7 unseen):", p7_test["degradation"]["ai"]["transition_timing"])

    p86_all = report["phase8_6_causal_models"]["evaluations_by_split"]["all_unseen"]
    print("Phase 8.6 blockage_1s (all_unseen):", p86_all["blockage_1s"]["ai"])
    print("Phase 8.6 blockage_1s pre-event recall:", p86_all["blockage_1s"]["ai"]["transition_timing"])
    print("Phase 8.6 rf_degradation_1s (all_unseen):", p86_all["rf_degradation_1s"]["ai"])
    print("Phase 8.6 future_snr_1s (all_unseen): AI RMSE=", p86_all["future_snr_1s"]["ai"]["rmse"], "vs Persist=", p86_all["future_snr_1s"]["persistence"]["rmse"])
    print("Runtime feature mismatch (Twin hardcoded 15m):", report["phase8_6_causal_models"]["runtime_feature_mismatch_audit"])


if __name__ == "__main__":
    main()
