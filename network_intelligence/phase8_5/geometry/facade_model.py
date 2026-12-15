"""Munich 3D prism & outward-normal facade model built from munich_2d_map.json (zero Sionna dependency)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry.geometry_types import BuildingPrism, FacadeSegment
from network_intelligence.phase8_5.geometry.geometry_validation import (
    signed_polygon_area_2d,
    validate_building_prism,
)
from simulation.simulation_config import PROJECT_ROOT

DEFAULT_MAP_PATH = PROJECT_ROOT / "simulation" / "outputs" / "munich_2d_map.json"


class MunichFacadeModel:
    """Vectorized 3D building prism and finite facade segment store."""

    def __init__(
        self,
        buildings: Sequence[Dict[str, Any]],
        gnbs: Optional[Sequence[Dict[str, Any]]] = None,
        geometry_version: Optional[str] = None,
    ) -> None:
        self.prisms: List[BuildingPrism] = []
        self.facades: List[FacadeSegment] = []
        self.gnbs: List[Dict[str, Any]] = list(gnbs or [])

        # Per-building precomputed edge halfspaces (CCW order -> outward normal = (dy, -dx)/L)
        self._bldg_poly_edges: List[Tuple[np.ndarray, np.ndarray, np.ndarray]] = []

        for idx, raw in enumerate(buildings):
            poly_raw = raw.get("polygon")
            if not poly_raw or len(poly_raw) < 3:
                mnx, mny = float(raw["min_x"]), float(raw["min_y"])
                mxx, mxy = float(raw["max_x"]), float(raw["max_y"])
                poly_raw = [[mnx, mny], [mxx, mny], [mxx, mxy], [mnx, mxy]]

            poly = [(float(p[0]), float(p[1])) for p in poly_raw]
            if signed_polygon_area_2d(poly) < 0.0:
                poly = list(reversed(poly))

            xs = [p[0] for p in poly]
            ys = [p[1] for p in poly]
            min_z = float(raw.get("min_z", 0.0))
            max_z = float(raw.get("max_z", min_z + float(raw.get("height_m", 15.0))))
            h_m = float(raw.get("height_m", max_z - min_z))
            bid = str(raw.get("id", f"bldg_{idx:03d}"))
            bname = str(raw.get("base_name", bid))

            prism = BuildingPrism(
                building_id=bid,
                base_name=bname,
                min_x=float(raw.get("min_x", min(xs))),
                min_y=float(raw.get("min_y", min(ys))),
                max_x=float(raw.get("max_x", max(xs))),
                max_y=float(raw.get("max_y", max(ys))),
                min_z=min_z,
                max_z=max_z,
                height_m=h_m,
                polygon=tuple(poly),
            )
            if not validate_building_prism(prism):
                continue

            b_idx = len(self.prisms)
            self.prisms.append(prism)

            pts = np.asarray(poly, dtype=np.float64)
            nxt = np.roll(pts, -1, axis=0)
            edges = nxt - pts
            lens = np.linalg.norm(edges, axis=1)
            safe_lens = np.where(lens > 1e-8, lens, 1.0)
            # CCW polygon -> outward normal is (dy, -dx) / L
            normals = np.stack([edges[:, 1] / safe_lens, -edges[:, 0] / safe_lens], axis=1)
            self._bldg_poly_edges.append((pts, normals, lens))

            for e_i in range(len(poly)):
                L = float(lens[e_i])
                if L < 0.25:
                    continue
                self.facades.append(
                    FacadeSegment(
                        facade_id=f"{bid}#e{e_i}",
                        building_id=bid,
                        edge_index=e_i,
                        p0_xy=(float(pts[e_i, 0]), float(pts[e_i, 1])),
                        p1_xy=(float(nxt[e_i, 0]), float(nxt[e_i, 1])),
                        normal_xy=(float(normals[e_i, 0]), float(normals[e_i, 1])),
                        length_m=L,
                        min_z=min_z,
                        max_z=max_z,
                    )
                )

        # Vectorized AABB arrays (B, 3) and padded edge arrays (B, E_max, 2) for 0-loop ray clipping
        n_b = len(self.prisms)
        if n_b > 0:
            self.bldg_min_xyz = np.array([[p.min_x, p.min_y, p.min_z] for p in self.prisms], dtype=np.float64)
            self.bldg_max_xyz = np.array([[p.max_x, p.max_y, p.max_z] for p in self.prisms], dtype=np.float64)
            max_e = max(len(pts) for pts, _, _ in self._bldg_poly_edges)
            self.bldg_edge_pts = np.zeros((n_b, max_e, 2), dtype=np.float64)
            self.bldg_edge_normals = np.zeros((n_b, max_e, 2), dtype=np.float64)
            self.bldg_edge_mask = np.zeros((n_b, max_e), dtype=bool)
            for bi, (pts, nrms, _) in enumerate(self._bldg_poly_edges):
                k = len(pts)
                self.bldg_edge_pts[bi, :k, :] = pts
                self.bldg_edge_normals[bi, :k, :] = nrms
                self.bldg_edge_mask[bi, :k] = True
        else:
            self.bldg_min_xyz = np.zeros((0, 3), dtype=np.float64)
            self.bldg_max_xyz = np.zeros((0, 3), dtype=np.float64)
            self.bldg_edge_pts = np.zeros((0, 0, 2), dtype=np.float64)
            self.bldg_edge_normals = np.zeros((0, 0, 2), dtype=np.float64)
            self.bldg_edge_mask = np.zeros((0, 0), dtype=bool)

        # Vectorized facade arrays (F, 2)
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
        else:
            digest = hashlib.sha256(
                json.dumps(
                    [
                        [p.building_id, round(p.min_z, 3), round(p.max_z, 3), p.polygon]
                        for p in self.prisms
                    ],
                    sort_keys=True,
                ).encode("utf-8")
            ).hexdigest()[:12]
            self.geometry_version = f"geom-{len(self.prisms)}b-{digest}"

    @classmethod
    def from_munich_json(cls, map_path: Optional[Path] = None) -> "MunichFacadeModel":
        path = Path(map_path) if map_path else DEFAULT_MAP_PATH
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls(buildings=raw.get("buildings", []), gnbs=raw.get("gnbs", []))
