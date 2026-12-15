"""Leakage-free predictive propagation dataset builder with trajectory-grouped splits."""

from __future__ import annotations

import json
import pickle
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from network_intelligence.phase8_5.geometry import (
    GeometricVisibilityKernel,
    ReflectionKernel,
)
from network_intelligence.phase8_5.propagation.propagation_features import (
    extract_causal_propagation_features,
)
from network_intelligence.phase8_5.propagation.verification_labeler import (
    attach_verified_rf_labels,
    compute_lookahead_transition_labels,
)
from simulation.simulation_config import PROJECT_ROOT, load_config

DEFAULT_PROP_OUT_DIR = PROJECT_ROOT / "simulation" / "outputs" / "phase8_5_2" / "propagation"


def _assign_trajectory_split(trajectory_id: str) -> str:
    if trajectory_id == "p8_3_1_heldout_backup_viable_blockage":
        return "heldout_test"
    if trajectory_id in ("p8_3_demo3_blockage_advisory", "p8_3_1_tight_crossing_fast"):
        return "val"
    return "train"


def build_propagation_dataset(
    out_dir: Optional[Path] = None,
    horizon_steps: int = 4,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Build versioned causal geometric+Sionna propagation dataset from immutable caches & datasets."""
    target_dir = Path(out_dir) if out_dir else DEFAULT_PROP_OUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    cfg = load_config()
    vis_kernel = GeometricVisibilityKernel()  # uses refined Munich geometry cleanly
    refl_kernel = ReflectionKernel(vis_kernel)
    p_gnb = cfg.primary_gnb
    b_gnb = cfg.backup_gnbs[0]

    # Load immutable Sionna observation cache + Phase 8.4 comm cache + Phase 3 dynamic dataset
    obs_path = PROJECT_ROOT / "simulation" / "outputs" / "phase8_3_1" / "cached_sionna_obs.pkl"
    comm_path = PROJECT_ROOT / "simulation" / "outputs" / "phase8_4" / "cached_comm_scenarios.pkl"
    dyn_csv_path = PROJECT_ROOT / "datasets" / "dynamic_drone_channel_dataset.csv"

    with obs_path.open("rb") as f:
        obs_cache = pickle.load(f)
    with comm_path.open("rb") as f:
        comm_cache = pickle.load(f)

    records: List[Dict[str, Any]] = []
    seen_keys: set[Tuple[str, int, str, str]] = set()

    # Source 1: Synchronized Phase 8.3.1 / 8.4 Sionna scenarios (all 5 scenarios)
    for tid, (gt_df, _) in sorted(obs_cache.items()):
        sub_gt = gt_df[gt_df["target_id"] == gt_df["target_id"].iloc[0]].sort_values("frame_id").reset_index(drop=True)
        has_comm = tid in comm_cache
        comm_df = comm_cache[tid][0] if has_comm else None
        split_name = _assign_trajectory_split(tid)

        # Precompute strict geometric LoS sequence first (needed ONLY for generating future transition labels)
        geom_seq: List[bool] = []
        positions: List[Tuple[float, float, float]] = []
        velocities: List[Tuple[float, float, float]] = []
        timestamps: List[float] = []
        for idx, row in sub_gt.iterrows():
            pos = (float(row["pos_x_m"]), float(row["pos_y_m"]), float(row["pos_z_m"]))
            vel = (float(row["vel_x_mps"]), float(row["vel_y_mps"]), float(row["vel_z_mps"]))
            positions.append(pos)
            velocities.append(vel)
            timestamps.append(float(row["timestamp_s"]))
            geom_seq.append(vis_kernel.check_visibility(p_gnb.gnb_id, p_gnb.position, "uav", pos).status.value == "LOS")

        for idx in range(len(sub_gt)):
            key = (tid, idx, str(sub_gt.loc[idx, "target_id"]), p_gnb.gnb_id)
            if key in seen_keys:
                continue
            seen_keys.add(key)

            # Strictly past-only observation history (t-4 .. t)
            past_vis = geom_seq[max(0, idx - 4) : idx + 1]
            prev_snr: Optional[float] = None
            prev_los: Optional[bool] = None
            if comm_df is not None and idx > 0 and idx - 1 < len(comm_df):
                raw_s = comm_df.loc[idx - 1, "snr_proxy_db"]
                prev_snr = float(raw_s) if np.isfinite(raw_s) else None
                prev_los = bool(comm_df.loc[idx - 1, "los_available"])

            accel = (0.0, 0.0, 0.0)
            if idx > 0:
                dt = max(1e-3, timestamps[idx] - timestamps[idx - 1])
                accel = tuple((velocities[idx][k] - velocities[idx - 1][k]) / dt for k in range(3))  # type: ignore[assignment]

            feats = extract_causal_propagation_features(
                position_m=positions[idx],
                velocity_mps=velocities[idx],
                acceleration_mps2=accel,
                gnb_position_m=p_gnb.position,
                vis_kernel=vis_kernel,
                refl_kernel=refl_kernel,
                entity_id=str(sub_gt.loc[idx, "target_id"]),
                gnb_id=p_gnb.gnb_id,
                past_visibility_history=past_vis,
                past_verified_snr_db=prev_snr,
                past_verified_los=prev_los,
            )

            lbl_vis = compute_lookahead_transition_labels(geom_seq, idx, horizon_steps=horizon_steps)

            # Future RF labels (only for scenarios present in comm_cache)
            next_idx = idx + horizon_steps
            rf_snr_next = None
            rf_los_next = None
            rf_deg_next = None
            if comm_df is not None and next_idx < len(comm_df):
                s_v = comm_df.loc[next_idx, "snr_proxy_db"]
                rf_snr_next = float(s_v) if np.isfinite(s_v) else None
                rf_los_next = bool(comm_df.loc[next_idx, "los_available"])
                rf_deg_next = int(comm_df.loc[next_idx, "degradation_label"])

            lbl_rf = attach_verified_rf_labels(
                sionna_los_next=rf_los_next,
                sionna_snr_db_next=rf_snr_next,
                sionna_degradation_next=rf_deg_next,
                source_name="sionna_rt_cached_phase8_4",
            )

            records.append(
                {
                    "session_id": f"cache_{tid}",
                    "trajectory_id": tid,
                    "split": split_name,
                    "sequence_id": idx,
                    "timestamp_s": round(timestamps[idx], 4),
                    "entity_id": str(sub_gt.loc[idx, "target_id"]),
                    "gnb_id": p_gnb.gnb_id,
                    "environment_version": vis_kernel.geometry_version,
                    **feats,
                    **lbl_vis,
                    **lbl_rf,
                }
            )

    # Source 2: Historical Phase 3 multi-trajectory Sionna channel dataset (train/val/test)
    if dyn_csv_path.exists():
        dyn_df = pd.read_csv(dyn_csv_path)
        for tid, grp in dyn_df.groupby("trajectory_id", sort=True):
            g_sorted = grp.sort_values("sample_id").reset_index(drop=True)
            # Use original split column safely (never move test into train)
            raw_split = str(g_sorted["split"].iloc[0])
            split_name = "train" if raw_split == "train" else ("val" if raw_split == "val" else "dyn_test")
            geom_seq_d: List[bool] = [
                vis_kernel.check_visibility(
                    p_gnb.gnb_id,
                    p_gnb.position,
                    "uav_dyn",
                    (float(r["drone_x"]), float(r["drone_y"]), float(r["drone_z"])),
                ).status.value == "LOS"
                for _, r in g_sorted.iterrows()
            ]
            for idx in range(len(g_sorted)):
                row = g_sorted.iloc[idx]
                key = (f"dyn_{tid}", idx, "UAV_DYN", p_gnb.gnb_id)
                if key in seen_keys:
                    continue
                seen_keys.add(key)

                past_vis = geom_seq_d[max(0, idx - 4) : idx + 1]
                prev_snr = (
                    float(g_sorted.loc[idx - 1, "snr_proxy_db"])
                    if idx > 0 and np.isfinite(g_sorted.loc[idx - 1, "snr_proxy_db"])
                    else None
                )
                prev_los = bool(g_sorted.loc[idx - 1, "los_available"]) if idx > 0 else None
                pos = (float(row["drone_x"]), float(row["drone_y"]), float(row["drone_z"]))
                vel = (float(row["velocity_x"]), float(row["velocity_y"]), float(row["velocity_z"]))

                feats = extract_causal_propagation_features(
                    position_m=pos,
                    velocity_mps=vel,
                    acceleration_mps2=(0.0, 0.0, 0.0),
                    gnb_position_m=p_gnb.position,
                    vis_kernel=vis_kernel,
                    refl_kernel=refl_kernel,
                    entity_id="UAV_DYN",
                    gnb_id=p_gnb.gnb_id,
                    past_visibility_history=past_vis,
                    past_verified_snr_db=prev_snr,
                    past_verified_los=prev_los,
                )
                lbl_vis = compute_lookahead_transition_labels(geom_seq_d, idx, horizon_steps=horizon_steps)

                n_idx = idx + horizon_steps
                rf_snr_next = None
                rf_los_next = None
                rf_deg_next = None
                if n_idx < len(g_sorted):
                    s_v = g_sorted.loc[n_idx, "snr_proxy_db"]
                    rf_snr_next = float(s_v) if np.isfinite(s_v) else None
                    rf_los_next = bool(g_sorted.loc[n_idx, "los_available"])
                    rf_deg_next = int(g_sorted.loc[n_idx, "degradation_label"])

                lbl_rf = attach_verified_rf_labels(
                    sionna_los_next=rf_los_next,
                    sionna_snr_db_next=rf_snr_next,
                    sionna_degradation_next=rf_deg_next,
                    source_name="sionna_rt_phase3_dataset",
                )

                records.append(
                    {
                        "session_id": f"dyn_{tid}",
                        "trajectory_id": str(tid),
                        "split": split_name,
                        "sequence_id": idx,
                        "timestamp_s": round(float(row["timestamp_s"]), 4),
                        "entity_id": "UAV_DYN",
                        "gnb_id": p_gnb.gnb_id,
                        "environment_version": vis_kernel.geometry_version,
                        **feats,
                        **lbl_vis,
                        **lbl_rf,
                    }
                )

    df = pd.DataFrame(records)
    # Remove incomplete horizon tail rows cleanly while tracking count
    df_complete = df[~df["label_horizon_incomplete"]].reset_index(drop=True)

    csv_path = target_dir / "propagation_dataset.csv"
    df_complete.to_csv(csv_path, index=False)

    manifest = {
        "environment_version": vis_kernel.geometry_version,
        "horizon_steps": horizon_steps,
        "total_raw_rows": int(len(df)),
        "complete_rows": int(len(df_complete)),
        "unique_trajectories": int(df_complete["trajectory_id"].nunique()),
        "split_counts": {str(k): int(v) for k, v in df_complete["split"].value_counts().items()},
        "provenance_counts": {str(k): int(v) for k, v in df_complete["label_provenance"].value_counts().items()},
        "leakage_checks": {
            "duplicate_session_seq_rows": int(df_complete.duplicated(subset=["session_id", "sequence_id", "entity_id", "gnb_id"]).sum()),
            "train_heldout_trajectory_overlap": sorted(
                set(df_complete[df_complete["split"] == "train"]["trajectory_id"])
                & set(df_complete[df_complete["split"] == "heldout_test"]["trajectory_id"])
            ),
        },
        "dataset_path": str(csv_path),
    }
    (target_dir / "dataset_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return df_complete, manifest
