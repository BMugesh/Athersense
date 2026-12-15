"""Concave, multi-wing, and courtyard-hole 3D prism geometry structures."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry.geometry_types import FacadeSegment
from network_intelligence.phase8_5.geometry.polygon_topology import (
    Point2,
    ensure_ring_orientation,
    intersect_segment_polygon_with_holes_2d,
    validate_polygon_with_holes,
)


@dataclass(frozen=True)
class ConcaveComponentPrism:
    """Single 3D extruded building component supporting concave rings and courtyard holes."""

    building_id: str
    component_id: str
    outer_polygon: Tuple[Point2, ...]
    holes: Tuple[Tuple[Point2, ...], ...]
    min_x: float
    min_y: float
    max_x: float
    max_y: float
    min_z: float
    max_z: float
    geometry_source: str = "multipolygon_topology"
    geometry_confidence: float = 1.0

    @property
    def height_m(self) -> float:
        return max(0.0, self.max_z - self.min_z)

    def extract_facades(self, min_edge_len_m: float = 0.25) -> List[FacadeSegment]:
        """Extract outward-normal finite vertical facade segments for outer and courtyard walls."""
        facades: List[FacadeSegment] = []
        rings: List[Tuple[str, Tuple[Point2, ...]]] = [("o", self.outer_polygon)]
        for h_idx, hole in enumerate(self.holes):
            # Hole CW orientation means (dy, -dx) points INTO the courtyard opening (outside solid!)
            rings.append((f"h{h_idx}", hole))

        for prefix, ring in rings:
            n = len(ring)
            for i in range(n):
                p0 = ring[i]
                p1 = ring[(i + 1) % n]
                dx = p1[0] - p0[0]
                dy = p1[1] - p0[1]
                length = float(np.hypot(dx, dy))
                if length < min_edge_len_m:
                    continue
                nx, ny = dy / length, -dx / length
                facades.append(
                    FacadeSegment(
                        facade_id=f"{self.component_id}#{prefix}e{i}",
                        building_id=self.building_id,
                        edge_index=i,
                        p0_xy=p0,
                        p1_xy=p1,
                        normal_xy=(nx, ny),
                        length_m=length,
                        min_z=self.min_z,
                        max_z=self.max_z,
                    )
                )
        return facades

    @classmethod
    def from_raw(
        cls,
        *,
        building_id: str,
        component_id: str,
        outer_polygon: Sequence[Sequence[float]],
        holes: Sequence[Sequence[Sequence[float]]] = (),
        min_z: float = 0.0,
        max_z: float = 20.0,
        geometry_source: str = "multipolygon_topology",
        geometry_confidence: float = 1.0,
    ) -> "ConcaveComponentPrism":
        ok, msg = validate_polygon_with_holes(outer_polygon, holes)
        if not ok:
            raise ValueError(f"Invalid geometry in {building_id}/{component_id}: {msg}")
        if max_z <= min_z:
            raise ValueError(
                f"Invalid elevation bounds [{min_z}, {max_z}] in {building_id}/{component_id}."
            )
        outer_ccw = ensure_ring_orientation(outer_polygon, ccw=True)
        holes_cw = tuple(ensure_ring_orientation(h, ccw=False) for h in holes)
        xs = [p[0] for p in outer_ccw]
        ys = [p[1] for p in outer_ccw]
        return cls(
            building_id=str(building_id),
            component_id=str(component_id),
            outer_polygon=outer_ccw,
            holes=holes_cw,
            min_x=min(xs),
            min_y=min(ys),
            max_x=max(xs),
            max_y=max(ys),
            min_z=float(min_z),
            max_z=float(max_z),
            geometry_source=str(geometry_source),
            geometry_confidence=float(geometry_confidence),
        )


def intersect_segment_concave_prism(
    prism: ConcaveComponentPrism,
    p0: np.ndarray,
    p1: np.ndarray,
    t_min_eps: float = 1e-4,
) -> Tuple[bool, Optional[float], Optional[float], str]:
    """Exact 3D intersection between segment p0->p1 and a concave/courtyard prism."""
    d = p1 - p0
    seg_len = float(np.linalg.norm(d))
    if seg_len < 1e-8:
        return False, None, None, "NOMINAL"

    # Quick AABB check
    if (
        max(p0[0], p1[0]) < prism.min_x - 1e-5
        or min(p0[0], p1[0]) > prism.max_x + 1e-5
        or max(p0[1], p1[1]) < prism.min_y - 1e-5
        or min(p0[1], p1[1]) > prism.max_y + 1e-5
        or max(p0[2], p1[2]) < prism.min_z - 1e-5
        or min(p0[2], p1[2]) > prism.max_z + 1e-5
    ):
        return False, None, None, "NOMINAL"

    t_z0 = t_min_eps
    t_z1 = 1.0 - t_min_eps
    if abs(d[2]) < 1e-9:
        if p0[2] < prism.min_z - 1e-5 or p0[2] > prism.max_z + 1e-5:
            return False, None, None, "NOMINAL"
    else:
        tz_a = (prism.min_z - p0[2]) / d[2]
        tz_b = (prism.max_z - p0[2]) / d[2]
        t_z0 = max(t_z0, min(tz_a, tz_b))
        t_z1 = min(t_z1, max(tz_a, tz_b))
        if t_z0 > t_z1 + 1e-7:
            return False, None, None, "NOMINAL"

    hit, te, tx, span_t = intersect_segment_polygon_with_holes_2d(
        p0[:2], p1[:2], prism.outer_polygon, prism.holes, t_sub_min=t_z0, t_sub_max=t_z1
    )
    if not hit or te is None:
        return False, None, None, "NOMINAL"
    chord_m = float(span_t) * seg_len
    qual = "GRAZING" if chord_m <= 0.25 else "NOMINAL"
    return True, te, tx, qual
