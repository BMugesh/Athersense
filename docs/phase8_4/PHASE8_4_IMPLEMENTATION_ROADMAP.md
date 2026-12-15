# Phase 8.4 — Incremental Implementation Roadmap

All implementation happens only **after explicit user approval** following this feasibility blueprint. Each milestone ends with deterministic unit/integration tests and non-destructive regression checks against the **50 existing Phase 2–8.3.1 tests**.

```mermaid
flowchart LR
    M1["8.4.1 Core Orchestrator & Unified State"] --> M2["8.4.2 4-Policy Closed-Loop Benchmark"]
    M2 --> M3["8.4.3 Backend + LangGraph Audit APIs"]
    M3 --> M4["8.4.4 Live WebSocket & Adapter Fix"]
    M4 --> M5["8.4.5 Particle World + Layer-2 Workspace"]
```

---

### Stage 8.4.1 — Unified State & Adaptive Decision Engine (`network_intelligence/phase8_4/`)
- **Files:** `unified_state.py`, `state_estimator.py`, `decision_engine.py`, `orchestrator.py` (with `dry_run`, `advisory_only`, `controlled_auto`), `decision_log.py`.
- **Gate Check:** Unit tests (`tests/phase8_4/test_unified_state_and_decision.py`) verifying explicit `None` handling, stale sensor decay, `CAUTION` handover lock, cooldown enforcement, atomic rollback on failure, and `VERIFY`/`ADAPT` feedback bounds.

### Stage 8.4.2 — Synchronized Closed-Loop Validation & Benchmarking
- **Files:** `network_intelligence/phase8_4/benchmark_runner.py`, `simulation/outputs/phase8_4/`.
- **Action:** Run synchronized comm (`beam_snrs`) + dual-node sensing (`cached_sionna_obs.pkl` + detection caching) across all 4 paired policies (`comm_only_predictive`, `comm_plus_sensing_advisory`, `comm_plus_sensing_assisted`, `closed_loop_orchestration`), measuring comm, sensing, prediction, orchestration recovery, and resource metrics honestly.
- **Gate Check:** Statistical report + comparative plots verifying latency `< 15 ms/step`, zero unsafe handovers, and honest evaluation of whether closed-loop adaptation improves recovery/outage without increasing false switching.

### Stage 8.4.3 — Additive Backend & LangGraph Integration (`backend/`, `agents/`)
- **Files:** Extend `AetherSenseRuntimeService` cleanly with synchronized orchestration trace support and ring-buffered `DecisionAuditLog`; add `/api/orchestration/{state,decisions,mode,benchmark}` and `"orchestration"` snapshot key; extend `SupervisoryState` (`total=False`) for decision explanation.
- **Gate Check:** FastAPI `TestClient` + WebSocket tests confirming 100% backward compatibility on all Phase 6–8.3.1 endpoints plus new orchestration endpoints.

### Stage 8.4.4 — Frontend Telemetry Alignment (`dashboard/src/api/`)
- **Action:** Replace polling-only `backendAdapter.ts` with real `/ws/telemetry` WebSocket subscriber + fallback; fix hardcoded `rx1Pos`, hardcoded `positionErrorM = 0.7`, and `28`-building slice truncation; bind real `serving_beam_idx`, `serving_gnb`, `tracks[]`, `advisory_state`, and `DecisionRecord` feed.
- **Gate Check:** Verified live synchronization against running FastAPI backend (`uvicorn backend.main:app`) with explicit source labels (`DEMO SYNTHETIC` vs. `BACKEND REPLAY` vs. `LIVE SIONNA`).

### Stage 8.4.5 — Particle World Elevation & Layer-2 Intelligence Workspace (`dashboard/src/`)
- **Files:** `simulation/particleBuilders.ts`, updated `Simulation3DView.tsx` (50k–66k point-cloud Munich urban skyline, particle quadrotor, uncertainty shells, tiered budgets), `components/workspace/` drawers (`DecisionTimelineDrawer.tsx`, `TrackListDrawer.tsx`, `ChannelBeamDrawer.tsx`, `OrchestrationControls.tsx`).
- **Gate Check:** Production `vite build` passes cleanly, `Simulation2DView` fallback verified, 60 FPS target measured at Tier 3 and graceful auto-step-down to Tier 1 on throttled WebGL.
