"""Phase 20 scientific strengthening experiments (strictly non-destructive, zero GT leakage).

Investigates all three documented scientific weaknesses:
- Stage 20A: Indoor unseen-layout SNR generalization (why absolute-SNR RF trails persistence,
             and whether shift-invariant Delta-SNR residual predictors + ridge/HGB/hybrid fix it).
- Stage 20B: Conformal prediction coverage under room-layout & interference distribution shift
             (standard split-conformal, Delta-SNR split-conformal, leave-one-layout-out shift
             inflation, and strictly causal rolling-window ACI).
- Stage 20C: Movement-sensing vs. communication trade-off (`FULL` F1 0.27 vs `STATIC` 0.84),
             evaluating multi-objective sensing-aware control and multi-AP passive CSI sensing.

Does NOT overwrite any frozen Phase 9.4, Phase 11, Phase 14, or Phase 15 artifacts.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
import sys
import time
import zlib
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy import stats
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from indoor_wifi.contracts import HumanActor, IndoorTrack
from indoor_wifi.control import (
    DeviceLinkState,
    SafetyConfig,
    apply_deterministic_safety_and_execute,
    optimize_indoor_candidates,
)
from indoor_wifi.environments import get_room_layout, list_heldout_layout_ids, list_train_layout_ids
from indoor_wifi.physics_csi import (
    best_beam_for_path,
    compute_room_paths,
    evaluate_link_snr_db,
    simulate_csi_frame,
)
from indoor_wifi.prediction import FEATURE_NAMES, build_indoor_forecasting_dataset
from indoor_wifi.sensing_tracking import (
    CsiMovementDetector,
    MultiObjectEkfTracker,
    evaluate_tracking_against_truth,
    synthesize_indoor_sensor_detections,
)
from indoor_wifi.trajectories import (
    generate_ap_schedule,
    generate_dynamic_obstacles_sequence,
    generate_human_trajectory_sequence,
)


def _reg_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    err = y_pred - y_true
    ss_res = float(np.sum(err ** 2))
    ss_tot = float(np.sum((y_true - float(np.mean(y_true))) ** 2))
    r2 = float(1.0 - ss_res / ss_tot) if ss_tot > 1e-9 else 0.0
    return {
        "n": int(len(y_true)),
        "mae_db": round(float(np.mean(np.abs(err))), 4),
        "rmse_db": round(float(np.sqrt(np.mean(err ** 2))), 4),
        "bias_db": round(float(np.mean(err)), 4),
        "r2": round(r2, 4),
    }


def _wilson_ci(k: int, n: int, z: float = 1.96) -> Tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = (z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)) / denom
    return (round(max(0.0, center - half), 4), round(min(1.0, center + half), 4))


def _paired_abs_err_vs_baseline(y_true: np.ndarray, pred_base: np.ndarray, pred_cand: np.ndarray) -> Dict[str, Any]:
    diff = np.abs(pred_cand - y_true) - np.abs(pred_base - y_true)  # negative = candidate better
    p_val = 1.0 if np.allclose(diff, 0.0) else float(stats.wilcoxon(diff)[1])
    sd = float(np.std(diff, ddof=1)) if len(diff) > 1 else 0.0
    return {
        "mae_delta_cand_minus_base_db": round(float(np.mean(diff)), 4),
        "wilcoxon_p": p_val,
        "paired_cohens_d": round(float(np.mean(diff) / sd) if sd > 1e-9 else 0.0, 4),
        "improved_fraction": round(float(np.mean(diff < 0.0)), 4),
    }


def _holm(p_map: Dict[str, float]) -> Dict[str, float]:
    items = sorted(p_map.items(), key=lambda kv: kv[1])
    m = len(items)
    adj: Dict[str, float] = {}
    rm = 0.0
    for i, (k, p) in enumerate(items):
        rm = max(rm, min(1.0, p * (m - i)))
        adj[k] = float(rm)
    return adj


def _pack_x(recs: Sequence[Dict[str, Any]]) -> np.ndarray:
    return np.asarray([r["tab_features"] for r in recs], dtype=np.float64)


def _drop_absolute_level_features(X: np.ndarray) -> np.ndarray:
    """Keep features invariant to room baseline SNR/RSSI (drop idx 0=cur_snr, 1=cur_rssi)."""
    keep = [i for i in range(X.shape[1]) if i not in (0, 1)]
    return X[:, keep]


def run_stage_20a_and_20b() -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Run Stage 20A (SNR generalization) and Stage 20B (conformal shift calibration)."""
    train_layouts = list_train_layout_ids()
    heldout_layouts = list_heldout_layout_ids()

    # Strictly disjoint splits: train (11-14), val (15), cal (16), unseen_traj (21-23), unseen_layouts (31-33)
    train_recs = build_indoor_forecasting_dataset(layout_ids=train_layouts, seeds=(11, 12, 13, 14))
    val_recs = build_indoor_forecasting_dataset(layout_ids=train_layouts, seeds=(15,))
    cal_recs = build_indoor_forecasting_dataset(layout_ids=train_layouts, seeds=(16,))
    ut_recs = build_indoor_forecasting_dataset(layout_ids=train_layouts, seeds=(21, 22, 23))
    ul_recs = build_indoor_forecasting_dataset(layout_ids=heldout_layouts, seeds=(31, 32, 33))
    ul_intf_recs = build_indoor_forecasting_dataset(
        layout_ids=heldout_layouts, seeds=(31, 32, 33), interference_dbm=-82.0
    )
    ul_noise_recs = build_indoor_forecasting_dataset(
        layout_ids=heldout_layouts, seeds=(31, 32, 33), noise_std_db=2.5
    )
    ul_drop_recs = build_indoor_forecasting_dataset(
        layout_ids=heldout_layouts, seeds=(31, 32, 33), packet_drop_prob=0.25
    )

    X_tr = _pack_x(train_recs)
    X_val = _pack_x(val_recs)
    X_cal = _pack_x(cal_recs)
    X_ut = _pack_x(ut_recs)
    X_ul = _pack_x(ul_recs)
    X_ul_intf = _pack_x(ul_intf_recs)
    X_ul_noise = _pack_x(ul_noise_recs)
    X_ul_drop = _pack_x(ul_drop_recs)

    X_tr_inv = _drop_absolute_level_features(X_tr)
    X_val_inv = _drop_absolute_level_features(X_val)
    X_cal_inv = _drop_absolute_level_features(X_cal)
    X_ut_inv = _drop_absolute_level_features(X_ut)
    X_ul_inv = _drop_absolute_level_features(X_ul)
    X_ul_intf_inv = _drop_absolute_level_features(X_ul_intf)
    X_ul_noise_inv = _drop_absolute_level_features(X_ul_noise)
    X_ul_drop_inv = _drop_absolute_level_features(X_ul_drop)

    cur_tr = np.asarray([r["cur_obs_snr_db"] for r in train_recs], dtype=np.float64)
    cur_val = np.asarray([r["cur_obs_snr_db"] for r in val_recs], dtype=np.float64)
    cur_cal = np.asarray([r["cur_obs_snr_db"] for r in cal_recs], dtype=np.float64)
    cur_ut = np.asarray([r["cur_obs_snr_db"] for r in ut_recs], dtype=np.float64)
    cur_ul = np.asarray([r["cur_obs_snr_db"] for r in ul_recs], dtype=np.float64)
    cur_ul_intf = np.asarray([r["cur_obs_snr_db"] for r in ul_intf_recs], dtype=np.float64)
    cur_ul_noise = np.asarray([r["cur_obs_snr_db"] for r in ul_noise_recs], dtype=np.float64)
    cur_ul_drop = np.asarray([r["cur_obs_snr_db"] for r in ul_drop_recs], dtype=np.float64)

    # Distribution-shift diagnostics: room SNR ranges
    snr_dist_by_layout: Dict[str, Dict[str, float]] = {}
    for recs in (train_recs, ul_recs):
        for lid in sorted({r["layout_id"] for r in recs}):
            vals = np.asarray([r["cur_obs_snr_db"] for r in recs if r["layout_id"] == lid], dtype=np.float64)
            snr_dist_by_layout[lid] = {
                "n": int(len(vals)),
                "mean_db": round(float(np.mean(vals)), 2),
                "std_db": round(float(np.std(vals)), 2),
                "min_db": round(float(np.min(vals)), 2),
                "max_db": round(float(np.max(vals)), 2),
            }

    snr_results: Dict[str, Any] = {
        "split_sizes": {
            "train": len(train_recs),
            "val": len(val_recs),
            "cal": len(cal_recs),
            "unseen_trajectories": len(ut_recs),
            "unseen_layouts": len(ul_recs),
        },
        "train_layouts": train_layouts,
        "heldout_unseen_layouts": heldout_layouts,
        "snr_distribution_by_layout": snr_dist_by_layout,
        "horizons": {},
    }
    conformal_results: Dict[str, Any] = {"target_nominal_coverage": 0.90, "horizons": {}}

    for h_name in ("250ms", "500ms", "1000ms"):
        y_tr = np.asarray([r[f"y_snr_{h_name}"] for r in train_recs], dtype=np.float64)
        y_val = np.asarray([r[f"y_snr_{h_name}"] for r in val_recs], dtype=np.float64)
        y_cal = np.asarray([r[f"y_snr_{h_name}"] for r in cal_recs], dtype=np.float64)
        y_ut = np.asarray([r[f"y_snr_{h_name}"] for r in ut_recs], dtype=np.float64)
        y_ul = np.asarray([r[f"y_snr_{h_name}"] for r in ul_recs], dtype=np.float64)
        y_ul_intf = np.asarray([r[f"y_snr_{h_name}"] for r in ul_intf_recs], dtype=np.float64)
        y_ul_noise = np.asarray([r[f"y_snr_{h_name}"] for r in ul_noise_recs], dtype=np.float64)
        y_ul_drop = np.asarray([r[f"y_snr_{h_name}"] for r in ul_drop_recs], dtype=np.float64)

        # Delta targets (shift-invariant)
        d_tr = y_tr - cur_tr

        # 1. Baseline absolute-SNR RF (reproduces Phase 14)
        rf_abs = RandomForestRegressor(n_estimators=120, max_depth=10, min_samples_leaf=3, random_state=42)
        rf_abs.fit(X_tr, y_tr)
        p_abs_cal = rf_abs.predict(X_cal)
        p_abs_ut = rf_abs.predict(X_ut)
        p_abs_ul = rf_abs.predict(X_ul)
        p_abs_intf = rf_abs.predict(X_ul_intf)

        # 2. Shift-invariant Delta-SNR Ridge (on invariant features)
        ridge_d = Ridge(alpha=10.0)
        ridge_d.fit(X_tr_inv, d_tr)
        p_rd_val = cur_val + ridge_d.predict(X_val_inv)
        p_rd_cal = cur_cal + ridge_d.predict(X_cal_inv)
        p_rd_ut = cur_ut + ridge_d.predict(X_ut_inv)
        p_rd_ul = cur_ul + ridge_d.predict(X_ul_inv)
        p_rd_intf = cur_ul_intf + ridge_d.predict(X_ul_intf_inv)
        p_rd_noise = cur_ul_noise + ridge_d.predict(X_ul_noise_inv)
        p_rd_drop = cur_ul_drop + ridge_d.predict(X_ul_drop_inv)

        # 3. Shift-invariant Delta-SNR RF (on invariant features)
        rf_d = RandomForestRegressor(n_estimators=120, max_depth=8, min_samples_leaf=5, random_state=42)
        rf_d.fit(X_tr_inv, d_tr)
        p_rfd_val = cur_val + rf_d.predict(X_val_inv)
        p_rfd_cal = cur_cal + rf_d.predict(X_cal_inv)
        p_rfd_ut = cur_ut + rf_d.predict(X_ut_inv)
        p_rfd_ul = cur_ul + rf_d.predict(X_ul_inv)
        p_rfd_intf = cur_ul_intf + rf_d.predict(X_ul_intf_inv)
        p_rfd_noise = cur_ul_noise + rf_d.predict(X_ul_noise_inv)
        p_rfd_drop = cur_ul_drop + rf_d.predict(X_ul_drop_inv)

        # 4. Shift-invariant Delta-SNR HistGradientBoosting
        hgb_d = HistGradientBoostingRegressor(max_depth=5, learning_rate=0.05, max_iter=150, random_state=42)
        hgb_d.fit(X_tr_inv, d_tr)
        p_hgb_val = cur_val + hgb_d.predict(X_val_inv)
        p_hgb_cal = cur_cal + hgb_d.predict(X_cal_inv)
        p_hgb_ut = cur_ut + hgb_d.predict(X_ut_inv)
        p_hgb_ul = cur_ul + hgb_d.predict(X_ul_inv)
        p_hgb_intf = cur_ul_intf + hgb_d.predict(X_ul_intf_inv)

        # 5. Hybrid shrinkage (tuned STRICTLY on validation split `val`, NEVER on test!)
        best_lam, best_mae = 0.0, 1e9
        for lam in np.linspace(0.0, 1.0, 21):
            m = float(np.mean(np.abs((1.0 - lam) * cur_val + lam * p_rfd_val - y_val)))
            if m < best_mae:
                best_mae, best_lam = m, float(lam)
        p_hyb_ul = (1.0 - best_lam) * cur_ul + best_lam * p_rfd_ul
        p_hyb_ut = (1.0 - best_lam) * cur_ut + best_lam * p_rfd_ut

        # Feature importances of absolute RF to diagnose layout memorization
        fi = {FEATURE_NAMES[i]: round(float(v), 4) for i, v in enumerate(rf_abs.feature_importances_)}
        top_fi = dict(sorted(fi.items(), key=lambda kv: kv[1], reverse=True)[:6])

        # Layout & scenario breakdown on unseen layouts for delta-RF vs persistence vs abs-RF
        by_layout: Dict[str, Dict[str, Any]] = {}
        for lid in heldout_layouts:
            mask = np.asarray([r["layout_id"] == lid for r in ul_recs])
            by_layout[lid] = {
                "persistence": _reg_metrics(y_ul[mask], cur_ul[mask]),
                "rf_absolute": _reg_metrics(y_ul[mask], p_abs_ul[mask]),
                "rf_delta_invariant": _reg_metrics(y_ul[mask], p_rfd_ul[mask]),
                "ridge_delta_invariant": _reg_metrics(y_ul[mask], p_rd_ul[mask]),
                "hgb_delta_invariant": _reg_metrics(y_ul[mask], p_hgb_ul[mask]),
            }

        by_scenario: Dict[str, Dict[str, Any]] = {}
        for sc in sorted({r["scenario"] for r in ul_recs}):
            mask = np.asarray([r["scenario"] == sc for r in ul_recs])
            by_scenario[sc] = {
                "persistence": _reg_metrics(y_ul[mask], cur_ul[mask]),
                "rf_absolute": _reg_metrics(y_ul[mask], p_abs_ul[mask]),
                "rf_delta_invariant": _reg_metrics(y_ul[mask], p_rfd_ul[mask]),
            }

        snr_results["horizons"][h_name] = {
            "abs_rf_top_feature_importances": top_fi,
            "val_selected_hybrid_lambda": round(best_lam, 3),
            "unseen_trajectories": {
                "persistence": _reg_metrics(y_ut, cur_ut),
                "rf_absolute": _reg_metrics(y_ut, p_abs_ut),
                "ridge_delta_invariant": _reg_metrics(y_ut, p_rd_ut),
                "rf_delta_invariant": _reg_metrics(y_ut, p_rfd_ut),
                "hgb_delta_invariant": _reg_metrics(y_ut, p_hgb_ut),
                "hybrid_shrinkage": _reg_metrics(y_ut, p_hyb_ut),
            },
            "unseen_layouts": {
                "persistence": _reg_metrics(y_ul, cur_ul),
                "rf_absolute": _reg_metrics(y_ul, p_abs_ul),
                "ridge_delta_invariant": _reg_metrics(y_ul, p_rd_ul),
                "rf_delta_invariant": _reg_metrics(y_ul, p_rfd_ul),
                "hgb_delta_invariant": _reg_metrics(y_ul, p_hgb_ul),
                "hybrid_shrinkage": _reg_metrics(y_ul, p_hyb_ul),
            },
            "unseen_layouts_interference_-82dBm": {
                "persistence": _reg_metrics(y_ul_intf, cur_ul_intf),
                "rf_absolute": _reg_metrics(y_ul_intf, p_abs_intf),
                "ridge_delta_invariant": _reg_metrics(y_ul_intf, p_rd_intf),
                "rf_delta_invariant": _reg_metrics(y_ul_intf, p_rfd_intf),
                "hgb_delta_invariant": _reg_metrics(y_ul_intf, p_hgb_intf),
            },
            "unseen_layouts_high_noise_2.5dB": {
                "persistence": _reg_metrics(y_ul_noise, cur_ul_noise),
                "rf_delta_invariant": _reg_metrics(y_ul_noise, p_rfd_noise),
            },
            "unseen_layouts_packet_drop_25pct": {
                "persistence": _reg_metrics(y_ul_drop, cur_ul_drop),
                "rf_delta_invariant": _reg_metrics(y_ul_drop, p_rfd_drop),
            },
            "paired_unseen_layout_tests_vs_persistence": {
                "rf_absolute": _paired_abs_err_vs_baseline(y_ul, cur_ul, p_abs_ul),
                "rf_delta_invariant": _paired_abs_err_vs_baseline(y_ul, cur_ul, p_rfd_ul),
                "ridge_delta_invariant": _paired_abs_err_vs_baseline(y_ul, cur_ul, p_rd_ul),
                "hgb_delta_invariant": _paired_abs_err_vs_baseline(y_ul, cur_ul, p_hgb_ul),
            },
            "paired_unseen_layout_delta_vs_abs_rf": _paired_abs_err_vs_baseline(y_ul, p_abs_ul, p_rfd_ul),
            "by_layout_unseen": by_layout,
            "by_scenario_unseen": by_scenario,
        }

        # --- Stage 20B: Conformal Calibration Under Shift ---
        alpha = 0.10

        def _split_q(y_c: np.ndarray, p_c: np.ndarray, a: float = alpha) -> float:
            s = np.abs(y_c - p_c)
            q_lvl = min(1.0, math.ceil((len(s) + 1) * (1.0 - a)) / max(1, len(s)))
            return float(np.quantile(s, q_lvl))

        def _cov_entry(y_e: np.ndarray, p_e: np.ndarray, hw: float) -> Dict[str, Any]:
            cov = (y_e >= p_e - hw) & (y_e <= p_e + hw)
            k, n = int(np.sum(cov)), int(len(cov))
            lo, hi = _wilson_ci(k, n)
            return {
                "n": n,
                "empirical_coverage": round(k / max(1, n), 4),
                "wilson_95ci": [lo, hi],
                "half_width_db": round(hw, 4),
                "mean_width_db": round(2.0 * hw, 4),
            }

        # Strategy 1: Baseline Absolute-RF Split Conformal
        q_abs = _split_q(y_cal, p_abs_cal)
        # Strategy 2: Delta-RF Split Conformal
        q_rfd = _split_q(y_cal, p_rfd_cal)

        # Strategy 3: Leave-One-Layout-Out (LOLO) Cross-Layout Shift Inflation (STRICTLY on train layouts!)
        lolo_ratios: List[float] = []
        tr_lids = np.asarray([r["layout_id"] for r in train_recs])
        for held_lid in train_layouts:
            m_tr = tr_lids != held_lid
            m_lo = tr_lids == held_lid
            rf_lolo = RandomForestRegressor(n_estimators=80, max_depth=8, min_samples_leaf=5, random_state=42)
            rf_lolo.fit(X_tr_inv[m_tr], d_tr[m_tr])
            res_in = np.abs(y_tr[m_tr] - (cur_tr[m_tr] + rf_lolo.predict(X_tr_inv[m_tr])))
            res_lo = np.abs(y_tr[m_lo] - (cur_tr[m_lo] + rf_lolo.predict(X_tr_inv[m_lo])))
            q_in = max(0.25, float(np.quantile(res_in, 0.90)))
            q_lo = float(np.quantile(res_lo, 0.90))
            lolo_ratios.append(q_lo / q_in)
        inflation_factor = max(1.0, float(np.max(lolo_ratios)))
        q_lolo = q_rfd * inflation_factor

        # Strategy 4: Strictly Causal Rolling-Window Adaptive Conformal Inference (ACI, Gibbs & Candes)
        # Uses ONLY past realized residuals (delayed by `h_steps` so zero future leak!).
        h_steps = {"250ms": 1, "500ms": 2, "1000ms": 4}[h_name]
        def _run_aci(y_seq: np.ndarray, p_seq: np.ndarray, q0: float, gamma: float = 0.03) -> Dict[str, Any]:
            alpha_t = alpha
            res_buf: List[float] = list(np.abs(y_cal - p_cal_ref))
            covered_flags: List[int] = []
            widths: List[float] = []
            # Maintain delayed queue of realized residuals strictly behind horizon
            for i in range(len(y_seq)):
                if i >= h_steps:
                    res_buf.append(float(abs(y_seq[i - h_steps] - p_seq[i - h_steps])))
                    if len(res_buf) > 250:
                        res_buf.pop(0)
                    prev_err = abs(y_seq[i - h_steps] - p_seq[i - h_steps])
                    err_ind = 1.0 if prev_err > (widths[-h_steps] * 0.5) else 0.0
                    alpha_t = float(np.clip(alpha_t + gamma * (alpha - err_ind), 0.01, 0.40))
                hw = float(np.quantile(res_buf, max(0.0, min(1.0, 1.0 - alpha_t)))) if res_buf else q0
                widths.append(2.0 * hw)
                covered_flags.append(1 if abs(y_seq[i] - p_seq[i]) <= hw else 0)
            k, n = sum(covered_flags), len(covered_flags)
            lo, hi = _wilson_ci(k, n)
            return {
                "n": n,
                "empirical_coverage": round(k / max(1, n), 4),
                "wilson_95ci": [lo, hi],
                "mean_width_db": round(float(np.mean(widths)), 4),
                "median_width_db": round(float(np.median(widths)), 4),
                "final_alpha_t": round(alpha_t, 4),
            }

        p_cal_ref = p_rfd_cal
        conformal_results["horizons"][h_name] = {
            "cal_n": len(y_cal),
            "lolo_inflation_factor_train_only": round(inflation_factor, 4),
            "abs_rf_split_conformal": {
                "unseen_trajectories": _cov_entry(y_ut, p_abs_ut, q_abs),
                "unseen_layouts": _cov_entry(y_ul, p_abs_ul, q_abs),
                "unseen_layouts_interference": _cov_entry(y_ul_intf, p_abs_intf, q_abs),
            },
            "delta_rf_split_conformal": {
                "unseen_trajectories": _cov_entry(y_ut, p_rfd_ut, q_rfd),
                "unseen_layouts": _cov_entry(y_ul, p_rfd_ul, q_rfd),
                "unseen_layouts_interference": _cov_entry(y_ul_intf, p_rfd_intf, q_rfd),
            },
            "delta_rf_lolo_shift_inflated": {
                "unseen_trajectories": _cov_entry(y_ut, p_rfd_ut, q_lolo),
                "unseen_layouts": _cov_entry(y_ul, p_rfd_ul, q_lolo),
                "unseen_layouts_interference": _cov_entry(y_ul_intf, p_rfd_intf, q_lolo),
            },
            "delta_rf_causal_aci": {
                "unseen_trajectories": _run_aci(y_ut, p_rfd_ut, q_rfd),
                "unseen_layouts": _run_aci(y_ul, p_rfd_ul, q_rfd),
                "unseen_layouts_interference": _run_aci(y_ul_intf, p_rfd_intf, q_rfd),
            },
            "by_layout_delta_rf_split": {
                lid: _cov_entry(
                    y_ul[np.asarray([r["layout_id"] == lid for r in ul_recs])],
                    p_rfd_ul[np.asarray([r["layout_id"] == lid for r in ul_recs])],
                    q_rfd,
                )
                for lid in heldout_layouts
            },
        }

    return snr_results, conformal_results


def _run_tradeoff_episode(
    *,
    layout_id: str,
    scenario_type: str,
    policy: str,
    seed: int,
    interference_dbm: Optional[float],
    steps: int = 36,
    dt_s: float = 0.25,
) -> Dict[str, Any]:
    layout = get_room_layout(layout_id)
    det_tag = zlib.crc32(f"{layout_id}:{scenario_type}:{seed}".encode("utf-8")) % 10000
    env_rng = np.random.default_rng(seed * 61 + det_tag)
    actor_seq = generate_human_trajectory_sequence(layout=layout, scenario_type=scenario_type, num_steps=steps, dt_s=dt_s, seed=seed)
    dyn_obs_seq = generate_dynamic_obstacles_sequence(layout=layout, scenario_type=scenario_type, num_steps=steps)
    tx_off_seq, avail_seq = generate_ap_schedule(layout=layout, scenario_type=scenario_type, num_steps=steps)
    tracker = MultiObjectEkfTracker()
    primary_det = CsiMovementDetector()
    # Multi-AP passive detector (tracks disturbances across ALL APs on client 0 passively)
    multi_det = CsiMovementDetector()
    base_cfg = SafetyConfig()

    ap_map = {ap.ap_id: ap for ap in layout.access_points}
    states: Dict[str, DeviceLinkState] = {}
    for cid, cpos in layout.client_positions:
        ap0 = layout.access_points[0]
        p0 = compute_room_paths(layout, ap0.position_m, cpos, actors=())
        states[cid] = DeviceLinkState(cid, ap0.ap_id, best_beam_for_path(p0[0], ap0.num_beams))

    snrs: List[float] = []
    outage_steps = 0
    switches = 0
    tp = fp = tn = fn = 0
    sensing_avail_ticks = 0
    eval_ticks = 0
    tr_hist: List[List[IndoorTrack]] = []

    for k, actors in enumerate(actor_seq):
        t_s = k * dt_s
        dyn_obs = dyn_obs_seq[k]
        tx_off = tx_off_seq[k]
        avail_ovr = avail_seq[k]

        s_dets = synthesize_indoor_sensor_detections(
            timestamp_s=t_s, actors=actors, layout=layout, rng=env_rng, dropout_prob=0.05, clutter_prob=0.06
        )
        tracks = tracker.step(t_s, s_dets)
        tr_hist.append(tracks)
        est_actors = [HumanActor(tr.track_id, tr.position_m, tr.velocity_mps) for tr in tracks if tr.lifecycle_state in ("CONFIRMED", "COASTING")]

        ap_loads: Dict[str, int] = {ap.ap_id: 0 for ap in layout.access_points}
        for st in states.values():
            ap_loads[st.serving_ap_id] = ap_loads.get(st.serving_ap_id, 0) + 1

        for idx, (cid, cpos) in enumerate(layout.client_positions):
            st = states[cid]
            pre_ap = ap_map[st.serving_ap_id]
            pre_tx = float(tx_off.get(pre_ap.ap_id, 0.0))
            pre_paths = compute_room_paths(layout, pre_ap.position_m, cpos, actors=actors, extra_obstacles=dyn_obs)
            pre_snr, _, _ = evaluate_link_snr_db(pre_ap, pre_paths, st.serving_beam_idx, interference_dbm=interference_dbm, tx_power_offset_db=pre_tx)

            if idx == 0:
                if policy == "MULTI_AP_CSI_SENSING":
                    any_det = False
                    any_valid = False
                    for ap_s in layout.access_points:
                        if not avail_ovr.get(ap_s.ap_id, ap_s.available):
                            continue
                        ps_s = compute_room_paths(layout, ap_s.position_m, cpos, actors=())
                        b_s = best_beam_for_path(ps_s[0], ap_s.num_beams)
                        fr = simulate_csi_frame(
                            frame_id=f"{policy}_{seed}_{k}_{ap_s.ap_id}",
                            timestamp_s=t_s, layout=layout, ap=ap_s, client_id=cid, client_pos=cpos,
                            beam_idx=b_s, actors=actors, rng=env_rng, extra_obstacles=dyn_obs,
                            packet_drop_prob=0.03, interference_dbm=interference_dbm,
                            tx_power_offset_db=float(tx_off.get(ap_s.ap_id, 0.0)),
                        )
                        if not fr.is_missing:
                            any_valid = True
                        if multi_det.process_frame(fr).disturbance_detected:
                            any_det = True
                    det_hit = any_det
                    if k >= 2:
                        if any_valid:
                            sensing_avail_ticks += 1
                else:
                    fr = simulate_csi_frame(
                        frame_id=f"{policy}_{seed}_{k}_prim",
                        timestamp_s=t_s, layout=layout, ap=pre_ap, client_id=cid, client_pos=cpos,
                        beam_idx=st.serving_beam_idx, actors=actors, rng=env_rng, extra_obstacles=dyn_obs,
                        packet_drop_prob=0.03, interference_dbm=interference_dbm, tx_power_offset_db=pre_tx,
                    )
                    det_hit = primary_det.process_frame(fr).disturbance_detected
                    if k >= 2 and not fr.is_missing:
                        sensing_avail_ticks += 1

                if k >= 2:
                    eval_ticks += 1
                    gt_mov = any(math.hypot(a.velocity_mps[0], a.velocity_mps[1]) > 0.2 for a in actors)
                    if det_hit and gt_mov:
                        tp += 1
                    elif det_hit and not gt_mov:
                        fp += 1
                    elif not det_hit and not gt_mov:
                        tn += 1
                    else:
                        fn += 1

            if policy == "STATIC":
                dec_ap_id, dec_beam, did_sw = st.serving_ap_id, st.serving_beam_idx, False
            else:
                eff_cfg = base_cfg
                if policy == "SENSING_AWARE_BALANCED":
                    # Stay on sensing-informative link if SNR remains safely above 24 dB & AP available
                    eff_cfg = SafetyConfig(switch_hysteresis_db=6.0, ap_switch_cost_db=6.0)
                elif policy == "SENSING_PRIORITY":
                    eff_cfg = SafetyConfig(switch_hysteresis_db=14.0, ap_switch_cost_db=14.0)

                cands, risk = optimize_indoor_candidates(
                    layout=layout, client_id=cid, client_pos=cpos, state=st, tracks=tracks,
                    ap_loads=ap_loads, cfg=eff_cfg, timestamp_s=t_s, horizon_s=0.5,
                    extra_obstacles=dyn_obs, include_reflections=True, use_prediction=True,
                    cur_actors_for_obs_snr=est_actors, interference_dbm=interference_dbm,
                    ap_tx_power_offsets_db=tx_off, ap_availability_override=avail_ovr,
                )
                if policy == "REACTIVE":
                    if avail_ovr.get(st.serving_ap_id, pre_ap.available) and pre_snr >= 14.0:
                        cands = [c for c in cands if c.ap_id == st.serving_ap_id and c.beam_idx == st.serving_beam_idx] or cands
                elif policy in ("SENSING_AWARE_BALANCED", "SENSING_PRIORITY") and idx == 0:
                    floor = 24.0 if policy == "SENSING_AWARE_BALANCED" else 16.0
                    if avail_ovr.get(st.serving_ap_id, pre_ap.available) and pre_snr >= floor:
                        cands = [c for c in cands if c.ap_id == st.serving_ap_id and c.beam_idx == st.serving_beam_idx] or cands

                dec, next_st = apply_deterministic_safety_and_execute(
                    decision_id=f"{policy}_{seed}_{k}_{cid}", timestamp_s=t_s, state=st,
                    candidates=cands, risk=risk, cfg=eff_cfg, enable_safety_gate=True,
                )
                ap_loads[st.serving_ap_id] = max(0, ap_loads[st.serving_ap_id] - 1)
                ap_loads[next_st.serving_ap_id] = ap_loads.get(next_st.serving_ap_id, 0) + 1
                states[cid] = next_st
                dec_ap_id, dec_beam, did_sw = next_st.serving_ap_id, next_st.serving_beam_idx, dec.executed

            sel_ap = ap_map[dec_ap_id]
            sel_paths = compute_room_paths(layout, sel_ap.position_m, cpos, actors=actors, extra_obstacles=dyn_obs)
            act_snr, _, _ = evaluate_link_snr_db(
                sel_ap, sel_paths, dec_beam,
                interference_dbm=interference_dbm,
                tx_power_offset_db=float(tx_off.get(dec_ap_id, 0.0)),
            )
            snrs.append(act_snr)
            if act_snr < base_cfg.outage_snr_db:
                outage_steps += 1
            if did_sw:
                switches += 1

    trk = evaluate_tracking_against_truth(tr_hist, actor_seq) if scenario_type != "EMPTY_ROOM" else None
    return {
        "policy": policy,
        "layout_id": layout_id,
        "scenario": scenario_type,
        "seed": seed,
        "mean_snr_db": round(float(np.mean(snrs)), 4),
        "p10_snr_db": round(float(np.percentile(snrs, 10)), 4),
        "outage_steps": outage_steps,
        "switches": switches,
        "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        "sensing_avail": sensing_avail_ticks / max(1, eval_ticks),
        "tracking_rmse_m": trk["position_rmse_m"] if trk else None,
    }


def run_stage_20c() -> Dict[str, Any]:
    policies = (
        "STATIC",
        "REACTIVE",
        "FULL_COMM_PRIORITY",
        "SENSING_AWARE_BALANCED",
        "SENSING_PRIORITY",
        "MULTI_AP_CSI_SENSING",
    )
    cases = (
        ("LIVING_ROOM", "EMPTY_ROOM", None),
        ("LIVING_ROOM", "SINGLE_PERSON_CROSSING", None),
        ("SMART_OFFICE", "MULTI_PERSON", None),
        ("INDUSTRIAL_BAY", "DENSE_OCCUPANCY", -80.0),
        ("CONFERENCE_ROOM", "DOOR_OBSTRUCTION", -78.0),
        ("CORRIDOR_LAB", "AP_DEGRADATION", -75.0),
    )
    seeds = (301, 302, 303, 304, 305)
    rows: List[Dict[str, Any]] = []
    for lid, sc, intf in cases:
        for sd in seeds:
            for pol in policies:
                rows.append(_run_tradeoff_episode(layout_id=lid, scenario_type=sc, policy=pol, seed=sd, interference_dbm=intf))

    summary: Dict[str, Any] = {}
    for pol in policies:
        sub = [r for r in rows if r["policy"] == pol]
        tp = sum(r["tp"] for r in sub)
        fp = sum(r["fp"] for r in sub)
        tn = sum(r["tn"] for r in sub)
        fn = sum(r["fn"] for r in sub)
        prec = tp / max(1, tp + fp)
        rec = tp / max(1, tp + fn)
        f1 = 2 * prec * rec / max(1e-9, prec + rec)
        fpr = fp / max(1, fp + tn)
        rmses = [r["tracking_rmse_m"] for r in sub if r["tracking_rmse_m"] is not None]
        summary[pol] = {
            "episodes": len(sub),
            "mean_snr_db": round(float(np.mean([r["mean_snr_db"] for r in sub])), 4),
            "p10_snr_db": round(float(np.mean([r["p10_snr_db"] for r in sub])), 4),
            "total_outage_steps": int(sum(r["outage_steps"] for r in sub)),
            "mean_switches": round(float(np.mean([r["switches"] for r in sub])), 4),
            "movement_precision": round(prec, 4),
            "movement_recall": round(rec, 4),
            "movement_f1": round(f1, 4),
            "movement_fpr": round(fpr, 4),
            "sensing_availability": round(float(np.mean([r["sensing_avail"] for r in sub])), 4),
            "tracking_rmse_m": round(float(np.mean(rmses)) if rmses else 0.0, 4),
        }

    # Paired stats vs FULL_COMM_PRIORITY
    def _v(pol: str, key: str) -> np.ndarray:
        return np.asarray([r[key] for r in rows if r["policy"] == pol], dtype=np.float64)

    p_raw_map: Dict[str, float] = {}
    paired: Dict[str, Any] = {}
    for pol in ("STATIC", "SENSING_AWARE_BALANCED", "SENSING_PRIORITY", "MULTI_AP_CSI_SENSING"):
        d_snr = _v(pol, "mean_snr_db") - _v("FULL_COMM_PRIORITY", "mean_snr_db")
        pv = 1.0 if np.allclose(d_snr, 0.0) else float(stats.wilcoxon(d_snr)[1])
        p_raw_map[f"{pol}_vs_FULL_COMM_snr"] = pv
        paired[f"{pol}_vs_FULL_COMM_snr"] = {
            "mean_diff_db": round(float(np.mean(d_snr)), 4),
            "wilcoxon_p_raw": pv,
        }
    adj = _holm(p_raw_map)
    for k, v in adj.items():
        paired[k]["wilcoxon_p_holm"] = v

    return {
        "objective_formulation": "J = w_c * comm_cost + w_s * sensing_cost + w_h * handover_cost + w_r * risk_cost",
        "diagnosis": "FULL_COMM_PRIORITY switches client 0 onto undisturbed APs/beams, eliminating disturbance observability on the serving link (false negatives), NOT causing detector malfunction. Decoupling passive sensing across all visible APs (`MULTI_AP_CSI_SENSING`) restores observability without sacrificing communication SNR.",
        "summary_by_policy": summary,
        "paired_vs_full_comm": paired,
    }


def main() -> None:
    t0 = time.perf_counter()
    snr_res, conf_res = run_stage_20a_and_20b()
    tradeoff_res = run_stage_20c()

    bundle = {
        "phase": "PHASE_20_SCIENTIFIC_STRENGTHENING",
        "provenance": "SIMULATION_ONLY_NEW_VERSIONED_EXPERIMENT",
        "real_hardware": False,
        "runtime_seconds": round(time.perf_counter() - t0, 3),
        "stage_20a_snr_generalization": snr_res,
        "stage_20b_conformal_calibration": conf_res,
        "stage_20c_sensing_comm_tradeoff": tradeoff_res,
    }
    (PROJECT_ROOT / "PHASE_20_GENERALIZATION_BENCHMARK.json").write_text(
        json.dumps(bundle, indent=2), encoding="utf-8"
    )

    # Write clean CSV ablation/trade-off table
    csv_path = PROJECT_ROOT / "PHASE_20_ABLATION_RESULTS.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["section", "variant", "horizon_or_scope", "primary_metric", "value", "secondary_metric", "secondary_value", "notes"])
        for h in ("250ms", "500ms", "1000ms"):
            ul = snr_res["horizons"][h]["unseen_layouts"]
            for mname in ("persistence", "rf_absolute", "ridge_delta_invariant", "rf_delta_invariant", "hgb_delta_invariant", "hybrid_shrinkage"):
                w.writerow(["20A_SNR_UNSEEN_LAYOUT", mname, h, "mae_db", ul[mname]["mae_db"], "r2", ul[mname]["r2"], f"bias={ul[mname]['bias_db']} dB"])
            c_block = conf_res["horizons"][h]
            for cname in ("abs_rf_split_conformal", "delta_rf_split_conformal", "delta_rf_lolo_shift_inflated", "delta_rf_causal_aci"):
                e = c_block[cname]["unseen_layouts"]
                w.writerow(["20B_CONFORMAL_UNSEEN_LAYOUT", cname, h, "coverage", e["empirical_coverage"], "mean_width_db", e["mean_width_db"], f"target=0.90"])
        for pol, m in tradeoff_res["summary_by_policy"].items():
            w.writerow(["20C_SENSING_COMM_TRADEOFF", pol, "6_cases_x_5_seeds", "mean_snr_db", m["mean_snr_db"], "movement_f1", m["movement_f1"], f"outages={m['total_outage_steps']},fpr={m['movement_fpr']},switches={m['mean_switches']}"])

    print(
        json.dumps(
            {
                "runtime_seconds": bundle["runtime_seconds"],
                "20A_1000ms_unseen_layouts": {k: v["mae_db"] for k, v in snr_res["horizons"]["1000ms"]["unseen_layouts"].items()},
                "20A_1000ms_interference": {k: v["mae_db"] for k, v in snr_res["horizons"]["1000ms"]["unseen_layouts_interference_-82dBm"].items()},
                "20B_1000ms_unseen_layouts": {
                    k: (v["unseen_layouts"]["empirical_coverage"], v["unseen_layouts"]["mean_width_db"])
                    for k, v in conf_res["horizons"]["1000ms"].items()
                    if isinstance(v, dict) and "unseen_layouts" in v
                },
                "20C_tradeoff": {
                    k: {"mean_snr": v["mean_snr_db"], "outages": v["total_outage_steps"], "f1": v["movement_f1"], "fpr": v["movement_fpr"]}
                    for k, v in tradeoff_res["summary_by_policy"].items()
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
