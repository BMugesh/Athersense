"""Reproducible multi-trajectory dynamic dataset generation, validation, and Phase 3 plots."""

from __future__ import annotations

import argparse
import hashlib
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

from simulation.doppler_analyzer import evaluate_doppler_vs_geometry
from simulation.dynamic_channel_simulator import DynamicChannelSimulator
from simulation.scene_utils import extract_2d_map_geometry, load_munich_scene
from simulation.simulation_config import AetherSenseConfig, load_config
from simulation.trajectory_generator import TrajectorySpec, build_default_trajectory_suite

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("dataset_generator")


def validate_dynamic_dataset(df: pd.DataFrame) -> Dict[str, Any]:
    """Run comprehensive Phase 3 validation checks on the generated time-series dataset."""
    issues: List[str] = []

    if df.empty:
        issues.append("Dataset is empty.")

    required_cols = [
        "scenario_id", "trajectory_id", "split", "sample_id", "timestamp_s",
        "drone_x", "drone_y", "drone_z", "velocity_x", "velocity_y", "velocity_z",
        "speed_mps", "heading_rad", "distance_to_gnb_m", "los_available",
        "multipath_detected", "path_count", "first_arrival_delay_ns",
        "strongest_path_amplitude", "total_path_power_statistic",
        "rms_delay_spread_ns", "mean_excess_delay_ns", "maximum_excess_delay_ns",
        "doppler_hz", "channel_variation", "link_quality_proxy",
        "degradation_label", "outage_label", "data_validity",
    ]
    missing_cols = [c for c in required_cols if c not in df.columns]
    if missing_cols:
        issues.append(f"Missing required columns: {missing_cols}")

    # Coordinate validity
    coord_cols = ["drone_x", "drone_y", "drone_z"]
    invalid_coords = int((~np.isfinite(df[coord_cols].to_numpy())).sum())
    if invalid_coords > 0:
        issues.append(f"Found {invalid_coords} non-finite coordinates.")

    # Impossible speed check (> 50 m/s for urban quadrotor drone)
    max_speed = float(df["speed_mps"].max()) if len(df) else 0.0
    impossible_speeds = int((df["speed_mps"] > 50.0).sum() + (df["speed_mps"] < 0.0).sum())
    if impossible_speeds > 0:
        issues.append(f"Found {impossible_speeds} samples with impossible drone speeds.")

    # Per-trajectory temporal ordering and duplicate timestamp check
    dup_timestamps = 0
    ordering_errors = 0
    for tid, grp in df.groupby("trajectory_id"):
        ts = grp["timestamp_s"].to_numpy()
        if len(ts) != len(np.unique(ts)):
            dup_timestamps += int(len(ts) - len(np.unique(ts)))
        if len(ts) > 1 and not np.all(np.diff(ts) > 0):
            ordering_errors += 1

    if dup_timestamps > 0:
        issues.append(f"Found {dup_timestamps} duplicate timestamps within trajectories.")
    if ordering_errors > 0:
        issues.append(f"Found {ordering_errors} trajectories with non-monotonic timestamps.")

    # Numerical instability (Inf values in numeric columns)
    num_df = df.select_dtypes(include=[np.number])
    inf_count = int(np.isinf(num_df.to_numpy()).sum())
    if inf_count > 0:
        issues.append(f"Found {inf_count} infinite values in numeric columns.")

    # Missing value summary (preserved intentionally as NaN where no paths exist!)
    missing_counts = {col: int(cnt) for col, cnt in df.isna().sum().items() if cnt > 0}

    # Check that rows with multipath_detected == False actually keep NaNs (not fabricated zeros!)
    no_path_rows = df[~df["multipath_detected"]]
    fabricated_zeros = 0
    if not no_path_rows.empty:
        fabricated_zeros = int(no_path_rows["strongest_path_amplitude"].notna().sum())
        if fabricated_zeros > 0:
            issues.append("Rows with multipath_detected=False contain non-NaN amplitude.")

    # Trajectory split summary
    split_counts = df.groupby("split")["trajectory_id"].nunique().to_dict()
    split_rows = df["split"].value_counts().to_dict()

    # Reproducibility digest of deterministic columns
    digest_cols = ["trajectory_id", "timestamp_s", "drone_x", "drone_y", "drone_z", "path_count", "los_available"]
    digest_str = df[digest_cols].to_csv(index=False)
    repro_hash = hashlib.sha256(digest_str.encode("utf-8")).hexdigest()[:16]

    report = {
        "validation_passed": len(issues) == 0,
        "issues": issues,
        "total_rows": int(len(df)),
        "num_trajectories": int(df["trajectory_id"].nunique()),
        "trajectory_ids": list(df["trajectory_id"].unique()),
        "trajectories_per_split": {str(k): int(v) for k, v in split_counts.items()},
        "rows_per_split": {str(k): int(v) for k, v in split_rows.items()},
        "los_fraction": float(df["los_available"].mean()),
        "multipath_detected_fraction": float(df["multipath_detected"].mean()),
        "degradation_fraction": float(df["degradation_label"].mean()),
        "outage_fraction": float(df["outage_label"].mean()),
        "data_validity_counts": {str(k): int(v) for k, v in df["data_validity"].value_counts().items()},
        "max_speed_mps": max_speed,
        "duplicate_timestamps": dup_timestamps,
        "ordering_errors": ordering_errors,
        "invalid_coordinates": invalid_coords,
        "infinite_numeric_values": inf_count,
        "missing_value_counts": missing_counts,
        "reproducibility_sha256_prefix": repro_hash,
    }
    return report


def generate_phase3_plots(
    df: pd.DataFrame,
    map_geo: Dict[str, Any],
    config: AetherSenseConfig,
    plots_dir: Path,
) -> List[str]:
    """Produce Phase 3 trajectory, LoS/NLoS, Doppler, delay spread, and degradation visualizations."""
    plots_dir.mkdir(parents=True, exist_ok=True)
    saved: List[str] = []

    # 1. 2D Munich Map + Trajectories colored by LoS/NLoS
    fig, ax = plt.subplots(figsize=(11, 9))
    for b in map_geo["buildings"]:
        poly = np.asarray(b["polygon"])
        ax.fill(poly[:, 0], poly[:, 1], color="#cbd5e1", edgecolor="#64748b", linewidth=0.5, alpha=0.65)

    for gnb in config.gnbs:
        marker = "^" if gnb.is_primary else "s"
        color = "#2563eb" if gnb.is_primary else "#7c3aed"
        ax.scatter(gnb.position[0], gnb.position[1], marker=marker, s=140, c=color, zorder=6, label=gnb.gnb_id)

    for tid, grp in df.groupby("trajectory_id", sort=False):
        ax.plot(grp["drone_x"], grp["drone_y"], linewidth=1.2, alpha=0.55, color="#334155")
        los_m = grp["los_available"].to_numpy(dtype=bool)
        ax.scatter(grp.loc[los_m, "drone_x"], grp.loc[los_m, "drone_y"], c="#16a34a", s=16, zorder=4)
        ax.scatter(grp.loc[~los_m, "drone_x"], grp.loc[~los_m, "drone_y"], c="#dc2626", s=18, marker="x", zorder=5)
        ax.annotate(tid.replace("traj_", "T"), (grp["drone_x"].iloc[0], grp["drone_y"].iloc[0]), fontsize=7)

    ax.set_xlim(-70, 120)
    ax.set_ylim(-20, 130)
    ax.set_xlabel("X (m)")
    ax.set_ylabel("Y (m)")
    ax.set_title("AetherSense Munich 2D Urban Map & Dynamic Drone Trajectories (Green=LoS, Red=NLoS)")
    ax.legend(loc="upper right")
    ax.grid(True, alpha=0.25)
    p1 = plots_dir / "trajectories_2d_map.png"
    fig.tight_layout()
    fig.savefig(p1, dpi=180)
    plt.close(fig)
    saved.append(str(p1))

    # 2. Channel Features vs Time (up to 3 representative trajectories)
    rep_ids = list(df["trajectory_id"].unique())[:3]
    fig, axes = plt.subplots(4, 1, figsize=(12, 11), sharex=False)
    for tid in rep_ids:
        grp = df[df["trajectory_id"] == tid]
        t = grp["timestamp_s"]
        axes[0].plot(t, grp["snr_proxy_db"], label=tid)
        axes[1].plot(t, grp["path_count"], label=tid)
        axes[2].plot(t, grp["rms_delay_spread_ns"], label=tid)
        axes[3].plot(t, grp["doppler_hz"], label=tid)

    axes[0].axhline(config.link_budget.snr_degradation_threshold_db, linestyle="--", color="orange", alpha=0.7)
    axes[0].axhline(config.link_budget.snr_outage_threshold_db, linestyle="--", color="red", alpha=0.7)
    axes[0].set_ylabel("SNR Proxy (dB)")
    axes[0].set_title("Dynamic Channel Features Over Time")
    axes[0].legend(fontsize=8)
    axes[1].set_ylabel("Path Count")
    axes[2].set_ylabel("RMS Delay Spread (ns)")
    axes[3].set_ylabel("Mean Doppler (Hz)")
    axes[3].set_xlabel("Time (s)")
    for ax in axes:
        ax.grid(True, alpha=0.25)
    p2 = plots_dir / "channel_features_vs_time.png"
    fig.tight_layout()
    fig.savefig(p2, dpi=180)
    plt.close(fig)
    saved.append(str(p2))

    # 3. Link Degradation & LoS/NLoS Timeline for first trajectory with transitions
    target_tid = rep_ids[0]
    grp = df[df["trajectory_id"] == target_tid]
    fig, ax = plt.subplots(figsize=(12, 4.5))
    t = grp["timestamp_s"]
    ax.plot(t, grp["link_quality_proxy"], color="#0284c7", linewidth=2.0, label="Link Quality Proxy")
    ax.fill_between(t, 0, 1, where=~grp["los_available"], color="#fca5a5", alpha=0.35, label="NLoS Region")
    ax.scatter(t[grp["degradation_label"] == 1], grp.loc[grp["degradation_label"] == 1, "link_quality_proxy"],
               c="#f97316", s=35, zorder=5, label="Degradation")
    ax.scatter(t[grp["outage_label"] == 1], grp.loc[grp["outage_label"] == 1, "link_quality_proxy"],
               c="#dc2626", s=55, marker="X", zorder=6, label="Outage")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Link Quality [0..1]")
    ax.set_title(f"LoS/NLoS & Link Degradation Timeline — {target_tid}")
    ax.legend(loc="best")
    ax.grid(True, alpha=0.25)
    p3 = plots_dir / "los_nlos_degradation_timeline.png"
    fig.tight_layout()
    fig.savefig(p3, dpi=180)
    plt.close(fig)
    saved.append(str(p3))

    return saved


def run_dataset_generation(
    mode: str = "full",
    config_path: Path | None = None,
    use_cache: bool = True,
    run_doppler_study: bool = True,
) -> Dict[str, Any]:
    """Execute Phase 3 simulation, export CSV/NPZ/JSON, and produce validation plots."""
    config = load_config(config_path)
    np.random.seed(config.seed)

    all_specs: List[TrajectorySpec] = build_default_trajectory_suite()
    if mode == "smoke":
        selected_ids = {
            "traj_01_west_shadow_entry",
            "traj_04_plaza_los_patrol",
            "traj_07_test_west_transition",
        }
        specs = [s for s in all_specs if s.trajectory_id in selected_ids]
        dt_s = config.simulation.smoke_dt_s
    else:
        specs = all_specs
        dt_s = config.simulation.default_dt_s

    simulator = DynamicChannelSimulator(config=config)
    gnb_checks = simulator.validate_gnb_placements()
    logger.info("gNB geometry checks: %s", gnb_checks)

    cache_dir = PROJECT_ROOT / "simulation" / "trajectories" / "cache" if use_cache else None

    dfs: List[pd.DataFrame] = []
    traj_arrays: Dict[str, Dict[str, np.ndarray]] = {}
    traj_validation: List[Dict[str, Any]] = []

    for spec in specs:
        df_t, arr_t, val_t = simulator.simulate_trajectory(spec, dt_s=dt_s, cache_dir=cache_dir)
        dfs.append(df_t)
        traj_arrays[spec.trajectory_id] = arr_t
        traj_validation.append(val_t)

    full_df = pd.concat(dfs, ignore_index=True)

    datasets_dir = PROJECT_ROOT / "datasets"
    datasets_dir.mkdir(parents=True, exist_ok=True)
    csv_path = datasets_dir / "dynamic_drone_channel_dataset.csv"
    npz_path = datasets_dir / "dynamic_drone_channel_dataset.npz"
    report_path = datasets_dir / "dataset_quality_report.json"

    full_df.to_csv(csv_path, index=False)

    # Save stacked NPZ plus per-trajectory beam arrays for Phase 5
    npz_payload: Dict[str, Any] = {
        "trajectory_id": full_df["trajectory_id"].to_numpy(dtype=str),
        "split": full_df["split"].to_numpy(dtype=str),
        "timestamp_s": full_df["timestamp_s"].to_numpy(dtype=np.float64),
        "positions": full_df[["drone_x", "drone_y", "drone_z"]].to_numpy(dtype=np.float64),
        "velocities": full_df[["velocity_x", "velocity_y", "velocity_z"]].to_numpy(dtype=np.float64),
        "los_available": full_df["los_available"].to_numpy(dtype=bool),
        "snr_proxy_db": full_df["snr_proxy_db"].to_numpy(dtype=np.float64),
        "link_quality_proxy": full_df["link_quality_proxy"].to_numpy(dtype=np.float64),
        "degradation_label": full_df["degradation_label"].to_numpy(dtype=np.int64),
        "outage_label": full_df["outage_label"].to_numpy(dtype=np.int64),
        "beam_gains": np.concatenate([traj_arrays[s.trajectory_id]["beam_gains"] for s in specs], axis=0),
        "beam_snrs_db": np.concatenate([traj_arrays[s.trajectory_id]["beam_snrs_db"] for s in specs], axis=0),
        "gnb_ids": np.asarray([g.gnb_id for g in config.gnbs], dtype=str),
        "gnb_positions": np.asarray([g.position for g in config.gnbs], dtype=np.float64),
    }
    np.savez_compressed(npz_path, **npz_payload)

    # Extract 2D map geometry for Digital Twin UI and plots
    scene = load_munich_scene(frequency_hz=config.frequency_hz, merge_shapes=False)
    map_geo = extract_2d_map_geometry(scene)
    map_geo["gnbs"] = [
        {"gnb_id": g.gnb_id, "position": g.position, "look_at": g.look_at, "is_primary": g.is_primary}
        for g in config.gnbs
    ]
    map_out_path = PROJECT_ROOT / "simulation" / "outputs" / "munich_2d_map.json"
    map_out_path.parent.mkdir(parents=True, exist_ok=True)
    with map_out_path.open("w", encoding="utf-8") as f:
        json.dump(map_geo, f, indent=2)

    plots_saved = generate_phase3_plots(
        full_df, map_geo, config, PROJECT_ROOT / "simulation" / "outputs" / "phase3_plots"
    )

    doppler_study = None
    if run_doppler_study:
        doppler_out = PROJECT_ROOT / "simulation" / "outputs" / "doppler_evolution_comparison.json"
        doppler_study = evaluate_doppler_vs_geometry(
            scene_loader=load_munich_scene,
            tx_pos=config.primary_gnb.position,
            frequency_hz=config.frequency_hz,
            output_path=doppler_out,
        )

    quality_report = validate_dynamic_dataset(full_df)
    quality_report["mode"] = mode
    quality_report["dt_s"] = dt_s
    quality_report["gnb_geometry_checks"] = gnb_checks
    quality_report["trajectory_geometry_validation"] = traj_validation
    quality_report["plots_saved"] = plots_saved
    quality_report["map_geometry_file"] = str(map_out_path.relative_to(PROJECT_ROOT))
    if doppler_study is not None:
        quality_report["doppler_comparison_file"] = "simulation/outputs/doppler_evolution_comparison.json"

    with report_path.open("w", encoding="utf-8") as f:
        json.dump(quality_report, f, indent=2)

    logger.info(
        "Phase 3 dataset generated: %s (%d rows, passed=%s)",
        csv_path, len(full_df), quality_report["validation_passed"],
    )
    return quality_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate AetherSense dynamic drone channel dataset.")
    parser.add_argument("--mode", choices=["smoke", "full"], default="full")
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--skip-doppler-study", action="store_true")
    args = parser.parse_args()
    report = run_dataset_generation(
        mode=args.mode,
        use_cache=not args.no_cache,
        run_doppler_study=not args.skip_doppler_study,
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
