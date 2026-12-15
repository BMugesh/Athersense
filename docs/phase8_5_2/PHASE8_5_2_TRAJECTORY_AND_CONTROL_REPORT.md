# PHASE 8.5.2 — TRAJECTORY, INTERACTIVE CONTROL & REPLAY REPORT

## 1. Interactive Control Capabilities
Exposed identically via Python `DigitalTwinSession.apply_command(...)`, [`TwinRuntimeAdapter.apply_command(...)`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/adapters/runtime_adapter.py), and REST `POST /api/twin/command` ([routes.py](file:///c:/Mugi/Projects/Athersense/backend/api/routes.py)):
- `SET_WAYPOINT` (target position, optional speed override, optional smooth-turn / queue clear)
- `SET_VELOCITY` (`[vx, vy, vz]` constant-velocity regime)
- `SET_ACCELERATION` (`[ax, ay, az]` constant-acceleration regime)
- `CHANGE_SPEED` (live speed scaling within `[0, 30.0] m/s`)
- `SET_ALTITUDE` (altitude envelope `[2.0, 150.0] m`)
- `PAUSE_ENTITY`, `RESUME_ENTITY`, `STOP_ENTITY` (requires `RESET_ENTITY` before resuming), `RESET_ENTITY`

## 2. Validation, Replay & Concurrency Verification Results
Verified in [`tests/phase8_5_2/test_interactive_twin_and_commands.py`](file:///c:/Mugi/Projects/Athersense/tests/phase8_5_2/test_interactive_twin_and_commands.py) and [`tests/phase8_5_2/test_api_ws_and_dsp_cache.py`](file:///c:/Mugi/Projects/Athersense/tests/phase8_5_2/test_api_ws_and_dsp_cache.py):
- Analytical kinematics verified to `1e-4`: constant-velocity `(4, 0, 2) m/s` over `0.5 s` shifts `(10, 40, 20) -> (12, 40, 21)`; constant-acceleration `(2, 0, 0) m/s^2` over `1.0 s` reaches `(17, 40, 23)` and `v = (6, 0, 2) m/s`.
- Out-of-bounds speed (`99 m/s`, HTTP 400 `250 m/s`), accel (`25 m/s^2`), altitude (`500 m`), `NaN` coordinates, and unknown `MISSING_DRONE` all raise `InvalidMotionCommandError` with zero partial mutation.
- Identical script (`CHANGE_SPEED`, `step(0.25)`, `PAUSE_ENTITY`, `step(0.25)`, `RESUME_ENTITY`, `SET_WAYPOINT`, `step(0.25)`, `step(0.50)`) executed across two independent sessions produced **bit-identical** `entity_states`, `geometric_visibility`, and `sequence_id == 4`.

## 3. Continuous Twin Performance Benchmark
Measured over `100` consecutive ticks with `2` active curved/waypoint entities in [`stage_8_5_2_performance_results.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_2/stage_8_5_2_performance_results.json):
- **Refined Geometric Dual-Link Visibility (`200` samples, 2,366 Munich components):** `p50 = 1.1191 ms`, `p95 = 1.8249 ms`, `p99 = 2.3970 ms`, `max = 3.7594 ms`.
- **Full `INTERACTIVE_GEOMETRIC_TWIN` Tick (2 entities + reflections):** `p50 = 8.3231 ms`, `p95 = 13.0361 ms`, `p99 = 13.5904 ms`.
- **WebSocket Delta Payload (`100` interactive ticks):** `min = 2,989 B`, **`max = 3,889 B`** (`38.0%` of `10,240 B` budget), serialization `p50 = 0.7601 ms`.
