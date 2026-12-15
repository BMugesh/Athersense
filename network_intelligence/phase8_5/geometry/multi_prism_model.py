"""Unified multi-prism & mesh-hybrid building store supporting concave/courtyard geometry."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry.concave_geometry import (
    ConcaveComponentPrism,
    intersect_segment_concave_prism,
)
from network_intelligence.phase8_5.geometry.facade_model import MunichFacadeModel
from network_intelligence.phase8_5.geometry.geometry_types import FacadeSegment
from network_intelligence.phase8_5.geometry.mesh_geometry_adapter import MeshComponentStore
from simulation.simulation_config import PROJECT_ROOT

DEFAULT_REFINED_MESH_NPZ = (
    PROJECT_ROOT / "simulation" / "outputs" / "phase8_5_2" / "geometry" / "munich_mesh_geometry.npz"
)
DEFAULT_REFINED_FACADES_JSON = (
    PROJECT_ROOT / "simulation" / "outputs" / "phase8_5_2" / "geometry" / "munich_refined_buildings.json"
)


def extract_vertical_facades_from_mesh(
    mesh_store: MeshComponentStore,
    *,
    min_edge_len_m: float = 0.75,
    min_height_m: float = 1.0,
) -> List[FacadeSegment]:
    """Extract deduplicated vertical facade segments directly from 3D building mesh triangles.

    Preserves multi-wing setbacks, roof towers, and inner courtyard walls instead of
    falling back to coarse convex outer hulls.
    """
    if mesh_store.num_components == 0 or mesh_store.num_triangles == 0:
        return []

    # Group coplanar vertical wall triangles per (building_id, nx_q, ny_q, d_q)
    buckets: Dict[Tuple[str, float, float, float], List[Tuple[float, float, float, float, float, float, float]]] = {}

    for c_i in range(mesh_store.num_components):
        b_id = str(mesh_store.building_ids[c_i])
        s = int(mesh_store.comp_tri_start[c_i])
        n_t = int(mesh_store.comp_tri_count[c_i])
        if n_t <= 0:
            continue
        v0 = mesh_store.tri_v0[s : s + n_t]
        e1 = mesh_store.tri_e1[s : s + n_t]
        e2 = mesh_store.tri_e2[s : s + n_t]
        v1 = v0 + e1
        v2 = v0 + e2

        norms = np.cross(e1, e2)
        n_len = np.linalg.norm(norms, axis=1)
        valid_n = n_len > 1e-6
        if not np.any(valid_n):
            continue
        un = np.zeros_like(norms)
        un[valid_n] = norms[valid_n] / n_len[valid_n, None]
        vert_mask = valid_n & (np.abs(un[:, 2]) < 0.15)
        if not np.any(vert_mask):
            continue

        idxs = np.flatnonzero(vert_mask)
        for ti in idxs:
            nx_raw, ny_raw = float(un[ti, 0]), float(un[ti, 1])
            nxy_len = float(np.hypot(nx_raw, ny_raw))
            if nxy_len < 1e-6:
                continue
            nx = nx_raw / nxy_len
            ny = ny_raw / nxy_len
            # Tangent unit vector t_xy = (-ny, nx)
            tx_u, ty_u = -ny, nx

            pts3 = (v0[ti], v1[ti], v2[ti])
            d_plane = float(pts3[0][0] * nx + pts3[0][1] * ny)
            s_vals = [float(p[0] * tx_u + p[1] * ty_u) for p in pts3]
            z_vals = [float(p[2]) for p in pts3]
            s_lo, s_hi = min(s_vals), max(s_vals)
            z_lo, z_hi = min(z_vals), max(z_vals)
            if (s_hi - s_lo) < 0.25 or (z_hi - z_lo) < 0.25:
                continue
            key = (b_id, round(nx, 2), round(ny, 2), round(d_plane, 1))
            buckets.setdefault(key, []).append((nx, ny, d_plane, s_lo, s_hi, z_lo, z_hi))

    facades: List[FacadeSegment] = []
    f_counter = 0
    for (b_id, _, _, _), items in sorted(buckets.items()):
        # Average normal & plane offset, then merge contiguous [s_lo, s_hi] spans
        nx_avg = float(np.mean([it[0] for it in items]))
        ny_avg = float(np.mean([it[1] for it in items]))
        nrm = max(1e-8, float(np.hypot(nx_avg, ny_avg)))
        nx, ny = nx_avg / nrm, ny_avg / nrm
        tx_u, ty_u = -ny, nx
        d_plane = float(np.mean([it[2] for it in items]))

        items_sorted = sorted(items, key=lambda it: (it[3], it[4]))
        merged: List[List[float]] = []
        for _, _, _, s_lo, s_hi, z_lo, z_hi in items_sorted:
            if not merged or s_lo > merged[-1][1] + 0.35:
                merged.append([s_lo, s_hi, z_lo, z_hi])
            else:
                merged[-1][1] = max(merged[-1][1], s_hi)
                merged[-1][2] = min(merged[-1][2], z_lo)
                merged[-1][3] = max(merged[-1][3], z_hi)

        for s_lo, s_hi, z_lo, z_hi in merged:
            seg_len = s_hi - s_lo
            if seg_len < min_edge_len_m or (z_hi - z_lo) < min_height_m:
                continue
            p0 = (round(d_plane * nx + s_lo * tx_u, 4), round(d_plane * ny + s_lo * ty_u, 4))
            p1 = (round(d_plane * nx + s_hi * tx_u, 4), round(d_plane * ny + s_hi * ty_u, 4))
            facades.append(
                FacadeSegment(
                    facade_id=f"{b_id}#mf{f_counter}",
                    building_id=b_id,
                    edge_index=f_counter,
                    p0_xy=p0,
                    p1_xy=p1,
                    normal_xy=(round(nx, 6), round(ny, 6)),
                    length_m=round(seg_len, 4),
                    min_z=round(z_lo, 4),
                    max_z=round(z_hi, 4),
                )
            )
            f_counter += 1
    return facades


class MultiPrismBuildingModel:
    """Represents complex concave, courtyard, multi-wing, and mesh-derived urban buildings.

    Exposes `.prisms`, `.facades`, vectorized `.fac_*` arrays, and `.geometry_version`
    so `ReflectionKernel` and `GeometricVisibilityKernel` operate uniformly on both
    analytical concave/courtyard prisms and Sionna-mesh-derived multi-component models.
    """

    def __init__(
        self,
        components: Sequence[ConcaveComponentPrism] = (),
        *,
        extra_facades: Optional[Sequence[FacadeSegment]] = None,
        mesh_store: Optional[MeshComponentStore] = None,
        fallback_convex_model: Optional[MunichFacadeModel] = None,
        geometry_version: Optional[str] = None,
    ) -> None:
        self.components: List[ConcaveComponentPrism] = list(components)
        self.mesh_store: Optional[MeshComponentStore] = mesh_store
        self.fallback_convex_model = fallback_convex_model

        # Backward compatibility aliases for ReflectionKernel & facade inspections
        self.prisms: List[Any] = (
            list(fallback_convex_model.prisms)
            if fallback_convex_model is not None
            else list(self.components)
        )

        facades_acc: List[FacadeSegment] = []
        if extra_facades is not None:
            facades_acc.extend(extra_facades)
        else:
            for comp in self.components:
                facades_acc.extend(comp.extract_facades())
        if not facades_acc and mesh_store is not None:
            facades_acc.extend(extract_vertical_facades_from_mesh(mesh_store))
        if not facades_acc and fallback_convex_model is not None:
            facades_acc.extend(fallback_convex_model.facades)
        self.facades: List[FacadeSegment] = facades_acc

        n_f = len(self.facades)
        if n_f > 0:
            self.fac_p0 = np.array([f.p0_xy for f in self.facades], dtype=np.float64)
            self.fac_p1 = np.array([f.p1_xy for f in self.facades], dtype=np.float64)
            self.fac_dir = self.fac_p1 - self.fac_p0
            self.fac_len = np.array([f.length_m for f in self.facades], dtype=np.float64)
            self.fac_normal = np.array([f.normal_xy for f in self.facades], dtype=np.float64)
            self.fac_min_z = np.array([f.min_z for f in self.facades], dtype=np.float64)
            self.fac_max_z = np.array([f.max_z for f in self.facades], dtype=np.float64)
            self.fac_mid = 0.5 * (self.fac_p0 + self.fac_p1)
        else:
            self.fac_p0 = np.zeros((0, 2), dtype=np.float64)
            self.fac_p1 = np.zeros((0, 2), dtype=np.float64)
            self.fac_dir = np.zeros((0, 2), dtype=np.float64)
            self.fac_len = np.zeros(0, dtype=np.float64)
            self.fac_normal = np.zeros((0, 2), dtype=np.float64)
            self.fac_min_z = np.zeros(0, dtype=np.float64)
            self.fac_max_z = np.zeros(0, dtype=np.float64)
            self.fac_mid = np.zeros((0, 2), dtype=np.float64)

        if geometry_version is not None:
            self.geometry_version = geometry_version
        elif mesh_store is not None:
            self.geometry_version = mesh_store.geometry_version
        else:
            digest = hashlib.sha256(
                json.dumps(
                    [
                        [c.component_id, round(c.min_z, 3), round(c.max_z, 3), len(c.holes)]
                        for c in self.components
                    ],
                    sort_keys=True,
                ).encode("utf-8")
            ).hexdigest()[:12]
            self.geometry_version = f"multiprism-{len(self.components)}c-{digest}"

    @classmethod
    def from_buildings_dicts(
        cls,
        buildings: Sequence[Dict[str, Any]],
        geometry_version: Optional[str] = None,
    ) -> "MultiPrismBuildingModel":
        """Build model from structured dicts supporting holes, multipolygons, and components."""
        comps: List[ConcaveComponentPrism] = []
        for idx, b in enumerate(buildings):
            bid = str(b.get("id", f"bldg_{idx:03d}"))
            if "components" in b:
                for c_idx, c in enumerate(b["components"]):
                    cid = str(c.get("component_id", f"{bid}#c{c_idx}"))
                    comps.append(
                        ConcaveComponentPrism.from_raw(
                            building_id=bid,
                            component_id=cid,
                            outer_polygon=c["outer_polygon"],
                            holes=c.get("holes", ()),
                            min_z=float(c.get("min_z", 0.0)),
                            max_z=float(c.get("max_z", 20.0)),
                            geometry_source=str(c.get("geometry_source", "multiprism_dict")),
                            geometry_confidence=float(c.get("geometry_confidence", 1.0)),
                        )
                    )
            else:
                comps.append(
                    ConcaveComponentPrism.from_raw(
                        building_id=bid,
                        component_id=f"{bid}#c0",
                        outer_polygon=b.get("outer_polygon", b.get("polygon", [])),
                        holes=b.get("holes", ()),
                        min_z=float(b.get("min_z", 0.0)),
                        max_z=float(b.get("max_z", 20.0)),
                        geometry_source=str(b.get("geometry_source", "polygon_dict")),
                        geometry_confidence=float(b.get("geometry_confidence", 1.0)),
                    )
                )
        return cls(components=comps, geometry_version=geometry_version)

    @classmethod
    def load_refined_munich(
        cls,
        mesh_npz: Optional[Path] = None,
        facades_json: Optional[Path] = None,
    ) -> "MultiPrismBuildingModel":
        """Load Sionna-independent refined Munich multi-component geometry from local assets."""
        npz_p = Path(mesh_npz) if mesh_npz else DEFAULT_REFINED_MESH_NPZ
        f_p = Path(facades_json) if facades_json else DEFAULT_REFINED_FACADES_JSON
        if not npz_p.exists():
            raise FileNotFoundError(
                f"Refined Munich mesh geometry asset not found at {npz_p}. "
                "Run Stage C geometry extraction first."
            )
        mesh_store = MeshComponentStore.load_npz(npz_p)
        convex_fallback = MunichFacadeModel.from_munich_json()
        comps: List[ConcaveComponentPrism] = []
        if f_p.exists():
            raw = json.loads(f_p.read_text(encoding="utf-8"))
            for item in raw.get("components", []):
                try:
                    comps.append(
                        ConcaveComponentPrism.from_raw(
                            building_id=item["building_id"],
                            component_id=item["component_id"],
                            outer_polygon=item["outer_polygon"],
                            holes=item.get("holes", ()),
                            min_z=float(item["min_z"]),
                            max_z=float(item["max_z"]),
                            geometry_source="sionna_mesh_tier",
                            geometry_confidence=float(item.get("confidence", 0.98)),
                        )
                    )
                except ValueError:
                    continue
        return cls(
            components=comps,
            mesh_store=mesh_store,
            fallback_convex_model=convex_fallback,
            geometry_version=mesh_store.geometry_version,
        )

    def intersect_segment(
        self,
        p0: np.ndarray,
        p1: np.ndarray,
        ignore_building_id: Optional[str] = None,
    ) -> Tuple[bool, Optional[str], Optional[str], Optional[float], str]:
        """Intersect 3D segment p0->p1 against mesh_store (if present) and concave components."""
        if self.mesh_store is not None:
            return self.mesh_store.intersect_segment(
                p0, p1, ignore_building_id=ignore_building_id
            )

        best_t = np.inf
        best_b: Optional[str] = None
        best_c: Optional[str] = None
        best_q = "NOMINAL"
        for comp in self.components:
            if ignore_building_id is not None and (
                comp.building_id == ignore_building_id or comp.component_id == ignore_building_id
            ):
                continue
            hit, te, _, qual = intersect_segment_concave_prism(comp, p0, p1)
            if hit and te is not None and te < best_t:
                best_t = float(te)
                best_b = comp.building_id
                best_c = comp.component_id
                best_q = qual
        if best_b is None:
            return False, None, None, None, "NOMINAL"
        return True, best_b, best_c, best_t, best_q
