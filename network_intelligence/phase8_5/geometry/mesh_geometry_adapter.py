"""Lightweight Sionna-independent 3D triangle mesh adapter (pure NumPy Möller-Trumbore)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np


class MeshComponentStore:
    """Stores pre-extracted 3D building triangles & per-component AABBs from offline asset."""

    def __init__(
        self,
        *,
        comp_ids: np.ndarray,
        building_ids: np.ndarray,
        comp_min_xyz: np.ndarray,
        comp_max_xyz: np.ndarray,
        comp_tri_start: np.ndarray,
        comp_tri_count: np.ndarray,
        tri_v0: np.ndarray,
        tri_e1: np.ndarray,
        tri_e2: np.ndarray,
        geometry_version: str = "munich_mesh_v1",
    ) -> None:
        self.comp_ids = comp_ids
        self.building_ids = building_ids
        self.comp_min_xyz = np.asarray(comp_min_xyz, dtype=np.float64)
        self.comp_max_xyz = np.asarray(comp_max_xyz, dtype=np.float64)
        self.comp_tri_start = np.asarray(comp_tri_start, dtype=np.int64)
        self.comp_tri_count = np.asarray(comp_tri_count, dtype=np.int64)
        self.tri_v0 = np.asarray(tri_v0, dtype=np.float64)
        self.tri_e1 = np.asarray(tri_e1, dtype=np.float64)
        self.tri_e2 = np.asarray(tri_e2, dtype=np.float64)
        self.geometry_version = str(geometry_version)

    @property
    def num_components(self) -> int:
        return int(len(self.comp_ids))

    @property
    def num_triangles(self) -> int:
        return int(len(self.tri_v0))

    @classmethod
    def load_npz(cls, npz_path: Path) -> "MeshComponentStore":
        data = np.load(npz_path, allow_pickle=False)
        return cls(
            comp_ids=data["comp_ids"],
            building_ids=data["building_ids"],
            comp_min_xyz=data["comp_min_xyz"],
            comp_max_xyz=data["comp_max_xyz"],
            comp_tri_start=data["comp_tri_start"],
            comp_tri_count=data["comp_tri_count"],
            tri_v0=data["tri_v0"],
            tri_e1=data["tri_e1"],
            tri_e2=data["tri_e2"],
            geometry_version=str(data["geometry_version"].item()),
        )

    def save_npz(self, npz_path: Path) -> None:
        npz_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            npz_path,
            comp_ids=self.comp_ids,
            building_ids=self.building_ids,
            comp_min_xyz=self.comp_min_xyz.astype(np.float32),
            comp_max_xyz=self.comp_max_xyz.astype(np.float32),
            comp_tri_start=self.comp_tri_start.astype(np.int32),
            comp_tri_count=self.comp_tri_count.astype(np.int32),
            tri_v0=self.tri_v0.astype(np.float32),
            tri_e1=self.tri_e1.astype(np.float32),
            tri_e2=self.tri_e2.astype(np.float32),
            geometry_version=np.array(self.geometry_version),
        )

    def intersect_segment(
        self,
        p0: np.ndarray,
        p1: np.ndarray,
        ignore_building_id: Optional[str] = None,
        t_min_eps_m: float = 0.05,
    ) -> Tuple[bool, Optional[str], Optional[str], Optional[float], str]:
        """Vectorized segment-AABB cull + Möller-Trumbore triangle intersection."""
        if self.num_components == 0 or self.num_triangles == 0:
            return False, None, None, None, "NOMINAL"

        d = p1 - p0
        seg_len = float(np.linalg.norm(d))
        if seg_len < 1e-8:
            return False, None, None, None, "NOMINAL"

        dir_u = d / seg_len
        t_lo = min(t_min_eps_m / seg_len, 0.01)
        t_hi = max(t_lo, 1.0 - t_lo)

        seg_min = np.minimum(p0, p1) - 1e-4
        seg_max = np.maximum(p0, p1) + 1e-4
        # Coarse 3D AABB cull
        overlap = np.all(
            (self.comp_max_xyz >= seg_min[None, :])
            & (self.comp_min_xyz <= seg_max[None, :]),
            axis=1,
        )
        cand_comps = np.flatnonzero(overlap)
        if len(cand_comps) == 0:
            return False, None, None, None, "NOMINAL"

        best_t = np.inf
        best_bldg: Optional[str] = None
        best_comp: Optional[str] = None
        hit_count_near = 0

        for c_i in cand_comps:
            b_id = str(self.building_ids[c_i])
            if ignore_building_id is not None and (
                b_id == ignore_building_id or str(self.comp_ids[c_i]) == ignore_building_id
            ):
                continue
            s = int(self.comp_tri_start[c_i])
            n_t = int(self.comp_tri_count[c_i])
            if n_t <= 0:
                continue

            v0 = self.tri_v0[s : s + n_t]
            e1 = self.tri_e1[s : s + n_t]
            e2 = self.tri_e2[s : s + n_t]

            # Vectorized Möller-Trumbore
            pvec = np.cross(dir_u, e2)
            det = np.sum(e1 * pvec, axis=1)
            mask = np.abs(det) > 1e-9
            if not np.any(mask):
                continue
            inv_det = np.zeros_like(det)
            inv_det[mask] = 1.0 / det[mask]

            tvec = p0[None, :] - v0
            u = np.sum(tvec * pvec, axis=1) * inv_det
            mask &= (u >= -1e-6) & (u <= 1.0 + 1e-6)
            if not np.any(mask):
                continue

            qvec = np.cross(tvec, e1)
            v = np.sum(dir_u[None, :] * qvec, axis=1) * inv_det
            mask &= (v >= -1e-6) & (u + v <= 1.0 + 1e-6)
            if not np.any(mask):
                continue

            t_dist = np.sum(e2 * qvec, axis=1) * inv_det
            t_norm = t_dist / seg_len
            mask &= (t_norm >= t_lo) & (t_norm <= t_hi)
            if not np.any(mask):
                continue

            hit_ts = np.sort(t_norm[mask])
            t_cand = float(hit_ts[0])
            if len(hit_ts) >= 2 and (float(hit_ts[-1]) - float(hit_ts[0])) * seg_len <= 0.25:
                hit_count_near += 1
            if t_cand < best_t:
                best_t = t_cand
                best_bldg = b_id
                best_comp = str(self.comp_ids[c_i])

        if best_bldg is None:
            return False, None, None, None, "NOMINAL"
        qual = "GRAZING" if hit_count_near > 0 else "NOMINAL"
        return True, best_bldg, best_comp, float(best_t), qual
