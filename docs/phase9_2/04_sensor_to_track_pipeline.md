# Phase 9.2 — Sensor-to-Track Pipeline Documentation

Implemented in [sensor_to_track.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_2/sensor_to_track.py).

## 1. Responsibilities

`SensorToTrackPipeline` bridges heterogeneous raw sensor streams (`MultiNodeSensorObservation` from Phase 8.8 ISAC nodes and synthesized onboard `GNSS_IMU` telemetry) to the cooperative fusion layer (`CooperativeTrackFusionEngine`):

- **Schema Normalization (`from_multi_node_observation`)**:
  - Converts gNB ISAC health states (`OUTAGE` -> `valid=False`), diagonal position variances -> `position_std_m`, and calibrated confidence (`compute_calibrated_observation_confidence`).
  - Explicitly strips any target hint from blind radar observations (`subject_uav_id=None`).
  - Preserves `estimated_velocity_mps=None` when the raw source omits velocity.
- **Noisy Onboard Telemetry Synthesis (`generate_uav_onboard_observations`)**:
  - Models noisy UAV position (`std=0.85 m`) and optional velocity (`std=0.45 m/s` or `None`) telemetry as separate `ONBOARD_TELEMETRY_ESTIMATE` observations.
  - Emits explicit `invalid=True` dropout records when a UAV is in `dropout_uav_ids` or `onboard_sensor_active=False`.
- **Temporal Hygiene & Batch Validation (`ingest_batch`)**:
  - Applies `validate_observation()` per item against `current_time_s`.
  - Tracks counters for `accepted`, `rejected`, `out_of_order_count`, `stale_count`, `duplicate_count`, and `malformed_count`.
  - Sorts accepted observations deterministically by `(timestamp_s, source_id, observation_id)` so multi-rate or out-of-order observations within `max_staleness_s` fuse chronologically.

## 2. Verified Edge Behaviors

- Duplicate `observation_id` values are dropped on second arrival (`test_09`).
- Stale observations older than `max_staleness_s` are counted and excluded (`test_09`).
- Non-finite `NaN`/`Inf`, negative standard deviations, and speeds > 80 m/s are rejected cleanly (`test_09`).
- Out-of-order observations within window are flagged (`out_of_order_count == 1`) and sorted chronologically (`test_10`).
