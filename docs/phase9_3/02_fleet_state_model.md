# Phase 9.3 — Fleet-Wide Operational State Model

Implemented in [state_model.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_3/state_model.py).

## 1. Immutable Operational Data Model

- **`UavOperationalState`** (frozen dataclass): `uav_id`, `available`, `stale`, `is_initial_bootstrap`, `position_m`, `velocity_mps`, `velocity_known`, `position_std_m`, `track_id`, `lifecycle_state`, `telemetry_age_s`, `sensor_confidence`, `serving_gnb_idx`, `serving_gnb_id`, `serving_beam_idx`, `steps_since_gnb_switch`, `steps_since_beam_switch`, `gnb_switch_count`, `in_recovery_mode`, `priority_weight`, `separation_safe`, `min_peer_effective_sep_m`, `provenance`.
- **`GnbResourceState`** (frozen dataclass): `gnb_idx`, `gnb_id`, `position_m`, `available`, `health`, `capacity`, `current_assigned_count`, `provenance`.
- **`PropagationAiState`** (frozen dataclass): per-`(UAV, gNB)` geometric LOS, path distance, isotropic & 16-beam SNR (`beam_snrs_db`), active-beam SNR, Phase 8.6 1s forecasts (`predicted_blockage_prob`, `predicted_degradation_prob`, `predicted_outage_prob`, `predicted_snr_1s_db`), `prediction_horizon_s`, `prediction_timestamp_s`, `prediction_valid`, `prediction_confidence`, and explicit `prediction_invalid_reason`.
- **`FleetOptimizationSnapshot`** (frozen dataclass): versioned (`snapshot_id`, `version`), canonically sorted by `uav_id`, carrying timestamp metadata, switching/safety thresholds, `valid`, and `temporal_inconsistency_reason`.

## 2. Boundary & Temporal Checks

- Enforces `_assert_no_truth_leakage(uav_estimates)` inside `build_fleet_optimization_snapshot()` (`test_35_and_36`).
- Rejects future-skewed timestamps (`obs_ts > timestamp_s + 0.05s`) via `temporal_inconsistency_reason`.
- Preserves missing/unavailable telemetry explicitly (`available=False`, `position_m=None`) rather than silently defaulting to truth coordinates.
