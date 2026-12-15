"""Phase 7 expanded multi-scenario dynamic dataset generation, checkpointing, and validation."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from simulation.dataset_generator import validate_dynamic_dataset
from simulation.dynamic_channel_simulator import DynamicChannelSimulator
from simulation.scene_utils import extract_2d_map_geometry, load_munich_scene, validate_trajectory_geometry
from simulation.simulation_config import AetherSenseConfig, load_config
from simulation.trajectory_generator import TrajectorySpec, WaypointSegment, sample_trajectory

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("phase7_expanded_dataset")


def _get_gpu_memory_mb() -> Optional[Dict[str, float]]:
    try:
        import torch

        if torch.cuda.is_available():
            return {
                "allocated_mb": round(torch.cuda.memory_allocated() / (1024 ** 2), 2),
                "reserved_mb": round(torch.cuda.memory_reserved() / (1024 ** 2), 2),
                "max_allocated_mb": round(torch.cuda.max_memory_allocated() / (1024 ** 2), 2),
            }
    except Exception:
        pass
    return None


def build_phase7_trajectory_suite() -> List[TrajectorySpec]:
    """Build 16 diverse Phase 7 trajectories across 8 scenario categories in Munich."""
    return [
        # 1. OPEN_LOS
        TrajectorySpec(
            scenario_id="OPEN_LOS",
            trajectory_id="p7_traj_01_open_los_high_alt",
            split="train",
            description="High-altitude open plaza LoS patrol with hover.",
            start_pos=[22.0, 82.0, 22.0],
            segments=[
                WaypointSegment([58.0, 88.0, 24.0], duration_s=4.0, mode="linear", label="open_los_east"),
                WaypointSegment([58.0, 88.0, 24.0], duration_s=1.5, mode="hover", label="open_los_hover"),
                WaypointSegment([54.0, 118.0, 20.0], duration_s=4.0, mode="decelerate", label="open_los_north"),
            ],
        ),
        TrajectorySpec(
            scenario_id="OPEN_LOS",
            trajectory_id="p7_traj_02_open_los_test_low",
            split="test",
            description="Held-out open LoS diagonal sweep at medium altitude.",
            start_pos=[18.0, 92.0, 10.0],
            segments=[
                WaypointSegment([55.0, 108.0, 13.0], duration_s=4.0, mode="accelerate", label="open_los_diag"),
                WaypointSegment([30.0, 120.0, 15.0], duration_s=3.5, mode="linear", label="open_los_return"),
            ],
        ),
        # 2. URBAN_LOS
        TrajectorySpec(
            scenario_id="URBAN_LOS",
            trajectory_id="p7_traj_03_urban_los_corridor",
            split="train",
            description="Urban LoS cruise parallel to primary gNB.",
            start_pos=[14.0, 52.0, 12.0],
            segments=[
                WaypointSegment([46.0, 68.0, 14.0], duration_s=4.0, mode="linear", label="urban_los_ne"),
                WaypointSegment([72.0, 74.0, 11.0], duration_s=3.5, mode="linear", label="urban_los_east"),
            ],
        ),
        TrajectorySpec(
            scenario_id="URBAN_LOS",
            trajectory_id="p7_traj_04_urban_los_val",
            split="val",
            description="Validation urban LoS patrol with curved turn.",
            start_pos=[16.0, 48.0, 16.0],
            segments=[
                WaypointSegment([52.0, 62.0, 16.0], duration_s=4.0, mode="curved", turn_offset=[8.0, -6.0, 0.0], label="urban_los_curve"),
                WaypointSegment([36.0, 86.0, 14.0], duration_s=3.5, mode="decelerate", label="urban_los_plaza"),
            ],
        ),
        # 3. URBAN_NLOS
        TrajectorySpec(
            scenario_id="URBAN_NLOS",
            trajectory_id="p7_traj_05_prolonged_west_nlos",
            split="train",
            description="Prolonged deep NLoS flight behind Neues Rathaus.",
            start_pos=[-18.0, 60.5, 2.0],
            segments=[
                WaypointSegment([-33.5, 61.0, 2.5], duration_s=4.0, mode="linear", label="deep_nlos_west"),
                WaypointSegment([-33.5, 61.0, 2.5], duration_s=1.5, mode="hover", label="deep_nlos_hover"),
                WaypointSegment([-20.0, 61.5, 3.0], duration_s=3.5, mode="linear", label="deep_nlos_east"),
            ],
        ),
        TrajectorySpec(
            scenario_id="URBAN_NLOS",
            trajectory_id="p7_traj_06_prolonged_east_nlos_test",
            split="test",
            description="Held-out prolonged east canyon NLoS flight.",
            start_pos=[88.5, 42.0, 3.5],
            segments=[
                WaypointSegment([88.5, 10.0, 2.0], duration_s=4.5, mode="decelerate", label="east_nlos_south"),
                WaypointSegment([88.5, 34.0, 3.0], duration_s=4.0, mode="accelerate", label="east_nlos_north"),
            ],
        ),
        # 4. BUILDING_EDGE_DIFFRACTION
        TrajectorySpec(
            scenario_id="BUILDING_EDGE_DIFFRACTION",
            trajectory_id="p7_traj_07_shadow_grazing_train",
            split="train",
            description="Repeated grazing crossings near Neues Rathaus shadow edge.",
            start_pos=[6.0, 70.0, 3.0],
            segments=[
                WaypointSegment([-16.0, 62.0, 2.5], duration_s=3.5, mode="linear", label="edge_cross_1"),
                WaypointSegment([-8.0, 78.0, 4.0], duration_s=3.0, mode="curved", turn_offset=[-6.0, 3.0, 0.0], label="edge_cross_2"),
                WaypointSegment([-19.0, 61.5, 2.5], duration_s=3.5, mode="linear", label="edge_cross_3"),
            ],
        ),
        TrajectorySpec(
            scenario_id="BUILDING_EDGE_DIFFRACTION",
            trajectory_id="p7_traj_08_shadow_grazing_test",
            split="test",
            description="Held-out shadow-boundary oscillation at 5m altitude.",
            start_pos=[4.0, 74.0, 5.0],
            segments=[
                WaypointSegment([-17.0, 63.0, 4.0], duration_s=3.5, mode="linear", label="test_edge_in"),
                WaypointSegment([-10.0, 82.0, 5.5], duration_s=3.5, mode="linear", label="test_edge_out"),
                WaypointSegment([-21.0, 62.0, 3.5], duration_s=3.5, mode="decelerate", label="test_edge_back"),
            ],
        ),
        # 5. REFLECTION_DOMINATED
        TrajectorySpec(
            scenario_id="REFLECTION_DOMINATED",
            trajectory_id="p7_traj_09_east_reflection_canyon",
            split="train",
            description="East street canyon dominated by wall specular reflections.",
            start_pos=[78.0, 68.0, 8.0],
            segments=[
                WaypointSegment([87.5, 45.0, 6.0], duration_s=3.5, mode="linear", label="refl_entry"),
                WaypointSegment([88.5, 22.0, 5.0], duration_s=4.0, mode="linear", label="refl_canyon"),
                WaypointSegment([82.0, 58.0, 9.0], duration_s=4.0, mode="accelerate", label="refl_exit"),
            ],
        ),
        TrajectorySpec(
            scenario_id="REFLECTION_DOMINATED",
            trajectory_id="p7_traj_10_east_reflection_val",
            split="val",
            description="Validation east canyon reflection sweep.",
            start_pos=[84.0, 62.0, 7.5],
            segments=[
                WaypointSegment([88.5, 26.0, 4.5], duration_s=4.5, mode="decelerate", label="val_refl_in"),
                WaypointSegment([86.0, 55.0, 8.0], duration_s=4.0, mode="accelerate", label="val_refl_out"),
            ],
        ),
        # 6. LOS_NLOS_TRANSITION
        TrajectorySpec(
            scenario_id="LOS_NLOS_TRANSITION",
            trajectory_id="p7_traj_11_sudden_blockage_train",
            split="train",
            description="Fast LoS-to-NLoS sudden blockage and recovery.",
            start_pos=[32.0, 76.0, 5.5],
            segments=[
                WaypointSegment([-26.0, 61.5, 2.5], duration_s=4.5, mode="linear", label="fast_blockage"),
                WaypointSegment([8.0, 82.0, 7.0], duration_s=4.5, mode="accelerate", label="fast_recovery"),
            ],
        ),
        TrajectorySpec(
            scenario_id="LOS_NLOS_TRANSITION",
            trajectory_id="p7_traj_12_sudden_blockage_test",
            split="test",
            description="Held-out sudden LoS-to-NLoS transition & hover.",
            start_pos=[28.0, 80.0, 6.0],
            segments=[
                WaypointSegment([-28.0, 61.0, 2.5], duration_s=4.5, mode="linear", label="test_blockage"),
                WaypointSegment([-28.0, 61.0, 2.5], duration_s=1.5, mode="hover", label="test_nlos_hover"),
                WaypointSegment([-10.0, 88.0, 9.0], duration_s=4.0, mode="accelerate", label="test_north_rec"),
            ],
        ),
        # 7. BACKUP_LINK_RECOVERY
        TrajectorySpec(
            scenario_id="BACKUP_LINK_RECOVERY",
            trajectory_id="p7_traj_13_backup_handover_train",
            split="train",
            description="Move from primary gNB plaza into gNB_backup north-west coverage.",
            start_pos=[18.0, 78.0, 8.0],
            segments=[
                WaypointSegment([-22.0, 62.0, 4.0], duration_s=3.5, mode="linear", label="primary_shadow"),
                WaypointSegment([-12.0, 86.0, 22.0], duration_s=3.5, mode="accelerate", label="corridor_climb"),
                WaypointSegment([-40.0, 98.0, 24.0], duration_s=3.5, mode="decelerate", label="backup_zone"),
            ],
        ),
        TrajectorySpec(
            scenario_id="BACKUP_LINK_RECOVERY",
            trajectory_id="p7_traj_14_backup_handover_test",
            split="test",
            description="Held-out backup-link handover and return to primary plaza.",
            start_pos=[24.0, 84.0, 7.0],
            segments=[
                WaypointSegment([-24.0, 62.0, 3.5], duration_s=3.5, mode="linear", label="test_prim_drop"),
                WaypointSegment([-14.0, 88.0, 22.0], duration_s=3.5, mode="linear", label="test_corridor_climb"),
                WaypointSegment([-38.0, 100.0, 24.0], duration_s=3.5, mode="linear", label="test_backup_hold"),
                WaypointSegment([14.0, 90.0, 14.0], duration_s=4.0, mode="accelerate", label="test_return_prim"),
            ],
        ),
        # 8. HIGH_MOBILITY
        TrajectorySpec(
            scenario_id="HIGH_MOBILITY",
            trajectory_id="p7_traj_15_high_speed_sweep_train",
            split="train",
            description="High-speed (18-24 m/s) rapid channel variation sweep.",
            start_pos=[64.0, 96.0, 12.0],
            segments=[
                WaypointSegment([-28.0, 62.0, 3.0], duration_s=4.5, mode="accelerate", label="high_speed_west"),
                WaypointSegment([48.0, 78.0, 15.0], duration_s=4.0, mode="linear", label="high_speed_east"),
            ],
        ),
        TrajectorySpec(
            scenario_id="HIGH_MOBILITY",
            trajectory_id="p7_traj_16_high_speed_test",
            split="test",
            description="Held-out high-mobility speed & altitude generalization test.",
            start_pos=[60.0, 82.0, 18.0],
            segments=[
                WaypointSegment([-25.0, 61.5, 4.0], duration_s=4.0, mode="linear", label="hm_dive_west"),
                WaypointSegment([35.0, 105.0, 22.0], duration_s=3.5, mode="accelerate", label="hm_climb_ne"),
            ],
        ),
    ]


def validate_expanded_dataset(df: pd.DataFrame, baseline_df: Optional[pd.DataFrame] = None) -> Dict[str, Any]:
    """Run Phase 7 expanded validation: base checks + scenario/drift/independence checks."""
    base_report = validate_dynamic_dataset(df)
    issues = list(base_report["issues"])

    # Trajectory uniqueness & scenario distribution
    n_trajs = int(df["trajectory_id"].nunique())
    scen_counts = {str(k): int(v) for k, v in df.groupby("scenario_id")["trajectory_id"].nunique().items()}
    scen_rows = {str(k): int(v) for k, v in df["scenario_id"].value_counts().items()}

    # Velocity validity check
    vel_cols = ["velocity_x", "velocity_y", "velocity_z"]
    invalid_vel = int((~np.isfinite(df[vel_cols].to_numpy())).sum())
    if invalid_vel > 0:
        issues.append(f"Found {invalid_vel} non-finite velocity entries.")

    # Label consistency check: outage_label == 1 => degradation_label == 1
    inconsistent_labels = int(((df["outage_label"] == 1) & (df["degradation_label"] == 0)).sum())
    if inconsistent_labels > 0:
        issues.append(f"Found {inconsistent_labels} rows with outage=1 but degradation=0.")

    # Trajectory spatial separation check between train and test splits (centroid distance)
    train_df = df[df["split"] == "train"]
    test_df = df[df["split"] == "test"]
    min_centroid_dist_m = None
    if not train_df.empty and not test_df.empty:
        tr_c = train_df.groupby("trajectory_id")[["drone_x", "drone_y", "drone_z"]].mean().to_numpy()
        te_c = test_df.groupby("trajectory_id")[["drone_x", "drone_y", "drone_z"]].mean().to_numpy()
        dists = np.linalg.norm(tr_c[:, None, :] - te_c[None, :, :], axis=-1)
        min_centroid_dist_m = float(np.min(dists))

    # Feature distribution drift vs Phase 3 baseline
    drift_stats: Dict[str, Any] = {}
    if baseline_df is not None and not baseline_df.empty:
        for col in ["snr_proxy_db", "rms_delay_spread_ns", "doppler_hz", "speed_mps", "distance_to_gnb_m"]:
            if col in df.columns and col in baseline_df.columns:
                a = df[col].dropna().to_numpy(dtype=float)
                b = baseline_df[col].dropna().to_numpy(dtype=float)
                if len(a) > 0 and len(b) > 0:
                    drift_stats[col] = {
                        "phase3_mean": round(float(np.mean(b)), 3),
                        "phase3_std": round(float(np.std(b)), 3),
                        "phase7_mean": round(float(np.mean(a)), 3),
                        "phase7_std": round(float(np.std(a)), 3),
                    }

    base_report["validation_passed"] = len(issues) == 0
    base_report["issues"] = issues
    base_report["scenario_trajectory_counts"] = scen_counts
    base_report["scenario_row_counts"] = scen_rows
    base_report["invalid_velocities"] = invalid_vel
    base_report["label_inconsistencies"] = inconsistent_labels
    base_report["min_train_test_centroid_dist_m"] = min_centroid_dist_m
    base_report["feature_drift_vs_phase3"] = drift_stats
    return base_report


def generate_phase7_dataset_plots(
    df: pd.DataFrame,
    map_geo: Dict[str, Any],
    config: AetherSenseConfig,
    plots_dir: Path,
) -> List[str]:
    plots_dir.mkdir(parents=True, exist_ok=True)
    saved: List[str] = []

    # 1. Expanded trajectories on Munich 2D map
    fig, ax = plt.subplots(figsize=(11, 9))
    for b in map_geo["buildings"]:
        poly = np.asarray(b["polygon"])
        ax.fill(poly[:, 0], poly[:, 1], color="#cbd5e1", edgecolor="#64748b", linewidth=0.5, alpha=0.6)
    for gnb in config.gnbs:
        marker = "^" if gnb.is_primary else "s"
        color = "#2563eb" if gnb.is_primary else "#7c3aed"
        ax.scatter(gnb.position[0], gnb.position[1], marker=marker, s=140, c=color, zorder=6, label=gnb.gnb_id)
    for tid, grp in df.groupby("trajectory_id", sort=False):
        ax.plot(grp["drone_x"], grp["drone_y"], linewidth=1.1, alpha=0.5, color="#334155")
        los_m = grp["los_available"].to_numpy(dtype=bool)
        ax.scatter(grp.loc[los_m, "drone_x"], grp.loc[los_m, "drone_y"], c="#16a34a", s=12, zorder=4)
        ax.scatter(grp.loc[~los_m, "drone_x"], grp.loc[~los_m, "drone_y"], c="#dc2626", s=14, marker="x", zorder=5)
    ax.set_xlim(-65, 115)
    ax.set_ylim(-10, 135)
    ax.set_xlabel("X (m)")
    ax.set_ylabel("Y (m)")
    ax.set_title("Phase 7 Expanded Drone Trajectories in Munich (Green=LoS, Red=NLoS)")
    ax.legend(loc="upper right")
    ax.grid(True, alpha=0.25)
    p1 = plots_dir / "phase7_trajectories_2d_map.png"
    fig.tight_layout()
    fig.savefig(p1, dpi=180)
    plt.close(fig)
    saved.append(str(p1))

    # 2. Scenario & class distribution
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    scen_df = df.groupby("scenario_id")[["degradation_label", "outage_label", "los_available"]].mean()
    scen_df.plot(kind="bar", ax=axes[0], color=["#f97316", "#dc2626", "#16a34a"])
    axes[0].set_title("LoS, Degradation & Outage Rates by Scenario")
    axes[0].set_ylabel("Fraction")
    axes[0].tick_params(axis="x", rotation=35)
    axes[0].grid(True, axis="y", alpha=0.25)

    axes[1].hist(df["snr_proxy_db"].dropna(), bins=30, color="#0284c7", alpha=0.8, edgecolor="white")
    axes[1].axvline(config.link_budget.snr_degradation_threshold_db, color="orange", linestyle="--", label="Degradation (10 dB)")
    axes[1].axvline(config.link_budget.snr_outage_threshold_db, color="red", linestyle="--", label="Outage (0 dB)")
    axes[1].set_title("Phase 7 SNR Proxy Distribution")
    axes[1].set_xlabel("SNR Proxy (dB)")
    axes[1].set_ylabel("Sample Count")
    axes[1].legend()
    axes[1].grid(True, alpha=0.25)
    p2 = plots_dir / "phase7_dataset_distribution.png"
    fig.tight_layout()
    fig.savefig(p2, dpi=180)
    plt.close(fig)
    saved.append(str(p2))

    return saved


def run_expanded_generation(
    mode: str = "full",
    config_path: Path | None = None,
    use_cache: bool = True,
) -> Dict[str, Any]:
    config = load_config(config_path)
    np.random.seed(config.seed)

    specs = build_phase7_trajectory_suite()
    if mode == "smoke":
        specs = specs[:4]
        dt_s = config.simulation.smoke_dt_s
    else:
        dt_s = config.simulation.default_dt_s

    cache_dir = PROJECT_ROOT / "simulation" / "trajectories" / "cache_phase7"
    out_dir = PROJECT_ROOT / "datasets" / "phase7"
    out_dir.mkdir(parents=True, exist_ok=True)
    plots_dir = PROJECT_ROOT / "simulation" / "outputs" / "phase7"

    sim = DynamicChannelSimulator(config=config, batch_size=48)
    dfs: List[pd.DataFrame] = []
    beam_snrs_list: List[np.ndarray] = []
    beam_gains_list: List[np.ndarray] = []
    geom_reports: List[Dict[str, Any]] = []

    t_all = time.perf_counter()
    for i, spec in enumerate(specs):
        logger.info("[%d/%d] Simulating %s (%s)...", i + 1, len(specs), spec.trajectory_id, spec.scenario_id)
        df_t, arr_t, g_info = sim.simulate_trajectory(spec, dt_s=dt_s, cache_dir=cache_dir if use_cache else None)
        g_info["scenario_id"] = spec.scenario_id
        g_info["gpu_memory"] = _get_gpu_memory_mb()
        dfs.append(df_t)
        beam_snrs_list.append(arr_t["beam_snrs_db"])
        beam_gains_list.append(arr_t["beam_gains"])
        geom_reports.append(g_info)

    full_df = pd.concat(dfs, ignore_index=True)
    full_beam_snrs = np.concatenate(beam_snrs_list, axis=0)
    full_beam_gains = np.concatenate(beam_gains_list, axis=0)

    csv_out = out_dir / "expanded_dynamic_dataset.csv"
    npz_out = out_dir / "expanded_dynamic_dataset.npz"
    report_out = out_dir / "expanded_dataset_quality_report.json"

    full_df.to_csv(csv_out, index=False)
    np.savez_compressed(
        npz_out,
        beam_snrs_db=full_beam_snrs,
        beam_gains=full_beam_gains,
        gnb_ids=np.array([g.gnb_id for g in config.gnbs]),
        trajectory_ids=full_df["trajectory_id"].to_numpy(dtype=str),
        timestamps_s=full_df["timestamp_s"].to_numpy(dtype=np.float64),
        positions=full_df[["drone_x", "drone_y", "drone_z"]].to_numpy(dtype=np.float64),
        los_available=full_df["los_available"].to_numpy(dtype=bool),
        degradation_label=full_df["degradation_label"].to_numpy(dtype=np.int64),
        outage_label=full_df["outage_label"].to_numpy(dtype=np.int64),
    )

    baseline_csv = PROJECT_ROOT / "datasets" / "dynamic_drone_channel_dataset.csv"
    baseline_df = pd.read_csv(baseline_csv) if baseline_csv.exists() else None
    report = validate_expanded_dataset(full_df, baseline_df=baseline_df)
    report["mode"] = mode
    report["dt_s"] = dt_s
    report["total_elapsed_s"] = round(time.perf_counter() - t_all, 2)
    report["trajectory_geometry_validation"] = geom_reports

    scene = load_munich_scene(frequency_hz=config.frequency_hz, merge_shapes=config.merge_shapes)
    map_geo = extract_2d_map_geometry(scene)
    report["plots_saved"] = generate_phase7_dataset_plots(full_df, map_geo, config, plots_dir)

    with report_out.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    logger.info("Phase 7 expanded dataset complete: %d rows, %d trajectories, validation_passed=%s",
                report["total_rows"], report["num_trajectories"], report["validation_passed"])
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Phase 7 expanded dynamic dataset generation.")
    parser.add_argument("--mode", choices=["smoke", "full"], default="full")
    parser.add_argument("--no-cache", action="store_true")
    args = parser.parse_args()
    run_expanded_generation(mode=args.mode, use_cache=not args.no_cache)
