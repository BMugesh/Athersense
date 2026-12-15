# PHASE 8.5.2 — REPOSITORY & MUNICH GEOMETRY AUDIT

## 1. Coordinate System Audit
Audited across [`simulation/simulation_config.py`](file:///c:/Mugi/Projects/Athersense/simulation/simulation_config.py), [`simulation/scene_utils.py`](file:///c:/Mugi/Projects/Athersense/simulation/scene_utils.py), [`simulation/outputs/munich_2d_map.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/munich_2d_map.json), [`sensing/ground_truth/visibility_checker.py`](file:///c:/Mugi/Projects/Athersense/sensing/ground_truth/visibility_checker.py), and [`dashboard/src/api/backendAdapter.ts`](file:///c:/Mugi/Projects/Athersense/dashboard/src/api/backendAdapter.ts):

| Subsystem | Frame Convention | Units | Verified Reference Example |
|---|---|---|---|
| **Sionna RT (`rt.scene.munich`) & Mitsuba (`mi_scene`)** | Local right-handed ENU (`+X` East, `+Y` North, `+Z` Up) | Meters | `gNB_primary = [8.5, 21.0, 27.0]`, `gNB_backup = [-45.0, 105.0, 28.0]` |
| **Trajectory / GT / Radar Localization / Fusion** | Identical Munich local ENU (`+X, +Y, +Z`) | Meters | `UAV_01` Frame 1 in held-out scenario = `[9.75, 73.5, 10.0]` |
| **`munich_2d_map.json` footprints & `z` bounds** | Identical Munich local ENU (`polygon: [[x, y], ...]`, `min_z`, `max_z`) | Meters | `Neues_Rathaus-itu_marble`: `x in [-57.446, 79.868]`, `y in [-108.907, 56.971]` |
| **Stage 8.5.1 `MunichFacadeModel` / `GeometricVisibilityKernel`** | Identical Munich local ENU | Meters | Exact parity with `munich_2d_map.json` |
| **Three.js Particle World (`munichToScene`)** | Y-up right-handed display (`[x, z, -y]`) | Meters | View-layer transform applied solely inside frontend adapter |

**Finding:** There is **zero coordinate-frame mismatch** between Sionna, `munich_2d_map.json`, gNB coordinates, or drone trajectories. Every `(x, y, z)` triple in simulation, backend state, and geometry kernels shares the same ENU basis.

## 2. Root Cause of the `Neues_Rathaus-itu_marble` / Primary gNB Discrepancy
Audited directly against [`simulation/scene_utils.py`](file:///c:/Mugi/Projects/Athersense/simulation/scene_utils.py#L76-L151) and live Mitsuba ray-casts saved in [`courtyard_diagnostic.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_2/geometry/courtyard_diagnostic.json):

1. **Historical Extraction Simplification (`extract_2d_map_geometry`):**
   - [`scene_utils.py`](file:///c:/Mugi/Projects/Athersense/simulation/scene_utils.py#L108-L113) flattens every mesh `obj.mi_mesh` into 2D (`pts2d`) and takes `scipy.spatial.ConvexHull(pts2d)`, then extrudes that single convex hull to uniform `[min_z, max_z]` while dropping `"metal"` submeshes when `base_name` repeats (`if base_name in seen_base_names and "metal" in name.lower(): continue`).
2. **Actual 3D `Neues_Rathaus` Topology in Sionna:**
   - `Neues_Rathaus-itu_marble` has **763 vertices / 821 triangle faces** spanning `[-57.446, 79.868] x [-108.907, 56.971]` with vertical height quantiles **`[0.0, 0.0, 16.86, 26.0, 59.0, 85.0] m`**, plus a companion `Neues_Rathaus-itu_metal` roof/detail mesh (`348` vertices / `369` faces, `z` quantiles `[0.0, 16.86, 16.86, 26.0, 59.0, 63.0] m`).
   - Only a southern bell-tower section reaches **`85.0 m`**. Within 15 m of `gNB_primary = [8.5, 21.0, 27.0]`, all 5 marble vertices lie in **`z in [0.0, 26.0] m`** and all 3 metal vertices lie in **`z in [17.95, 26.0] m`**.
3. **Direct Mitsuba Probe Verification:**
   - Straight downward ray from `[8.5, 21.0, 27.0]` hits the Rathaus wing roof at `1.00 m` (`z = 26.0 m`).
   - Straight upward ray (`+80 m`) is **unobstructed** (`False`).
   - All 12 radial azimuth probes (`0..330 deg` at `30 deg` increments, `60 m` range at `z = 27.0 m`) are **unobstructed (`None`)**.
   - Direct ray `[8.5, 21.0, 27.0] -> [9.75, 73.5, 10.0]` (`55.1979 m`) in Mitsuba is **unobstructed (`mitsuba_obstructed: False`)**.

**Exact Root Cause:** Combining a concave courtyard / multi-wing building (`85.0 m` tower vs `26.0 m` northern wing) into **one single uniform-height (`max_z = 85.0 m`) 2D convex hull** filled in the courtyard/low-wing airspace above `z = 26.0 m`, falsely enclosing `gNB_primary = [8.5, 21.0, 27.0]`. This is 100% a geometry-simplification bug in `munich_2d_map.json`, not a coordinate bug.

## 3. Whole-Scene Sionna Inventory & Stage B Strategy
- Full Munich Sionna scene (`rt.scene.munich`, `merge_shapes=False`) contains **2,366 building meshes** (`240` overlapping the ROI `[-140, 160] x [-100, 180]`) totaling **only `38,934` triangles** across the entire city (largest single mesh: `Heilig_Geist-itu_metal` with `11,889` faces).
- **Stage B Design Decision:**
  1. Preserve historical `munich_2d_map.json`, `scene_utils.py`, and Stage 8.5.1 `MunichFacadeModel` untouched.
  2. Build general **concave polygon + interior hole (courtyard) + multipolygon + multi-component height-tier prism** geometry (`polygon_topology.py`, `concave_geometry.py`, `multi_prism_model.py`, `mesh_geometry_adapter.py`) so concave shapes, holes, courtyards, and stepped wings work purely from vector topology.
  3. Extract an immutable, Sionna-independent lightweight multi-component triangle/prism geometry asset from the actual Munich Sionna meshes once into `simulation/outputs/phase8_5_2/geometry/` so `GeometricVisibilityKernel` evaluates exact 3D courtyard/wing/roof occlusion in **pure NumPy (`< 2 ms` per tick)** while `ReflectionKernel` uses accurate concave/multi-component facades.
