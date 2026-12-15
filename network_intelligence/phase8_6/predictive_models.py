"""Phase 8.6 Predictive Propagation Intelligence: multi-trajectory dataset, model benchmark, and runtime predictor."""

from __future__ import annotations

import json
import math
from pathlib import Path
import pickle
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import (
    GradientBoostingRegressor,
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
    RandomForestClassifier,
)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, ReflectionKernel, VisibilityStatus
from network_intelligence.phase8_5.propagation.propagation_dataset import _assign_trajectory_split
from network_intelligence.phase8_5.propagation.propagation_evaluation import (
    evaluate_binary_predictor,
    evaluate_continuous_predictor,
)
from network_intelligence.phase8_5.propagation.propagation_features import extract_causal_propagation_features
from network_intelligence.phase8_5.propagation.reliability_analysis import (
    CAUSAL_ENHANCED_FEATURE_COLS,
    _compute_lead_times,
    add_causal_forward_ray_features,
    select_cost_sensitive_threshold,
)
from network_intelligence.phase8_5.propagation.verification_labeler import (
    attach_verified_rf_labels,
    compute_lookahead_transition_labels,
)
from simulation.simulation_config import PROJECT_ROOT, load_config

DEFAULT_PHASE86_OUT_DIR = PROJECT_ROOT / "simulation" / "outputs" / "phase8_6"

RF_CAUSAL_FEATURE_COLS = [
    *CAUSAL_ENHANCED_FEATURE_COLS,
    "fspl_db_geom",
    "prev_verified_snr_db",
    "prev_verified_los",
    "prev_snr_slope_db_s",
    "prev_delay_spread_ns",
    "prev_doppler_hz",
    "prev_backup_snr_db",
    "prev_backup_los",
    "snr_margin_primary_minus_backup_db",
    "snr_mean_4",
    "snr_min_4",
    "snr_std_4",
    "geom_los_frac_4",
]


def _safe_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _compute_fspl_db(dist_m: float, freq_hz: float = 28e9) -> float:
    d = max(1.0, float(dist_m))
    lam = 299_792_458.0 / float(freq_hz)
    return round(float(20.0 * math.log10(4.0 * math.pi * d / lam)), 3)


def _build_rows_from_comm_df(
    *,
    session_id: str,
    tid: str,
    split_name: str,
    df_src: pd.DataFrame,
    entity_id: str,
    p_gnb: Any,
    b_gnb: Any,
    vis_kernel: GeometricVisibilityKernel,
    refl_kernel: ReflectionKernel,
    freq_hz: float,
    outage_thr_db: float,
    horizon_steps: int,
    source_name: str,
    seen_keys: set,
) -> List[Dict[str, Any]]:
    rows_out: List[Dict[str, Any]] = []
    g_sorted = df_src.sort_values("sample_id" if "sample_id" in df_src.columns else "frame_id").reset_index(drop=True)
    if g_sorted.empty:
        return rows_out

    x_col = "drone_x" if "drone_x" in g_sorted.columns else "pos_x_m"
    y_col = "drone_y" if "drone_y" in g_sorted.columns else "pos_y_m"
    z_col = "drone_z" if "drone_z" in g_sorted.columns else "pos_z_m"
    vx_col = "velocity_x" if "velocity_x" in g_sorted.columns else "vel_x_mps"
    vy_col = "velocity_y" if "velocity_y" in g_sorted.columns else "vel_y_mps"
    vz_col = "velocity_z" if "velocity_z" in g_sorted.columns else "vel_z_mps"

    geom_seq: List[bool] = [
        vis_kernel.check_visibility(
            p_gnb.gnb_id,
            p_gnb.position,
            entity_id,
            (float(r[x_col]), float(r[y_col]), float(r[z_col])),
        ).status == VisibilityStatus.LOS
        for _, r in g_sorted.iterrows()
    ]

    snr_hist: List[float] = []
    for idx in range(len(g_sorted)):
        row = g_sorted.iloc[idx]
        key = (session_id, idx, entity_id, p_gnb.gnb_id)
        if key in seen_keys:
            continue
        seen_keys.add(key)

        pos = (float(row[x_col]), float(row[y_col]), float(row[z_col]))
        vel = (float(row.get(vx_col, 0.0)), float(row.get(vy_col, 0.0)), float(row.get(vz_col, 0.0)))
        ts_now = float(row["timestamp_s"])

        past_vis = geom_seq[max(0, idx - 4) : idx + 1]
        prev_snr = _safe_float(g_sorted.loc[idx - 1, "snr_proxy_db"]) if idx > 0 and "snr_proxy_db" in g_sorted.columns else None
        prev_los = bool(g_sorted.loc[idx - 1, "los_available"]) if idx > 0 and "los_available" in g_sorted.columns else None
        prev_ds = _safe_float(g_sorted.loc[idx - 1, "rms_delay_spread_ns"]) if idx > 0 and "rms_delay_spread_ns" in g_sorted.columns else None
        prev_dop = _safe_float(g_sorted.loc[idx - 1, "doppler_hz"]) if idx > 0 and "doppler_hz" in g_sorted.columns else None
        prev_bk_snr = _safe_float(g_sorted.loc[idx - 1, "backup_snr_proxy_db"]) if idx > 0 and "backup_snr_proxy_db" in g_sorted.columns else None
        prev_bk_los = (
            bool(g_sorted.loc[idx - 1, "backup_los_available"])
            if idx > 0 and "backup_los_available" in g_sorted.columns and pd.notna(g_sorted.loc[idx - 1, "backup_los_available"])
            else None
        )

        # Strictly causal SNR slope between t-2 and t-1
        prev_slope = 0.0
        if idx >= 2 and prev_snr is not None:
            s_m2 = _safe_float(g_sorted.loc[idx - 2, "snr_proxy_db"]) if "snr_proxy_db" in g_sorted.columns else None
            dt_p = max(1e-3, float(g_sorted.loc[idx - 1, "timestamp_s"]) - float(g_sorted.loc[idx - 2, "timestamp_s"]))
            if s_m2 is not None:
                prev_slope = float(np.clip((prev_snr - s_m2) / dt_p, -40.0, 40.0))

        if prev_snr is not None:
            snr_hist.append(prev_snr)
        win_snr = snr_hist[-4:]
        snr_mean_4 = float(np.mean(win_snr)) if win_snr else None
        snr_min_4 = float(np.min(win_snr)) if win_snr else None
        snr_std_4 = float(np.std(win_snr)) if len(win_snr) >= 2 else (0.0 if win_snr else None)
        geom_los_frac_4 = float(np.mean([1.0 if x else 0.0 for x in past_vis[-4:]]))

        accel = (0.0, 0.0, 0.0)
        if idx > 0:
            dt = max(1e-3, ts_now - float(g_sorted.loc[idx - 1, "timestamp_s"]))
            v_prev = (
                float(g_sorted.loc[idx - 1, vx_col]) if vx_col in g_sorted.columns else 0.0,
                float(g_sorted.loc[idx - 1, vy_col]) if vy_col in g_sorted.columns else 0.0,
                float(g_sorted.loc[idx - 1, vz_col]) if vz_col in g_sorted.columns else 0.0,
            )
            accel = tuple(float(np.clip((vel[k] - v_prev[k]) / dt, -15.0, 15.0)) for k in range(3))  # type: ignore[assignment]

        feats = extract_causal_propagation_features(
            position_m=pos,
            velocity_mps=vel,
            acceleration_mps2=accel,
            gnb_position_m=p_gnb.position,
            vis_kernel=vis_kernel,
            refl_kernel=refl_kernel,
            entity_id=entity_id,
            gnb_id=p_gnb.gnb_id,
            past_visibility_history=past_vis,
            past_verified_snr_db=prev_snr,
            past_verified_los=prev_los,
        )
        lbl_vis = compute_lookahead_transition_labels(geom_seq, idx, horizon_steps=horizon_steps)

        n_idx = idx + horizon_steps
        rf_snr_next = None
        rf_los_next = None
        rf_deg_next = None
        rf_out_next = None
        rf_lq_next = None
        if n_idx < len(g_sorted):
            rf_snr_next = _safe_float(g_sorted.loc[n_idx, "snr_proxy_db"]) if "snr_proxy_db" in g_sorted.columns else None
            rf_los_next = bool(g_sorted.loc[n_idx, "los_available"]) if "los_available" in g_sorted.columns else None
            if "degradation_label" in g_sorted.columns and pd.notna(g_sorted.loc[n_idx, "degradation_label"]):
                rf_deg_next = int(g_sorted.loc[n_idx, "degradation_label"])
            elif rf_snr_next is not None:
                rf_deg_next = int(rf_snr_next < 10.0 or (rf_los_next is False))
            if rf_snr_next is not None:
                rf_out_next = int(rf_snr_next < outage_thr_db)
            elif "outage_label" in g_sorted.columns and pd.notna(g_sorted.loc[n_idx, "outage_label"]):
                rf_out_next = int(g_sorted.loc[n_idx, "outage_label"])
            rf_lq_next = _safe_float(g_sorted.loc[n_idx, "link_quality_proxy"]) if "link_quality_proxy" in g_sorted.columns else None

        lbl_rf = attach_verified_rf_labels(
            sionna_los_next=rf_los_next,
            sionna_snr_db_next=rf_snr_next,
            sionna_degradation_next=rf_deg_next,
            source_name=source_name,
        )

        rows_out.append(
            {
                "session_id": session_id,
                "trajectory_id": str(tid),
                "split": split_name,
                "sequence_id": idx,
                "timestamp_s": round(ts_now, 4),
                "entity_id": entity_id,
                "gnb_id": p_gnb.gnb_id,
                "environment_version": vis_kernel.geometry_version,
                **feats,
                "fspl_db_geom": _compute_fspl_db(feats["distance_to_gnb_m"], freq_hz=freq_hz),
                "prev_snr_slope_db_s": round(prev_slope, 4),
                "prev_delay_spread_ns": prev_ds,
                "prev_doppler_hz": prev_dop,
                "prev_backup_snr_db": prev_bk_snr,
                "prev_backup_los": float(prev_bk_los) if prev_bk_los is not None else None,
                "snr_margin_primary_minus_backup_db": (
                    round(prev_snr - prev_bk_snr, 4) if (prev_snr is not None and prev_bk_snr is not None) else None
                ),
                "snr_mean_4": round(snr_mean_4, 4) if snr_mean_4 is not None else None,
                "snr_min_4": round(snr_min_4, 4) if snr_min_4 is not None else None,
                "snr_std_4": round(snr_std_4, 4) if snr_std_4 is not None else None,
                "geom_los_frac_4": round(geom_los_frac_4, 4),
                **lbl_vis,
                **lbl_rf,
                "target_rf_outage_next": rf_out_next,
                "target_rf_lq_next": round(rf_lq_next, 4) if rf_lq_next is not None else None,
            }
        )
    return rows_out


def build_phase8_6_propagation_dataset(
    out_dir: Optional[Path] = None,
    horizon_steps: int = 4,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Build expanded multi-trajectory leakage-free Phase 8.6 propagation dataset."""
    target_dir = Path(out_dir) if out_dir else DEFAULT_PHASE86_OUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    cfg = load_config()
    vis_kernel = GeometricVisibilityKernel()
    refl_kernel = ReflectionKernel(vis_kernel)
    p_gnb = cfg.primary_gnb
    b_gnb = cfg.backup_gnbs[0]
    outage_thr = float(cfg.link_budget.snr_outage_threshold_db)

    records: List[Dict[str, Any]] = []
    seen_keys: set = set()

    # 1. Phase 8.3.1 / 8.4 cached Sionna scenarios
    obs_path = PROJECT_ROOT / "simulation" / "outputs" / "phase8_3_1" / "cached_sionna_obs.pkl"
    comm_path = PROJECT_ROOT / "simulation" / "outputs" / "phase8_4" / "cached_comm_scenarios.pkl"
    with obs_path.open("rb") as f:
        obs_cache = pickle.load(f)
    with comm_path.open("rb") as f:
        comm_cache = pickle.load(f)

    for tid, (gt_df, _) in sorted(obs_cache.items()):
        sub_gt = gt_df[gt_df["target_id"] == gt_df["target_id"].iloc[0]].sort_values("frame_id").reset_index(drop=True)
        comm_df = comm_cache[tid][0] if tid in comm_cache else None
        split_name = _assign_trajectory_split(tid)
        if comm_df is not None:
            merged = comm_df.copy()
            if "pos_x_m" not in merged.columns and len(merged) == len(sub_gt):
                merged["pos_x_m"] = sub_gt["pos_x_m"].values
                merged["pos_y_m"] = sub_gt["pos_y_m"].values
                merged["pos_z_m"] = sub_gt["pos_z_m"].values
                merged["vel_x_mps"] = sub_gt["vel_x_mps"].values
                merged["vel_y_mps"] = sub_gt["vel_y_mps"].values
                merged["vel_z_mps"] = sub_gt["vel_z_mps"].values
            src_df = merged
        else:
            src_df = sub_gt
        records.extend(
            _build_rows_from_comm_df(
                session_id=f"cache_{tid}",
                tid=tid,
                split_name=split_name,
                df_src=src_df,
                entity_id=str(sub_gt.loc[0, "target_id"]),
                p_gnb=p_gnb,
                b_gnb=b_gnb,
                vis_kernel=vis_kernel,
                refl_kernel=refl_kernel,
                freq_hz=float(cfg.frequency_hz),
                outage_thr_db=outage_thr,
                horizon_steps=horizon_steps,
                source_name="sionna_rt_cached_phase8_4",
                seen_keys=seen_keys,
            )
        )

    # 2. Phase 3 dynamic dataset + Phase 7 expanded 16-trajectory dataset (strictly keeping train/val/test separation)
    for csv_rel, prefix, src_tag in [
        ("datasets/dynamic_drone_channel_dataset.csv", "dyn", "sionna_rt_phase3_dataset"),
        ("datasets/phase7/expanded_dynamic_dataset.csv", "p7", "sionna_rt_phase7_expanded"),
    ]:
        p = PROJECT_ROOT / csv_rel
        if not p.exists():
            continue
        df_s = pd.read_csv(p)
        for tid, grp in df_s.groupby("trajectory_id", sort=True):
            raw_split = str(grp["split"].iloc[0])
            split_name = "train" if raw_split == "train" else ("val" if raw_split == "val" else "dyn_test")
            records.extend(
                _build_rows_from_comm_df(
                    session_id=f"{prefix}_{tid}",
                    tid=str(tid),
                    split_name=split_name,
                    df_src=grp,
                    entity_id=f"UAV_{prefix.upper()}",
                    p_gnb=p_gnb,
                    b_gnb=b_gnb,
                    vis_kernel=vis_kernel,
                    refl_kernel=refl_kernel,
                    freq_hz=float(cfg.frequency_hz),
                    outage_thr_db=outage_thr,
                    horizon_steps=horizon_steps,
                    source_name=src_tag,
                    seen_keys=seen_keys,
                )
            )

    df_raw = pd.DataFrame(records)
    df_complete = df_raw[~df_raw["label_horizon_incomplete"]].reset_index(drop=True)
    df_complete = add_causal_forward_ray_features(df_complete, vis_kernel=vis_kernel)

    csv_path = target_dir / "propagation_phase8_6_dataset.csv"
    df_complete.to_csv(csv_path, index=False)

    manifest = {
        "environment_version": vis_kernel.geometry_version,
        "horizon_steps": horizon_steps,
        "total_raw_rows": int(len(df_raw)),
        "complete_rows": int(len(df_complete)),
        "unique_trajectories": int(df_complete["trajectory_id"].nunique()),
        "split_counts": {str(k): int(v) for k, v in df_complete["split"].value_counts().items()},
        "provenance_counts": {str(k): int(v) for k, v in df_complete["label_provenance"].value_counts().items()},
        "leakage_checks": {
            "duplicate_session_seq_rows": int(df_complete.duplicated(subset=["session_id", "sequence_id", "entity_id", "gnb_id"]).sum()),
            "train_eval_trajectory_overlap": sorted(
                set(df_complete[df_complete["split"] == "train"]["trajectory_id"])
                & set(df_complete[df_complete["split"].isin(["val", "dyn_test", "heldout_test"])]["trajectory_id"])
            ),
        },
        "dataset_path": str(csv_path),
    }
    (target_dir / "dataset_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return df_complete, manifest


def _evaluate_binary_suite(
    task_name: str,
    df_train: pd.DataFrame,
    df_eval: pd.DataFrame,
    df_held: pd.DataFrame,
    feature_cols: Sequence[str],
    target_col: str,
    persist_probs_eval: np.ndarray,
    persist_probs_held: np.ndarray,
) -> Tuple[Dict[str, Any], Any, float]:
    X_tr = df_train[list(feature_cols)].astype(float)
    y_tr = df_train[target_col].astype(int).to_numpy()
    X_ev = df_eval[list(feature_cols)].astype(float)
    y_ev = df_eval[target_col].astype(int).to_numpy()
    X_he = df_held[list(feature_cols)].astype(float)
    y_he = df_held[target_col].astype(int).to_numpy()

    candidates: List[Tuple[str, Any]] = [
        (
            "LogisticRegression",
            Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler()), ("clf", LogisticRegression(max_iter=600, random_state=42))]),
        ),
        (
            "CalibratedRandomForest",
            CalibratedClassifierCV(
                Pipeline([("imp", SimpleImputer(strategy="median")), ("clf", RandomForestClassifier(n_estimators=120, max_depth=6, random_state=42))]),
                method="sigmoid",
                cv=3,
            ),
        ),
        (
            "HistGradientBoosting",
            Pipeline([("imp", SimpleImputer(strategy="median")), ("clf", HistGradientBoostingClassifier(max_depth=4, max_iter=120, learning_rate=0.06, random_state=42))]),
        ),
        (
            "TemporalContextMLP",
            Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler()), ("clf", MLPClassifier(hidden_layer_sizes=(32, 16), max_iter=400, early_stopping=True, random_state=42))]),
        ),
    ]

    results: List[Dict[str, Any]] = []
    p_eval_res = evaluate_binary_predictor("Persistence", y_ev, persist_probs_eval, threshold=0.50)
    p_eval_res["false_interventions"] = int(np.sum((persist_probs_eval >= 0.5) & (y_ev == 0)))
    p_eval_res["missed_events"] = int(np.sum((persist_probs_eval < 0.5) & (y_ev == 1)))
    p_eval_res["inference_ms_per_sample"] = 0.0
    if "geom_los" in df_eval.columns and target_col == "target_geom_nlos_next_1s":
        p_eval_res["lead_time"] = _compute_lead_times(df_eval, persist_probs_eval, 0.50)
    results.append(p_eval_res)

    best_model = None
    best_name = "Persistence"
    best_score = float(p_eval_res.get("roc_auc") or 0.0)
    best_thr = 0.50

    for name, pipe in candidates:
        pipe.fit(X_tr, y_tr)
        tr_probs = pipe.predict_proba(X_tr)[:, 1]
        opt_thr, _ = select_cost_sensitive_threshold(y_tr, tr_probs, cost_fn=4.0, cost_fp=1.0)
        # Guard threshold to reasonable operational range [0.20, 0.65]
        opt_thr = float(np.clip(opt_thr, 0.20, 0.65))

        t0 = time.perf_counter()
        probs_ev = pipe.predict_proba(X_ev)[:, 1]
        lat_ms = (time.perf_counter() - t0) * 1000.0 / max(1, len(X_ev))

        ev_m = evaluate_binary_predictor(name, y_ev, probs_ev, threshold=opt_thr)
        ev_m["threshold"] = opt_thr
        ev_m["false_interventions"] = int(np.sum((probs_ev >= opt_thr) & (y_ev == 0)))
        ev_m["missed_events"] = int(np.sum((probs_ev < opt_thr) & (y_ev == 1)))
        ev_m["inference_ms_per_sample"] = round(lat_ms, 5)
        if "geom_los" in df_eval.columns and target_col == "target_geom_nlos_next_1s":
            ev_m["lead_time"] = _compute_lead_times(df_eval, probs_ev, opt_thr)

        if len(X_he) > 0:
            probs_he = pipe.predict_proba(X_he)[:, 1]
            ev_m["heldout_eval"] = evaluate_binary_predictor(f"{name}_heldout", y_he, probs_he, threshold=opt_thr)

        results.append(ev_m)
        auc = float(ev_m.get("roc_auc") or 0.0)
        f1 = float(ev_m.get("f1") or 0.0)
        score = 0.6 * auc + 0.4 * f1
        if score > best_score and auc >= float(p_eval_res.get("roc_auc") or 0.0):
            best_score = score
            best_model = pipe
            best_name = name
            best_thr = opt_thr

    held_persist = evaluate_binary_predictor("Persistence_heldout", y_he, persist_probs_held, threshold=0.50) if len(X_he) > 0 else None

    return {
        "task": task_name,
        "selected_model": best_name,
        "selected_threshold": best_thr,
        "beats_persistence": best_model is not None,
        "models": results,
        "heldout_persistence": held_persist,
    }, best_model, best_thr


def _evaluate_beam_suitability(df_src_path: Path) -> Dict[str, Any]:
    """Benchmark causal beam-suitability ranking on Phase 3 / Phase 8.4 NPZ beam SNRs."""
    npz_p = PROJECT_ROOT / "datasets" / "dynamic_drone_channel_dataset.npz"
    csv_p = PROJECT_ROOT / "datasets" / "dynamic_drone_channel_dataset.csv"
    if not npz_p.exists() or not csv_p.exists():
        return {"available": False}
    df_c = pd.read_csv(csv_p)
    beam_snrs = np.asarray(np.load(npz_p, allow_pickle=False)["beam_snrs_db"], dtype=np.float64)
    df_c["g_idx"] = np.arange(len(df_c), dtype=int)

    # Compare causal persistence (t-1 best beam on serving gNB) vs angular/SNR-slope beam predictor
    top1_persist = []
    top3_persist = []
    top1_model = []
    top3_model = []
    for _, grp in df_c[df_c["split"] != "train"].groupby("trajectory_id"):
        g = grp.sort_values("sample_id")
        idxs = g["g_idx"].to_numpy()
        for k in range(2, len(idxs)):
            cur_snrs = beam_snrs[idxs[k], 0]
            prev1 = beam_snrs[idxs[k - 1], 0]
            prev2 = beam_snrs[idxs[k - 2], 0]
            if not np.all(np.isfinite(cur_snrs)):
                continue
            true_best = int(np.argmax(cur_snrs))
            top3_true = set(np.argsort(cur_snrs)[-3:].tolist())

            p_best = int(np.argmax(prev1))
            top1_persist.append(int(p_best == true_best))
            top3_persist.append(int(p_best in top3_true))

            # Causal linear trend extrapolation across codebook beams
            score_vec = prev1 + 0.35 * np.clip(prev1 - prev2, -6.0, 6.0)
            m_best = int(np.argmax(score_vec))
            top1_model.append(int(m_best == true_best))
            top3_model.append(int(m_best in top3_true))

    return {
        "available": True,
        "samples": len(top1_persist),
        "persistence_top1_acc": round(float(np.mean(top1_persist)), 4) if top1_persist else None,
        "persistence_top3_acc": round(float(np.mean(top3_persist)), 4) if top3_persist else None,
        "causal_trend_top1_acc": round(float(np.mean(top1_model)), 4) if top1_model else None,
        "causal_trend_top3_acc": round(float(np.mean(top3_model)), 4) if top3_model else None,
    }


def train_and_benchmark_phase8_6_models(
    out_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Train & benchmark Phase 8.6 models against baselines on held-out/unseen trajectories."""
    target_dir = Path(out_dir) if out_dir else DEFAULT_PHASE86_OUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    df, manifest = build_phase8_6_propagation_dataset(target_dir)

    tr = df[df["split"] == "train"].copy()
    ev = df[df["split"].isin(["val", "dyn_test", "heldout_test"])].copy()
    he = df[df["split"] == "heldout_test"].copy()

    # Task 1: Blockage 1.0 s ahead (all rows)
    blk_rep, blk_model, blk_thr = _evaluate_binary_suite(
        "blockage_1s",
        tr,
        ev,
        he,
        CAUSAL_ENHANCED_FEATURE_COLS,
        "target_geom_nlos_next_1s",
        (1.0 - ev["geom_los"].astype(float)).to_numpy(),
        (1.0 - he["geom_los"].astype(float)).to_numpy(),
    )

    # Task 2 & 3: Channel degradation & outage (strictly genuine Sionna RF rows)
    rf = df[(~df["missing_rf_label"]) & (~df["missing_prev_rf"])].copy()
    rf_tr = rf[rf["split"] == "train"].copy()
    rf_ev = rf[rf["split"].isin(["val", "dyn_test", "heldout_test"])].copy()
    rf_he = rf[rf["split"] == "heldout_test"].copy()

    deg_rep, deg_model, deg_thr = _evaluate_binary_suite(
        "rf_degradation_1s",
        rf_tr,
        rf_ev,
        rf_he,
        RF_CAUSAL_FEATURE_COLS,
        "target_rf_degradation_next",
        (rf_ev["prev_verified_snr_db"].astype(float) < 10.0).astype(float).to_numpy(),
        (rf_he["prev_verified_snr_db"].astype(float) < 10.0).astype(float).to_numpy(),
    )

    out_rep, out_model, out_thr = _evaluate_binary_suite(
        "rf_outage_1s",
        rf_tr,
        rf_ev,
        rf_he,
        RF_CAUSAL_FEATURE_COLS,
        "target_rf_outage_next",
        (rf_ev["prev_verified_snr_db"].astype(float) < 0.0).astype(float).to_numpy(),
        (rf_he["prev_verified_snr_db"].astype(float) < 0.0).astype(float).to_numpy(),
    )

    # Task 4: Future SNR regression (strictly genuine Sionna RF rows)
    X_snr_tr = rf_tr[RF_CAUSAL_FEATURE_COLS].astype(float)
    y_snr_tr = rf_tr["target_rf_snr_db_next"].astype(float).to_numpy()
    X_snr_ev = rf_ev[RF_CAUSAL_FEATURE_COLS].astype(float)
    y_snr_ev = rf_ev["target_rf_snr_db_next"].astype(float).to_numpy()

    snr_persist = evaluate_continuous_predictor("Persistence (prev_verified_snr_db)", y_snr_ev, rf_ev["prev_verified_snr_db"].astype(float).to_numpy())
    snr_ma4 = evaluate_continuous_predictor("MovingAverage(4)", y_snr_ev, rf_ev["snr_mean_4"].fillna(rf_ev["prev_verified_snr_db"]).astype(float).to_numpy())

    reg_cands = [
        ("Ridge", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler()), ("reg", Ridge(alpha=5.0, random_state=42))])),
        ("GradientBoostingRegressor", Pipeline([("imp", SimpleImputer(strategy="median")), ("reg", GradientBoostingRegressor(max_depth=3, n_estimators=120, learning_rate=0.06, random_state=42))])),
        ("HistGradientBoostingRegressor", Pipeline([("imp", SimpleImputer(strategy="median")), ("reg", HistGradientBoostingRegressor(max_depth=4, max_iter=120, learning_rate=0.06, random_state=42))])),
    ]
    snr_models = [snr_persist, snr_ma4]
    best_snr_model = None
    best_snr_name = "Persistence"
    best_rmse = float(snr_persist["rmse_db"])
    for rname, rpipe in reg_cands:
        rpipe.fit(X_snr_tr, y_snr_tr)
        t0 = time.perf_counter()
        preds = rpipe.predict(X_snr_ev)
        lat = (time.perf_counter() - t0) * 1000.0 / max(1, len(X_snr_ev))
        m = evaluate_continuous_predictor(rname, y_snr_ev, preds)
        m["inference_ms_per_sample"] = round(lat, 5)
        snr_models.append(m)
        if float(m["rmse_db"]) < best_rmse:
            best_rmse = float(m["rmse_db"])
            best_snr_model = rpipe
            best_snr_name = rname

    # Task 5: Link quality evolution
    lq_df = rf[rf["target_rf_lq_next"].notna()].copy()
    lq_tr = lq_df[lq_df["split"] == "train"]
    lq_ev = lq_df[lq_df["split"].isin(["val", "dyn_test", "heldout_test"])]
    lq_ridge = Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler()), ("reg", Ridge(alpha=5.0, random_state=42))])
    lq_ridge.fit(lq_tr[RF_CAUSAL_FEATURE_COLS].astype(float), lq_tr["target_rf_lq_next"].astype(float).to_numpy())
    lq_preds = np.clip(lq_ridge.predict(lq_ev[RF_CAUSAL_FEATURE_COLS].astype(float)), 0.0, 1.0)
    lq_res = evaluate_continuous_predictor("Ridge_LinkQuality", lq_ev["target_rf_lq_next"].astype(float).to_numpy(), lq_preds)

    # Save trained bundle
    bundle = {
        "version": "phase8_6_v1",
        "environment_version": manifest["environment_version"],
        "blockage_model": blk_model,
        "blockage_threshold": blk_thr,
        "blockage_features": list(CAUSAL_ENHANCED_FEATURE_COLS),
        "degradation_model": deg_model,
        "degradation_threshold": deg_thr,
        "outage_model": out_model,
        "outage_threshold": out_thr,
        "snr_model": best_snr_model,
        "lq_model": lq_ridge,
        "rf_features": list(RF_CAUSAL_FEATURE_COLS),
    }
    joblib.dump(bundle, target_dir / "phase8_6_predictors.joblib")

    report = {
        "stage": "phase8_6",
        "dataset_manifest": manifest,
        "blockage_1s_benchmark": blk_rep,
        "rf_degradation_1s_benchmark": deg_rep,
        "rf_outage_1s_benchmark": out_rep,
        "future_snr_1s_benchmark": {
            "selected_model": best_snr_name,
            "beats_persistence": best_snr_model is not None,
            "models": snr_models,
        },
        "link_quality_benchmark": lq_res,
        "beam_suitability_benchmark": _evaluate_beam_suitability(target_dir),
    }
    (target_dir / "predictive_models_benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


_FEATURE_DOMAIN_BOUNDS: Dict[str, Tuple[float, float]] = {
    "altitude_m": (0.0, 500.0),
    "speed_mps": (0.0, 100.0),
    "accel_mps2": (0.0, 50.0),
    "distance_to_gnb_m": (0.5, 5000.0),
    "elevation_angle_deg": (-90.0, 90.0),
    "radial_vel_mps": (-100.0, 100.0),
    "tangential_vel_mps": (0.0, 100.0),
    "nearest_building_dist_m": (0.0, 5000.0),
    "nearest_facade_dist_m": (0.0, 5000.0),
    "geom_los": (0.0, 1.0),
    "visibility_transition_rate_hz": (0.0, 20.0),
    "reflection_candidate_count": (0.0, 100.0),
    "proj_geom_nlos_0_5s": (0.0, 1.0),
    "proj_geom_nlos_1_0s": (0.0, 1.0),
    "proj_obstruction_ratio": (0.0, 5.0),
    "fspl_db_geom": (40.0, 160.0),
    "prev_verified_snr_db": (-40.0, 60.0),
    "prev_verified_los": (0.0, 1.0),
    "prev_snr_slope_db_s": (-150.0, 150.0),
    "prev_delay_spread_ns": (0.0, 5000.0),
    "prev_doppler_hz": (-20000.0, 20000.0),
    "prev_backup_snr_db": (-40.0, 60.0),
    "prev_backup_los": (0.0, 1.0),
    "snr_margin_primary_minus_backup_db": (-80.0, 80.0),
    "snr_mean_4": (-40.0, 60.0),
    "snr_min_4": (-40.0, 60.0),
    "snr_std_4": (0.0, 40.0),
    "geom_los_frac_4": (0.0, 1.0),
}


class CausalPropagationPredictor:
    """Fast causal runtime wrapper over validated Phase 8.6 predictors with baseline fallback."""

    MODEL_IDENTITY = "phase8_6_causal_propagation_bundle_v1"
    HORIZON_S = 1.0
    HORIZON_STEPS = 4

    def __init__(self, bundle_path: Optional[Path] = None) -> None:
        self.bundle_path = Path(bundle_path) if bundle_path else (DEFAULT_PHASE86_OUT_DIR / "phase8_6_predictors.joblib")
        self._bundle: Optional[Dict[str, Any]] = None
        self._fast_evals: Dict[str, Any] = {}
        if self.bundle_path.exists():
            self._bundle = joblib.load(self.bundle_path)
            self._prepare_fast_evaluators()
            # Warm sklearn pipelines once so real-time ticks avoid cold threadpool/dispatch latency
            self._warmup()

    def _prepare_fast_evaluators(self) -> None:
        """Cache imputer/scaler NumPy arrays & Cython tree handles for sub-10ms bit-exact single-row inference."""
        if self._bundle is None:
            return
        self._fast_evals = {}
        for key in ("blockage_model", "snr_model", "lq_model"):
            model = self._bundle.get(key)
            if isinstance(model, Pipeline) and "imp" in model.named_steps:
                imp = model.named_steps["imp"]
                sc = model.named_steps.get("sc")
                est = model.steps[-1][1]
                self._fast_evals[key] = (
                    np.asarray(imp.statistics_, dtype=np.float64),
                    np.asarray(sc.mean_, dtype=np.float64) if sc is not None else None,
                    np.asarray(sc.scale_, dtype=np.float64) if sc is not None else None,
                    est,
                )
        for key in ("degradation_model", "outage_model"):
            cal = self._bundle.get(key)
            if isinstance(cal, CalibratedClassifierCV) and getattr(cal, "calibrated_classifiers_", None):
                folds = []
                valid_rf = True
                for cc in cal.calibrated_classifiers_:
                    pipe = cc.estimator
                    if not (isinstance(pipe, Pipeline) and "imp" in pipe.named_steps and "clf" in pipe.named_steps):
                        valid_rf = False
                        break
                    clf = pipe.named_steps["clf"]
                    if not hasattr(clf, "estimators_"):
                        valid_rf = False
                        break
                    folds.append(
                        (
                            np.asarray(pipe.named_steps["imp"].statistics_, dtype=np.float64),
                            [est.tree_ for est in clf.estimators_],
                            cc.calibrators[0],
                        )
                    )
                if valid_rf and folds:
                    self._fast_evals[key] = folds

    @staticmethod
    def _eval_fast_pipe(spec: Tuple[np.ndarray, Optional[np.ndarray], Optional[np.ndarray], Any], x_arr: np.ndarray, *, proba: bool) -> float:
        stats, mean_, scale_, est = spec
        xi = np.where(np.isnan(x_arr), stats, x_arr)
        if mean_ is not None and scale_ is not None:
            xi = (xi - mean_) / scale_
        if proba:
            return float(est.predict_proba(xi)[0, 1])
        return float(est.predict(xi)[0])

    @staticmethod
    def _eval_fast_cal_rf(folds: List[Tuple[np.ndarray, List[Any], Any]], x_arr: np.ndarray) -> float:
        total = 0.0
        for stats, trees, calibrator in folds:
            xi = np.where(np.isnan(x_arr), stats, x_arr).astype(np.float32)
            s_prob = 0.0
            for t in trees:
                counts = t.predict(xi)[0]
                denom = counts[0] + counts[1]
                s_prob += (counts[1] / denom) if denom > 0.0 else 0.5
            p_raw = s_prob / len(trees)
            total += float(calibrator.predict(np.array([p_raw], dtype=np.float64))[0])
        return total / len(folds)

    def _warmup(self) -> None:
        if self._bundle is None:
            return
        b_cols: List[str] = self._bundle["blockage_features"]
        rf_cols: List[str] = self._bundle["rf_features"]
        xb = pd.DataFrame([[0.0] * len(b_cols)], columns=b_cols, dtype=float)
        xr = pd.DataFrame([[0.0] * len(rf_cols)], columns=rf_cols, dtype=float)
        for k in ("blockage_model",):
            if k in self._fast_evals:
                self._eval_fast_pipe(self._fast_evals[k], np.zeros((1, len(b_cols)), dtype=np.float64), proba=True)
            elif self._bundle.get(k) is not None:
                self._bundle[k].predict_proba(xb)
        for k in ("degradation_model", "outage_model"):
            if k in self._fast_evals:
                self._eval_fast_cal_rf(self._fast_evals[k], np.zeros((1, len(rf_cols)), dtype=np.float64))
            elif self._bundle.get(k) is not None:
                self._bundle[k].predict_proba(xr)
        for k in ("snr_model", "lq_model"):
            if k in self._fast_evals:
                self._eval_fast_pipe(self._fast_evals[k], np.zeros((1, len(rf_cols)), dtype=np.float64), proba=False)
            elif self._bundle.get(k) is not None:
                self._bundle[k].predict(xr)

    @property
    def available(self) -> bool:
        return self._bundle is not None

    @staticmethod
    def _inspect_features(
        feature_row: Dict[str, Any],
        b_cols: Sequence[str],
        rf_cols: Sequence[str],
    ) -> Tuple[Dict[str, Optional[float]], Dict[str, Optional[float]], Dict[str, Any]]:
        b_vals = {c: _safe_float(feature_row.get(c)) for c in b_cols}
        rf_vals = {c: _safe_float(feature_row.get(c)) for c in rf_cols}
        b_present = sum(1 for v in b_vals.values() if v is not None)
        rf_present = sum(1 for v in rf_vals.values() if v is not None)

        non_finite_keys: List[str] = []
        ood_flags: List[str] = []
        for k, raw_v in feature_row.items():
            if raw_v is None or isinstance(raw_v, bool):
                continue
            try:
                fv = float(raw_v)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(fv):
                non_finite_keys.append(str(k))
                continue
            if k in _FEATURE_DOMAIN_BOUNDS:
                lo, hi = _FEATURE_DOMAIN_BOUNDS[k]
                if fv < lo or fv > hi:
                    ood_flags.append(f"{k}={fv:.3g} outside [{lo},{hi}]")

        core_required = ("altitude_m", "speed_mps", "distance_to_gnb_m", "geom_los")
        missing_core = [k for k in core_required if b_vals.get(k) is None and _safe_float(feature_row.get(k)) is None]
        insufficient = bool(missing_core) or (b_present < min(6, len(b_cols)))

        info = {
            "blockage_present": b_present,
            "blockage_total": len(b_cols),
            "rf_present": rf_present,
            "rf_total": len(rf_cols),
            "missing_core_features": missing_core,
            "non_finite_keys": non_finite_keys,
            "ood_flags": ood_flags,
            "insufficient": insufficient,
            "missing_rf_features": rf_vals.get("prev_verified_snr_db") is None,
        }
        return b_vals, rf_vals, info

    def predict_step(
        self,
        feature_row: Dict[str, Any],
        *,
        observation_timestamp_s: Optional[float] = None,
        prediction_timestamp_s: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Predict blockage, degradation, outage, future SNR, link quality, validity & confidence."""
        t0 = time.perf_counter()
        row_safe = feature_row if isinstance(feature_row, dict) else {}
        geom_los_raw = _safe_float(row_safe.get("geom_los"))
        geom_los = bool(geom_los_raw >= 0.5) if geom_los_raw is not None else bool(row_safe.get("geom_los", True))
        prev_snr = _safe_float(row_safe.get("prev_verified_snr_db"))

        b_cols: List[str] = list(self._bundle["blockage_features"]) if self._bundle is not None else list(CAUSAL_ENHANCED_FEATURE_COLS)
        rf_cols: List[str] = list(self._bundle["rf_features"]) if self._bundle is not None else list(RF_CAUSAL_FEATURE_COLS)
        b_vals, rf_vals, f_info = self._inspect_features(row_safe, b_cols, rf_cols)

        avail_summary = {
            "blockage_present": f_info["blockage_present"],
            "blockage_total": f_info["blockage_total"],
            "rf_present": f_info["rf_present"],
            "rf_total": f_info["rf_total"],
            "missing_core_features": f_info["missing_core_features"],
            "missing_rf_features": f_info["missing_rf_features"],
            "ood_flags": f_info["ood_flags"] + f_info["non_finite_keys"],
        }

        if f_info["non_finite_keys"] or f_info["ood_flags"]:
            return {
                "valid": False,
                "invalid_reason": "out_of_distribution_or_non_finite_features",
                "blockage_prob": None,
                "degradation_prob": None,
                "outage_prob": None,
                "predicted_snr_db": None,
                "predicted_link_quality": None,
                "confidence": 0.0,
                "blockage_threshold": float(self._bundle.get("blockage_threshold", 0.35)) if self._bundle else 0.50,
                "model_identity": self.MODEL_IDENTITY if self._bundle else "persistence_fallback",
                "horizon_s": self.HORIZON_S,
                "horizon_steps": self.HORIZON_STEPS,
                "prediction_timestamp_s": prediction_timestamp_s,
                "source_observation_timestamp_s": observation_timestamp_s,
                "feature_availability": avail_summary,
                "provenance": "invalid_out_of_distribution",
                "inference_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        if f_info["insufficient"]:
            return {
                "valid": False,
                "invalid_reason": "insufficient_input_features",
                "blockage_prob": None,
                "degradation_prob": None,
                "outage_prob": None,
                "predicted_snr_db": None,
                "predicted_link_quality": None,
                "confidence": 0.0,
                "blockage_threshold": float(self._bundle.get("blockage_threshold", 0.35)) if self._bundle else 0.50,
                "model_identity": self.MODEL_IDENTITY if self._bundle else "persistence_fallback",
                "horizon_s": self.HORIZON_S,
                "horizon_steps": self.HORIZON_STEPS,
                "prediction_timestamp_s": prediction_timestamp_s,
                "source_observation_timestamp_s": observation_timestamp_s,
                "feature_availability": avail_summary,
                "provenance": "invalid_insufficient_features",
                "inference_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        blk_cov = f_info["blockage_present"] / max(1, f_info["blockage_total"])
        rf_cov = f_info["rf_present"] / max(1, f_info["rf_total"])
        avail_factor = float(np.clip(0.65 * blk_cov + 0.35 * rf_cov, 0.25, 1.0))

        if self._bundle is None:
            # Deterministic persistence fallback when bundle unavailable (only on valid inputs)
            deg_p = 1.0 if (prev_snr is not None and prev_snr < 10.0) or (not geom_los) else 0.05
            out_p = 1.0 if (prev_snr is not None and prev_snr < 0.0) else 0.02
            blk_p = 0.85 if not geom_los else 0.10
            conf = round(float(np.clip(0.55 * avail_factor, 0.15, 0.55)), 4)
            return {
                "valid": True,
                "invalid_reason": None,
                "blockage_prob": blk_p,
                "degradation_prob": deg_p,
                "outage_prob": out_p,
                "predicted_snr_db": round(float(np.clip(prev_snr, -35.0, 45.0)), 3) if prev_snr is not None else None,
                "predicted_link_quality": 0.5,
                "confidence": conf,
                "blockage_threshold": 0.50,
                "model_identity": "persistence_fallback",
                "horizon_s": self.HORIZON_S,
                "horizon_steps": self.HORIZON_STEPS,
                "prediction_timestamp_s": prediction_timestamp_s,
                "source_observation_timestamp_s": observation_timestamp_s,
                "feature_availability": avail_summary,
                "provenance": "persistence_fallback",
                "inference_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        blk_m = self._bundle.get("blockage_model")
        deg_m = self._bundle.get("degradation_model")
        out_m = self._bundle.get("outage_model")
        snr_m = self._bundle.get("snr_model")
        lq_m = self._bundle.get("lq_model")

        xb_arr = np.array([[np.nan if b_vals[c] is None else b_vals[c] for c in b_cols]], dtype=np.float64)
        xr_arr = np.array([[np.nan if rf_vals[c] is None else rf_vals[c] for c in rf_cols]], dtype=np.float64)

        need_df = any(
            (m is not None and k not in self._fast_evals)
            for k, m in (
                ("blockage_model", blk_m),
                ("degradation_model", deg_m),
                ("outage_model", out_m),
                ("snr_model", snr_m),
                ("lq_model", lq_m),
            )
        )
        X_blk = pd.DataFrame([b_vals], columns=b_cols, dtype=float) if (need_df and blk_m is not None and "blockage_model" not in self._fast_evals) else None
        X_rf = pd.DataFrame([rf_vals], columns=rf_cols, dtype=float) if need_df else None

        if "blockage_model" in self._fast_evals:
            blk_raw = self._eval_fast_pipe(self._fast_evals["blockage_model"], xb_arr, proba=True)
        elif blk_m is not None:
            blk_raw = float(blk_m.predict_proba(X_blk)[0, 1])
        else:
            blk_raw = 0.9 if not geom_los else 0.1
        blk_p = float(np.clip(blk_raw, 0.0, 1.0))

        if "degradation_model" in self._fast_evals:
            deg_raw = self._eval_fast_cal_rf(self._fast_evals["degradation_model"], xr_arr)
        elif deg_m is not None:
            deg_raw = float(deg_m.predict_proba(X_rf)[0, 1])
        else:
            deg_raw = blk_p
        deg_p = float(np.clip(deg_raw, 0.0, 1.0))

        if "outage_model" in self._fast_evals:
            out_raw = self._eval_fast_cal_rf(self._fast_evals["outage_model"], xr_arr)
        elif out_m is not None:
            out_raw = float(out_m.predict_proba(X_rf)[0, 1])
        else:
            out_raw = 0.8 if (prev_snr is not None and prev_snr < 0.0) else 0.05
        out_p = float(np.clip(out_raw, 0.0, 1.0))

        if "snr_model" in self._fast_evals:
            raw_pred_snr = self._eval_fast_pipe(self._fast_evals["snr_model"], xr_arr, proba=False)
        elif snr_m is not None:
            raw_pred_snr = float(snr_m.predict(X_rf)[0])
        else:
            raw_pred_snr = prev_snr
        pred_snr = float(np.clip(raw_pred_snr, -35.0, 45.0)) if raw_pred_snr is not None and math.isfinite(raw_pred_snr) else None

        if "lq_model" in self._fast_evals:
            lq_raw = self._eval_fast_pipe(self._fast_evals["lq_model"], xr_arr, proba=False)
        elif lq_m is not None:
            lq_raw = float(lq_m.predict(X_rf)[0])
        else:
            lq_raw = 0.5
        pred_lq = float(np.clip(lq_raw, 0.0, 1.0))

        blk_thr = float(self._bundle.get("blockage_threshold", 0.35))
        margin = max(abs(blk_p - blk_thr), abs(deg_p - 0.5), abs(out_p - 0.5))
        conf = round(float(np.clip((0.52 + margin) * avail_factor, 0.15, 0.99)), 4)

        return {
            "valid": True,
            "invalid_reason": None,
            "blockage_prob": round(blk_p, 4),
            "degradation_prob": round(deg_p, 4),
            "outage_prob": round(out_p, 4),
            "predicted_snr_db": round(pred_snr, 3) if pred_snr is not None else None,
            "predicted_link_quality": round(pred_lq, 4),
            "confidence": conf,
            "blockage_threshold": blk_thr,
            "model_identity": self.MODEL_IDENTITY,
            "horizon_s": self.HORIZON_S,
            "horizon_steps": self.HORIZON_STEPS,
            "prediction_timestamp_s": prediction_timestamp_s,
            "source_observation_timestamp_s": observation_timestamp_s,
            "feature_availability": avail_summary,
            "provenance": "phase8_6_causal_ml",
            "inference_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


if __name__ == "__main__":
    rep = train_and_benchmark_phase8_6_models()
    print("Dataset:", json.dumps(rep["dataset_manifest"], indent=2))
    print("Blockage:", rep["blockage_1s_benchmark"]["selected_model"], "beats_persistence=", rep["blockage_1s_benchmark"]["beats_persistence"])
    print("Degradation:", rep["rf_degradation_1s_benchmark"]["selected_model"], "beats_persistence=", rep["rf_degradation_1s_benchmark"]["beats_persistence"])
    print("Outage:", rep["rf_outage_1s_benchmark"]["selected_model"], "beats_persistence=", rep["rf_outage_1s_benchmark"]["beats_persistence"])
    print("Future SNR:", rep["future_snr_1s_benchmark"]["selected_model"], "beats_persistence=", rep["future_snr_1s_benchmark"]["beats_persistence"])
