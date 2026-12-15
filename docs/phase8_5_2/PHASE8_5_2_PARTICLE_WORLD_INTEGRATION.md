# PHASE 8.5.2 — PARTICLE WORLD LIVE INTEGRATION

## 1. Preserved Visual Identity & Rendering Architecture
All Three.js Particle World rendering tiers (`full` 60k / `balanced` 20k / `reduced` 6k), moss-black palette (`#050608`), cyan/teal/green signal accents, WebGL context-loss fallback to interactive 2D Canvas (`Simulation2DView.tsx`), and WebSocket reconnect loops remain intact in [`dashboard/src/`](file:///c:/Mugi/Projects/Athersense/dashboard/src/App.tsx). Static Munich building particles are never rebuilt or resent on incremental telemetry updates.

## 2. Stage 8.5.2 Live Bindings & Label Provenance
Updated in [`types.ts`](file:///c:/Mugi/Projects/Athersense/dashboard/src/simulation/types.ts), [`backendAdapter.ts`](file:///c:/Mugi/Projects/Athersense/dashboard/src/api/backendAdapter.ts), [`OrchestrationWorkspace.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/components/home/OrchestrationWorkspace.tsx), and [`App.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/App.tsx):
- **Operational `Twin Ctrl` Tab:** Supports selecting active drone (`UAV_01`/`UAV_02`), switching session mode (`INTERACTIVE_GEOMETRIC_TWIN` vs `PAIRED_CACHE_LIVE`), manual `+0.25s` stepping, `PAUSE_ENTITY`/`RESUME_ENTITY`/`RESET_ENTITY`, live speed (`CHANGE_SPEED`), altitude (`SET_ALTITUDE`), custom XY waypoint (`SET_WAYPOINT`), toggling `Geom Vis` & `Reflections`, and triggering `ASYNC_SIONNA_VERIFY` (`POST /api/twin/verify`) — every UI button issues only documented backend endpoints (`/api/twin/command`, `/api/twin/step`, `/api/twin/reset`, `/api/twin/verify`).
- **Explicit Distinction of Estimated vs Verified Paths:** First-order geometric reflection candidates mapped by `adaptBackendSnapshot` carry `estimated: true` and `"Geometric Reflection Estimate (facade_id, unverified)"` rather than impersonating measured CIR multipath. Unmeasured RF telemetry in `INTERACTIVE_GEOMETRIC_TWIN` preserves `null` semantics (`primary_snr_db: null` verified in WS delta test).

## 3. Verification
- TypeScript strict check: `npx tsc --noEmit` exited `0`.
- Production bundle: `vite build` (`vite v6.4.6`) succeeded in **`6.07 s`**.
- API/WS contract tested end-to-end against `POST /api/twin/reset`, `POST /api/twin/command`, `POST /api/twin/step`, and `WS /ws/telemetry?mode=delta` in [`test_api_ws_and_dsp_cache.py`](file:///c:/Mugi/Projects/Athersense/tests/phase8_5_2/test_api_ws_and_dsp_cache.py).
