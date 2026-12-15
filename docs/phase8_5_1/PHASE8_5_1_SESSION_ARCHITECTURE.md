# PHASE 8.5.1 — SESSION ARCHITECTURE

## 1. Overview & Single State Ownership
Stage 8.5.1 replaces fragmented replay-state management with one authoritative stateful session: [`DigitalTwinSession`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/session/digital_twin_session.py). All simulation time progression, monotonic sequence numbering, geometric visibility, fault injection, orchestration coupling, and asynchronous verification tracking flow through this single owner under [`network_intelligence/phase8_5/session/`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/session/__init__.py).

## 2. Implemented Modules
- [`session_config.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/session/session_config.py): Defines `SessionLifecycleState`, `SessionMode` (`PAIRED_CACHE_LIVE`, `INTERACTIVE_GEOMETRIC_TWIN`), `WaypointNode`, `EntitySpec`, and `SessionConfig`.
- [`session_clock.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/session/session_clock.py): Implements `SessionClock` with two-phase `preview_advance(dt_s)` / `commit(next_seq, next_time_s)` so simulation time and `sequence_id` advance monotonically and depend solely on `dt_s` (never wall-clock time).
- [`session_validation.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/session/session_validation.py): Enforces explicit `ALLOWED_LIFECYCLE_TRANSITIONS` (`CREATED -> INITIALIZED -> RUNNING <-> PAUSED -> STOPPED`, terminal `FAILED`), `validate_step_allowed`, and `validate_timestep` bounds.
- [`session_events.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/session/session_events.py): Provides bounded `SessionEvent` and FIFO `SessionEventLog` (`maxlen=256`).
- [`session_state.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/session/session_state.py): Defines immutable `EntityTruthState` and `GnbNodeState`.
- [`session_snapshot.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/session/session_snapshot.py): Provides `TwinSnapshot`, recursively freezing nested dicts/lists with `MappingProxyType` and tuples while exposing fresh Python copies via `to_dict()`.
- [`digital_twin_session.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/session/digital_twin_session.py): Implements transactional `step(dt_s)` with staged state construction, adapter reuse (`HardenedDualNodeDsp`, `HardenedMultiSensorTracker`, `HardenedBlockageAdvisoryGenerator`, `AdaptiveDecisionEngine`, `ClosedLoopOrchestrator`), and rollback on tick exceptions.

## 3. Lifecycle State Machine & Failure Isolation
1. **Unstarted/Stopped Guards:** `step()` and `pause()` raise `InvalidLifecycleTransitionError` in `CREATED`, `STOPPED`, or `FAILED` states. A `STOPPED` session cannot silently resume without an explicit `reset()`.
2. **Transactional Ticks:** `step(dt_s)` snapshots fault-injector internal tracking sets before calling `_build_staged_tick(...)`. Any exception (verified using `pre_commit_hook`) leaves `sequence_id`, `simulation_time_s`, and `get_snapshot()` completely untouched.
3. **Verification Isolation:** Failed, cancelled, or timed-out jobs inside `SionnaVerificationService` do not transition the session to `FAILED` or block `step(dt_s)`.

## 4. Operating Modes & Non-Fabrication Semantics
- **`PAIRED_CACHE_LIVE`:** Reads immutable cached Sionna radar and comm datasets via `_ReadOnlyPairedCacheRegistry` (`copy(deep=True)` and read-only NumPy arrays with `write=False`), preserving explicit source-to-session timestamps inside `source_record_mapping`. Runs `HardenedDualNodeDsp`, `HardenedMultiSensorTracker`, and `ClosedLoopOrchestrator` dynamically per tick, using `_GeometricVisibilityBridge` so `HardenedBlockageAdvisoryGenerator` executes against fast vectorized building prisms.
- **`INTERACTIVE_GEOMETRIC_TWIN`:** Advances entities analytically from `WaypointNode` trajectories, computes vectorized 3D visibility and 1st-order reflections, and leaves unmeasured RF/radar metrics (`primary_snr_db`, `backup_snr_db`, `los_available`, `radar_available`, `fused_tracks`) explicitly `None`/`False`. Free-space path-loss reference checks are strictly segregated under `geometric_estimate` (`verified: False`, `source: "geometric_estimate"`).

## 5. Snapshot Schema (14 Core Fields + Extensions)
Every published `TwinSnapshot` provides: `session_id`, `sequence_id`, `simulation_time_s`, `wall_time_timestamp`, `environment_version`, `lifecycle_state`, `mode`, `source_record_mapping`, `gnb_nodes`, `entity_states`, `geometric_visibility`, `link_states`, `sensing_state`, `fused_tracks`, `predictions`, `decisions`, `fault_state`, `verification_state`, and `event_history`.
