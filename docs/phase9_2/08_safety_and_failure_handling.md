# Phase 9.2 — Safety & Failure-Handling Behavior

Implemented in [cooperative_coordinator.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_2/cooperative_coordinator.py) and [safety_gate.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/safety_gate.py).

## 1. Deterministic Safety Gates

Every proposed cooperative action passes through `DeterministicSafetyGate.evaluate(...)`:

- **Telemetry Freshness & Prediction Validity Gates**: Invalid/OOD predictions (`valid=False`) block `HANDOVER_PREPARE`, `SWITCH_LINK`, and `RETURN_TO_PREFERRED` (`test_16_and_17`).
- **Backup Viability & LoS Occlusion Gates**: Candidate backup gNBs with `< min_backup_viable_snr_db` (`8.0 dB`) or occluded NLoS paths `< 12.0 dB` are demoted in ranking and blocked by `SafetyGate`.
- **Cooldown, Min Dwell & Hysteresis**: Enforced by `LinkManager`; `CHANGE_BEAM` is proposed only when active-beam gain exceeds `beam_switch_cost_db` (`1.5 dB`), preventing micro-churn (`test_08`, `test_18`).

## 2. Uncertainty-Aware Separation Constraint (Simulation Level)

For each active UAV pair `(i, j)`, `CooperativeNetworkCoordinator` evaluates:

`effective_sep_m = ||p_i - p_j|| - uncertainty_sep_sigma * (pos_std_i + pos_std_j)` (`sigma = 2.0`, minimum `8.0 m`).

Spatial proposals (`proposed_waypoints_m`) violating `effective_sep_m < min_uav_separation_m` are deterministically rejected with `UNCERTAINTY_SEPARATION_GATE` (`approved_action="HOLD_DECONFLICT"`, `safety_approved=False`) and emit `separation_warnings` (`test_14`). *Scope note: this is a simulation-level geometric separation constraint, not real-world flight certification.*

## 3. Degraded & Failure Matrix

| Failure Mode | Observed Behavior | Verified By |
|---|---|---|
| All sensors missing / no tracks | Explicit `UNAVAILABLE` / `HOLD_DEGRADED`, no truth fallback | `test_07` |
| Single UAV sensor dropout | Track enters `COASTING` then `STALE`, peer UAVs unaffected | `test_08`, benchmark `dropout_ep` |
| Stale / duplicate / NaN / >80 m/s obs | Rejected at `SensorToTrackPipeline.ingest_batch` | `test_09`, `test_10` |
| All gNBs in `OUTAGE` | Returns degraded `-60.0 dB` safe fallback without crashing | `test_15` |
| Invalid/OOD ML features | `prediction_valid=False`, speculative handover blocked | `test_16_and_17` |
| Concurrent tick invocations | Serialized atomically under `threading.RLock()` | `test_21` |
