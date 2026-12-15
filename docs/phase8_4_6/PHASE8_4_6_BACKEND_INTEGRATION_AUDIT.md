# Phase 8.4.6 — Backend Integration Audit

**Audit Date:** 2026-12-14  
**Scope:** `network_intelligence/phase8_4/` (`unified_state.py`, `state_estimator.py`, `decision_engine.py`, `orchestrator.py`, `decision_log.py`), `backend/services/runtime_service.py`, `backend/api/routes.py`.

---

## 1. Unified State & Telemetry Synchronization

| Check | Status | Evidence & Observation |
|---|---|---|
| Consistent time basis (`timestamp_s`) | **PASS** | `UnifiedNetworkState.timestamp_s`, `comm_timestamp_s`, `sensing_timestamp_s` share scalar seconds (`float`). |
| Explicit `None` missingness (no implicit zero coercion) | **PASS** | Verified in `test_unified_state_explicit_missingness_and_staleness_decay` and `audit_backend_ws.py`: absent `comm_obs`, `ml_forecast`, `backup_snr_db`, and `NaN`/`Inf` inputs stay explicit `None` via `_finite_or_none`. |
| Stale sensing safety gating | **PASS** | When `sens_age > max_staleness_s` (0.50 s), `staleness_factor = exp(-(sens_age - 0.50))` attenuates `track_confidence` and `decision_confidence`; when `staleness_factor <= 0.7`, `handover_recommended` is forced `False`. |
| Out-of-order telemetry handling | **FIXED -> PASS** | **Pre-fix defect:** `state_estimator.py` used `max(0.0, timestamp_s - comm_timestamp_s)`, masking future/out-of-order timestamps as `0.0 s` age. **Fix:** Signed `comm_age_s`/`sensing_age_s` preserved; `sens_age < 0` sets `staleness_factor = 0.0` so out-of-order sensing cannot trigger handovers. Verified by `test_state_estimator_rejects_invalid_tracks_and_flags_ooo_telemetry`. |
| Invalid target state handling (`NaN`/`Inf`/negative uncertainty) | **FIXED -> PASS** | **Pre-fix defect:** `NaN` track coordinates and negative `pos_std_m` passed into `KalmanRolloutPredictor` and produced non-RFC-8259 `NaN` JSON. **Fix:** `StateEstimator.estimate` filters out tracks with non-finite coordinates/velocities/confidence/uncertainty or `pos_std_m < 0`. Verified by regression test. |
| Duplicate timestamp handling | **PASS** | `trk.timestamp_s > prev[0]` guard skips finite-difference acceleration update on duplicate timestamps (`accel_est_mps2=None`, `motion_model="CV"`), preventing `ZeroDivisionError`. |
| ENU coordinate consistency | **PASS** | Munich ENU `(x, y, z)` maps cleanly through `munichToScene([x, y, z]) -> [(x-12)*0.65, z*0.65, (y-65)*0.65]`. (Building height scaling mismatch `0.55` vs `0.65` in `backendAdapter.ts` was corrected to `0.65`.) |

---

## 2. Closed-Loop Orchestration Audit (`ClosedLoopOrchestrator`)

All three operating modes were exercised across normal, missing-sensing, missing-backup, stale-sensing, duplicate-timestamp, cooldown, execution-exception, and 600-step bounded-log stress runs:

| Check | `dry_run` | `advisory_only` | `controlled_auto` | Notes |
|---|---|---|---|---|
| State updates (`OBSERVE`–`ESTIMATE`) | PASS | PASS | PASS | Produces `UnifiedNetworkState` without mutating `LinkState` in `dry_run` / `advisory_only`. |
| Action generation (`DECIDE`) | PASS | PASS | PASS | `execution_status` = `SKIPPED_DRY_RUN` / `ADVISORY_ONLY` / `EXECUTED`. |
| Execution & atomic rollback (`EXECUTE`) | N/A | N/A | PASS | `test_atomic_rollback_and_verify_adapt_loop` confirmed `LinkState` restores atomically on `execute_hook` exception (`ROLLED_BACK`). |
| Outcome verification & adaptation (`VERIFY`–`ADAPT`) | N/A | N/A | PASS |Verified `REGRESSED` outcome tightens `adaptive_margin_offset_db` by `+0.75 dB`; `recent_outcomes` bounded to last 20. (Deep semantic investigation deferred to Phase 8.4.7.) |
| Audit logging (`DecisionAuditLog`) | PASS | PASS | PASS | `deque(maxlen=500)` remained bounded at `500` after 600 ticks. |
| Missing sensing / missing backup | PASS | PASS | PASS | Missing sensing elevates cadence to `PRIORITY_HIGH_CONF`; missing backup blocks speculative `SWITCH_LINK`. |
| Cooldown & min-dwell enforcement | PASS | PASS | PASS | Non-emergency `SWITCH_LINK` blocked during cooldown and counted in `rejected_unsafe_count`. |

---

## 3. Known Remaining Backend Observations (Non-Blocking for 8.4.6, Logged for 8.4.7)

1. **Trajectory-aware beam azimuth tie-breaker (`decision_engine.py:160`)**: Computes `az_world_deg` toward predicted target position `p_fut`, then calls `self._az_diff_deg(b.azimuth_deg, 0.0)` instead of comparing against the gNB-relative target azimuth. Impact is bounded (`<= 0.2 dB` tie-breaker); left untouched in 8.4.6 to preserve Phase 8.4 benchmark baseline parity prior to Phase 8.4.7.
2. **Primary-track bias in `orchestrator.py:137` & `decision_engine.py:67,145`**: Advisory evaluation and beam/cadence heuristics inspect `fused_tracks[0]` (`tracks[0]`) only. Multi-track safety/ghost handling is scheduled for Phase 8.4.7.
3. **Comm telemetry staleness**: `comm_age_s` is computed and exposed in `UnifiedNetworkState`, while `DecisionEngine` currently gates only on `sensing_age_s`-attenuated advisory confidence.
4. **Static replay mode vs live re-simulation in `runtime_service.py`**: `get_orchestration_state()` serves pre-recorded `phase8_4_orchestration_traces.json` frames; **fixed in 8.4.6** so `execution_mode` (`dry_run`, `advisory_only`, `controlled_auto`) projects faithfully onto `execution_status` and `controller_state.policy_mode`, and switching `scenario_id` synchronizes matching `sensing` demos. Note that `self._traj_rows` (Phase 7 replay) still drives `current_step` modulo orchestration frame count.
