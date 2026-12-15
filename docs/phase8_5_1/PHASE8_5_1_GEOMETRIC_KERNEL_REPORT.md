# PHASE 8.5.1 — GEOMETRIC KERNEL REPORT

## 1. Objective & Isolation Requirement
Stage 8.5.1 requires a deterministic 3D geometric visibility and first-order reflection kernel completely independent of Sionna/Mitsuba runtime execution (`< 5 ms` per baseline tick). All geometry modules under [`network_intelligence/phase8_5/geometry/`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/__init__.py) operate purely with standard Python + NumPy (zero `sionna` or `mitsuba` AST imports, enforced by unit test `test_geometry_kernel_has_no_sionna_or_mitsuba_dependency`).

## 2. Reusable Environmental Grounding
- [`facade_model.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/facade_model.py): `MunichFacadeModel.from_munich_json()` loads all **125** Munich building polygons, `min_z`, `max_z`, and `height_m` bounds directly from [`simulation/outputs/munich_2d_map.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/munich_2d_map.json), extracting **716** outward-normal finite facade segments (`length >= 0.25 m`) and precomputing padded vectorized arrays (`(125, E_max, 2)` and `(716, 2)`), tagged with deterministic content-hashed `geometry_version` (`geom-125b-82bb271dac9f`).
- [`ray_geometry.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/ray_geometry.py): Implements `intersect_segment_prisms` using 3D AABB slab culling, vectorized Z-slab `[min_z, max_z]` clipping, and vectorized 2D Cyrus-Beck convex polygon clipping with endpoint tolerances and grazing-chord classification (`GRAZING_CLEARANCE_M = 0.25 m`).
- [`visibility_kernel.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/visibility_kernel.py): Exposes `GeometricVisibilityKernel.check_visibility(...)` returning `VisibilityResult` (`LOS`, `NLOS`, `UNKNOWN`, `INVALID_GEOMETRY`, obstructing building ID, intersection point, distance to obstruction, path distance, `quality` in `{"NOMINAL", "GRAZING", "ENDPOINT_INSIDE", "INVALID"}`).

## 3. Controlled Geometry Verification Results
Verified in [`tests/phase8_5_1/test_geometry_and_reflection.py`](file:///c:/Mugi/Projects/Athersense/tests/phase8_5_1/test_geometry_and_reflection.py):
- Clear free-space LoS returns `VisibilityStatus.LOS` with `obstructing_building_id = None`.
- Through-building ray returns `VisibilityStatus.NLOS` with exact face intersection (`x = 10.0 m`) and obstructing prism ID.
- Elevated ray (`z = 40.0 m` over `max_z = 35.0 m`) clears cleanly (`LOS`); climbing ray passing inside `[min_z, max_z]` reports `NLOS`.
- Grazing rays cleanly distinguish 5 cm exterior clearance (`LOS`) vs. <= 0.25 m corner-chord contact (`quality="GRAZING"`).
- Non-finite / negative-z endpoints explicitly return `VisibilityStatus.INVALID_GEOMETRY`.

## 4. Divergences Between 2D Convex Prisms and 3D Sionna Mesh
During independent real Sionna GPU smoke testing (`stage_8_5_1_gpu_smoke.json`) on `p8_3_1_heldout_backup_viable_blockage`, we observed an explicit visibility disagreement between the 2D convex extrusion kernel (`NLOS`) and full 3D triangle-mesh Sionna RT (`primary_los: True`):
- **Observed Cause:** `gNB_primary` sits at `(8.5, 21.0, 27.0)` ENU, which lies inside the simplified 2D convex hull of `Neues_Rathaus-itu_marble` in `munich_2d_map.json` (`x in [-57.45, 79.87]`, `y in [-108.91, 56.97]`, `min_z = 0.0`, `max_z = 85.0 m`). Consequently `intersect_segment_prisms` reports `distance_to_obstruction_m = 0.0055 m` at `t_min_eps` exiting the convex prism, whereas Sionna's concave 3D courtyard/tower triangle mesh places `(8.5, 21.0, 27.0)` in an unoccluded exterior corridor (`primary_snr_db = 17.81 dB` at seq 1).
- **Operational Handling:** The discrepancy is surfaced explicitly via `visibility_agreement = False` rather than suppressed or masked. Sub-prism courtyard decomposition (multi-part concave footprint support) is documented for a later stage when 3D facade fidelity upgrades are scoped.
