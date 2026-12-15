"""Fast vectorized 3D ray-vs-convex-prism intersection routines (pure NumPy)."""

from __future__ import annotations

from typing import Optional, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry.facade_model import MunichFacadeModel
from network_intelligence.phase8_5.geometry.geometry_validation import GRAZING_CLEARANCE_M


def intersect_segment_prisms(
    model: MunichFacadeModel,
    p0: np.ndarray,
    p1: np.ndarray,
    ignore_building_id: Optional[str] = None,
    t_min_eps: float = 1e-4,
) -> Tuple[bool, Optional[int], Optional[float], str]:
    """Intersect 3D segment p0->p1 against all Munich building prisms in vectorized NumPy."""
    n_b = len(model.prisms)
    if n_b == 0:
        return False, None, None, "NOMINAL"

    d = p1 - p0
    seg_len = float(np.linalg.norm(d))
    if seg_len < 1e-8:
        return False, None, None, "NOMINAL"

    # 1. Coarse 3D AABB slab culling
    seg_min = np.minimum(p0, p1) - 1e-5
    seg_max = np.maximum(p0, p1) + 1e-5
    overlap = np.all((model.bldg_max_xyz >= seg_min[None, :]) & (model.bldg_min_xyz <= seg_max[None, :]), axis=1)
    cand_indices = np.flatnonzero(overlap)
    if len(cand_indices) == 0:
        return False, None, None, "NOMINAL"

    if ignore_building_id is not None:
        cand_indices = np.array(
            [idx for idx in cand_indices if model.prisms[int(idx)].building_id != ignore_building_id],
            dtype=np.int64,
        )
        if len(cand_indices) == 0:
            return False, None, None, "NOMINAL"

    m = len(cand_indices)
    t_enter = np.full(m, t_min_eps, dtype=np.float64)
    t_exit = np.full(m, 1.0 - t_min_eps, dtype=np.float64)

    # 2. Vectorized Z-slab clipping
    z_min = model.bldg_min_xyz[cand_indices, 2]
    z_max = model.bldg_max_xyz[cand_indices, 2]
    if abs(d[2]) < 1e-9:
        z_ok = (p0[2] >= z_min - 1e-5) & (p0[2] <= z_max + 1e-5)
    else:
        tz1 = (z_min - p0[2]) / d[2]
        tz2 = (z_max - p0[2]) / d[2]
        t_enter = np.maximum(t_enter, np.minimum(tz1, tz2))
        t_exit = np.minimum(t_exit, np.maximum(tz1, tz2))
        z_ok = t_enter <= t_exit + 1e-7

    if not np.any(z_ok):
        return False, None, None, "NOMINAL"

    # 3. Vectorized 2D Cyrus-Beck convex polygon clipping across surviving candidates
    sub = np.flatnonzero(z_ok)
    c_sub = cand_indices[sub]
    te = t_enter[sub]
    tx = t_exit[sub]

    edge_pts = model.bldg_edge_pts[c_sub]        # (S, E, 2)
    normals = model.bldg_edge_normals[c_sub]     # (S, E, 2)
    mask = model.bldg_edge_mask[c_sub]           # (S, E)

    num = np.sum((edge_pts - p0[None, None, :2]) * normals, axis=-1)  # (S, E)
    den = normals @ d[:2]                                             # (S, E)

    par = mask & (np.abs(den) < 1e-10)
    par_fail = np.any(par & (num < -1e-6), axis=1)

    safe_den = np.where(np.abs(den) >= 1e-10, den, 1.0)
    t_edge = num / safe_den

    ent_mask = mask & (den < -1e-10)
    ex_mask = mask & (den > 1e-10)

    ent_vals = np.where(ent_mask, t_edge, -np.inf)
    ex_vals = np.where(ex_mask, t_edge, np.inf)

    te = np.maximum(te, np.max(ent_vals, axis=1))
    tx = np.minimum(tx, np.min(ex_vals, axis=1))

    hits = (~par_fail) & (te <= tx + 1e-7)
    if not np.any(hits):
        return False, None, None, "NOMINAL"

    hit_rows = np.flatnonzero(hits)
    hit_ts = np.clip(te[hit_rows], t_min_eps, 1.0 - t_min_eps)
    best_pos = int(np.argmin(hit_ts))
    best_row = int(hit_rows[best_pos])
    best_t = float(hit_ts[best_pos])
    best_b = int(c_sub[best_row])
    chord_m = max(0.0, float(tx[best_row] - te[best_row])) * seg_len
    qual = "GRAZING" if chord_m <= GRAZING_CLEARANCE_M else "NOMINAL"
    return True, best_b, best_t, qual
