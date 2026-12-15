"""Causal geometric, kinematic, reflection, and past-observation propagation features."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry import (
    GeometricVisibilityKernel,
    ReflectionKernel,
    VisibilityStatus,
)


def extract_causal_propagation_features(
    *,
    position_m: Sequence[float],
    velocity_mps: Sequence[float],
    acceleration_mps2: Sequence[float],
    gnb_position_m: Sequence[float],
    vis_kernel: GeometricVisibilityKernel,
    refl_kernel: ReflectionKernel,
    entity_id: str,
    gnb_id: str,
    past_visibility_history: Sequence[bool] = (),
    past_verified_snr_db: Optional[float] = None,
    past_verified_los: Optional[bool] = None,
    dt_s: float = 0.25,
) -> Dict[str, Any]:
    """Compute strictly causal propagation features at timestamp t (no future leakage)."""
    p = np.asarray(position_m[:3], dtype=np.float64)
    v = np.asarray(velocity_mps[:3], dtype=np.float64)
    a = np.asarray(acceleration_mps2[:3], dtype=np.float64)
    g = np.asarray(gnb_position_m[:3], dtype=np.float64)

    rel = p - g
    dist_m = float(np.linalg.norm(rel))
    horiz_dist = float(math.hypot(rel[0], rel[1]))
    speed = float(np.linalg.norm(v))
    accel_mag = float(np.linalg.norm(a))
    heading_rad = float(math.atan2(v[1], v[0])) if math.hypot(v[0], v[1]) > 1e-6 else 0.0
    elev_deg = float(math.degrees(math.atan2(rel[2], max(horiz_dist, 1e-6))))

    u_los = rel / max(dist_m, 1e-6)
    radial_vel = float(np.dot(v, u_los))
    tangential_vel = float(math.sqrt(max(0.0, speed * speed - radial_vel * radial_vel)))

    vis_res = vis_kernel.check_visibility(gnb_id, g, entity_id, p)
    geom_los = vis_res.status == VisibilityStatus.LOS

    # Proximity to nearest facade segment midpoint & nearest building AABB (pure geometry)
    model = vis_kernel.model
    nearest_facade_m: Optional[float] = None
    if hasattr(model, "fac_mid") and len(model.fac_mid) > 0:
        d_fac = np.linalg.norm(model.fac_mid - p[:2][None, :], axis=1)
        nearest_facade_m = float(np.min(d_fac))

    nearest_bldg_m: Optional[float] = None
    if hasattr(model, "mesh_store") and model.mesh_store is not None and model.mesh_store.num_components > 0:
        dx = np.maximum(0.0, np.maximum(model.mesh_store.comp_min_xyz[:, 0] - p[0], p[0] - model.mesh_store.comp_max_xyz[:, 0]))
        dy = np.maximum(0.0, np.maximum(model.mesh_store.comp_min_xyz[:, 1] - p[1], p[1] - model.mesh_store.comp_max_xyz[:, 1]))
        dz = np.maximum(0.0, np.maximum(model.mesh_store.comp_min_xyz[:, 2] - p[2], p[2] - model.mesh_store.comp_max_xyz[:, 2]))
        nearest_bldg_m = float(np.min(np.sqrt(dx * dx + dy * dy + dz * dz)))
    elif hasattr(model, "bldg_min_xyz") and len(model.bldg_min_xyz) > 0:
        dx = np.maximum(0.0, np.maximum(model.bldg_min_xyz[:, 0] - p[0], p[0] - model.bldg_max_xyz[:, 0]))
        dy = np.maximum(0.0, np.maximum(model.bldg_min_xyz[:, 1] - p[1], p[1] - model.bldg_max_xyz[:, 1]))
        dz = np.maximum(0.0, np.maximum(model.bldg_min_xyz[:, 2] - p[2], p[2] - model.bldg_max_xyz[:, 2]))
        nearest_bldg_m = float(np.min(np.sqrt(dx * dx + dy * dy + dz * dz)))

    # First-order reflection candidates
    cands = refl_kernel.generate_candidates(gnb_id, g, entity_id, p, max_candidates=6)
    min_excess_ns = (
        round(min(c.excess_path_length_m for c in cands) / 0.299792458, 3)
        if cands
        else None
    )

    # Past-only visibility transition rate over lookback window
    trans_rate_hz = 0.0
    if len(past_visibility_history) >= 2:
        flips = sum(
            1
            for i in range(1, len(past_visibility_history))
            if past_visibility_history[i] != past_visibility_history[i - 1]
        )
        window_s = max(dt_s, (len(past_visibility_history) - 1) * dt_s)
        trans_rate_hz = float(flips / window_s)

    return {
        "pos_x_m": round(float(p[0]), 4),
        "pos_y_m": round(float(p[1]), 4),
        "pos_z_m": round(float(p[2]), 4),
        "altitude_m": round(float(p[2]), 4),
        "speed_mps": round(speed, 4),
        "accel_mps2": round(accel_mag, 4),
        "heading_rad": round(heading_rad, 4),
        "distance_to_gnb_m": round(dist_m, 4),
        "elevation_angle_deg": round(elev_deg, 3),
        "radial_vel_mps": round(radial_vel, 4),
        "tangential_vel_mps": round(tangential_vel, 4),
        "nearest_building_dist_m": round(nearest_bldg_m, 3) if nearest_bldg_m is not None else None,
        "nearest_facade_dist_m": round(nearest_facade_m, 3) if nearest_facade_m is not None else None,
        "geom_los": bool(geom_los),
        "geom_obstruction_dist_m": vis_res.distance_to_obstruction_m,
        "visibility_transition_rate_hz": round(trans_rate_hz, 4),
        "reflection_candidate_count": len(cands),
        "min_reflection_excess_delay_ns": min_excess_ns,
        "prev_verified_snr_db": round(float(past_verified_snr_db), 4) if past_verified_snr_db is not None else None,
        "prev_verified_los": past_verified_los,
        "missing_prev_rf": past_verified_snr_db is None,
    }
