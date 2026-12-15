"""Validation helpers and CPU/GPU resource telemetry for Phase 8.1."""

from __future__ import annotations

import os
import subprocess
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd


def query_cpu_memory_mb() -> Optional[float]:
    try:
        import psutil

        return round(psutil.Process(os.getpid()).memory_info().rss / (1024.0 ** 2), 2)
    except Exception:
        return None


def query_gpu_memory_mb() -> Optional[Dict[str, float]]:
    """Query current GPU memory usage via nvidia-smi without touching PyTorch CUDA."""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total,memory.free", "--format=csv,noheader,nounits"],
            encoding="utf-8",
            timeout=5,
        ).strip()
        first_line = out.splitlines()[0]
        used, total, free = [float(x.strip()) for x in first_line.split(",")]
        return {"used_mb": used, "total_mb": total, "free_mb": free}
    except Exception:
        return None


def validate_ground_truth_dataframe(df: pd.DataFrame) -> Dict[str, Any]:
    """Validate independent sensing ground-truth schema, ordering, and physical consistency."""
    issues: List[str] = []
    if df.empty:
        issues.append("Ground-truth DataFrame is empty.")
        return {"validation_passed": False, "issues": issues, "total_rows": 0}

    required = [
        "scenario_id", "trajectory_id", "split", "frame_id", "timestamp_s",
        "target_id", "target_model", "pos_x_m", "pos_y_m", "pos_z_m",
        "vel_x_mps", "vel_y_mps", "vel_z_mps", "accel_x_mps2", "accel_y_mps2", "accel_z_mps2",
        "speed_mps", "heading_rad", "gt_range_m", "gt_radial_vel_mps",
        "gt_expected_doppler_hz", "gt_azimuth_phi_deg", "gt_zenith_theta_deg",
        "gt_elevation_deg", "gt_los_visible", "min_clearance_valid",
    ]
    missing = [c for c in required if c not in df.columns]
    if missing:
        issues.append(f"Missing ground-truth columns: {missing}")

    num_cols = df.select_dtypes(include=[np.number]).to_numpy()
    inf_cnt = int(np.isinf(num_cols).sum())
    nan_cnt = int(np.isnan(num_cols).sum())
    if inf_cnt > 0:
        issues.append(f"Found {inf_cnt} infinite values in numeric ground-truth columns.")
    if nan_cnt > 0:
        issues.append(f"Found {nan_cnt} NaN values in numeric ground-truth columns.")

    # Check strictly increasing timestamps per (trajectory_id, target_id)
    dup_ts = 0
    order_err = 0
    for (_, _), grp in df.groupby(["trajectory_id", "target_id"]):
        ts = grp["timestamp_s"].to_numpy()
        if len(ts) != len(np.unique(ts)):
            dup_ts += int(len(ts) - len(np.unique(ts)))
        if len(ts) > 1 and not np.all(np.diff(ts) > 0):
            order_err += 1
    if dup_ts > 0:
        issues.append(f"Found {dup_ts} duplicate timestamps within target tracks.")
    if order_err > 0:
        issues.append(f"Found {order_err} non-monotonic timestamp sequences.")

    if (df["gt_range_m"] <= 0.0).any():
        issues.append("Found non-positive ground-truth range.")

    return {
        "validation_passed": len(issues) == 0,
        "issues": issues,
        "total_rows": int(len(df)),
        "num_trajectories": int(df["trajectory_id"].nunique()),
        "num_unique_targets": int(df["target_id"].nunique()),
        "los_visible_fraction": float(df["gt_los_visible"].mean()),
        "duplicate_timestamps": dup_ts,
        "ordering_errors": order_err,
    }
