# Phase 8.4.6 — Particle World Visual Acceptance Audit

**Audit Date:** 2026-12-14  
**Visual Evidence:**
- `simulation/outputs/phase8_4_6/hero_particle_world.png`
- `simulation/outputs/phase8_4_6/munich_backend_60k_multitrack.png`
- `simulation/outputs/phase8_4_6/munich_2d_fallback.png`

---

## 1. Visual Identity & Atmospheric Presentation

| Criterion | Status | Observation |
|---|---|---|
| Moss-black background (`#050608`) | **PASS** | `renderer.setClearColor(0x050608, 1)` and `THREE.FogExp2(0x050608, 0.0046)` match target palette. |
| Restrained cyan/teal/green luminous palette | **PASS** | Uses `#55D9E8` (cyan), `#71E6AE` (mint-emerald), `#568DFF` (reflected), `#E8BB70` (caution), `#E57D78` (critical/obstructed). |
| Minimal clutter & cinematic depth | **PASS** | Soft circular GLSL particle falloff (`smoothstep(0.5, 0.05, d)`), additive blending, subtle coordinate grid. |

---

## 2. Particle City (Munich 3D Geometry)

Verified against `simulation/outputs/munich_2d_map.json` and `dashboard/src/simulation/particleBuilders.ts`:

| Criterion | Status | Evidence |
|---|---|---|
| All 125 Munich building footprints considered | **PASS** | Inspected `munich_2d_map.json`: `125` buildings, all `125` have `polygon` (`>= 3` vertices), `height_m` in `[4.10 m, 90.57 m]`. `backendAdapter.ts` maps all 125 without slicing. |
| Particle positions sampled from actual geometry | **PASS** | `buildUrbanParticleCloud` samples roof ridges (42%), polygon corners (28%), and facade edges (30%) using deterministic `seeded01` hash (zero frame-to-frame flicker). |
| Proportional geometric density | **FIXED -> PASS** | **Pre-fix defect:** `floor(budget / buildings.length)` assigned identical `416` dots to every building regardless of size. **Fix:** Weighted per-building allocation by `perimeter * height` (with minimum 32 dots/building so all 125 footprints remain visible). |
| ENU coordinate & height consistency | **FIXED -> PASS** | **Pre-fix defect:** Building `height_m` used `0.55` scale while drone/gNB Z used `0.65`. **Fix:** Unified building height scale to `0.65` in `backendAdapter.ts`. |
| Skyline readability | **IMPROVED -> PASS** | Slightly raised roof/corner dot scale (`2.25` / `1.55`) and facade luminance so Munich skyline reads cleanly at orbit distance (~110 m). |

---

## 3. Drone & Multi-Track Particle Representation

| Criterion | Status | Evidence |
|---|---|---|
| Every active fused track represented | **FIXED -> PASS** | **Pre-fix defect:** Both `Simulation3DView.tsx` and `Simulation2DView.tsx` only rendered `tracks[0]` (`fused_tracks[0]`), hiding tracks 2 & 3 in `p8_3_demo3_blockage_advisory` (`HFUS_004`, `HFUS_005`) and track 2 in `p8_3_demo1_obstructed_drone` / `p8_3_1`. **Fix:** Added `MAX_EXTRA_TRACKS = 7` pooled particle clouds + uncertainty shells + rings + predicted trajectories + projected labels in 3D, and multi-track rendering in 2D. Verified live: `HFUS_001`, `HFUS_004`, `HFUS_005` all render simultaneously. |
| Velocity affects orientation | **PASS** | Lead and secondary drone clouds rotate via `rotation.y = -atan2(vz, vx)` derived from track velocity. |
| Uncertainty shells from actual covariance | **PASS** | Fibonacci unit-sphere point cloud scaled by `position_uncertainty_m * 0.65` (matching ENU scene scale). |
| `TENTATIVE` / `CONFIRMED` / `LOST` visual distinction | **FIXED -> PASS** | `CONFIRMED` = emerald/cyan (`0x71e6ae` / `0x55d9e8`, alpha `0.88–0.94`); `TENTATIVE` = amber (`0xe8bb70`, alpha `0.68`); `LOST` = coral-amber (`0xe57d78`, alpha `0.44–0.52`). |
| Deleted tracks disappear | **PASS** | Unused pool slots set `group.visible = false` and `predLine.visible = false` immediately when absent from `tracks`. |

---

## 4. Communication & Sensing Visualization

| Criterion | Status | Evidence |
|---|---|---|
| gNB coordinates match configured Munich positions | **PASS** | `gNB_primary` `[8.5, 21.0, 27.0]` and `gNB_backup` `[-45.0, 105.0, 28.0]` loaded from `/api/map/geometry`. Overlapping monostatic `TRANSMITTER` / `RECEIVER` labels merged into `PRIMARY gNB (TX / MONO RX)` in 3D and vertically offset in 2D. |
| Signal paths & blockage state | **PASS** | Direct (`#55D9E8`), reflected (`#568DFF`), and obstructed (`#E57D78` dashed past `uObstructionT`) driven by real `los_available`, `snrDb`, and `backup_los_prob`. |
| Predicted trajectories from Kalman rollout | **PASS** | Uses `predicted_trajectory_m` (`250`, `500`, `1000` ms horizons) from `StateEstimator` when available. |
| Stale telemetry does not fake live animations | **FIXED -> PASS** | **Pre-fix defect:** Signal pulses & wavefronts kept animating normally on stale/disconnected telemetry. **Fix:** `stale` (`comm_age_s > 1.0`, `sensing_age_s > 1.0`, `< 0`, or WS disconnected) freezes animations (`uReducedMotion = 1.0`), dims pulse opacity (`0.16`), and labels `TELEMETRY STALE`. |
