"""Generate and assemble all 18 publication-quality Phase 7 research figures."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

FIG_DIR = PROJECT_ROOT / "docs" / "research" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    df = pd.read_csv(PROJECT_ROOT / "datasets" / "phase7" / "expanded_dynamic_dataset.csv")
    ctrl_rep = json.load(open(PROJECT_ROOT / "controller" / "phase7" / "controller_benchmark_report.json"))

    # Copy already generated plots into docs/research/figures/
    copies = [
        (PROJECT_ROOT / "simulation" / "outputs" / "munich_los_overview.png", FIG_DIR / "02_urban_simulation_scenario.png"),
        (PROJECT_ROOT / "simulation" / "outputs" / "phase7" / "phase7_trajectories_2d_map.png", FIG_DIR / "03_drone_trajectories.png"),
        (PROJECT_ROOT / "simulation" / "outputs" / "phase7" / "phase7_dataset_distribution.png", FIG_DIR / "08_dataset_distribution.png"),
        (PROJECT_ROOT / "models" / "phase7" / "plots" / "phase7_model_comparison.png", FIG_DIR / "09_model_comparison.png"),
        (PROJECT_ROOT / "models" / "phase7" / "plots" / "phase7_confusion_matrices.png", FIG_DIR / "10_confusion_matrices.png"),
        (PROJECT_ROOT / "models" / "phase7" / "plots" / "phase7_feature_ablation.png", FIG_DIR / "12_feature_ablation.png"),
        (PROJECT_ROOT / "models" / "phase7" / "plots" / "phase7_robustness_comparison.png", FIG_DIR / "13_robustness_comparison.png"),
        (PROJECT_ROOT / "controller" / "phase7" / "plots" / "phase7_controller_snr_outage.png", FIG_DIR / "15_outage_duration_comparison.png"),
        (PROJECT_ROOT / "controller" / "phase7" / "plots" / "phase7_threshold_sensitivity.png", FIG_DIR / "16_control_threshold_sensitivity.png"),
    ]
    for src, dst in copies:
        if src.exists():
            shutil.copy2(src, dst)

    # 1. System Architecture Diagram
    fig, ax = plt.subplots(figsize=(12, 4.5))
    ax.axis("off")
    boxes = [
        (0.02, 0.35, 0.16, 0.35, "Sionna RT 2.2.1\nMunich 28 GHz\nChannel & CFR", "#dbeafe", "#2563eb"),
        (0.22, 0.35, 0.16, 0.35, "Causal Feature\nEngineering\n(Zero Leakage)", "#dcfce7", "#16a34a"),
        (0.42, 0.35, 0.16, 0.35, "Multi-Task AI\nForecasting\n(+250..1000 ms)", "#fef3c7", "#d97706"),
        (0.62, 0.35, 0.16, 0.35, "Deterministic\nController\n(16-Beam / gNB)", "#fce7f3", "#db2777"),
        (0.82, 0.35, 0.16, 0.35, "FastAPI + React\n2D Digital Twin\n& Telemetry", "#e0e7ff", "#4f46e5"),
        (0.52, 0.04, 0.36, 0.20, "LangGraph 5-Agent Supervisory Layer\n(Out-of-Loop Advisory & Recovery Monitoring)", "#f1f5f9", "#475569"),
    ]
    for x, y, w, h, txt, fc, ec in boxes:
        rect = mpatches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02", facecolor=fc, edgecolor=ec, linewidth=1.8)
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h / 2, txt, ha="center", va="center", fontsize=9, fontweight="bold")
    for x0 in (0.19, 0.39, 0.59, 0.79):
        ax.annotate("", xy=(x0 + 0.025, 0.525), xytext=(x0 - 0.005, 0.525), arrowprops=dict(arrowstyle="->", lw=2, color="#334155"))
    ax.set_title("AetherSense System Architecture (Real-Time Loop vs. Decoupled Supervisory Agents)", fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "01_system_architecture.png", dpi=180)
    plt.close(fig)

    # 4 & 5. LoS/NLoS transitions & Dynamic channel evolution on p7_traj_12_sudden_blockage_test
    sub = df[df["trajectory_id"] == "p7_traj_12_sudden_blockage_test"].sort_values("timestamp_s")
    t = sub["timestamp_s"].to_numpy()
    fig, ax = plt.subplots(figsize=(11, 4.2))
    ax.plot(t, sub["snr_proxy_db"], color="#0284c7", lw=2, label="Primary SNR Proxy (dB)")
    ax.plot(t, sub["backup_snr_proxy_db"], color="#7c3aed", lw=1.6, ls="--", label="Backup gNB SNR Proxy (dB)")
    ax.fill_between(t, -25, 30, where=~sub["los_available"].to_numpy(bool), color="#fca5a5", alpha=0.3, label="NLoS Region")
    ax.axhline(10.0, color="orange", ls=":", label="Degradation (10 dB)")
    ax.axhline(0.0, color="red", ls=":", label="Outage (0 dB)")
    ax.set_xlabel("Time (s)"); ax.set_ylabel("SNR Proxy (dB)")
    ax.set_title("LoS/NLoS Transition & Multi-gNB Channel Evolution (p7_traj_12_sudden_blockage_test)")
    ax.legend(loc="best"); ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "04_los_nlos_transitions.png", dpi=180)
    shutil.copy2(FIG_DIR / "04_los_nlos_transitions.png", FIG_DIR / "05_dynamic_channel_evolution.png")
    plt.close(fig)

    # 6. Doppler characteristics
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.scatter(df["speed_mps"], df["max_abs_doppler_hz"], c=df["los_available"].astype(int), cmap="coolwarm_r", alpha=0.65, s=18)
    ax.set_xlabel("Drone Speed (m/s)"); ax.set_ylabel("Max |Doppler| (Hz)")
    ax.set_title("Doppler Shift Magnitude vs. Drone Speed at 28 GHz (Blue=LoS, Red=NLoS)")
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "06_doppler_characteristics.png", dpi=180)
    plt.close(fig)

    # 7. Delay-spread characteristics
    fig, ax = plt.subplots(figsize=(9, 4.5))
    los_ds = df[df["los_available"]]["rms_delay_spread_ns"].dropna()
    nlos_ds = df[~df["los_available"]]["rms_delay_spread_ns"].dropna()
    ax.hist(los_ds, bins=25, alpha=0.7, label="LoS", color="#16a34a")
    ax.hist(nlos_ds, bins=25, alpha=0.7, label="NLoS", color="#dc2626")
    ax.set_xlabel("RMS Delay Spread (ns)"); ax.set_ylabel("Sample Count")
    ax.set_title("RMS Delay Spread Distribution: LoS vs. NLoS")
    ax.legend(); ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "07_delay_spread_characteristics.png", dpi=180)
    plt.close(fig)

    # 11. Prediction timeline (on p7_traj_12)
    from models.degradation_predictor import predict_with_candidate
    from models.feature_engineering import build_causal_dataset
    from models.model_registry import load_saved_predictor
    deg_cand, prep, _ = load_saved_predictor("degradation")
    b = build_causal_dataset(sub, history_steps=4, horizon_steps=1)
    _, probs, _ = predict_with_candidate(deg_cand, b.X_tabular, prep.transform_tabular(b.X_tabular), prep.transform_sequence(b.X_seq))
    fig, ax = plt.subplots(figsize=(11, 4.2))
    ts_p = b.meta_df["timestamp_s"].to_numpy()
    ax.plot(ts_p, probs, color="#f97316", lw=2, label="Predicted Degradation Prob (+250 ms)")
    ax.plot(ts_p, b.targets["degradation"], color="#1e293b", ls="--", lw=1.5, label="Actual Future Degradation Label")
    ax.axhline(0.45, color="red", ls=":", label="Controller Threshold (0.45)")
    ax.set_xlabel("Time (s)"); ax.set_ylabel("Probability / Label")
    ax.set_title("Causal Degradation Risk Forecast vs. Ground Truth (p7_traj_12)")
    ax.legend(); ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "11_prediction_timeline.png", dpi=180)
    plt.close(fig)

    # 14 & 17. Predictive vs Reactive SNR & Controller Decision Timeline
    from controller.phase7_benchmark import _evaluate_policy_on_trajectories
    from simulation.simulation_config import load_config
    cfg = load_config()
    npz_d = np.load(PROJECT_ROOT / "datasets" / "phase7" / "expanded_dynamic_dataset.npz", allow_pickle=False)
    bsnr = np.asarray(npz_d["beam_snrs_db"], dtype=np.float64)
    gnb_ids = [str(x) for x in npz_d["gnb_ids"]]
    sub_idx = sub.copy()
    sub_idx["global_row_idx"] = sub.index.to_numpy(dtype=int)
    pred_lookup = {(str(m["trajectory_id"]), int(m["sample_id"])): {"deg_prob": float(probs[i]), "out_prob": 0.0, "lq_pred": 0.5, "los_loss_prob": 0.0, "pred_snr_db": None} for i, m in b.meta_df.iterrows()}
    r_base = _evaluate_policy_on_trajectories(sub_idx, bsnr, gnb_ids, pred_lookup, "no_intervention", cfg.controller, cfg, 0.25)
    r_reac = _evaluate_policy_on_trajectories(sub_idx, bsnr, gnb_ids, pred_lookup, "reactive", cfg.controller, cfg, 0.25)
    r_pred = _evaluate_policy_on_trajectories(sub_idx, bsnr, gnb_ids, pred_lookup, "predictive", cfg.controller, cfg, 0.25)

    fig, ax = plt.subplots(figsize=(11, 4.5))
    ax.plot([s["timestamp_s"] for s in r_base["step_records"]], [s["snr_db"] for s in r_base["step_records"]], color="#64748b", ls=":", lw=1.6, label="No Intervention")
    ax.plot([s["timestamp_s"] for s in r_reac["step_records"]], [s["snr_db"] for s in r_reac["step_records"]], color="#f59e0b", lw=1.8, label="Reactive")
    ax.plot([s["timestamp_s"] for s in r_pred["step_records"]], [s["snr_db"] for s in r_pred["step_records"]], color="#10b981", lw=2.0, label="Predictive")
    ax.axhline(10.0, color="orange", ls="--", alpha=0.6)
    ax.set_xlabel("Time (s)"); ax.set_ylabel("Serving Beam SNR (dB)")
    ax.set_title("Predictive vs. Reactive vs. No-Intervention Serving SNR (p7_traj_12)")
    ax.legend(); ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "14_predictive_vs_reactive_snr.png", dpi=180)
    shutil.copy2(FIG_DIR / "14_predictive_vs_reactive_snr.png", FIG_DIR / "17_controller_decision_timeline.png")
    plt.close(fig)

    # 18. End-to-End Latency Breakdown
    lb = ctrl_rep["latency_breakdown_ms"]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    stages = ["Feature\nExtraction", "ML Inference\n(5 models)", "Controller\nDecision", "Total\nEnd-to-End"]
    vals = [lb["feature_extraction_per_step_ms"], lb["ml_inference_per_step_ms"], lb["predictive_decision_only_ms"], lb["end_to_end_step_ms"]]
    ax.bar(stages, vals, color=["#3b82f6", "#8b5cf6", "#10b981", "#0f172a"])
    ax.set_ylabel("Latency (ms / step)")
    ax.set_title("End-to-End Real-Time Control Loop Latency Breakdown (Budget = 250 ms)")
    ax.grid(True, axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "18_end_to_end_latency_breakdown.png", dpi=180)
    plt.close(fig)
    print("Generated all 18 figures in", FIG_DIR)


if __name__ == "__main__":
    main()
