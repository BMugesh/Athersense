# Phase 9.2 — Observation Schema Documentation

Implemented in [observation_schema.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_2/observation_schema.py).

## 1. Enumerations

- **`SensorObservationType`**:
  - `RADAR_ISAC`: Blind or semi-blind gNB radar/ISAC detections (`source_role="gnb"`, `subject_uav_id=None`).
  - `GNSS_IMU`: Noisy UAV onboard self-telemetry (`source_role="uav"`, `subject_uav_id=<uav_id>`).
  - `GEOMETRIC_LOS`: Line-of-sight visibility observation.
  - `CHANNEL_EST`: RF channel / SNR observation.

- **`ObservationProvenance`**:
  - `simulated_sensor_measurement`
  - `derived_geometric_estimate`
  - `onboard_telemetry_estimate`
  - `unavailable`

## 2. `UavSensorObservation` Contract

| Field | Type | Constraints / Provenance Rules |
|---|---|---|
| `source_id` | `str` | Non-empty gNB or UAV identifier |
| `source_role` | `str` | `"gnb"` or `"uav"` |
| `observation_id` | `str` | Unique observation identifier (deduplicated) |
| `timestamp_s` | `float` | Finite simulation timestamp (seconds) |
| `obs_type` | `SensorObservationType` | Sensor modality tag |
| `subject_uav_id` | `Optional[str]` | Populated for onboard self-telemetry; `None` for blind gNB radar detections |
| `estimated_position_m` | `Optional[Tuple[float, float, float]]` | Munich ENU coordinates; bounded (`\|x\|,\|y\| <= 5000`, `-5 <= z <= 1500`) |
| `estimated_velocity_mps` | `Optional[Tuple[float, float, float]]` | Remains `None` if source does not measure velocity (never fabricated) |
| `position_std_m` | `Optional[Tuple[float, float, float]]` | Strictly positive finite standard deviations |
| `velocity_std_mps` | `Optional[Tuple[float, float, float]]` | Strictly positive when present |
| `snr_db` | `Optional[float]` | Finite (`\|snr\| <= 120 dB`) |
| `los_visible` | `Optional[bool]` | Inferred geometric/RF LoS state when available |
| `confidence` | `Optional[float]` | Bounded calibrated score (`0.05..0.95`, capped at `0.88` without velocity) |
| `provenance` | `ObservationProvenance` | Explicit origin tag |
| `valid` / `invalid_reason` | `bool` / `Optional[str]` | Explicit invalidity marker |

## 3. Deterministic Validation Rules (`validate_observation`)

1. Rejects observations flagged invalid at source (`marked_invalid_at_source`).
2. Rejects missing IDs, `NaN`/`Inf` timestamps, positions, velocities, SNRs, or confidences.
3. Rejects non-positive or missing `position_std_m` / `velocity_std_mps`.
4. Rejects implausible altitude (`z < -5` or `z > 1500`) or speed (`> 80.0 m/s`).
5. Rejects duplicate `observation_id` via rolling cache (`duplicate_observation_id`).
6. Rejects future timestamps (`ts > current_time_s + max_future_skew_s`) and stale observations (`current_time_s - ts > max_staleness_s`).
7. Detects within-window out-of-order arrivals (`out_of_order_within_window`) for chronological sorting.
