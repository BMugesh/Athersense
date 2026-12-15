# PHASE 8.5.2 — SIONNA GEOMETRY REFERENCE COMPARISON REPORT

## 1. Validation Methodology
- Offline extraction via [`extract_sionna_geometry.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/validation/extract_sionna_geometry.py) captured all **2,366** meshes / **38,934** triangles of `rt.scene.munich` (`merge_shapes=False`) into immutable asset [`munich_mesh_geometry.npz`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_2/geometry/munich_mesh_geometry.npz) (`munich-mesh-2366m-38934t-711df398abe1`).
- Live cross-validation via [`sionna_ray_validator.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/validation/sionna_ray_validator.py) compared Stage 8.5.1 convex extrusions (`geom-125b-82bb271dac9f`) vs Stage 8.5.2 refined pure-NumPy geometry against live Mitsuba 3D triangle ray intersection (`mi_scene.ray_intersect`), saved at [`sionna_validation_report.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_2/geometry/sionna_validation_report.json).

## 2. Documented 29-Ray Validation Matrix (10 Required Topologies)
Categories: `primary_gnb_courtyard` (3), `clear_outdoor_los` (2), `behind_building_nlos` (2), `building_edge` (2), `above_roof` (2), `inside_courtyard` (2), `courtyard_opening` (2), `grazing_ray` (2), `two_building_obstruction` (2), `complex_second_building` (`Heilig_Geist`, `Frauenkirche`: 3), plus `height_sensitivity` (4) and `position_sensitivity` (3).

| Metric | Stage 8.5.1 Convex Baseline (`munich_2d_map.json`) | Stage 8.5.2 Refined Geometry (`munich_mesh_geometry.npz`) |
|---|---:|---:|
| **Total Validation Rays** | 29 | 29 |
| **Agreement (%)** | 62.07% (18 / 29) | **100.00% (29 / 29)** |
| **True LoS / True NLoS** | 4 / 14 | **15 / 14** |
| **False-LoS Rate** | 0.0000 (0) | **0.0000 (0)** |
| **False-NLoS Rate** | 0.3793 (11) | **0.0000 (0)** |
| **`UNKNOWN` Rate** | 0.0000 | **0.0000** |
| **Primary Courtyard Rays Agree** | False (`1 / 3`) | **True (`3 / 3`)** |
| **`Neues_Rathaus` Focus (`20` rays)** | `11 / 20` | **`20 / 20`** |

- Specifically on `p8_3_1_heldout_backup_viable_blockage` Frame 1 (`gNB_primary [8.5, 21, 27] -> UAV [9.75, 73.5, 10.0]`): Stage 8.5.1 reported `NLOS` (`False-NLoS`), whereas Stage 8.5.2 refined geometry and live Mitsuba/Sionna both report **`LOS`** (`visibility_agreement = True` verified on real RTX 4050 GPU smoke test [`stage_8_5_2_performance_results.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_2/stage_8_5_2_performance_results.json)).

## 3. Additional 200-Ray Deterministic ROI Stress Cross-Check & Latency
Tested 200 seeded pseudo-random 3D rays (`seed=2026`, endpoints in `[-120..130] x [-80..130] x [6..45] m`) against live Mitsuba:
- **Stage 8.5.1 Convex Baseline:** `67.0%` agreement (`134 / 200`).
- **Stage 8.5.2 Refined Pure-NumPy Geometry:** **`100.0%` agreement (`200 / 200`)** at **`p50 = 0.4948 ms`**, `p95 = 2.7028 ms`, `p99 = 4.9965 ms`.

## 4. Physical Limitation Scope
Geometric visibility (`LOS`/`NLOS`) measures optical/geometric obstruction across 3D building triangles only. It does not guarantee RF SNR sufficiency (due to path loss, array gain, Fresnel zones) and does not rule out NLoS multipath diffraction/reflection energy.
