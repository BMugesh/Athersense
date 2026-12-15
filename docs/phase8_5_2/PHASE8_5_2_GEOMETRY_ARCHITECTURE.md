# PHASE 8.5.2 — GEOMETRY ARCHITECTURE

## 1. Design Overview
Stage B extends [`network_intelligence/phase8_5/geometry/`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/__init__.py) to support general concave polygons, courtyard interior holes, multipolygon/multi-wing buildings with varying roof heights, and Sionna-mesh-derived 3D triangle components while preserving pure-NumPy runtime independence from Sionna and Mitsuba.

## 2. Modules Added & Preserved
- [`polygon_topology.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/polygon_topology.py): Exact 2D winding (`ensure_ring_orientation`), validation (`validate_polygon_with_holes`), even-odd point-in-polygon with hole exclusion (`point_in_polygon_with_holes_2d`), and cut-interval segment intersection (`intersect_segment_polygon_with_holes_2d`) with zero convex-hull replacement.
- [`concave_geometry.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/concave_geometry.py): `ConcaveComponentPrism` (`outer_polygon`, `holes`, `[min_z, max_z]`, `geometry_source`, `geometry_confidence`), outer + CW-hole outward normal facade extraction (`extract_facades`), and 3D segment intersection (`intersect_segment_concave_prism`).
- [`mesh_geometry_adapter.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/mesh_geometry_adapter.py): Pure-NumPy `MeshComponentStore` reading compressed `.npz` triangle meshes extracted once offline, using per-component 3D AABB culling + vectorized Möller-Trumbore intersection.
- [`multi_prism_model.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/multi_prism_model.py): `MultiPrismBuildingModel` unifies analytical `ConcaveComponentPrism` fixtures and `munich_mesh_geometry.npz` (`2,366` components, `38,934` triangles, `645,826 B`) while exposing `.prisms`, `.facades`, and vectorized `.fac_*` arrays so `ReflectionKernel` operates transparently.
- **Backward Compatibility Preserved:** [`MunichFacadeModel`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/facade_model.py), [`GeometricVisibilityKernel`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/visibility_kernel.py), [`VisibilityResult`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/geometry_types.py) (`obstructing_component_id` and `reason` added with default `None`), and [`ReflectionKernel`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/reflection_kernel.py) remain fully compatible.

## 3. Verification Summary
Verified in [`tests/phase8_5_2/test_concave_and_multi_prism_geometry.py`](file:///c:/Mugi/Projects/Athersense/tests/phase8_5_2/test_concave_and_multi_prism_geometry.py):
- Hollow courtyard hole allows vertical/overhead LoS while blocking horizontal walls cleanly.
- Concave L-wing open notch stays clear (`LOS`), solid wing blocks (`NLOS`), and taller wing components (`south_tower`, `max_z=55 m`) distinguish obstructing component IDs.
- Invalid polygons/holes/inverted elevations fail fast, and empty models explicitly return `VisibilityStatus.UNKNOWN`.
- AST inspection inside [`tests/phase8_5_1/test_geometry_and_reflection.py`](file:///c:/Mugi/Projects/Athersense/tests/phase8_5_1/test_geometry_and_reflection.py) continues passing cleanly (zero runtime Sionna/Mitsuba imports).
