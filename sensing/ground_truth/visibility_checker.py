"""Independent Mitsuba geometric LoS visibility checker (decoupled from radar detection)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

import mitsuba as mi
import numpy as np

from simulation.scene_utils import load_munich_scene, validate_trajectory_geometry


class VisibilityChecker:
    """Checks direct geometric LoS obstruction between sensing node and target positions."""

    def __init__(self, scene=None, frequency_hz: float = 28.0e9) -> None:
        self._scene = scene if scene is not None else load_munich_scene(frequency_hz=frequency_hz, merge_shapes=False)

    def check_visibility_batch(
        self,
        sensor_pos: Sequence[float],
        target_positions: np.ndarray,
        margin_m: float = 0.5,
    ) -> List[Dict[str, Any]]:
        """Evaluate geometric direct-path obstruction for N target positions in one ray-cast."""
        pts = np.asarray(target_positions, dtype=np.float64)
        if pts.ndim == 1:
            pts = pts[None, :]
        n = len(pts)
        if n == 0:
            return []

        s = np.asarray(sensor_pos, dtype=np.float64)
        vecs = pts - s[None, :]
        dists = np.linalg.norm(vecs, axis=1)
        safe_dists = np.where(dists > 1e-6, dists, 1.0)
        dirs = vecs / safe_dists[:, None]

        origins = np.repeat(s[None, :], n, axis=0)
        o = mi.Point3f(origins[:, 0], origins[:, 1], origins[:, 2])
        d = mi.Vector3f(dirs[:, 0], dirs[:, 1], dirs[:, 2])
        si = self._scene.mi_scene.ray_intersect(mi.Ray3f(o, d))

        valid = np.asarray(si.is_valid().numpy(), dtype=bool)
        hit_t = np.asarray(si.t.numpy(), dtype=np.float64)

        results: List[Dict[str, Any]] = []
        for i in range(n):
            obstructed = bool(valid[i] and np.isfinite(hit_t[i]) and hit_t[i] < (dists[i] - margin_m))
            results.append(
                {
                    "gt_los_visible": not obstructed,
                    "obstruction_detected": obstructed,
                    "obstruction_distance_m": float(hit_t[i]) if obstructed else None,
                    "sensor_to_target_m": float(dists[i]),
                }
            )
        return results

    def check_building_clearance(
        self,
        target_positions: np.ndarray,
        clearance_m: float = 1.0,
    ) -> Tuple[bool, List[Dict[str, Any]]]:
        """Verify target trajectory points maintain physical clearance from Munich buildings."""
        return validate_trajectory_geometry(self._scene, target_positions, clearance_m=clearance_m)
