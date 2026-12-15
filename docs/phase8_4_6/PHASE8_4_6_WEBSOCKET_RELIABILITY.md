# Phase 8.4.6 — API & WebSocket Reliability Report

**Audit Date:** 2026-12-14  
**Endpoints Inspected:** `/api/orchestration/state`, `/api/orchestration/decisions`, `/api/orchestration/mode`, `/api/orchestration/benchmark`, `/api/snapshot`, `/ws/telemetry`.

---

## 1. Endpoint Contract & Consistency Verification

| Endpoint | Status | Findings |
|---|---|---|
| `GET /api/orchestration/state` | **PASS (after fix)** | Matches `snapshot["orchestration"]` identically (`rest_vs_snap_orch_equal: true`). Now reflects active `execution_mode` in `latest_decision.execution_status` and `unified_state.controller_state.policy_mode`. |
| `GET /api/orchestration/decisions?limit=N` | **PASS (after fix)** | Bounded slice `[-max(1, limit):]` with mode projection applied consistently. |
| `POST /api/orchestration/mode` | **PASS (after fix)** | Validates `execution_mode` (`422` on invalid) and `scenario_id` (`404` on unknown). Syncs matching `_active_sensing_demo_id` when available. |
| `GET /api/orchestration/benchmark` | **PASS** | Returns Phase 8.4 benchmark report JSON without mutating historical files. |
| `GET /api/snapshot` | **PASS (after fix)** | Preserves all historical keys plus additive `sequence_id` and `server_timestamp_s`. |
| `WS /ws/telemetry` | **PASS (after fix)** | Streams valid RFC 8259 JSON (`allow_nan=False` with sanitization fallback) at 0.35 s cadence with strictly monotonic `sequence_id`. |

---

## 2. Pre-Fix Defects Found & Fixed

1. **Unconditional 2.5 s REST polling alongside active WebSocket (`App.tsx`)**:
   - *Root cause:* `setInterval(pull, 2500)` ran unconditionally even while `wsConnected === true`, and re-fetched `/api/map/geometry` (all 125 Munich buildings) every 2.5 s, creating redundant network traffic and out-of-order state overwrite risk.
   - *Fix:* Cached `/api/map/geometry` once per backend session; gated 2.5 s REST fallback polling strictly on `!wsConnectedRef.current`; enforced monotonic `sequence_id` check on incoming snapshots.
2. **Missing sequence ID / server timestamp & NaN serialization hazard (`runtime_service.py`, `routes.py`)**:
   - *Root cause:* Snapshots lacked `sequence_id` and `server_timestamp_s`, and `websocket.send_json` allowed Python `NaN` serialization.
   - *Fix:* Added monotonic `_snapshot_seq` (`sequence_id`) and `server_timestamp_s` in `get_full_snapshot()`, and switched `/ws/telemetry` to `json.dumps(..., allow_nan=False)` with `_sanitize_json` fallback.
3. **Mode switching did not update decision `execution_status` (`runtime_service.py`)**:
   - *Root cause:* `_orch_execution_mode` was returned at top level only, leaving `latest_decision.execution_status = "EXECUTED"` even in `dry_run`.
   - *Fix:* Added `_apply_orch_mode_view` projecting `SKIPPED_DRY_RUN` / `ADVISORY_ONLY` onto non-mutating copies.

---

## 3. Reconnect, Disconnect & Memory Growth Measurements

Measured via `audit_backend_ws.py` (`simulation/outputs/phase8_4_6/backend_ws_audit_postfix.json`) and live FastAPI/Chrome DevTools verification:

- **Monotonic sequence IDs**: Verified `f2["sequence_id"] > f1["sequence_id"]` across WebSocket frames (`test_backend_mode_projection_and_ws_sequence_ids`).
- **10 sequential WebSocket connect/disconnect cycles** (`tracemalloc`): `90.06 KB` transient Python allocation delta (no unbounded queue or connection list retained on server; each handler exits cleanly on `WebSocketDisconnect`).
- **Frontend reconnect behavior (`backendAdapter.ts`)**: Exponential backoff starting at `800 ms` up to `8,000 ms` (`retryMs * 1.6`), cleared cleanly on React unmount.
- **No fabricated defaults**: Missing fields remain explicit `None`/`null`; when WebSocket disconnects in `backend` mode, `App.tsx` sets `telemetry.stale = true` rather than continuing simulated live animations.
