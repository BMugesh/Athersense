# Phase 18 — Negative & Failure-Mode Testing Report

**Date**: 2026-12-22  
**Verdict**: **PASS**

| Failure / Negative Case | Verification Layer | Observed Behavior |
|---|---|---|
| Backend unavailable / disconnected | Frontend Vitest (`NegativeCases.test.tsx`, `App.test.tsx`) | Explicit `DISCONNECTED` badge; zero fabricated live metrics. |
| WebSocket disconnect, duplicate & stale frames | Frontend Vitest (`NegativeCases.test.tsx`) | Bounded reconnect backoff, duplicate `sequence_id` suppression, `boot_epoch` reset, stale-telemetry warning badge. |
| Invalid prediction / safety rejection | Frontend Vitest (`NegativeCases.test.tsx`) | Displays invalid reason and `REJECTED` safety badge rather than faking execution. |
| Invalid Indoor lifecycle transitions | Backend Pytest (`test_phase16_backend_consolidation.py`) | `pause`/`resume` from `INITIALIZED`, `resume` from `RUNNING`, `stop` from `STOPPED` cleanly return HTTP `409`. |
| Invalid layout / scenario / horizon / step | Backend Pytest (`test_indoor_api_integration.py`, `test_phase18_e2e_and_negative.py`) | Returns HTTP `400` without mutating active session state. |
| Path-traversal & invalid Experiment Store ID | Backend Pytest (`test_phase16_backend_consolidation.py`) | Rejected with HTTP `400`/`404`. |
| Invalid UAV obstacle / delete / sim mode | Backend Pytest (`test_phase18_e2e_and_negative.py`, `test_frontend_integration_endpoints.py`) | Returns HTTP `400`/`404` cleanly. |
| Concurrent read/step access (`6` threads) | Backend Pytest (`test_phase18_e2e_and_negative.py`) | `12/12` returned HTTP `200` with thread-safe `threading.Lock`. |
| Reset during `RUNNING` Indoor session | Backend Pytest (`test_phase18_e2e_and_negative.py`) | Cleanly resets to `INITIALIZED`, tick `0`. |
| Forced switch execution failure | Unit test (`test_indoor_wifi.py`) + toggle in UI | Rolls back atomically (`rolled_back=True`, `EXEC_FAILURE_RECOVERED`). |

**Verdict**: **PASS**
