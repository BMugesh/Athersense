"""Phase 7 Predictive vs. Reactive Control Benchmarking, Stress Testing, and Sensitivity Analysis."""

from __future__ import annotations

import copy
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from controller.controller_evaluation import _count_episodes_and_recovery, _snr_to_throughput_proxy_mbps
from controller.predictive_controller import PredictiveController
from controller.reactive_controller import NoInterventionBaseline, ReactiveController
from models.degradation_predictor import predict_with_candidate
from models.feature_engineering import build_causal_dataset
from models.model_registry import load_saved_predictor
from simulation.simulation_config import ControllerConfig, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("phase7_controller_benchmark")


def _evaluate_policy_on_trajectories(
    df: pd.DataFrame,
    beam_snrs_all: np.ndarray,
    gnb_ids: List[str],
    pred_lookup: Dict[tuple, Dict[str, float]],
    policy_name: str,
    ctrl_cfg: ControllerConfig,
    config,
    dt_s: float,
    handover_penalty_db: float = 0.0,
    backup_available: bool = True,
) -> Dict[str, Any]:
    """Run paired step-by-step evaluation of one policy across all trajectories in `df`."""
    history_steps = int(config.ml.history_steps)
    per_traj_rows: List[Dict[str, Any]] = []
    all_snrs: List[float] = []
    all_out: List[bool] = []
    all_deg: List[bool] = []
    all_tp: List[float] = []
    all_lat_ms: List[float] = []
    step_records: List[Dict[str, Any]] = []

    for tid, traj_df in df.groupby("trajectory_id", sort=False):
        tdf = traj_df.sort_values("sample_id").reset_index(drop=True)
        g_idx = tdf["global_row_idx"].to_numpy(dtype=int)
        bsnr_traj = beam_snrs_all[g_idx].copy()
        if not backup_available and bsnr_traj.shape[1] > 1:
            bsnr_traj[:, 1:, :] = -30.0

        n_t = len(tdf)
        if n_t < history_steps + 1:
            continue

        t0_idx = history_steps - 1
        init_beam = int(np.argmax(bsnr_traj[t0_idx, 0]))

        if policy_name == "no_intervention":
            ctrl = NoInterventionBaseline(gnb_ids)
        elif policy_name == "reactive":
            ctrl = ReactiveController(gnb_ids, ctrl_cfg)
        else:
            ctrl = PredictiveController(gnb_ids, ctrl_cfg)
        state = ctrl.link_manager.init_state(0, init_beam)

        t_snrs: List[float] = []
        t_out: List[bool] = []
        t_deg: List[bool] = []
        t_tp: List[float] = []
        false_int = 0
        total_int = 0
        raw_deg = tdf["degradation_label"].to_numpy(dtype=bool)
        prev_gnb = state.serving_gnb_idx

        for t in range(t0_idx, n_t - 1):
            sid = int(tdf.loc[t, "sample_id"])
            ts = float(tdf.loc[t, "timestamp_s"])
            cur_snr = float(bsnr_traj[t, state.serving_gnb_idx, state.serving_beam_idx])
            if handover_penalty_db > 0.0 and state.serving_gnb_idx != prev_gnb:
                cur_snr -= handover_penalty_db
            prev_gnb = state.serving_gnb_idx

            is_out = (not np.isfinite(cur_snr)) or (cur_snr < config.link_budget.snr_outage_threshold_db)
            is_deg = is_out or (cur_snr < config.link_budget.snr_degradation_threshold_db)
            tp = _snr_to_throughput_proxy_mbps(cur_snr, config.bandwidth_hz, config.link_budget.snr_outage_threshold_db)

            t_snrs.append(cur_snr)
            t_out.append(is_out)
            t_deg.append(is_deg)
            t_tp.append(tp)

            pinfo = pred_lookup.get(
                (str(tid), sid),
                {"deg_prob": 0.0, "out_prob": 0.0, "lq_pred": 0.5, "los_loss_prob": 0.0, "pred_snr_db": None},
            )
            cur_iso = float(tdf.loc[t, "snr_proxy_db"]) if np.isfinite(tdf.loc[t, "snr_proxy_db"]) else None
            if policy_name in ("no_intervention", "reactive"):
                dec = ctrl.step(state, t, ts, bsnr_traj[t])
            else:
                dec = ctrl.step(
                    state=state,
                    step_idx=t,
                    timestamp_s=ts,
                    beam_snrs_t=bsnr_traj[t],
                    beam_snrs_prev=bsnr_traj[t - 1] if t > 0 else None,
                    pred_degradation_prob=pinfo["deg_prob"],
                    pred_outage_prob=pinfo["out_prob"],
                    pred_link_quality=pinfo["lq_pred"],
                    pred_los_to_nlos_prob=pinfo["los_loss_prob"],
                    pred_snr_db=pinfo["pred_snr_db"],
                    cur_iso_snr_db=cur_iso,
                )
            all_lat_ms.append(dec.latency_ms)
            if dec.action in ("CHANGE_BEAM", "SWITCH_LINK", "RECOVERY_MODE"):
                total_int += 1
                win_end = min(n_t, t + 3)
                if not np.any(raw_deg[t:win_end]) and cur_snr >= config.link_budget.snr_degradation_threshold_db:
                    false_int += 1

            step_records.append({
                "trajectory_id": str(tid),
                "scenario_id": str(tdf.loc[t, "scenario_id"]),
                "timestamp_s": ts,
                "snr_db": cur_snr,
                "action": dec.action,
                "serving_gnb_id": state.serving_gnb_id,
                "serving_beam_idx": state.serving_beam_idx,
            })

        # Final step
        last_snr = float(bsnr_traj[n_t - 1, state.serving_gnb_idx, state.serving_beam_idx])
        last_out = (not np.isfinite(last_snr)) or (last_snr < config.link_budget.snr_outage_threshold_db)
        last_deg = last_out or (last_snr < config.link_budget.snr_degradation_threshold_db)
        t_snrs.append(last_snr)
        t_out.append(last_out)
        t_deg.append(last_deg)
        t_tp.append(_snr_to_throughput_proxy_mbps(last_snr, config.bandwidth_hz, config.link_budget.snr_outage_threshold_db))

        all_snrs.extend(t_snrs)
        all_out.extend(t_out)
        all_deg.extend(t_deg)
        all_tp.extend(t_tp)

        out_ep = _count_episodes_and_recovery(np.asarray(t_out, dtype=bool), dt_s)
        per_traj_rows.append({
            "trajectory_id": str(tid),
            "scenario_id": str(tdf["scenario_id"].iloc[0]),
            "split": str(tdf["split"].iloc[0]),
            "policy": policy_name,
            "steps": len(t_snrs),
            "outage_duration_s": out_ep["duration_s"],
            "outage_events": out_ep["event_count"],
            "degradation_duration_s": float(np.sum(t_deg) * dt_s),
            "mean_snr_db": float(np.mean(t_snrs)),
            "p10_snr_db": float(np.percentile(t_snrs, 10)),
            "mean_tp_mbps": float(np.mean(t_tp)),
            "beam_switches": int(state.beam_switch_count),
            "gnb_switches": int(state.gnb_switch_count),
            "total_interventions": int(total_int),
            "false_interventions": int(false_int),
        })

    out_stats = _count_episodes_and_recovery(np.asarray(all_out, dtype=bool), dt_s)
    return {
        "policy": policy_name,
        "total_steps": int(len(all_snrs)),
        "outage_duration_s": out_stats["duration_s"],
        "outage_pct": round(100.0 * float(np.mean(all_out)), 3) if all_out else 0.0,
        "outage_events": out_stats["event_count"],
        "mean_recovery_time_s": out_stats["mean_recovery_time_s"],
        "degradation_duration_s": float(np.sum(all_deg) * dt_s),
        "mean_snr_db": float(np.mean(all_snrs)) if all_snrs else 0.0,
        "p10_snr_db": float(np.percentile(all_snrs, 10)) if all_snrs else 0.0,
        "mean_throughput_mbps": float(np.mean(all_tp)) if all_tp else 0.0,
        "beam_switches": sum(r["beam_switches"] for r in per_traj_rows),
        "gnb_switches": sum(r["gnb_switches"] for r in per_traj_rows),
        "false_interventions": sum(r["false_interventions"] for r in per_traj_rows),
        "decision_latency_mean_ms": float(np.mean(all_lat_ms)) if all_lat_ms else 0.0,
        "decision_latency_p95_ms": float(np.percentile(all_lat_ms, 95)) if all_lat_ms else 0.0,
        "per_trajectory": per_traj_rows,
        "step_records": step_records,
    }


def run_phase7_controller_benchmark() -> Dict[str, Any]:
    config = load_config()
    out_dir = PROJECT_ROOT / "controller" / "phase7"
    out_dir.mkdir(parents=True, exist_ok=True)
    plots_dir = out_dir / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)

    csv_p = PROJECT_ROOT / "datasets" / "phase7" / "expanded_dynamic_dataset.csv"
    npz_p = PROJECT_ROOT / "datasets" / "phase7" / "expanded_dynamic_dataset.npz"
    df = pd.read_csv(csv_p)
    npz_d = np.load(npz_p, allow_pickle=False)
    beam_snrs_all = np.asarray(npz_d["beam_snrs_db"], dtype=np.float64)
    gnb_ids = [str(x) for x in npz_d["gnb_ids"]]
    df["global_row_idx"] = np.arange(len(df), dtype=int)
    dt_s = float(config.simulation.default_dt_s)

    # Load Phase 4 predictors and measure end-to-end feature+inference latency
    deg_cand, prep, deg_meta = load_saved_predictor("degradation")
    out_cand, _, _ = load_saved_predictor("outage")
    lq_cand, _, _ = load_saved_predictor("link_quality")
    los_cand, _, _ = load_saved_predictor("los_to_nlos")
    snr_cand, _, _ = load_saved_predictor("future_snr_db")

    t_fe0 = time.perf_counter()
    bundle = build_causal_dataset(
        df,
        history_steps=int(config.ml.history_steps),
        horizon_steps=1,
        tx_pos=config.primary_gnb.position,
        projection_horizon_steps=int(deg_meta.get("horizon_steps", 1)),
    )
    X_tab_s = prep.transform_tabular(bundle.X_tabular)
    X_seq_s = prep.transform_sequence(bundle.X_seq)
    fe_ms_per_step = ((time.perf_counter() - t_fe0) * 1000.0) / max(len(bundle.X_tabular), 1)

    t_inf0 = time.perf_counter()
    _, deg_probs, _ = predict_with_candidate(deg_cand, bundle.X_tabular, X_tab_s, X_seq_s)
    _, out_probs, _ = predict_with_candidate(out_cand, bundle.X_tabular, X_tab_s, X_seq_s)
    lq_preds, _, _ = predict_with_candidate(lq_cand, bundle.X_tabular, X_tab_s, X_seq_s)
    _, los_probs, _ = predict_with_candidate(los_cand, bundle.X_tabular, X_tab_s, X_seq_s)
    snr_preds, _, _ = predict_with_candidate(snr_cand, bundle.X_tabular, X_tab_s, X_seq_s)
    ml_inf_ms_per_step = ((time.perf_counter() - t_inf0) * 1000.0) / max(len(bundle.X_tabular), 1)

    pred_lookup: Dict[tuple, Dict[str, float]] = {}
    for idx_r, mrow in bundle.meta_df.iterrows():
        pred_lookup[(str(mrow["trajectory_id"]), int(mrow["sample_id"]))] = {
            "deg_prob": float(deg_probs[idx_r]) if deg_probs is not None else 0.0,
            "out_prob": float(out_probs[idx_r]) if out_probs is not None else 0.0,
            "lq_pred": float(lq_preds[idx_r]),
            "los_loss_prob": float(los_probs[idx_r]) if los_probs is not None else 0.0,
            "pred_snr_db": float(snr_preds[idx_r]),
        }

    # 1. Main paired comparison across all 16 expanded trajectories (and held-out test subset)
    comp_rows = []
    scenario_rows = []
    main_results: Dict[str, Any] = {}
    for subset_name, sub_df in (("all_16_trajectories", df), ("held_out_test_7_trajectories", df[df["split"] == "test"])):
        main_results[subset_name] = {}
        for pol in ("no_intervention", "reactive", "predictive"):
            res = _evaluate_policy_on_trajectories(
                sub_df, beam_snrs_all, gnb_ids, pred_lookup, pol, config.controller, config, dt_s
            )
            res["end_to_end_latency_ms"] = round(fe_ms_per_step + ml_inf_ms_per_step + res["decision_latency_mean_ms"], 4)
            main_results[subset_name][pol] = {k: v for k, v in res.items() if k not in ("per_trajectory", "step_records")}
            comp_rows.append({"subset": subset_name, **main_results[subset_name][pol]})
            if subset_name == "all_16_trajectories":
                scenario_rows.extend(res["per_trajectory"])

    pd.DataFrame(comp_rows).to_csv(out_dir / "controller_comparison.csv", index=False)
    scen_df = pd.DataFrame(scenario_rows)
    scen_df.to_csv(out_dir / "scenario_results.csv", index=False)

    # Paired improvement stats (Predictive vs Reactive across all 16 trajectories)
    piv = scen_df.pivot(index="trajectory_id", columns="policy", values=["mean_snr_db", "outage_duration_s", "mean_tp_mbps"])
    snr_diff = (piv["mean_snr_db"]["predictive"] - piv["mean_snr_db"]["reactive"]).to_numpy()
    out_diff = (piv["outage_duration_s"]["predictive"] - piv["outage_duration_s"]["reactive"]).to_numpy()
    tp_diff = (piv["mean_tp_mbps"]["predictive"] - piv["mean_tp_mbps"]["reactive"]).to_numpy()
    paired_stats = {
        "n_trajectories": int(len(snr_diff)),
        "snr_diff_pred_minus_react_mean_db": round(float(np.mean(snr_diff)), 4),
        "snr_diff_std_db": round(float(np.std(snr_diff, ddof=1)), 4),
        "predictive_wins_snr_count": int(np.sum(snr_diff > 0.05)),
        "reactive_wins_snr_count": int(np.sum(snr_diff < -0.05)),
        "outage_diff_mean_s": round(float(np.mean(out_diff)), 4),
        "tp_diff_mean_mbps": round(float(np.mean(tp_diff)), 4),
    }

    # 2. Stress tests: (a) backup gNB unavailable, (b) 3 dB handover interruption penalty
    stress_results = {}
    for stress_name, kwargs in (
        ("backup_unavailable", {"backup_available": False, "handover_penalty_db": 0.0}),
        ("handover_penalty_3dB", {"backup_available": True, "handover_penalty_db": 3.0}),
    ):
        stress_results[stress_name] = {}
        for pol in ("reactive", "predictive"):
            r = _evaluate_policy_on_trajectories(df, beam_snrs_all, gnb_ids, pred_lookup, pol, config.controller, config, dt_s, **kwargs)
            stress_results[stress_name][pol] = {k: v for k, v in r.items() if k not in ("per_trajectory", "step_records")}

    # 3. Threshold sensitivity sweep for PredictiveController
    thresh_rows = []
    for p_thr in (0.25, 0.35, 0.45, 0.55, 0.65, 0.75):
        cfg_t = copy.deepcopy(config.controller)
        cfg_t.degradation_prob_threshold = p_thr
        r = _evaluate_policy_on_trajectories(df, beam_snrs_all, gnb_ids, pred_lookup, "predictive", cfg_t, config, dt_s)
        thresh_rows.append({
            "degradation_prob_threshold": p_thr,
            "outage_duration_s": r["outage_duration_s"],
            "mean_snr_db": round(r["mean_snr_db"], 4),
            "mean_throughput_mbps": round(r["mean_throughput_mbps"], 2),
            "beam_switches": r["beam_switches"],
            "gnb_switches": r["gnb_switches"],
            "false_interventions": r["false_interventions"],
        })
    thresh_df = pd.DataFrame(thresh_rows)
    thresh_df.to_csv(out_dir / "threshold_sensitivity.csv", index=False)

    # 4. Comparative plots
    plots_saved: List[str] = []
    # Plot 1: SNR & Outage comparison
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    pols = ["no_intervention", "reactive", "predictive"]
    m_all = main_results["all_16_trajectories"]
    axes[0].bar(pols, [m_all[p]["mean_snr_db"] for p in pols], color=["#64748b", "#f59e0b", "#10b981"])
    axes[0].set_ylabel("Mean SNR (dB)")
    axes[0].set_title("Phase 7 Mean SNR Across 16 Trajectories")
    axes[0].grid(True, axis="y", alpha=0.25)

    axes[1].bar(pols, [m_all[p]["outage_duration_s"] for p in pols], color=["#64748b", "#f59e0b", "#10b981"])
    axes[1].set_ylabel("Total Outage Duration (s)")
    axes[1].set_title("Phase 7 Total Outage Duration (16 Trajectories)")
    axes[1].grid(True, axis="y", alpha=0.25)
    p1 = plots_dir / "phase7_controller_snr_outage.png"
    fig.tight_layout()
    fig.savefig(p1, dpi=180)
    plt.close(fig)
    plots_saved.append(str(p1))

    # Plot 2: Threshold sensitivity
    fig, ax1 = plt.subplots(figsize=(9, 4.5))
    ax1.plot(thresh_df["degradation_prob_threshold"], thresh_df["mean_snr_db"], "o-", color="#2563eb", label="Mean SNR (dB)")
    ax1.set_xlabel("Degradation Probability Threshold")
    ax1.set_ylabel("Mean SNR (dB)", color="#2563eb")
    ax2 = ax1.twinx()
    ax2.plot(thresh_df["degradation_prob_threshold"], thresh_df["false_interventions"], "s--", color="#dc2626", label="False Interventions")
    ax2.set_ylabel("False Interventions", color="#dc2626")
    ax1.set_title("Phase 7 Predictive Control Threshold Sensitivity")
    ax1.grid(True, alpha=0.25)
    p2 = plots_dir / "phase7_threshold_sensitivity.png"
    fig.tight_layout()
    fig.savefig(p2, dpi=180)
    plt.close(fig)
    plots_saved.append(str(p2))

    report = {
        "latency_breakdown_ms": {
            "feature_extraction_per_step_ms": round(fe_ms_per_step, 4),
            "ml_inference_per_step_ms": round(ml_inf_ms_per_step, 4),
            "predictive_decision_only_ms": round(main_results["all_16_trajectories"]["predictive"]["decision_latency_mean_ms"], 4),
            "end_to_end_step_ms": round(fe_ms_per_step + ml_inf_ms_per_step + main_results["all_16_trajectories"]["predictive"]["decision_latency_mean_ms"], 4),
        },
        "main_comparison": main_results,
        "paired_statistics_all_16": paired_stats,
        "stress_tests": stress_results,
        "threshold_sensitivity": thresh_rows,
        "plots_saved": plots_saved,
    }
    with (out_dir / "controller_benchmark_report.json").open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    logger.info("Phase 7 controller benchmark complete -> %s", out_dir)
    return report


if __name__ == "__main__":
    run_phase7_controller_benchmark()
