# Phase 8.5.1 — Initial Inspection Note & Implementation Plan

**Date:** 2026-12-14  
**Stage:** 8.5.1 (Parent: Phase 8.5 — Continuous Predictive Network Digital Twin)  
**Baseline Verified Before Code Edits:**
- `pytest -q`: **64 passed in 43.98 s**
- `dashboard` (`npx tsc --noEmit` + `vite build`): **Passed in 6.94 s**
- Historical SHA-256 baseline (`103` files): `simulation/outputs/phase8_5_1/historical_checksums_baseline.json`

---

## 1. Repository Inspection Findings & Architecture Conflict Resolution

1. **Authoritative Runtime & Replay Fragmentation (`backend/services/runtime_service.py`):**
   - `AetherSenseRuntimeService` currently maintains `self.current_step` over `self._traj_rows` (`dynamic_drone_channel_dataset.csv`), while `get_sensing_status()` reads `phase8_3_demo_traces.json` and `get_orchestration_state()` reads `phase8_4_orchestration_traces.json` modulo `len(frames)`.
   - **Plan:** Keep `AetherSenseRuntimeService`'s existing endpoints 100% backward-compatible, and add a minimal, non-destructive `TwinSessionAdapter` + additive `/api/twin/*` endpoints and optional `"twin"` delta block in `/api/snapshot` / `/ws/telemetry`. Do NOT break or delete existing replay routes.
2. **Sionna Independence of Geometric Kernel (`sensing/ground_truth/visibility_checker.py` vs. `munich_2d_map.json`):**
   - `VisibilityChecker` imports `mitsuba` and `sionna.rt` (`load_munich_scene`), violating Stage 8.5.1's requirement that the geometric kernel be **independent of Sionna execution** and **< 5 ms/tick**.
   - Meanwhile, `simulation/outputs/munich_2d_map.json` contains **all 125 Munich building convex polygon footprints**, exact `min_x/max_x/min_y/max_y`, and exact **`min_z` (`0.0–30.0 m`) / `max_z` (`4.10–90.57 m`) / `height_m`**, plus `gNB_primary` and `gNB_backup` coordinates.
   - **Plan:** Build `network_intelligence/phase8_5/geometry/` purely in NumPy over `munich_2d_map.json` (zero Mitsuba/Sionna imports!), using vectorized 3D ray-vs-convex-prism (`min_z..max_z` + 2D polygon slab) and 1st-order facade image-source reflection geometry. Cross-validate against Sionna's `VisibilityChecker` in verification tests.
3. **Sionna Scene Reuse & Single-Job Concurrency (`simulation/dynamic_channel_simulator.py`):**
   - `DynamicChannelSimulator._configure_base_scene()` creates a fresh `rt.Scene` per call (`load_munich_scene`).
   - **Plan:** `SionnaVerificationService` enforces a strict single-worker executor (`max_workers=1`, explicit `QUEUED`/`RUNNING`/`COMPLETED`/`FAILED`/`CANCELLED` states), reuses a cached base Sionna scene when running GPU verification, isolates failures/timeouts, and guards against stale results via `(session_id, source_sequence_id)`.

---

## 2. Files to Create (`network_intelligence/phase8_5/`)

1. **`network_intelligence/phase8_5/__init__.py`**
2. **`network_intelligence/phase8_5/session/`**
   - `session_config.py`, `session_state.py`, `session_events.py`, `session_snapshot.py`, `session_clock.py`, `session_validation.py`, `digital_twin_session.py`, `__init__.py`
3. **`network_intelligence/phase8_5/geometry/`**
   - `geometry_types.py`, `geometry_validation.py`, `facade_model.py`, `ray_geometry.py`, `visibility_kernel.py`, `reflection_kernel.py`, `__init__.py`
4. **`network_intelligence/phase8_5/faults/`**
   - `fault_models.py`, `fault_scenarios.py`, `fault_injector.py`, `fault_replay.py`, `__init__.py`
5. **`network_intelligence/phase8_5/verification/`**
   - `verification_config.py`, `verification_job.py`, `verification_queue.py`, `verification_result.py`, `sionna_verification_service.py`, `__init__.py`
6. **`network_intelligence/phase8_5/adapters/`**
   - `runtime_adapter.py`, `delta_serializer.py`, `__init__.py`

---

## 3. Minimal Integration Changes (Existing Files)

| File | Minimal Additive Integration |
|---|---|
| `backend/services/runtime_service.py` | Attach optional `TwinRuntimeAdapter` (lazy/additive; exposes `get_twin_state()`, `get_twin_delta()`, `step_twin()`, `inject_twin_fault()`, `request_sionna_verify()`), additive `"twin_meta"` / `"twin_delta"` without altering any existing `/api/*` contract. |
| `backend/api/routes.py` | Additive `/api/twin/session`, `/api/twin/step`, `/api/twin/reset`, `/api/twin/fault`, `/api/twin/verify`, `/api/twin/delta`, plus optional delta mode on `/ws/telemetry?mode=delta` (default `/ws/telemetry` remains backward-compatible with monotonic `sequence_id`). |
| `dashboard/src/simulation/types.ts`, `dashboard/src/api/backendAdapter.ts`, `dashboard/src/components/simulation/Simulation3DView.tsx`, `dashboard/src/components/home/OrchestrationWorkspace.tsx` | Minimal additive Twin overlay support: render geometric reflection candidate paths, Twin verification job status indicator, and active fault badge when present in `snapshot.orchestration` / `snapshot.twin`, preserving 60k/20k/6k/2D tiers and fallback. |

---

## 4. Existing Components Reused

- `simulation/outputs/munich_2d_map.json` (125 Munich buildings & gNBs)
- `simulation/simulation_config.py` (`load_config`, `ControllerConfig`, `LinkBudgetConfig`)
- `simulation/trajectory_generator.py` (`TrajectorySpec`, `WaypointSegment`, `sample_trajectory`)
- `controller/beam_manager.py` (`BeamCodebook`) & `controller/link_manager.py` (`LinkManager`, `LinkState`)
- `sensing/phase8_3_1/hardened_tracker.py` & `hardened_advisory.py`
- `network_intelligence/phase8_4/` (`StateEstimator`, `AdaptiveDecisionEngine`, `ClosedLoopOrchestrator`, `safety_and_verification.py`)
- `simulation/dynamic_channel_simulator.py` (wrapped asynchronously inside `SionnaVerificationService`)

---

## 5. Risks & Assumptions

- **Performance Risk:** Pure-Python per-edge loops over 125 buildings × 30–100 facade segments per reflection query could exceed `5 ms`. **Mitigation:** Pre-compute vectorized NumPy facade arrays (`(F, 2)` endpoints, normals, `min_z`, `max_z`, bounding boxes) once at `VisibilityKernel` / `ReflectionKernel` init so both visibility and reflection queries execute as vectorized NumPy operations.
- **Sionna Windows Memory/GPU Risk:** Creating repeated `rt.Scene` instances leaks Mitsuba/LLVM memory. **Mitigation:** Reuse a cached base `rt.Scene` and strictly enforce `max_concurrent_jobs = 1` + explicit cleanup.
- **Ghost Ambiguity Risk:** Specular mirror-locus matching can only flag reflection-consistent ghosts when a plausible source target & facade exist; ambiguous detections must be retained/flagged, never blindly deleted.

---

## 6. Planned Test Coverage (`tests/phase8_5_1/`)

- `test_session_lifecycle_and_stepping.py` (lifecycle transitions, invalid transitions, deterministic `step(dt_s)`, transactional rollback on tick error, immutability, `None` preservation, `PAIRED_CACHE_LIVE` & `INTERACTIVE_GEOMETRIC_TWIN`).
- `test_geometry_and_reflection.py` (LoS, NLoS, height obstruction, `min_z > 0`, grazing rays, `INVALID_GEOMETRY`, image-source reflection correctness, finite facade clipping, secondary obstruction, stable candidate IDs, `< 5 ms/tick` benchmark).
- `test_ghost_discrimination.py` (controlled fixtures: open-plaza reflection, building-edge reflection, genuine LoS, genuine NLoS, two-target crossing, grazing boundary ray; precision, recall, FAR, FRR).
- `test_fault_injection.py` (seed determinism, start/duration/end events, multiple simultaneous faults, dropout/delayed/OOO telemetry, reset reproducibility, source immutability).
- `test_async_sionna_verification.py` (single concurrent job, queuing, non-blocking ticks, failure isolation, stale result rejection, duplicate requests, timeout/cancellation + separate real GPU smoke test).
- `test_api_ws_delta_budget.py` (backward compatibility of `/api/snapshot` & `/ws/telemetry`, new `/api/twin/*` endpoints, delta payload `< 10 KB` measured in bytes).
