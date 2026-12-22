# AetherSense — Phase 9.3.3 Stage A: Architecture, Lifecycle & Resource Audit

**Date:** 2026-12-15  
**Scope:** Runtime ownership, session lifecycle, cache/queue/thread bounds, memory retention risks, failure propagation, recovery pathways, and observability gaps prior to Phase 9.3.3 hardening.

---

## 1. Authoritative Baseline & Historical Preservation Check
- Repository clean on `main` (`75d6d80 first commit`, working tree clean prior to Phase 9.3.3).
- Full test suite verified at baseline: `178 passed, 0 failed, 0 errors, 0 skipped` (`phase9_3_2_pytest_results.xml`).
- Historical SHA-256 verified intact (`phase9_3_2_regression_and_hashes.json`):
  - `phase8_6_predictors.joblib`: `b545babd3c1ff41772fdb666f8762ad38da6f0446011966189092f46499a325f`
  - `phase9_2_benchmark_results.json`: `a8661a8506e863a2a99fb82ff8bacbeea3d85c5ab39bb8ba344ab41c181ee697`
  - `phase9_3_benchmark_results.json`: `59c32a4b066e70b1f0c3579e5a45963b5f448358cf37edfaf4d5f2f7417c05b0`

---

## 2. Resource & Lifecycle Ownership Map

| Subsystem | Owner Class | Resources Owned | Shutdown / Reset Support Today |
|---|---|---|---|
| Single-UAV Twin Session | `DigitalTwinSession` (`phase8_5/session/digital_twin_session.py`) | `SessionClock`, `SessionEventLog`, `FaultInjector`, `InteractiveEntityController`, `GeometricVisibilityKernel`, `ReflectionKernel`, `CausalPropagationPredictor`, `AutonomousRecoveryController`, `ClosedLoopOrchestrator` (paired mode), `HardenedDualNodeDsp` / `_dsp_cache`, `HardenedMultiSensorTracker`, optional `SionnaVerificationService` | Has `initialize()`, `start()`, `pause()`, `stop()`, `reset()`; **lacks** `close()`, `__enter__`/`__exit__`, `resume()` alias, and cleanup of `_dsp_cache`/`_tracker`/`_recovery_ctrl` on stop |
| Simulation Clock | `SessionClock` (`phase8_5/session/session_clock.py`) | `sequence_id`, `simulation_time_s`, transactional `preview_advance()` / `commit()` | Clean transactional semantics; `reset()` restores `(0, 0.0)` |
| Multi-UAV Fleet Session | `MultiDroneNetworkSession` (`phase8_8/multi_drone_network.py`) | `InteractiveEntityController`, `Phase932RealTimePipeline`, `AcceleratedPhase93Orchestrator` / `Phase93NetworkOrchestrator`, `CooperativeNetworkCoordinator`, `CoordinatedResourceAllocator`, `RLock` | Has `close()` delegating to `phase9_3_2_pipeline.close()` and `phase9_3_orchestrator.reset()`, **lacks** `__enter__`/`__exit__` and `FAILED` terminal state tracking on unrecoverable failure |
| Upstream Acceleration | `Phase932RealTimePipeline` (`phase9_3_2/phase9_3_2_pipeline.py`) | `AcceleratedGeometryEngine` (`_vis_cache` max 1024, `_refl_cache` max 256), `AcceleratedGnssImuPipeline` (`_seen_ids`/`_seen_deque` max 1024), `AcceleratedCooperativeFusionEngine` (`_expired_history` `deque(maxlen=64)`), `BoundedSessionResourceManager` (`telemetry_history` `deque(maxlen=256)`) | Has `reset()` and `close()`; bounded LRU/deque policies verified over 30-40 ticks |
| Orchestrator | `AcceleratedPhase93Orchestrator` (`phase9_3_1/accelerated_orchestrator.py`) | `TickGeometryFeatureCache` / `AcceleratedTickGeometryCache`, `ControlledPredictionCache` (`max_entries=512`, `max_source_age_s=0.50 s`), `BoundedPredictionScheduler`, `_uav_states`, `_decision_history` (`[-64:]`) | Has `reset()`, `bump_state_version()`; base `Phase93NetworkOrchestrator` trims `_decision_history` to `[-64:]` and `AcceleratedPhase93Orchestrator` trims `past_vis`/`past_snr` to `[-12:]` |
| Async Verification Worker | `SionnaVerificationService` (`phase8_5/verification/sionna_verification_service.py`) | `ThreadPoolExecutor(max_workers=1)`, `VerificationQueue`, `_jobs`, `_results`, `_cancelled_job_ids`, `_sessions`, `DefaultSionnaSinglePointRunner` | Has `shutdown(wait=False)` + `reset_session()`; **not auto-shut-down** when owning `DigitalTwinSession` closes/stops unless caller invokes externally |

---

## 3. Concrete Retention, Lifecycle & Failure-Handling Gaps Identified

### A. Unbounded Memory Retention Points Found in Existing Code
1. **`LinkState.history` (`controller/link_manager.py:29, 108`)**: Appends a dict every tick per UAV without any maximum length (`N=10` x 1,000 ticks = 10,000 dicts). Note: `orchestrator.py:663` and `cooperative_coordinator.py:772` compute `step_idx = len(u_st.link_state.history) + 1`, so bounding `history` must preserve or decouple monotonic `step_idx` cleanly.
2. **`AutonomousRecoveryController.decision_history` & `verification_history` (`phase8_6/recovery_controller.py:100-101, 397`)**: Unbounded Python lists appended every `DigitalTwinSession.step()`. Must stay uncapped for small N (e.g. `<= 256` where Phase 9.1 asserts length `== 2`) or retain capped window (`>= 256`) so 1,000+ tick runs stay bounded without breaking Phase 9.1 tests.
3. **`ClosedLoopOrchestrator.audit_log` (`phase8_4/orchestrator.py:279`)**: Unbounded list in `PAIRED_CACHE_LIVE` mode.
4. **`Phase93NetworkOrchestrator._uav_states[uid].past_vis` / `past_snr` (`phase9_3/orchestrator.py:385-386`) & `CooperativeNetworkCoordinator` (`phase9_2/cooperative_coordinator.py:490-491`)**: Unbounded lists (note: `AcceleratedPhase93Orchestrator` already trims them `[-12:]`, but non-accelerated fallback does not).
5. **`SionnaVerificationService._jobs`, `_results`, `_cancelled_job_ids` (`sionna_verification_service.py:271-276`)**: Unbounded dictionaries/sets; `submit_verification` linearly scans `self._jobs.values()` for deduplication.
6. **`_ReadOnlyPairedCacheRegistry` (`digital_twin_session.py:158`)**: Process-global read-only scenario cache (`cached_sionna_obs.pkl` & `cached_comm_scenarios.pkl`) — intentionally static per process, zero per-tick growth.

### B. Lifecycle & Cleanup Gaps
- `DigitalTwinSession`:
  - `validate_step_allowed` (`session_validation.py:63`) currently permits `step()` while `PAUSED` (`SessionLifecycleState.PAUSED`). Stage D requires pausing not to advance simulation time and resume (`start()` / `resume()`) to resume cleanly. *(Verify impact on existing tests: no existing test calls `step()` while `PAUSED`.)*
  - `DigitalTwinSession` lacks idempotent `close()` and context-manager (`__enter__` / `__exit__`) teardown, and `stop()` does not clear `_dsp_cache`, `_last_tracker_tracks`, or recovery histories.
  - Explicit `FAILED` terminal transition: `DigitalTwinSession.reset()` can currently overwrite `FAILED` if called after initialization failure; Stage D requires `FAILED` to remain strictly terminal (no silent return to `RUNNING`).
- `MultiDroneNetworkSession`:
  - Lacks `__enter__` / `__exit__`, explicit `FAILED` fault-latched state on unrecoverable internal error, and centralized cleanup on exception/destruction.

### C. Recovery, Replay & Observability Gaps
- No Phase 9.3.3 operational event/input recorder & deterministic replay harness (`operational inputs -> replay`).
- No comprehensive fault-injection harness spanning sensor (dropout, NaN/Inf, OOO, dup, delay), network (multi-gNB outage, capacity saturation), and runtime (exception, timeout, ill-conditioned covariance) fault classes.
- No unified bounded `RuntimeHealthMonitor` reporting `HEALTHY | DEGRADED | RECOVERING | FAILED` across session, pipeline, resources, and rolling latency (`p50/p95/p99/max`) without mutating authoritative decisions or accessing `truth_entities`.
