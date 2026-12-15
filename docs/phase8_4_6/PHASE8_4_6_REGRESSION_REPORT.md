# Phase 8.4.6 — Regression & Historical Preservation Report

**Audit Date:** 2026-12-14  

---

## 1. Automated Test Results

### Python Suite (`C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe -m pytest -q`)

- **Baseline run (before Phase 8.4.6 edits):** `56 passed in 32.72s` (50 historical Phase 2–8.3.1 tests + 6 Phase 8.4 tests).
- **Post-fix run (after all Phase 8.4.6 edits):** **`59 passed in 44.65s`** (50 historical + 6 Phase 8.4 + 3 new Phase 8.4.6 regression tests in `tests/phase8_4/test_phase8_4_6_reliability.py`).
  - `test_state_estimator_rejects_invalid_tracks_and_flags_ooo_telemetry` — **PASSED**
  - `test_orchestrator_all_modes_and_duplicate_timestamps` — **PASSED**
  - `test_backend_mode_projection_and_ws_sequence_ids` — **PASSED**

### Frontend Build & Typecheck (`dashboard/`)

- `npx tsc --noEmit` — **PASSED (exit code 0)**
- `npm run build` (`vite v6.4.6`) — **PASSED (`✓ built in 8.12s`, 2,252 modules)**

---

## 2. Isolated Code Modifications Summary

| File | Justification | Change Summary |
|---|---|---|
| `network_intelligence/phase8_4/state_estimator.py` | Invalid `NaN`/negative-uncertainty tracks and silent out-of-order clamping | Filter non-finite/negative-uncertainty tracks; preserve signed age and zero-trust `sens_age < 0`. |
| `backend/services/runtime_service.py` | Mode switch ignored in decision status; missing WS sequence ID; sensing/orch scenario desync | Added `sequence_id`, `server_timestamp_s`, `_apply_orch_mode_view`, and matching sensing demo sync on `scenario_id` switch. |
| `backend/api/routes.py` | WebSocket JSON `NaN` serialization safety | Switched `/ws/telemetry` to `json.dumps(..., allow_nan=False)` with `_sanitize_json` fallback. |
| `dashboard/src/simulation/types.ts` | Expose `executionStatus` & `stale` cleanly | Added optional `executionStatus` on `OrchestrationOverlay` and `stale` on `SimulationTelemetry`. |
| `dashboard/src/api/backendAdapter.ts` | Single-track only; `0.55` vs `0.65` ENU building height mismatch; mixed Phase 7/8.4 telemetry | Unified `0.65` building scale; mapped all active fused tracks; derived velocity/SNR/paths from `unified_state` when active; flagged `stale`. |
| `dashboard/src/simulation/particleBuilders.ts` | Uniform per-building dot count regardless of size | Weighted building dot allocation by `perimeter * height` (min 32/building) and tuned roof/facade visibility. |
| `dashboard/src/components/simulation/Simulation3DView.tsx` | Missing tracks `[1..N]`; missing `webglcontextlost` fallback; tier rebuild incomplete; stale animations; label overlap | Added `MAX_EXTRA_TRACKS = 7` pooled tracks with status styling; added `webglcontextlost` & shader runnable checks; rebuilt all particle geometries on tier switch; dimmed/froze stale animations; merged monostatic TX/RX label. |
| `dashboard/src/components/simulation/Simulation2DView.tsx` | Missing tracks `[1..N]`; overlapping TX/RX labels | Added multi-track 2D rendering and vertical offset for colocated TX/RX labels. |
| `dashboard/src/components/home/OrchestrationWorkspace.tsx` | Workspace overlapped `ExplanationLayer`; missing `executionStatus` | Docked Workspace on left (`top: 126, left: 28`) and surfaced `executionStatus` in Advisory & Decisions. |
| `dashboard/src/App.tsx` | Redundant 2.5 s `/api/map/geometry` & `/api/snapshot` polling while WS live; no sequence check | Cached map geometry once; restricted 2.5 s REST poll to `!wsConnected`; enforced monotonic `sequence_id`; flagged `stale` on WS disconnect. |

---

## 3. Historical Preservation Verification

SHA-256 checksums of **103 historical files** across `datasets/`, `models/`, `simulation/outputs/phase3_plots/`, `simulation/outputs/phase7/`, `simulation/outputs/phase8_2/`, `simulation/outputs/phase8_3/`, `simulation/outputs/phase8_3_1/`, `simulation/outputs/phase8_4/`, `simulation/outputs/munich_2d_map.json`, and `controller/evaluation/` were recorded before any edits in `simulation/outputs/phase8_4_6/historical_checksums_baseline.json` and re-verified after all edits:

- **`historical_files_checked: 103`**
- **`changed_or_missing: []`** (Zero historical files modified, overwritten, renamed, or deleted.)
