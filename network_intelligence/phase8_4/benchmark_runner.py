"""Stage 8.4.2 synchronized 4-policy paired closed-loop orchestration benchmark."""

from __future__ import annotations

import json
import logging
import pickle
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from controller.beam_manager import BeamCodebook
from controller.controller_evaluation import _count_episodes_and_recovery, _snr_to_throughput_proxy_mbps
from controller.predictive_controller import PredictiveController
from models.degradation_predictor import predict_with_candidate
from models.feature_engineering import build_causal_dataset
from models.model_registry import load_saved_predictor
from network_intelligence.phase8_4.decision_engine import AdaptiveDecisionEngine
from network_intelligence.phase8_4.orchestrator import ClosedLoopOrchestrator
from sensing.bistatic.bistatic_config import load_bistatic_config
from sensing.phase8_3_1.experiment_runner import build_phase8_3_1_scenarios
from sensing.phase8_3_1.hardened_advisory import (
    HardenedBlockageAdvisoryGenerator,
    step_controller_stage_d,
)
from sensing.phase8_3_1.hardened_cfar import HardenedDualNodeDsp
from sensing.phase8_3_1.hardened_tracker import (
    HardenedMultiSensorTracker,
    HardenedTrackerConfig,
    evaluate_stage_b_tracking_purity,
)
from sensing.utils.validation_utils import query_cpu_memory_mb, query_gpu_memory_mb
from simulation.dynamic_channel_simulator import DynamicChannelSimulator
from simulation.simulation_config import PROJECT_ROOT, load_config
from simulation.trajectory_generator import TrajectorySpec, WaypointSegment

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("phase8_4_benchmark")


def _load_or_build_comm_cache(scn_ids: List[str], scns: Dict[str, Any], cache_path: Path) -> Dict[str, Tuple[pd.DataFrame, np.ndarray]]:
    if cache_path.exists():
        logger.info("Loading cached comm traces from %s", cache_path)
        with cache_path.open("rb") as f:
            return pickle.load(f)

    comm_cfg = load_config()
    comm_sim = DynamicChannelSimulator(comm_cfg, batch_size=48)
    out: Dict[str, Tuple[pd.DataFrame, np.ndarray]] = {}
    for tid in scn_ids:
        scn = scns[tid]
        logger.info("Simulating synchronized Sionna comm channel for %s...", tid)
        t_spec = TrajectorySpec(
            scenario_id=scn.scenario_id, trajectory_id=scn.trajectory_id, split=scn.split,
            start_pos=scn.targets[0].start_pos,
            segments=[WaypointSegment(s.target_pos, s.duration_s, mode=s.mode, label=s.label) for s in scn.targets[0].segments],
        )
        comm_df, comm_arr, _ = comm_sim.simulate_trajectory(t_spec, dt_s=0.25, cache_dir=None)
        out[tid] = (comm_df, comm_arr["beam_snrs_db"])
    with cache_path.open("wb") as f:
        pickle.dump(out, f)
    return out


def _extract_cached_sensing(gt_df: pd.DataFrame, obs_list: List[Any], bi_cfg: Any) -> Dict[str, Any]:
    dsp = HardenedDualNodeDsp(bi_cfg)
    trk = HardenedMultiSensorTracker(
        bi_cfg.tx_gnb.position, bi_cfg.mono_rx_gnb.position, bi_cfg.bistatic_rx_gnb.position,
        HardenedTrackerConfig(confirm_m=4, confirm_n=5),
    )
    mono_recs, tracks_by_f = {}, {}
    for dual in obs_list:
        m_ad = dsp.process_monostatic(dual.monostatic_obs)
        b_ad = dsp.process_bistatic(dual.bistatic_obs)
        mono_recs[dual.frame_id] = [a.record for a in m_ad]
        tracks_by_f[dual.frame_id] = trk.step(dual.frame_id, dual.timestamp_s, m_ad, b_ad)

    from sensing.evaluation.detection_metrics import compute_detection_metrics
    md = compute_detection_metrics(mono_recs, gt_df, gate_radius_m=12.0)
    purity = evaluate_stage_b_tracking_purity(tracks_by_f, gt_df, gate_radius_m=12.0)
    return {
        "mono_detection": {k: v for k, v in md.items() if k != "matched_pairs"},
        "tracking": purity,
        "tracks_by_f": tracks_by_f,
    }


def _compute_ml_preds(comm_df: pd.DataFrame, comm_cfg: Any) -> Dict[int, Dict[str, float]]:
    deg_c, prep, deg_meta = load_saved_predictor("degradation")
    out_c, _, _ = load_saved_predictor("outage")
    lq_c, _, _ = load_saved_predictor("link_quality")
    los_c, _, _ = load_saved_predictor("los_to_nlos")
    snr_c, _, _ = load_saved_predictor("future_snr_db")

    bundle = build_causal_dataset(
        comm_df, history_steps=comm_cfg.ml.history_steps, horizon_steps=1,
        tx_pos=comm_cfg.primary_gnb.position, projection_horizon_steps=int(deg_meta.get("horizon_steps", 1)),
    )
    Xt, Xs = prep.transform_tabular(bundle.X_tabular), prep.transform_sequence(bundle.X_seq)
    _, dp, _ = predict_with_candidate(deg_c, bundle.X_tabular, Xt, Xs)
    _, op, _ = predict_with_candidate(out_c, bundle.X_tabular, Xt, Xs)
    lp, _, _ = predict_with_candidate(lq_c, bundle.X_tabular, Xt, Xs)
    _, losp, _ = predict_with_candidate(los_c, bundle.X_tabular, Xt, Xs)
    sp, _, _ = predict_with_candidate(snr_c, bundle.X_tabular, Xt, Xs)
    return {
        int(m["sample_id"]): {
            "deg_prob": float(dp[i]), "out_prob": float(op[i]),
            "lq_pred": float(lp[i]), "los_loss_prob": float(losp[i]),
            "pred_snr_db": float(sp[i]), "horizon_ms": int(deg_meta.get("horizon_ms", 250)),
        }
        for i, m in bundle.meta_df.iterrows()
    }


def run_paired_policies_on_scenario(
    tid: str,
    comm_df: pd.DataFrame,
    beam_snrs: np.ndarray,
    gt_df: pd.DataFrame,
    sensing_bundle: Dict[str, Any],
    comm_cfg: Any,
    bi_cfg: Any,
) -> Dict[str, Any]:
    gnb_ids = [g.gnb_id for g in comm_cfg.gnbs]
    gnb_positions = [g.position for g in comm_cfg.gnbs]
    codebook = BeamCodebook(
        num_rows=comm_cfg.primary_gnb.array_rows, num_cols=comm_cfg.primary_gnb.array_cols,
        num_azimuth_beams=comm_cfg.codebook.num_azimuth_beams, num_elevation_beams=comm_cfg.codebook.num_elevation_beams,
        azimuth_span_deg=comm_cfg.codebook.azimuth_span_deg, zenith_angles_deg=tuple(comm_cfg.codebook.elevation_angles_deg),
    )
    ml_by_sid = _compute_ml_preds(comm_df, comm_cfg)
    tracks_by_f = sensing_bundle["tracks_by_f"]
    adv_gen = HardenedBlockageAdvisoryGenerator(comm_cfg.gnbs[0].position, comm_cfg.gnbs[1].position)

    n_t = min(len(comm_df), int(gt_df["frame_id"].max()) + 1)
    t0 = min(int(comm_cfg.ml.history_steps) - 1, max(0, n_t - 2))
    init_beam = int(np.argmax(beam_snrs[t0, 0]))
    raw_deg = comm_df["degradation_label"].to_numpy(dtype=bool)
    raw_los = comm_df["los_available"].to_numpy(dtype=bool)
    dt_s = 0.25

    configs = (
        "comm_only_predictive",
        "comm_plus_sensing_advisory",
        "comm_plus_sensing_assisted",
        "closed_loop_orchestration",
    )
    policy_out: Dict[str, Any] = {}
    replay_frames: List[Dict[str, Any]] = []

    for mode in configs:
        snrs, outs, degs, tps_raw, tps_eff = [], [], [], [], []
        dec_lats, ex_lats = [], []
        rej_unsafe_total = false_int = total_int = unnec_int = 0
        caution_cnt = critical_cnt = false_warn_cnt = 0
        warn_lead_times: List[float] = []

        if mode == "closed_loop_orchestration":
            engine = AdaptiveDecisionEngine(gnb_ids, comm_cfg.controller, gnb_positions, codebook)
            orch = ClosedLoopOrchestrator(engine, advisory_gen=adv_gen, execution_mode="controlled_auto")
            state = engine.link_manager.init_state(0, init_beam)
        else:
            ctrl = PredictiveController(gnb_ids, comm_cfg.controller)
            state = ctrl.link_manager.init_state(0, init_beam)

        for t in range(t0, n_t - 1):
            sid = int(comm_df.loc[t, "sample_id"])
            ts = float(comm_df.loc[t, "timestamp_s"])
            cur_snr = float(beam_snrs[t, state.serving_gnb_idx, state.serving_beam_idx])
            is_out = (not np.isfinite(cur_snr)) or (cur_snr < comm_cfg.link_budget.snr_outage_threshold_db)
            is_deg = is_out or (cur_snr < comm_cfg.link_budget.snr_degradation_threshold_db)
            tp_raw = _snr_to_throughput_proxy_mbps(cur_snr, comm_cfg.bandwidth_hz, comm_cfg.link_budget.snr_outage_threshold_db)

            pinfo = ml_by_sid.get(sid, {"deg_prob": 0.0, "out_prob": 0.0, "lq_pred": 0.5, "los_loss_prob": 0.0, "pred_snr_db": None})
            cur_iso = float(comm_df.loc[t, "snr_proxy_db"]) if np.isfinite(comm_df.loc[t, "snr_proxy_db"]) else None
            snaps = tracks_by_f.get(t, [])

            eta_s = 0.0
            if mode == "closed_loop_orchestration":
                comm_obs = {
                    "trajectory_id": tid,
                    "primary_snr_db": cur_iso,
                    "backup_snr_db": float(np.max(beam_snrs[t, 1])) if beam_snrs.shape[0] > 1 else None,
                    "primary_link_quality": float(comm_df.loc[t, "link_quality_proxy"]),
                    "backup_link_quality": None,
                    "los_available": bool(comm_df.loc[t, "los_available"]),
                    "multipath_detected": bool(comm_df.loc[t, "multipath_detected"]) if "multipath_detected" in comm_df.columns else None,
                    "delay_spread_ns": float(comm_df.loc[t, "rms_delay_spread_ns"]) if ("rms_delay_spread_ns" in comm_df.columns and np.isfinite(comm_df.loc[t, "rms_delay_spread_ns"])) else None,
                }
                res = orch.step(
                    frame_id=t, timestamp_s=ts, link_state=state,
                    beam_snrs_t=beam_snrs[t], beam_snrs_prev=beam_snrs[t - 1] if t > 0 else None,
                    comm_obs=comm_obs, comm_timestamp_s=ts,
                    fused_tracks=snaps, sensing_timestamp_s=ts if snaps else None,
                    ml_forecast=pinfo, outage_threshold_db=comm_cfg.link_budget.snr_outage_threshold_db,
                )
                drec = res.decision_record
                dec_lats.append(drec.decision_latency_ms)
                ex_lats.append(drec.action_execution_latency_ms)
                rej_unsafe_total += res.rejected_unsafe_count
                eta_s = drec.sensing_overhead_fraction
                act = drec.selected_action
                adv_s = res.unified_state.advisory_state
                if adv_s is not None and adv_s.advisory_state in ("CAUTION", "CRITICAL"):
                    if adv_s.advisory_state == "CAUTION":
                        caution_cnt += 1
                    else:
                        critical_cnt += 1
                    future_nlos = ~raw_los[t : min(n_t, t + 6)]
                    if not np.any(future_nlos):
                        false_warn_cnt += 1
                    elif adv_s.estimated_time_to_blockage_s is not None:
                        warn_lead_times.append(float(adv_s.estimated_time_to_blockage_s))
                if tid in ("p8_3_demo3_blockage_advisory", "p8_3_1_heldout_backup_viable_blockage", "p8_3_demo1_obstructed_drone"):
                    gt_row = gt_df[gt_df["frame_id"] == t]
                    replay_frames.append({
                        "frame_id": int(t), "timestamp_s": ts,
                        "gt_pos": [float(gt_row["pos_x_m"].iloc[0]), float(gt_row["pos_y_m"].iloc[0]), float(gt_row["pos_z_m"].iloc[0])] if not gt_row.empty else None,
                        "unified_state": res.unified_state.to_dict(),
                        "decision_record": drec.to_dict(),
                        "beam_snrs_serving": [round(float(x), 2) for x in beam_snrs[t, state.serving_gnb_idx]],
                    })
            else:
                adv = None
                if mode != "comm_only_predictive" and snaps:
                    bk_snr = float(np.max(beam_snrs[t, 1])) if beam_snrs.shape[0] > 1 else None
                    cd_rem = max(0, ctrl.link_manager.cooldown_steps - state.steps_since_gnb_switch) * dt_s
                    adv = adv_gen.evaluate(snaps[0], primary_deg_forecast=max(pinfo["deg_prob"], pinfo["los_loss_prob"]), serving_snr_db=cur_snr, backup_snr_db=bk_snr, cooldown_remaining_s=cd_rem)
                    if adv.advisory_state == "CAUTION":
                        caution_cnt += 1
                    elif adv.advisory_state == "CRITICAL":
                        critical_cnt += 1
                    if adv.advisory_state in ("CAUTION", "CRITICAL"):
                        future_nlos = ~raw_los[t : min(n_t, t + 6)]
                        if not np.any(future_nlos):
                            false_warn_cnt += 1
                        elif adv.estimated_time_to_blockage_s is not None:
                            warn_lead_times.append(float(adv.estimated_time_to_blockage_s))

                pmap = {"comm_only_predictive": "comm_only_predictive", "comm_plus_sensing_advisory": "sensing_advisory_no_handover", "comm_plus_sensing_assisted": "confidence_gated_sensing_predictive"}[mode]
                dec = step_controller_stage_d(
                    ctrl, state, t, ts, beam_snrs[t], beam_snrs[t - 1] if t > 0 else None,
                    pinfo["deg_prob"], pinfo["out_prob"], pinfo["lq_pred"], pinfo["los_loss_prob"], pinfo["pred_snr_db"], cur_iso,
                    adv, policy_mode=pmap,
                )
                dec_lats.append(dec.latency_ms)
                act = dec.action

            snrs.append(cur_snr); outs.append(is_out); degs.append(is_deg)
            tps_raw.append(tp_raw)
            tps_eff.append((1.0 - eta_s) * tp_raw)

            if act in ("CHANGE_BEAM", "SWITCH_LINK", "RECOVERY_MODE"):
                total_int += 1
                win_end = min(n_t, t + 3)
                if not np.any(raw_deg[t:win_end]) and cur_snr >= comm_cfg.link_budget.snr_degradation_threshold_db:
                    false_int += 1
                    unnec_int += 1

        # Final frame metrics
        last_snr = float(beam_snrs[n_t - 1, state.serving_gnb_idx, state.serving_beam_idx])
        last_out = (not np.isfinite(last_snr)) or (last_snr < comm_cfg.link_budget.snr_outage_threshold_db)
        last_deg = last_out or (last_snr < comm_cfg.link_budget.snr_degradation_threshold_db)
        snrs.append(last_snr); outs.append(last_out); degs.append(last_deg)
        tp_l = _snr_to_throughput_proxy_mbps(last_snr, comm_cfg.bandwidth_hz, comm_cfg.link_budget.snr_outage_threshold_db)
        tps_raw.append(tp_l); tps_eff.append(tp_l)
        ep = _count_episodes_and_recovery(np.asarray(outs, dtype=bool), dt_s)

        entry: Dict[str, Any] = {
            "communication": {
                "mean_snr_db": round(float(np.mean(snrs)), 4),
                "p10_snr_db": round(float(np.percentile(snrs, 10)), 4),
                "mean_throughput_raw_mbps": round(float(np.mean(tps_raw)), 2),
                "mean_throughput_effective_mbps": round(float(np.mean(tps_eff)), 2),
                "outage_duration_s": ep["duration_s"],
                "outage_events": ep["event_count"],
                "mean_recovery_time_s": ep["mean_recovery_time_s"],
                "beam_switches": int(state.beam_switch_count),
                "link_switches": int(state.gnb_switch_count),
                "unnecessary_interventions": int(unnec_int),
                "false_interventions": int(false_int),
            },
            "prediction": {
                "caution_warnings": int(caution_cnt),
                "critical_warnings": int(critical_cnt),
                "false_warning_rate": round(float(false_warn_cnt / max(caution_cnt + critical_cnt, 1)), 3) if (caution_cnt + critical_cnt) > 0 else 0.0,
                "mean_warning_lead_time_s": round(float(np.mean(warn_lead_times)), 3) if warn_lead_times else None,
            },
            "orchestration": {
                "mean_decision_latency_ms": round(float(np.mean(dec_lats)), 4) if dec_lats else 0.0,
                "mean_execution_latency_ms": round(float(np.mean(ex_lats)), 4) if ex_lats else 0.0,
                "rejected_unsafe_actions": int(rej_unsafe_total),
            },
        }
        if mode == "closed_loop_orchestration":
            outcomes = orch.recent_outcomes
            succ = sum(1 for o in outcomes if o.outcome_label in ("IMPROVED", "RECOVERY_SUCCESS"))
            entry["orchestration"]["verified_action_count"] = len(outcomes)
            entry["orchestration"]["successful_outcome_rate"] = round(float(succ / len(outcomes)), 3) if outcomes else None
            entry["orchestration"]["final_adaptive_margin_db"] = orch.adaptive_margin_offset_db
        policy_out[mode] = entry

    return {
        "sensing_summary": {
            "mono_detection": sensing_bundle["mono_detection"],
            "tracking": sensing_bundle["tracking"],
        },
        "policies": policy_out,
        "replay_frames": replay_frames,
    }


def run_all_phase8_4_benchmarks() -> Dict[str, Any]:
    t0 = time.perf_counter()
    out_dir = PROJECT_ROOT / "simulation" / "outputs" / "phase8_4"
    out_dir.mkdir(parents=True, exist_ok=True)

    obs_cache_path = PROJECT_ROOT / "simulation" / "outputs" / "phase8_3_1" / "cached_sionna_obs.pkl"
    if not obs_cache_path.exists():
        raise FileNotFoundError(f"Missing Phase 8.3.1 Sionna cache at {obs_cache_path}")
    with obs_cache_path.open("rb") as f:
        obs_cached = pickle.load(f)

    scns = build_phase8_3_1_scenarios()
    eval_tids = [
        "p8_3_demo1_obstructed_drone",
        "p8_3_demo3_blockage_advisory",
        "p8_3_1_heldout_backup_viable_blockage",
    ]
    comm_cached = _load_or_build_comm_cache(eval_tids, scns, out_dir / "cached_comm_scenarios.pkl")

    bi_cfg = load_bistatic_config(max_depth=2, include_static_clutter=True)
    comm_cfg = load_config()

    scenario_results: Dict[str, Any] = {}
    csv_rows: List[Dict[str, Any]] = []
    traces_export: Dict[str, Any] = {}

    for tid in eval_tids:
        gt_df, obs_list = obs_cached[tid]
        comm_df, beam_snrs = comm_cached[tid]
        sensing_bundle = _extract_cached_sensing(gt_df, obs_list, bi_cfg)
        res = run_paired_policies_on_scenario(tid, comm_df, beam_snrs, gt_df, sensing_bundle, comm_cfg, bi_cfg)
        scenario_results[tid] = {
            "sensing_summary": res["sensing_summary"],
            "policies": res["policies"],
        }
        traces_export[tid] = {
            "tx_gnb": list(comm_cfg.primary_gnb.position),
            "backup_gnb": list(comm_cfg.backup_gnbs[0].position),
            "frames": res["replay_frames"],
        }
        for p_name, p_res in res["policies"].items():
            csv_rows.append({
                "scenario": tid, "policy": p_name,
                **p_res["communication"],
                "caution_warnings": p_res["prediction"]["caution_warnings"],
                "critical_warnings": p_res["prediction"]["critical_warnings"],
                "mean_decision_latency_ms": p_res["orchestration"]["mean_decision_latency_ms"],
                "rejected_unsafe_actions": p_res["orchestration"]["rejected_unsafe_actions"],
            })

    pd.DataFrame(csv_rows).to_csv(out_dir / "phase8_4_policy_comparison.csv", index=False)
    with (out_dir / "phase8_4_orchestration_traces.json").open("w", encoding="utf-8") as f:
        json.dump(traces_export, f, indent=2)

    # Plot 4-policy paired comparison
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6))
    p_keys = ["comm_only_predictive", "comm_plus_sensing_advisory", "comm_plus_sensing_assisted", "closed_loop_orchestration"]
    p_lbls = ["Comm-Only", "Advisory", "Assisted", "Closed-Loop"]
    x = np.arange(len(eval_tids))
    w = 0.2
    colors = ["#64748b", "#38bdf8", "#a78bfa", "#10b981"]

    for i, (pk, pl, col) in enumerate(zip(p_keys, p_lbls, colors)):
        axes[0].bar(x + (i - 1.5) * w, [scenario_results[t]["policies"][pk]["communication"]["mean_snr_db"] for t in eval_tids], w, label=pl, color=col)
        axes[1].bar(x + (i - 1.5) * w, [scenario_results[t]["policies"][pk]["communication"]["outage_duration_s"] for t in eval_tids], w, label=pl, color=col)
        axes[2].bar(x + (i - 1.5) * w, [scenario_results[t]["policies"][pk]["communication"]["mean_throughput_effective_mbps"] for t in eval_tids], w, label=pl, color=col)

    short_t = ["Demo 1 (Obstr.)", "Demo 3 (No-Bk-LoS)", "Held-Out (Bk-Viable)"]
    for ax, ylabel, title in (
        (axes[0], "Mean SNR (dB)", "Paired Mean SNR Across 4 Policies"),
        (axes[1], "Outage Duration (s)", "Outage Duration (Lower Better)"),
        (axes[2], "Effective Throughput (Mbps)", "Effective Throughput (After Sensing Overhead)"),
    ):
        ax.set_xticks(x); ax.set_xticklabels(short_t, fontsize=8.5)
        ax.set_ylabel(ylabel); ax.set_title(title); ax.grid(True, axis="y", alpha=0.25); ax.legend(fontsize=7.5)

    fig_path = out_dir / "phase8_4_comparison.png"
    fig.tight_layout(); fig.savefig(fig_path, dpi=180); plt.close(fig)

    report = {
        "phase": "8.4",
        "total_runtime_s": round(time.perf_counter() - t0, 2),
        "cpu_rss_mb": query_cpu_memory_mb(),
        "gpu_memory_mb": query_gpu_memory_mb(),
        "scenarios": scenario_results,
        "figure_path": str(fig_path),
    }
    with (out_dir / "phase8_4_benchmark_report.json").open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    logger.info("Phase 8.4 paired benchmarks completed in %.2fs -> %s", report["total_runtime_s"], out_dir)
    return report


if __name__ == "__main__":
    run_all_phase8_4_benchmarks()
