# Phase 8.4 — Backend & LangGraph Integration Design

## 1. Preservation & Backward Compatibility Guarantee
All existing FastAPI endpoints in `backend/api/routes.py` (`/api/health`, `/api/simulation/*`, `/api/drone/*`, `/api/channel/*`, `/api/predictions/latest`, `/api/controller/*`, `/api/network/events`, `/api/agents/report`, `/api/experiments/summary`, `/api/map/geometry`, `/api/trajectories`, `/api/snapshot`, `/api/sensing/status`, `/api/sensing/demo`, `/ws/telemetry`) remain 100% preserved without breaking schemas.

---

## 2. Unified State & Orchestration Services (Additive Only)

```mermaid
flowchart TB
    RS["AetherSenseRuntimeService (Single State Lock)"] --> US["UnifiedStateBuilder (Phase 8.4)"]
    US --> ORC["ClosedLoopOrchestrator (dry_run | advisory_only | controlled_auto)"]
    ORC --> DL["DecisionAuditLog (Ring Buffer <= 500 DecisionRecords)"]
    ORC --> LG["LangGraph SupervisoryAgentWorkflow (+ Sensing/Decision Context)"]
    US & ORC & DL & LG --> API["FastAPI Additive Routes + /ws/telemetry"]
```

### Key Architectural Fixes Identified in Baseline Audit
1. **Single Synchronized Replay/Simulation Source:** Currently `_traj_rows` (Phase 3 CSV) and `_sensing_demos` (`phase8_3_demo_traces.json`) step independently. Phase 8.4 adds a unified scenario runner/replayer (`orchestrated_scenario_id`) where communication `beam_snrs` and dual-node radar observations share identical trajectory coordinates and `timestamp_s`!
2. **Thread Safety & Zero GPU Blocking:** Long-running Sionna comm/ISAC simulations continue running in background worker threads (`_sim_job_thread`), publishing immutable `UnifiedNetworkState` snapshots read cleanly by `/api/snapshot` and `/ws/telemetry` under `self._lock`.
3. **Fix `backendAdapter.ts` Alignment:** Expose exact `primary_gnb` and `backup_gnb` positions from `/api/map/geometry` (`gnbs`), populate real measured residual errors (not hardcoded constants), and expose `beam_snrs`, `serving_beam_idx`, `controller` actions, and `advisory_state`.

---

## 3. Proposed Additive FastAPI Contracts (`backend/api/routes_phase8_4.py` or additive routes)

| Endpoint | Method | Purpose & Payload Contract |
|---|---|---|
| `/api/orchestration/state` | `GET` | Returns serialized `UnifiedNetworkState` (tracks, comm link, forecast, controller, 3-state advisory, explicit `null` when unavailable). |
| `/api/orchestration/decisions` | `GET` | Query `?limit=50`: returns chronological `DecisionRecord` audit log (`decision_id`, `selected_action`, `rejected_alternatives`, `rationale_bullets`, `post_action_verification`). |
| `/api/orchestration/mode` | `POST` | Request `{ "execution_mode": "dry_run" | "advisory_only" | "controlled_auto" }`: safely switches orchestration execution authority without restarting backend. |
| `/api/orchestration/benchmark` | `GET` | Returns Phase 8.4 paired 4-configuration summary JSON from `simulation/outputs/phase8_4/` (if generated). |
| `/api/snapshot` & `/ws/telemetry` | `GET`/`WS` | Additively embeds optional `"orchestration": { "state", "latest_decision", "execution_mode" }` field alongside existing keys. |

---

## 4. Additive LangGraph Supervisory Extension (`agents/state.py`)
- Extend `SupervisoryState` (`total=False` ensures zero breaking change to existing Phase 6/7 agent tests!) with optional keys: `sensing_tracks`, `three_state_advisory`, `latest_decision_record`, `outcome_verification`.
- **Agents remain asynchronous explainers & diagnostics ONLY:** Never called inside `ClosedLoopOrchestrator.step()`. `NetworkStrategyAgent` and `SupervisoryCoordinator` synthesize `DecisionRecord` chains into human-readable narrative explanations referencing verified telemetry only.
