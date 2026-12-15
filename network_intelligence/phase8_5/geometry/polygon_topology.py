"""2D polygon topology utilities for concave rings, interior holes, and segment intersection."""

from __future__ import annotations

import math
from typing import List, Optional, Sequence, Tuple

import numpy as np

Point2 = Tuple[float, float]


def ring_signed_area(ring: Sequence[Sequence[float]]) -> float:
    """Shoelace signed area (> 0 for CCW, < 0 for CW)."""
    n = len(ring)
    if n < 3:
        return 0.0
    area = 0.0
    for i in range(n):
        x0, y0 = float(ring[i][0]), float(ring[i][1])
        x1, y1 = float(ring[(i + 1) % n][0]), float(ring[(i + 1) % n][1])
        area += x0 * y1 - x1 * y0
    return 0.5 * area


def ensure_ring_orientation(ring: Sequence[Sequence[float]], ccw: bool = True) -> Tuple[Point2, ...]:
    """Return closed-free tuple of 2D vertices oriented CCW (if ccw=True) or CW (if False)."""
    pts = [(float(p[0]), float(p[1])) for p in ring]
    if len(pts) > 1 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-7:
        pts = pts[:-1]
    area = ring_signed_area(pts)
    if ccw and area < 0.0:
        pts = list(reversed(pts))
    elif (not ccw) and area > 0.0:
        pts = list(reversed(pts))
    return tuple(pts)


def validate_polygon_with_holes(
    outer: Sequence[Sequence[float]],
    holes: Sequence[Sequence[Sequence[float]]] = (),
) -> Tuple[bool, str]:
    """Validate finite coordinates, non-zero area, and valid ring topology."""
    if len(outer) < 3:
        return False, "Outer ring must have >= 3 distinct vertices."
    for pt in outer:
        if len(pt) < 2 or not (math.isfinite(float(pt[0])) and math.isfinite(float(pt[1]))):
            return False, "Non-finite coordinate in outer ring."
    outer_clean = ensure_ring_orientation(outer, ccw=True)
    if abs(ring_signed_area(outer_clean)) < 1e-4:
        return False, "Degenerate zero-area outer polygon."
    for idx, hole in enumerate(holes):
        if len(hole) < 3:
            return False, f"Hole {idx} has < 3 vertices."
        for pt in hole:
            if len(pt) < 2 or not (math.isfinite(float(pt[0])) and math.isfinite(float(pt[1]))):
                return False, f"Non-finite coordinate in hole {idx}."
        hole_clean = ensure_ring_orientation(hole, ccw=False)
        if abs(ring_signed_area(hole_clean)) < 1e-4:
            return False, f"Degenerate zero-area hole {idx}."
    return True, "OK"


def point_on_ring_boundary(x: float, y: float, ring: Sequence[Point2], tol: float = 1e-6) -> bool:
    n = len(ring)
    for i in range(n):
        x0, y0 = ring[i]
        x1, y1 = ring[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0
        l2 = dx * dx + dy * dy
        if l2 < 1e-14:
            continue
        u = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / l2))
        px, py = x0 + u * dx, y0 + u * dy
        if math.hypot(x - px, y - py) <= tol:
            return True
    return False


def point_in_ring_2d(x: float, y: float, ring: Sequence[Point2]) -> bool:
    """Even-odd ray casting test for arbitrary concave simple polygons."""
    n = len(ring)
    if n < 3:
        return False
    inside = False
    for i in range(n):
        x0, y0 = ring[i]
        x1, y1 = ring[(i + 1) % n]
        if (y0 > y) != (y1 > y):
            x_int = (x1 - x0) * (y - y0) / (y1 - y0 + 1e-30) + x0
            if x < x_int:
                inside = not inside
    return inside


def point_in_polygon_with_holes_2d(
    x: float,
    y: float,
    outer: Sequence[Point2],
    holes: Sequence[Sequence[Point2]] = (),
    include_boundary: bool = True,
) -> bool:
    """Check if (x, y) is inside outer ring AND outside every interior hole (courtyard)."""
    if not point_in_ring_2d(x, y, outer):
        if include_boundary and point_on_ring_boundary(x, y, outer):
            pass
        else:
            return False
    for hole in holes:
        if point_in_ring_2d(x, y, hole):
            if include_boundary and point_on_ring_boundary(x, y, hole):
                return True
            return False
    return True


def _segment_edge_intersection_t(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    cx: float,
    cy: float,
    dx: float,
    dy: float,
) -> List[float]:
    """Return parameter t in [0, 1] along A->B where segment A->B meets edge C->D."""
    rx, ry = bx - ax, by - ay
    sx, sy = dx - cx, dy - cy
    rxs = rx * sy - ry * sx
    qpx, qpy = cx - ax, cy - ay
    if abs(rxs) < 1e-11:
        # Collinear check
        if abs(qpx * ry - qpy * rx) > 1e-8:
            return []
        r2 = rx * rx + ry * ry
        if r2 < 1e-14:
            return []
        t0 = ((cx - ax) * rx + (cy - ay) * ry) / r2
        t1 = ((dx - ax) * rx + (dy - ay) * ry) / r2
        lo, hi = max(0.0, min(t0, t1)), min(1.0, max(t0, t1))
        if lo <= hi + 1e-9:
            return [lo, hi]
        return []
    t = (qpx * sy - qpy * sx) / rxs
    u = (qpx * ry - qpy * rx) / rxs
    if -1e-9 <= t <= 1.0 + 1e-9 and -1e-9 <= u <= 1.0 + 1e-9:
        return [max(0.0, min(1.0, t))]
    return []


def intersect_segment_polygon_with_holes_2d(
    p0_xy: Sequence[float],
    p1_xy: Sequence[float],
    outer: Sequence[Point2],
    holes: Sequence[Sequence[Point2]] = (),
    t_sub_min: float = 0.0,
    t_sub_max: float = 1.0,
) -> Tuple[bool, Optional[float], Optional[float], float]:
    """Exact 2D intersection of parameterized segment [t_sub_min, t_sub_max] vs polygon-with-holes.

    Returns `(hit, t_enter, t_exit, total_inside_t_span)`. Works identically for convex,
    concave, L/U-shaped, and courtyard (hole-containing) rings without convex-hull approximation.
    """
    ax, ay = float(p0_xy[0]), float(p0_xy[1])
    bx, by = float(p1_xy[0]), float(p1_xy[1])
    rx, ry = bx - ax, by - ay

    cuts: List[float] = [float(t_sub_min), float(t_sub_max)]
    for ring in (outer, *holes):
        n = len(ring)
        for i in range(n):
            cx, cy = ring[i]
            dx, dy = ring[(i + 1) % n]
            for t_val in _segment_edge_intersection_t(ax, ay, bx, by, cx, cy, dx, dy):
                if t_sub_min - 1e-9 <= t_val <= t_sub_max + 1e-9:
                    cuts.append(max(t_sub_min, min(t_sub_max, t_val)))

    cuts.sort()
    # Deduplicate close cut parameters
    uniq: List[float] = []
    for c in cuts:
        if not uniq or abs(c - uniq[-1]) > 1e-7:
            uniq.append(c)

    hit = False
    first_enter: Optional[float] = None
    first_exit: Optional[float] = None
    total_span = 0.0

    for i in range(len(uniq) - 1):
        t0, t1 = uniq[i], uniq[i + 1]
        if t1 - t0 <= 1e-9:
            continue
        tm = 0.5 * (t0 + t1)
        mx, my = ax + tm * rx, ay + tm * ry
        if point_in_polygon_with_holes_2d(mx, my, outer, holes, include_boundary=False):
            hit = True
            total_span += t1 - t0
            if first_enter is None:
                first_enter = t0
            first_exit = t1

    if hit:
        return True, first_enter, first_exit, total_span

    # Handle exact boundary-touching / single-vertex grazing
    for i in range(len(uniq)):
        t_val = uniq[i]
        if t_val <= t_sub_min + 1e-6 or t_val >= t_sub_max - 1e-6:
            continue
        px, py = ax + t_val * rx, ay + t_val * ry
        if point_on_ring_boundary(px, py, outer, tol=1e-4) or any(
            point_on_ring_boundary(px, py, h, tol=1e-4) for h in holes
        ):
            return True, t_val, t_val, 0.0

    return False, None, None, 0.0
