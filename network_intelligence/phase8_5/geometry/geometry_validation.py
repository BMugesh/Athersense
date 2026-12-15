"""Geometry input validation and coordinate sanity checks."""

from __future__ import annotations

import math
from typing import Optional, Sequence, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry.geometry_types import BuildingPrism

EPS_COORD = 1e-6
GRAZING_CLEARANCE_M = 0.25


def is_valid_point3(pt: Optional[Sequence[float]]) -> bool:
    if pt is None or len(pt) < 3:
        return False
    try:
        vals = [float(pt[0]), float(pt[1]), float(pt[2])]
    except (TypeError, ValueError):
        return False
    return all(math.isfinite(v) for v in vals)


def to_point3(pt: Sequence[float]) -> Tuple[float, float, float]:
    return (float(pt[0]), float(pt[1]), float(pt[2]))


def validate_building_prism(b: BuildingPrism) -> bool:
    if len(b.polygon) < 3:
        return False
    vals = (b.min_x, b.min_y, b.max_x, b.max_y, b.min_z, b.max_z, b.height_m)
    if not all(math.isfinite(float(v)) for v in vals):
        return False
    if b.max_z <= b.min_z + 1e-3:
        return False
    for px, py in b.polygon:
        if not (math.isfinite(float(px)) and math.isfinite(float(py))):
            return False
    return True


def signed_polygon_area_2d(poly: Sequence[Tuple[float, float]]) -> float:
    arr = np.asarray(poly, dtype=np.float64)
    if len(arr) < 3:
        return 0.0
    x = arr[:, 0]
    y = arr[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))
