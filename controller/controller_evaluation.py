"""Comparative evaluation of No Intervention, Reactive, and Predictive controllers on Sionna RT channels."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any, Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from controller.predictive_controller import PredictiveController
from controller.reactive_controller import NoInterventionBaseline, ReactiveController
from models.degradation_predictor import predict_with_candidate
from models.feature_engineering import build_causal_dataset
from models.model_registry import load_saved_predictor
from simulation.simulation_config import AetherSenseConfig, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("controller_evaluation")


def _snr_to_throughput_proxy_mbps(snr_db: float, bandwidth_hz: float, outage_thresh_db: float) -> float:
    """Bounded Shannon spectral efficiency proxy (max 6 bps/Hz, 0 during outage)."""
    if not np.isfinite(snr_db) or snr_db < outage_thresh_db:
        return 0.0
    snr_lin = 10.0 ** (snr_db / 10.0)
    se = min(6.0, 0.75 * float(np.log2(1.0 + snr_lin)))
    return float((bandwidth_hz * se) / 1e6)


def _count_episodes_and_recovery(flags: np.ndarray, dt_s: float) -> Dict[str, float]:
    episodes = 0
    recovery_times: List[float] = []
    in_ep = False
    ep_len = 0
    for f in flags:
        if f and not in_ep:
            in_ep = True
            episodes += 1
            ep_len = 1
        elif f and in_ep:
            ep_len += 1
        elif not f and in_ep:
            in_ep = False
            recovery_times.append(ep_len * dt_s)
    if in_ep:
        recovery_times.append(ep_len * dt_s)
    return {
        "event_count": int(episodes),
        "duration_s": float(np.sum(flags) * dt_s),
        "mean_recovery_time_s": float(np.mean(recovery_times)) if recovery_times else 0.0,
    }


def run_controller_comparison(
    dataset_csv: Path | None = None,
    dataset_npz: Path | None = None,
    config_path: Path | None = None,
    split_filter: str | None = "test",
    out_dir: Path | None = None,
) -> Dict[str, Any]:
    """Run fair step-by-step evaluation of all three controllers on Sionna RT beam channels."""
    config = load_config(config_path)
    csv_p = dataset_csv or (PROJECT_ROOT / "datasets" / "dynamic_drone_channel_dataset.csv")
    npz_p = dataset_npz or (PROJECT_ROOT / "datasets" / "dynamic_drone_channel_dataset.npz")
    out_path_dir = out_dir or (PROJECT_ROOT / "controller" / "evaluation")
    out_path_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(csv_p)
    npz_data = np.load(npz_p, allow_pickle=False)
    beam_snrs_all = np.asarray(npz_data["beam_snrs_db"], dtype=np.float64)
    gnb_ids = [str(x) for x in npz_data["gnb_ids"]]

    if len(df) != len(beam_snrs_all):
        raise RuntimeError("Dataset CSV and NPZ sample lengths do not match.")

    df["global_row_idx"] = np.arange(len(df), dtype=int)

    # Load trained Phase 4 models
    deg_cand, prep, deg_meta = load_saved_predictor("degradation")
    out_cand, _, out_meta = load_saved_predictor("outage")
    lq_cand, _, _ = load_saved_predictor("link_quality")
    los_cand, _, _ = load_saved_predictor("los_to_nlos")
    snr_cand, _, _ = load_saved_predictor("future_snr_db")

    if split_filter and split_filter in set(df["split"].unique()):
        eval_df = df[df["split"] == split_filter].copy()
    else:
        eval_df = df.copy()

    history_steps = int(config.ml.history_steps)
    horizon_steps = int(deg_meta["horizon_steps"])
    ts_list = [float(np.median(np.diff(g["timestamp_s"].to_numpy()))) for _, g in eval_df.groupby("trajectory_id") if len(g) > 1]
    dt_s = float(np.median(ts_list)) if ts_list else 0.25

    # Build causal ML inputs for evaluation trajectories
    # Note: to evaluate step-by-step starting from t = history_steps - 1 up to N - 2,
    # we build causal windows with horizon_steps=1 so the last causal step t = N-2 maps cleanly!
    bundle = build_causal_dataset(
        eval_df,
        history_steps=history_steps,
        horizon_steps=1,
        tx_pos=config.primary_gnb.position,
    )
    X_tab_scaled = prep.transform_tabular(bundle.X_tabular)
    X_seq_scaled = prep.transform_sequence(bundle.X_seq)

    _, deg_probs, _ = predict_with_candidate(deg_cand, bundle.X_tabular, X_tab_scaled, X_seq_scaled)
    _, out_probs, _ = predict_with_candidate(out_cand, bundle.X_tabular, X_tab_scaled, X_seq_scaled)
    lq_preds, _, _ = predict_with_candidate(lq_cand, bundle.X_tabular, X_tab_scaled, X_seq_scaled)
    _, los_probs, _ = predict_with_candidate(los_cand, bundle.X_tabular, X_tab_scaled, X_seq_scaled)
    snr_preds, _, _ = predict_with_candidate(snr_cand, bundle.X_tabular, X_tab_scaled, X_seq_scaled)
    if deg_probs is None:
        deg_probs = np.zeros(len(bundle.X_tabular), dtype=float)
    if out_probs is None:
        out_probs = np.zeros(len(bundle.X_tabular), dtype=float)
    if los_probs is None:
        los_probs = np.zeros(len(bundle.X_tabular), dtype=float)

    # Index ML predictions by (trajectory_id, sample_id)
    pred_lookup: Dict[tuple, Dict[str, float]] = {}
    for idx_row, mrow in bundle.meta_df.iterrows():
        pred_lookup[(str(mrow["trajectory_id"]), int(mrow["sample_id"]))] = {
            "deg_prob": float(deg_probs[idx_row]),
            "out_prob": float(out_probs[idx_row]),
            "lq_pred": float(lq_preds[idx_row]),
            "los_loss_prob": float(los_probs[idx_row]),
            "pred_snr_db": float(snr_preds[idx_row]),
        }

    policies = ["no_intervention", "reactive", "predictive"]
    policy_metrics: Dict[str, Dict[str, Any]] = {}
    step_traces: Dict[str, List[Dict[str, Any]]] = {p: [] for p in policies}

    for policy_name in policies:
        all_snrs: List[float] = []
        all_outage: List[bool] = []
        all_deg: List[bool] = []
        all_tp: List[float] = []
        all_lat_ms: List[float] = []
        total_beam_switches = 0
        total_gnb_switches = 0
        total_interventions = 0
        false_interventions = 0
        detected_deg_events = 0
        missed_deg_events = 0
        lead_times: List[float] = []

        for tid, traj_df in eval_df.groupby("trajectory_id", sort=False):
            tdf = traj_df.sort_values("sample_id").reset_index(drop=True)
            g_indices = tdf["global_row_idx"].to_numpy(dtype=int)
            beam_snrs_traj = beam_snrs_all[g_indices]  # (T, n_gnbs, n_beams)
            n_t = len(tdf)
            if n_t < history_steps + 1:
                continue

            # All policies start from identical initial state at t = history_steps - 1
            t0_idx = history_steps - 1
            init_beam = int(np.argmax(beam_snrs_traj[t0_idx, 0]))

            if policy_name == "no_intervention":
                ctrl = NoInterventionBaseline(gnb_ids)
                state = ctrl.link_manager.init_state(0, init_beam)
            elif policy_name == "reactive":
                ctrl = ReactiveController(gnb_ids, config.controller)
                state = ctrl.link_manager.init_state(0, init_beam)
            else:
                ctrl = PredictiveController(gnb_ids, config.controller)
                state = ctrl.link_manager.init_state(0, init_beam)

            traj_snrs: List[float] = []
            traj_intervene_steps: List[int] = []
            raw_deg_flags = tdf["degradation_label"].to_numpy(dtype=bool)

            for t in range(t0_idx, n_t - 1):
                sid = int(tdf.loc[t, "sample_id"])
                ts = float(tdf.loc[t, "timestamp_s"])

                # Measured SNR on currently active (gnb, beam) at step t
                cur_snr = float(beam_snrs_traj[t, state.serving_gnb_idx, state.serving_beam_idx])
                is_out = (not np.isfinite(cur_snr)) or (cur_snr < config.link_budget.snr_outage_threshold_db)
                is_deg = is_out or (cur_snr < config.link_budget.snr_degradation_threshold_db)
                tp_mbps = _snr_to_throughput_proxy_mbps(
                    cur_snr, config.bandwidth_hz, config.link_budget.snr_outage_threshold_db
                )

                all_snrs.append(cur_snr)
                all_outage.append(is_out)
                all_deg.append(is_deg)
                all_tp.append(tp_mbps)
                traj_snrs.append(cur_snr)

                # Controller decides action at t -> executed for t+1
                pinfo = pred_lookup.get(
                    (str(tid), sid),
                    {"deg_prob": 0.0, "out_prob": 0.0, "lq_pred": 0.5, "los_loss_prob": 0.0, "pred_snr_db": None},
                )
                cur_iso_snr = float(tdf.loc[t, "snr_proxy_db"]) if np.isfinite(tdf.loc[t, "snr_proxy_db"]) else None
                if policy_name == "no_intervention":
                    decision = ctrl.step(state, t, ts, beam_snrs_traj[t])
                elif policy_name == "reactive":
                    decision = ctrl.step(state, t, ts, beam_snrs_traj[t])
                else:
                    decision = ctrl.step(
                        state=state,
                        step_idx=t,
                        timestamp_s=ts,
                        beam_snrs_t=beam_snrs_traj[t],
                        beam_snrs_prev=beam_snrs_traj[t - 1] if t > 0 else None,
                        pred_degradation_prob=pinfo["deg_prob"],
                        pred_outage_prob=pinfo["out_prob"],
                        pred_link_quality=pinfo["lq_pred"],
                        pred_los_to_nlos_prob=pinfo["los_loss_prob"],
                        pred_snr_db=pinfo["pred_snr_db"],
                        cur_iso_snr_db=cur_iso_snr,
                    )

                all_lat_ms.append(decision.latency_ms)
                intervened = decision.action in ("CHANGE_BEAM", "SWITCH_LINK", "RECOVERY_MODE")
                if intervened:
                    total_interventions += 1
                    traj_intervene_steps.append(t)
                    # Check if a baseline primary degradation occurs in [t, t + horizon_steps + 1]
                    win_end = min(n_t, t + horizon_steps + 2)
                    if not np.any(raw_deg_flags[t:win_end]) and cur_snr >= config.link_budget.snr_degradation_threshold_db:
                        false_interventions += 1

                step_traces[policy_name].append(
                    {
                        "trajectory_id": str(tid),
                        "sample_id": sid,
                        "timestamp_s": ts,
                        "serving_gnb_id": state.serving_gnb_id,
                        "serving_gnb_idx": state.serving_gnb_idx,
                        "serving_beam_idx": state.serving_beam_idx,
                        "measured_snr_db": cur_snr,
                        "throughput_proxy_mbps": tp_mbps,
                        "outage": is_out,
                        "degraded": is_deg,
                        "action": decision.action,
                        "pred_degradation_prob": pinfo["deg_prob"],
                        "pred_outage_prob": pinfo["out_prob"],
                        "reason": decision.reason,
                    }
                )

            # Record final step t = n_t - 1 outcome
            last_snr = float(beam_snrs_traj[n_t - 1, state.serving_gnb_idx, state.serving_beam_idx])
            last_out = (not np.isfinite(last_snr)) or (last_snr < config.link_budget.snr_outage_threshold_db)
            last_deg = last_out or (last_snr < config.link_budget.snr_degradation_threshold_db)
            all_snrs.append(last_snr)
            all_outage.append(last_out)
            all_deg.append(last_deg)
            all_tp.append(_snr_to_throughput_proxy_mbps(last_snr, config.bandwidth_hz, config.link_budget.snr_outage_threshold_db))

            total_beam_switches += state.beam_switch_count
            total_gnb_switches += state.gnb_switch_count

            # Evaluate event detection & lead time vs primary link raw degradation episodes
            in_ep = False
            ep_start = 0
            for idx_e in range(t0_idx, n_t):
                if raw_deg_flags[idx_e] and not in_ep:
                    in_ep = True
                    ep_start = idx_e
                elif not raw_deg_flags[idx_e] and in_ep:
                    in_ep = False
                    hits = [s for s in traj_intervene_steps if (ep_start - horizon_steps) <= s <= idx_e]
                    if hits:
                        detected_deg_events += 1
                        lead_times.append(max(0.0, (ep_start - hits[0]) * dt_s))
                    else:
                        missed_deg_events += 1
            if in_ep:
                hits = [s for s in traj_intervene_steps if (ep_start - horizon_steps) <= s < n_t]
                if hits:
                    detected_deg_events += 1
                    lead_times.append(max(0.0, (ep_start - hits[0]) * dt_s))
                else:
                    missed_deg_events += 1

        out_ep = _count_episodes_and_recovery(np.asarray(all_outage, dtype=bool), dt_s)
        deg_ep = _count_episodes_and_recovery(np.asarray(all_deg, dtype=bool), dt_s)

        snr_arr = np.asarray(all_snrs, dtype=float)
        policy_metrics[policy_name] = {
            "total_steps": int(len(all_snrs)),
            "outage_duration_s": out_ep["duration_s"],
            "outage_event_count": out_ep["event_count"],
            "outage_fraction": float(np.mean(all_outage)),
            "mean_link_recovery_time_s": out_ep["mean_recovery_time_s"],
            "degradation_duration_s": deg_ep["duration_s"],
            "degradation_events_detected": int(detected_deg_events),
            "missed_degradation_events": int(missed_deg_events),
            "false_interventions": int(false_interventions),
            "total_interventions": int(total_interventions),
            "beam_switching_count": int(total_beam_switches),
            "link_switching_count": int(total_gnb_switches),
            "mean_snr_db": float(np.mean(snr_arr)),
            "p10_snr_db": float(np.percentile(snr_arr, 10)),
            "min_snr_db": float(np.min(snr_arr)),
            "mean_throughput_proxy_mbps": float(np.mean(all_tp)),
            "mean_controller_latency_ms": float(np.mean(all_lat_ms)) if all_lat_ms else 0.0,
            "mean_prediction_lead_time_s": float(np.mean(lead_times)) if lead_times else 0.0,
        }

    # Compute comparative deltas
    base_snr = policy_metrics["no_intervention"]["mean_snr_db"]
    react_snr = policy_metrics["reactive"]["mean_snr_db"]
    pred_snr = policy_metrics["predictive"]["mean_snr_db"]

    comparison_summary = {
        "split_evaluated": split_filter or "all",
        "dt_s": dt_s,
        "trajectories_evaluated": list(eval_df["trajectory_id"].unique()),
        "predictor_models": {
            "degradation": deg_meta["model_name"],
            "outage": out_meta["model_name"],
            "horizon_ms": deg_meta["horizon_ms"],
        },
        "policies": policy_metrics,
        "predictive_gains": {
            "snr_gain_vs_no_intervention_db": float(pred_snr - base_snr),
            "snr_gain_vs_reactive_db": float(pred_snr - react_snr),
            "outage_duration_reduction_vs_no_intervention_s": float(
                policy_metrics["no_intervention"]["outage_duration_s"] - policy_metrics["predictive"]["outage_duration_s"]
            ),
            "outage_duration_reduction_vs_reactive_s": float(
                policy_metrics["reactive"]["outage_duration_s"] - policy_metrics["predictive"]["outage_duration_s"]
            ),
            "throughput_gain_vs_reactive_mbps": float(
                policy_metrics["predictive"]["mean_throughput_proxy_mbps"] - policy_metrics["reactive"]["mean_throughput_proxy_mbps"]
            ),
        },
    }

    report_path = out_path_dir / "controller_evaluation_report.json"
    with report_path.open("w", encoding="utf-8") as f:
        json.dump(comparison_summary, f, indent=2)

    traces_path = out_path_dir / "controller_step_traces.json"
    with traces_path.open("w", encoding="utf-8") as f:
        json.dump(step_traces, f, indent=2)

    _plot_controller_comparison(comparison_summary, step_traces, out_path_dir / "controller_comparison.png")
    logger.info("Saved Phase 5 controller evaluation to %s", report_path)
    return comparison_summary


def _plot_controller_comparison(
    summary: Dict[str, Any],
    traces: Dict[str, List[Dict[str, Any]]],
    out_file: Path,
) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))

    # Left: SNR time series on first evaluated trajectory
    first_tid = traces["predictive"][0]["trajectory_id"] if traces["predictive"] else ""
    colors = {"no_intervention": "#64748b", "reactive": "#f59e0b", "predictive": "#10b981"}
    for pol in ("no_intervention", "reactive", "predictive"):
        sub = [r for r in traces[pol] if r["trajectory_id"] == first_tid]
        axes[0].plot([r["timestamp_s"] for r in sub], [r["measured_snr_db"] for r in sub],
                     label=pol.replace("_", " ").title(), color=colors[pol], linewidth=1.8)
    axes[0].axhline(0.0, color="#ef4444", linestyle="--", alpha=0.6, label="Outage (0 dB)")
    axes[0].axhline(10.0, color="#f97316", linestyle=":", alpha=0.6, label="Degradation (10 dB)")
    axes[0].set_xlabel("Time (s)")
    axes[0].set_ylabel("Serving Beam SNR Proxy (dB)")
    axes[0].set_title(f"Serving Link SNR Comparison ({first_tid})")
    axes[0].legend(fontsize=8)
    axes[0].grid(True, alpha=0.25)

    # Right: Summary metric bars
    pols = ["no_intervention", "reactive", "predictive"]
    out_durs = [summary["policies"][p]["outage_duration_s"] for p in pols]
    mean_snrs = [summary["policies"][p]["mean_snr_db"] for p in pols]
    x = np.arange(len(pols))
    ax2 = axes[1]
    ax2.bar(x - 0.18, out_durs, width=0.35, color="#ef4444", label="Outage Duration (s)")
    ax2_r = ax2.twinx()
    ax2_r.bar(x + 0.18, mean_snrs, width=0.35, color="#2563eb", label="Mean SNR (dB)")
    ax2.set_xticks(x)
    ax2.set_xticklabels(["No Intervention", "Reactive", "Predictive"])
    ax2.set_ylabel("Outage Duration (s)", color="#ef4444")
    ax2_r.set_ylabel("Mean SNR (dB)", color="#2563eb")
    ax2.set_title("Outage Duration vs Mean SNR by Controller Policy")
    ax2.grid(True, axis="y", alpha=0.25)

    fig.tight_layout()
    fig.savefig(out_file, dpi=180)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Phase 5 controllers.")
    parser.add_argument("--split", default="test", help="Split to evaluate (test, val, train, or all)")
    args = parser.parse_args()
    sf = None if args.split == "all" else args.split
    summary = run_controller_comparison(split_filter=sf)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
