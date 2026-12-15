"""Phase 8.1 dataset generator producing independent ground truth, compact radar observations, and plots."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sensing.config import C_LIGHT, SensingConfig, load_sensing_config
from sensing.ground_truth.ground_truth_manager import GroundTruthManager
from sensing.ground_truth.trajectory_generator import MultiTargetScenarioSpec, build_phase8_1_scenario_suite
from sensing.ground_truth.visibility_checker import VisibilityChecker
from sensing.sensing_simulator import MonostaticSensingSimulator
from sensing.utils.validation_utils import query_cpu_memory_mb, query_gpu_memory_mb
from simulation.scene_utils import extract_2d_map_geometry, load_munich_scene

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("phase8_dataset_generator")


def _generate_phase8_1_plots(
    gt_df: pd.DataFrame,
    obs_df: pd.DataFrame,
    config: SensingConfig,
    plots_dir: Path,
) -> List[str]:
    plots_dir.mkdir(parents=True, exist_ok=True)
    saved: List[str] = []

    scene = load_munich_scene(frequency_hz=config.waveform.carrier_frequency_hz, merge_shapes=False)
    map_geo = extract_2d_map_geometry(scene)

    # 1. 2D Munich Map + Ground-Truth Target Trajectories (colored by gt_los_visible)
    fig, ax = plt.subplots(figsize=(11, 8.5))
    for b in map_geo["buildings"]:
        poly = np.asarray(b["polygon"])
        ax.fill(poly[:, 0], poly[:, 1], color="#cbd5e1", edgecolor="#64748b", linewidth=0.5, alpha=0.6)

    gpos = config.sensing_gnb.position
    ax.scatter(gpos[0], gpos[1], marker="^", s=160, c="#2563eb", zorder=6, label=f"{config.sensing_gnb.gnb_id} (Monostatic)")

    for (tid, tgt), grp in gt_df.groupby(["trajectory_id", "target_id"], sort=False):
        ax.plot(grp["pos_x_m"], grp["pos_y_m"], linewidth=1.3, alpha=0.6, color="#334155")
        vis = grp["gt_los_visible"].to_numpy(dtype=bool)
        ax.scatter(grp.loc[vis, "pos_x_m"], grp.loc[vis, "pos_y_m"], c="#16a34a", s=16, zorder=4)
        ax.scatter(grp.loc[~vis, "pos_x_m"], grp.loc[~vis, "pos_y_m"], c="#dc2626", s=20, marker="x", zorder=5)
        ax.annotate(f"{tid.replace('p8_traj_', 'T')}:{tgt}", (grp["pos_x_m"].iloc[0], grp["pos_y_m"].iloc[0]), fontsize=7.5)

    ax.set_xlim(-45, 85)
    ax.set_ylim(10, 125)
    ax.set_xlabel("X (m)")
    ax.set_ylabel("Y (m)")
    ax.set_title("Phase 8.1 Ground-Truth UAV Trajectories in Munich (Green=LoS Visible, Red=Obstructed)")
    ax.legend(loc="upper right")
    ax.grid(True, alpha=0.25)
    p1 = plots_dir / "phase8_1_gt_trajectories_2d.png"
    fig.tight_layout()
    fig.savefig(p1, dpi=180)
    plt.close(fig)
    saved.append(str(p1))

    # 2. Ground-Truth vs Raw RCSSolver Physical Observables (Delay-derived Range & Doppler)
    fig, axes = plt.subplots(2, 1, figsize=(11, 8))
    # Plot scenario 5 (LoS->NLoS) and scenario 6 (Multi-drone crossing)
    scn5_gt = gt_df[gt_df["trajectory_id"] == "p8_traj_05_los_to_nlos"]
    scn5_obs = obs_df[obs_df["trajectory_id"] == "p8_traj_05_los_to_nlos"]
    axes[0].plot(scn5_gt["timestamp_s"], scn5_gt["gt_range_m"], "b-", lw=2, label="GT Range (m)")
    axes[0].scatter(scn5_obs["timestamp_s"], scn5_obs["obs_range_from_delay_m"], c="#f97316", s=24, label="Raw RCSSolver c*tau/2 (m)")
    axes[0].fill_between(scn5_gt["timestamp_s"], 0, 80, where=~scn5_gt["gt_los_visible"].to_numpy(bool), color="#fca5a5", alpha=0.3, label="GT Obstructed (NLoS)")
    axes[0].set_ylabel("Range (m)")
    axes[0].set_title("p8_traj_05_los_to_nlos: GT Range vs. Raw RCSSolver Path Delay")
    axes[0].legend(loc="best")
    axes[0].grid(True, alpha=0.25)

    scn6_gt = gt_df[gt_df["trajectory_id"] == "p8_traj_06_multi_drone_crossing"]
    scn6_obs = obs_df[obs_df["trajectory_id"] == "p8_traj_06_multi_drone_crossing"]
    for tgt, g in scn6_gt.groupby("target_id"):
        axes[1].plot(g["timestamp_s"], g["gt_expected_doppler_hz"], lw=2, label=f"GT Doppler ({tgt})")
    axes[1].scatter(scn6_obs["timestamp_s"], scn6_obs["obs_doppler_hz"], c="#0f172a", s=22, marker="x", label="Raw RCSSolver Path Doppler (Hz)")
    axes[1].set_xlabel("Time (s)")
    axes[1].set_ylabel("Doppler Shift (Hz)")
    axes[1].set_title("p8_traj_06_multi_drone_crossing: Multi-Target GT Doppler vs. Raw RCSSolver Doppler")
    axes[1].legend(loc="best")
    axes[1].grid(True, alpha=0.25)

    p2 = plots_dir / "phase8_1_raw_sensing_observables.png"
    fig.tight_layout()
    fig.savefig(p2, dpi=180)
    plt.close(fig)
    saved.append(str(p2))
    return saved


def run_phase8_1_dataset_generation(
    mode: str = "full",
    dt_s: float | None = None,
) -> Dict[str, Any]:
    """Generate Phase 8.1 ground truth, run monostatic RCSSolver, and export under datasets/phase8/."""
    config = load_sensing_config()
    step_dt = float(dt_s) if dt_s is not None else float(config.dt_s)
    np.random.seed(config.seed)

    base_out = PROJECT_ROOT / "datasets" / "phase8"
    gt_dir = base_out / "ground_truth"
    obs_dir = base_out / "observations"
    meta_dir = base_out / "metadata"
    rep_dir = base_out / "reports"
    for d in (gt_dir, obs_dir, meta_dir, rep_dir):
        d.mkdir(parents=True, exist_ok=True)

    scenarios: List[MultiTargetScenarioSpec] = build_phase8_1_scenario_suite()
    if mode == "smoke":
        scenarios = [scenarios[0], scenarios[5]]  # 1 single-target + 1 multi-target

    vis_checker = VisibilityChecker(frequency_hz=config.waveform.carrier_frequency_hz)
    gt_mgr = GroundTruthManager(visibility_checker=vis_checker, clearance_m=config.min_clearance_m)
    sim = MonostaticSensingSimulator(config=config)

    all_gt_dfs: List[pd.DataFrame] = []
    all_obs_rows: List[Dict[str, Any]] = []
    episode_stats: List[Dict[str, Any]] = []
    t_total_start = time.perf_counter()

    for idx_scn, scn in enumerate(scenarios):
        logger.info("[%d/%d] Generating GT & simulating %s (%s)...", idx_scn + 1, len(scenarios), scn.trajectory_id, scn.scenario_type)
        gt_df = gt_mgr.generate_scenario_ground_truth(
            scn,
            dt_s=step_dt,
            sensor_pos=config.sensing_gnb.position,
            carrier_hz=config.waveform.carrier_frequency_hz,
        )
        gt_df.to_csv(gt_dir / f"{scn.trajectory_id}_gt.csv", index=False)
        all_gt_dfs.append(gt_df)

        specs = [t.target_spec for t in scn.targets]
        frame_ids = sorted(gt_df["frame_id"].unique())
        f0 = gt_df[gt_df["frame_id"] == frame_ids[0]]
        init_pos = {r["target_id"]: [r["pos_x_m"], r["pos_y_m"], r["pos_z_m"]] for _, r in f0.iterrows()}
        init_vel = {r["target_id"]: [r["vel_x_mps"], r["vel_y_mps"], r["vel_z_mps"]] for _, r in f0.iterrows()}

        if not sim.is_initialized:
            sim.initialize_scene(specs, init_pos, init_vel)
        else:
            sim.reset_targets(specs, init_pos, init_vel)

        # Compact NPZ storage per episode (concatenated ragged paths with frame offsets, NO 16x16x256x416 tensor!)
        ep_coeffs: List[np.ndarray] = []
        ep_delays: List[np.ndarray] = []
        ep_dopplers: List[np.ndarray] = []
        ep_theta: List[np.ndarray] = []
        ep_phi: List[np.ndarray] = []
        ep_frame_idx: List[np.ndarray] = []
        ep_ts: List[float] = []
        ep_path_counts: List[int] = []
        step_times: List[float] = []

        for fid in frame_ids:
            fdf = gt_df[gt_df["frame_id"] == fid]
            ts = float(fdf["timestamp_s"].iloc[0])
            pos_map = {r["target_id"]: [r["pos_x_m"], r["pos_y_m"], r["pos_z_m"]] for _, r in fdf.iterrows()}
            vel_map = {r["target_id"]: [r["vel_x_mps"], r["vel_y_mps"], r["vel_z_mps"]] for _, r in fdf.iterrows()}

            obs = sim.step(frame_id=int(fid), timestamp_s=ts, positions=pos_map, velocities=vel_map)
            step_times.append(obs.solver_elapsed_s)
            ep_ts.append(ts)
            ep_path_counts.append(obs.num_valid_paths)

            if obs.num_valid_paths > 0:
                # Store as (P, num_rx_ant, num_tx_ant) for clean axis-0 concatenation
                ep_coeffs.append(np.transpose(obs.cir_ant_coeffs, (2, 0, 1)))
                ep_delays.append(obs.path_delays_s)
                ep_dopplers.append(obs.path_dopplers_hz)
                ep_theta.append(obs.path_theta_r_deg)
                ep_phi.append(obs.path_phi_r_deg)
                ep_frame_idx.append(np.full(obs.num_valid_paths, int(fid), dtype=np.int64))

            for rec in obs.paths:
                all_obs_rows.append(
                    {
                        "scenario_id": scn.scenario_id,
                        "trajectory_id": scn.trajectory_id,
                        "split": scn.split,
                        "frame_id": int(fid),
                        "timestamp_s": ts,
                        "path_index": rec.path_index,
                        "provenance_target_id": rec.provenance_target_id or "UNMAPPED",
                        "obs_delay_ns": rec.delay_s * 1e9,
                        "obs_range_from_delay_m": 0.5 * C_LIGHT * rec.delay_s,
                        "obs_doppler_hz": rec.doppler_hz,
                        "obs_theta_r_deg": rec.theta_r_deg,
                        "obs_phi_r_deg": rec.phi_r_deg,
                        "obs_iso_gain_db": 10.0 * np.log10(max(abs(rec.iso_complex_coeff) ** 2, 1e-30)),
                        "obs_total_ant_power": rec.total_ant_power,
                        "interaction_chain": "-".join(str(x) for x in rec.interaction_chain),
                    }
                )

        # Save compact episode NPZ
        npz_path = obs_dir / f"{scn.trajectory_id}_observations.npz"
        np.savez_compressed(
            npz_path,
            frame_timestamps_s=np.asarray(ep_ts, dtype=np.float64),
            frame_path_counts=np.asarray(ep_path_counts, dtype=np.int64),
            path_frame_id=np.concatenate(ep_frame_idx) if ep_frame_idx else np.zeros((0,), dtype=np.int64),
            cir_ant_coeffs=np.concatenate(ep_coeffs, axis=0) if ep_coeffs else np.zeros((0, 16, 16), dtype=np.complex64),
            path_delays_s=np.concatenate(ep_delays) if ep_delays else np.zeros((0,), dtype=np.float64),
            path_dopplers_hz=np.concatenate(ep_dopplers) if ep_dopplers else np.zeros((0,), dtype=np.float64),
            path_theta_r_deg=np.concatenate(ep_theta) if ep_theta else np.zeros((0,), dtype=np.float64),
            path_phi_r_deg=np.concatenate(ep_phi) if ep_phi else np.zeros((0,), dtype=np.float64),
            clutter_delays_s=sim._clutter_delays_s if sim._clutter_delays_s is not None else np.zeros((0,), dtype=np.float64),
            clutter_cir_ant_coeffs=sim._clutter_coeffs if sim._clutter_coeffs is not None else np.zeros((16, 16, 0), dtype=np.complex64),
        )
        episode_stats.append(
            {
                "trajectory_id": scn.trajectory_id,
                "scenario_id": scn.scenario_id,
                "split": scn.split,
                "num_targets": len(scn.targets),
                "num_frames": len(frame_ids),
                "total_valid_paths": int(sum(ep_path_counts)),
                "mean_warm_step_s": round(float(np.mean(step_times)), 4),
                "npz_size_kb": round(npz_path.stat().st_size / 1024.0, 2),
            }
        )

    full_gt_df = pd.concat(all_gt_dfs, ignore_index=True)
    full_obs_df = pd.DataFrame(all_obs_rows)
    full_gt_df.to_csv(gt_dir / "phase8_1_ground_truth.csv", index=False)
    full_obs_df.to_csv(obs_dir / "phase8_1_observations_summary.csv", index=False)

    gt_val = GroundTruthManager.validate(full_gt_df)

    # Physical consistency audit (compare LoS-visible raw paths against GT range/Doppler)
    merged = pd.merge(
        full_obs_df,
        full_gt_df,
        left_on=["trajectory_id", "frame_id", "provenance_target_id"],
        right_on=["trajectory_id", "frame_id", "target_id"],
        how="inner",
    )
    los_m = merged[merged["gt_los_visible"]]
    range_mae_m = float(np.mean(np.abs(los_m["obs_range_from_delay_m"] - los_m["gt_range_m"]))) if not los_m.empty else None
    dopp_mae_hz = float(np.mean(np.abs(los_m["obs_doppler_hz"] - los_m["gt_expected_doppler_hz"]))) if not los_m.empty else None

    plots_saved = _generate_phase8_1_plots(full_gt_df, full_obs_df, config, rep_dir)

    manifest = {
        "phase": "8.1",
        "mode": mode,
        "dt_s": step_dt,
        "seed": config.seed,
        "sensing_gnb": {
            "gnb_id": config.sensing_gnb.gnb_id,
            "position": config.sensing_gnb.position,
            "look_at": config.sensing_gnb.look_at,
            "array": f"{config.sensing_gnb.array_rows}x{config.sensing_gnb.array_cols}",
        },
        "waveform_design_params": {
            "carrier_frequency_hz": config.waveform.carrier_frequency_hz,
            "bandwidth_hz": config.waveform.bandwidth_hz,
            "subcarrier_spacing_hz": config.waveform.subcarrier_spacing_hz,
            "num_subcarriers": config.waveform.num_subcarriers,
            "num_pulses": config.waveform.num_pulses,
            "pri_s": config.waveform.pri_s,
            "range_resolution_m": round(config.waveform.range_resolution_m, 4),
            "unambiguous_range_m": round(config.waveform.unambiguous_range_m, 4),
            "velocity_resolution_mps": round(config.waveform.velocity_resolution_mps, 4),
            "unambiguous_velocity_mps": round(config.waveform.unambiguous_velocity_mps, 4),
            "cpi_duration_s": round(config.waveform.cpi_duration_s, 6),
            "noise_floor_dbm": round(config.waveform.noise_floor_dbm, 2),
        },
        "episodes": episode_stats,
    }
    with (meta_dir / "phase8_1_manifest.json").open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    quality_report = {
        "ground_truth_validation": gt_val,
        "total_gt_rows": int(len(full_gt_df)),
        "total_observation_paths": int(len(full_obs_df)),
        "scene_loads_count": sim.scene_loads_count,
        "cold_init_s": round(sim.cold_init_s, 3),
        "total_elapsed_s": round(time.perf_counter() - t_total_start, 2),
        "mean_warm_step_s": round(float(np.mean([e["mean_warm_step_s"] for e in episode_stats])), 4),
        "physical_consistency_los": {
            "matched_los_paths": int(len(los_m)),
            "range_from_delay_mae_m": round(range_mae_m, 6) if range_mae_m is not None else None,
            "doppler_mae_hz": round(dopp_mae_hz, 4) if dopp_mae_hz is not None else None,
        },
        "cpu_rss_mb": query_cpu_memory_mb(),
        "gpu_memory_mb": query_gpu_memory_mb(),
        "plots_saved": plots_saved,
    }
    with (rep_dir / "phase8_1_quality_report.json").open("w", encoding="utf-8") as f:
        json.dump(quality_report, f, indent=2)

    logger.info("Phase 8.1 dataset complete -> %s (GT rows=%d, Obs paths=%d, scene_loads=%d)",
                base_out, len(full_gt_df), len(full_obs_df), sim.scene_loads_count)
    return quality_report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate Phase 8.1 ISAC sensing dataset.")
    parser.add_argument("--mode", choices=["smoke", "full"], default="full")
    args = parser.parse_args()
    run_phase8_1_dataset_generation(mode=args.mode)
