"""Scene utilities for Munich urban geometry, collision validation, and 2D digital twin extraction."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import mitsuba as mi
import numpy as np
import sionna.rt as rt

logger = logging.getLogger(__name__)


INTERACTION_LABELS: Dict[int, str] = {
    0: "NONE",
    1: "SPECULAR",
    2: "DIFFUSE",
    4: "REFRACTION",
    8: "DIFFRACTION",
    16: "SENSING",
}


@dataclass
class BuildingObstacle:
    name: str
    object_id: int
    min_xyz: np.ndarray
    max_xyz: np.ndarray

    @property
    def height_m(self) -> float:
        return float(self.max_xyz[2] - self.min_xyz[2])


def load_munich_scene(
    frequency_hz: float = 28e9,
    merge_shapes: bool = False,
) -> rt.Scene:
    """Load the built-in Munich scene at the specified carrier frequency."""
    scene = rt.load_scene(rt.scene.munich, merge_shapes=merge_shapes)
    scene.frequency = frequency_hz
    return scene


def extract_building_obstacles(
    scene: rt.Scene,
    min_height_m: float = 2.0,
) -> List[BuildingObstacle]:
    """Extract axis-aligned bounding boxes for non-ground scene meshes."""
    obstacles: List[BuildingObstacle] = []
    for name, obj in scene.objects.items():
        if name.lower() == "ground" or not hasattr(obj, "mi_mesh"):
            continue
        try:
            bbox = obj.mi_mesh.bbox()
            min_xyz = np.array(bbox.min, dtype=float)
            max_xyz = np.array(bbox.max, dtype=float)
            if (max_xyz[2] - min_xyz[2]) < min_height_m:
                continue
            obstacles.append(
                BuildingObstacle(
                    name=name,
                    object_id=int(getattr(obj, "object_id", -1)),
                    min_xyz=min_xyz,
                    max_xyz=max_xyz,
                )
            )
        except Exception as exc:
            logger.debug("Skipping obstacle %s bbox extraction: %s", name, exc)
    return obstacles


def extract_2d_map_geometry(
    scene: rt.Scene,
    x_bounds: Tuple[float, float] = (-140.0, 160.0),
    y_bounds: Tuple[float, float] = (-100.0, 180.0),
) -> Dict[str, Any]:
    """Extract 2D projected building footprints and heights for the Digital Twin UI.

    For each building mesh overlapping the region of interest, extracts either a convex/2D
    bounding polygon or projected AABB rectangle along with height and material category.
    """
    buildings = []
    seen_base_names = set()
    for name, obj in scene.objects.items():
        if name.lower() == "ground" or not hasattr(obj, "mi_mesh"):
            continue
        try:
            bbox = obj.mi_mesh.bbox()
            mn = np.array(bbox.min, dtype=float)
            mx = np.array(bbox.max, dtype=float)
            if mx[2] - mn[2] < 2.0:
                continue
            if mx[0] < x_bounds[0] or mn[0] > x_bounds[1] or mx[1] < y_bounds[0] or mn[1] > y_bounds[1]:
                continue

            # Deduplicate roof/wall submeshes sharing base name if identical footprints
            base_name = name.split("-itu_")[0]
            # Extract 2D polygon from mesh vertices where possible for accurate footprints
            polygon = None
            try:
                v_buf = obj.mi_mesh.vertex_positions_buffer()
                verts = np.array(v_buf, dtype=float).reshape(-1, 3)
                if len(verts) >= 3:
                    from scipy.spatial import ConvexHull

                    pts2d = np.unique(np.round(verts[:, :2], 2), axis=0)
                    if len(pts2d) >= 3:
                        hull = ConvexHull(pts2d)
                        polygon = [[float(pts2d[idx, 0]), float(pts2d[idx, 1])] for idx in hull.vertices]
            except Exception:
                polygon = None

            if polygon is None:
                polygon = [
                    [float(mn[0]), float(mn[1])],
                    [float(mx[0]), float(mn[1])],
                    [float(mx[0]), float(mx[1])],
                    [float(mn[0]), float(mx[1])],
                ]

            if base_name in seen_base_names and "metal" in name.lower():
                continue
            seen_base_names.add(base_name)

            buildings.append(
                {
                    "id": name,
                    "base_name": base_name,
                    "min_x": float(mn[0]),
                    "min_y": float(mn[1]),
                    "max_x": float(mx[0]),
                    "max_y": float(mx[1]),
                    "min_z": float(mn[2]),
                    "max_z": float(mx[2]),
                    "height_m": float(mx[2] - mn[2]),
                    "polygon": polygon,
                }
            )
        except Exception as exc:
            logger.debug("Skipping 2D export for %s: %s", name, exc)

    return {
        "x_bounds": list(x_bounds),
        "y_bounds": list(y_bounds),
        "building_count": len(buildings),
        "buildings": buildings,
    }


def _batch_ray_intersect(mi_scene: Any, origins: np.ndarray, dirs: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Vectorized Mitsuba ray_intersect across N rays in a single GPU call."""
    if len(origins) == 0:
        return np.zeros(0, dtype=bool), np.full(0, np.inf, dtype=float)
    o = mi.Point3f(origins[:, 0], origins[:, 1], origins[:, 2])
    d = mi.Vector3f(dirs[:, 0], dirs[:, 1], dirs[:, 2])
    si = mi_scene.ray_intersect(mi.Ray3f(o, d))
    valid = np.asarray(si.is_valid().numpy(), dtype=bool)
    t_vals = np.asarray(si.t.numpy(), dtype=float)
    t_vals = np.where(valid, t_vals, np.inf)
    return valid, t_vals


def check_point_inside_mesh(
    scene: rt.Scene,
    point: np.ndarray,
    obstacles: Optional[List[BuildingObstacle]] = None,
    clearance_m: float = 0.5,
) -> Tuple[bool, Optional[str]]:
    """Check whether a 3D point is below ground, inside a building AABB/mesh, or too close to geometry."""
    p = np.asarray(point, dtype=float)
    if p[2] < 0.5:
        return True, "ground_clearance_violation"

    if obstacles is None:
        obstacles = extract_building_obstacles(scene)

    near_obs = [
        obs for obs in obstacles
        if np.all(p >= obs.min_xyz - clearance_m) and np.all(p <= obs.max_xyz + clearance_m)
    ]
    if not near_obs:
        return False, None

    dirs = np.array([
        [0.0, 0.0, 1.0], [0.0, 0.0, -1.0],
        [1.0, 0.0, 0.0], [-1.0, 0.0, 0.0],
        [0.0, 1.0, 0.0], [0.0, -1.0, 0.0],
    ], dtype=float)
    origins = np.repeat(p[None, :], 6, axis=0)
    _, hit_dists = _batch_ray_intersect(scene.mi_scene, origins, dirs)

    obs = near_obs[0]
    if float(np.min(hit_dists)) < clearance_m:
        return True, f"near_or_inside:{obs.name}"
    if np.isfinite(hit_dists[0]) and p[2] <= obs.max_xyz[2]:
        return True, f"enclosed_by:{obs.name}"
    return False, None


def validate_trajectory_geometry(
    scene: rt.Scene,
    positions: np.ndarray,
    clearance_m: float = 0.5,
) -> Tuple[bool, List[Dict[str, Any]]]:
    """Validate all trajectory sample points against Munich scene geometry using batched GPU rays.

    Note: Passing this geometry check indicates the sampled coordinates are outside
    modeled building meshes with `clearance_m` margin; it is NOT an aviation safety
    or FAA/EASA certified flight path clearance.
    """
    obstacles = extract_building_obstacles(scene)
    issues: List[Dict[str, Any]] = []
    pos_arr = np.asarray(positions, dtype=float)
    n = len(pos_arr)
    if n == 0:
        return True, issues

    # Ground clearance check
    for idx in range(n):
        if pos_arr[idx, 2] < 0.5:
            issues.append({"sample_idx": idx, "position": pos_arr[idx].tolist(), "reason": "ground_clearance_violation"})

    # AABB pre-filter
    cand_indices: List[int] = []
    cand_obs: List[BuildingObstacle] = []
    for idx in range(n):
        p = pos_arr[idx]
        for obs in obstacles:
            if np.all(p >= obs.min_xyz - clearance_m) and np.all(p <= obs.max_xyz + clearance_m):
                cand_indices.append(idx)
                cand_obs.append(obs)
                break

    # Vectorized 6-direction ray check for all AABB candidates in one GPU call
    if cand_indices:
        dirs_6 = np.array([
            [0.0, 0.0, 1.0], [0.0, 0.0, -1.0],
            [1.0, 0.0, 0.0], [-1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0], [0.0, -1.0, 0.0],
        ], dtype=float)
        origins = np.repeat(pos_arr[cand_indices], 6, axis=0)
        dirs = np.tile(dirs_6, (len(cand_indices), 1))
        _, t_vals = _batch_ray_intersect(scene.mi_scene, origins, dirs)
        t_mat = t_vals.reshape(len(cand_indices), 6)
        for k, idx in enumerate(cand_indices):
            obs = cand_obs[k]
            if float(np.min(t_mat[k])) < clearance_m:
                issues.append({"sample_idx": idx, "position": pos_arr[idx].tolist(), "reason": f"near_or_inside:{obs.name}"})
            elif np.isfinite(t_mat[k, 0]) and pos_arr[idx, 2] <= obs.max_xyz[2]:
                issues.append({"sample_idx": idx, "position": pos_arr[idx].tolist(), "reason": f"enclosed_by:{obs.name}"})

    # Vectorized segment intersection check across consecutive points
    if n > 1:
        segs = pos_arr[1:] - pos_arr[:-1]
        seg_lens = np.linalg.norm(segs, axis=1)
        move_mask = seg_lens > 1e-6
        if np.any(move_mask):
            m_idx = np.where(move_mask)[0]
            seg_origins = pos_arr[m_idx]
            seg_dirs = segs[m_idx] / seg_lens[m_idx, None]
            s_valid, s_t = _batch_ray_intersect(scene.mi_scene, seg_origins, seg_dirs)
            for k, orig_idx in enumerate(m_idx):
                if s_valid[k] and s_t[k] < seg_lens[orig_idx]:
                    issues.append({
                        "sample_idx": int(orig_idx + 1),
                        "position": pos_arr[orig_idx + 1].tolist(),
                        "reason": f"segment_intersects_mesh_at_t={float(s_t[k]):.2f}m",
                    })

    return len(issues) == 0, issues


def test_direct_ray_obstruction(
    scene: rt.Scene,
    tx_pos: np.ndarray,
    rx_pos: np.ndarray,
) -> Dict[str, Any]:
    """Independent Mitsuba geometric ray-mesh obstruction check between TX and RX."""
    tx = np.asarray(tx_pos, dtype=float)
    rx = np.asarray(rx_pos, dtype=float)
    vec = rx - tx
    dist = float(np.linalg.norm(vec))
    if dist < 1e-9:
        return {"distance_m": 0.0, "obstructed": False, "hit_t_m": None, "hit_point": None}

    ray = mi.Ray3f(mi.Point3f(tx), mi.Vector3f(vec / dist))
    si = scene.mi_scene.ray_intersect(ray)
    valid = bool(si.is_valid()[0])
    if valid:
        hit_t = float(si.t[0])
        if hit_t < dist - 1e-3:
            hit_pt = (tx + hit_t * (vec / dist)).tolist()
            return {
                "distance_m": dist,
                "obstructed": True,
                "hit_t_m": hit_t,
                "hit_point": hit_pt,
                "shape_repr": str(si.shape),
            }
    return {
        "distance_m": dist,
        "obstructed": False,
        "hit_t_m": None,
        "hit_point": None,
    }
