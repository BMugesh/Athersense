# Phase 9.1 Environmental Feature Wiring Report

**Date:** 2026-12-15  
**Primary Modules:** [geometric_link_estimator.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/propagation/geometric_link_estimator.py), [propagation_features.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/propagation/propagation_features.py), [digital_twin_session.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/session/digital_twin_session.py)

---

## 1. Restored Features & Verified Origin

| Feature Name | Previous Defect | Restored Source & Calculation | Observed Value Range (`phase9_1_evidence.json`) |
| :--- | :--- | :--- | :--- |
| `nearest_building_dist_m` | Hardcoded `15.0` | Euclidean distance from UAV 3D position to nearest Munich `MultiPrismBuildingModel` mesh component AABB | `0.0 m` (over plaza ground AABB), `5.029 m` (`y=62,z=12`), `10.851–13.029 m` (`p8_3_1` paired trajectory) |
| `nearest_facade_dist_m` | Hardcoded `15.0` | 2D Euclidean distance to nearest extracted vertical facade midpoint (`8,366` Munich facades) | `6.612–24.740 m` varying smoothly per tick |
| `accel_mps2` | Hardcoded `0.0` | Clamped finite-difference magnitude `‖(v_t - v_{t-1}) / dt‖` from `_prev_vel_by_entity` history (`0.0` if steady velocity; restored atomically on rollback) | `0.0`, `3.2`, `5.9628`, `8.0`, `15.0`, `21.2132 m/s²` |
| `visibility_transition_rate_hz` | Hardcoded `0.0` | Count of LoS/NLoS flips across sliding causal window `_vis_hist_p86` divided by window duration `s` | `0.0 Hz` clear plaza -> `0.2222–0.4211 Hz` after shadow crossing |
| `prev_doppler_hz` | Dropped from `raw_comm_obs` and set to `None` | In `PAIRED_CACHE_LIVE`: extracted from cached Sionna `doppler_hz`; in `INTERACTIVE_GEOMETRIC_TWIN`: `-(v · u_los) * fc / c` | `3.196 Hz` -> `> 100 Hz` depending on radial geometry; explicit `None` under `TELEMETRY_DROPOUT` |
| `prev_backup_los` | Set to `None` | Extracted from cached `backup_los_available` (with geometric `backup_gnb` LoS fallback when absent in cache) or interactive `GeometricVisibilityKernel` | `True`/`False`, explicit `None` during telemetry dropout |
| `prev_verified_snr_db`, `prev_backup_snr_db`, `snr_mean_4`, `snr_min_4`, `snr_std_4` | Mixed tick-t behavior & absent cleanup on dropout | Updated strictly from fresh valid observations (`0 <= age <= 0.50 s`) into `_prev_comm_obs_p86` and `_snr_hist_p86`; explicitly cleared to `None` on dropout | Marked `missing_rf_features: true` (`rf_present: 17/28`) during `TELEMETRY_DROPOUT` |

---

## 2. Telemetry Provenance Discipline

- **Unmeasured RF/Radar Preservation:** In `INTERACTIVE_GEOMETRIC_TWIN`, `link_states["comm_available"]` remains `False`, `link_states["primary_snr_db"]` and `backup_snr_db` remain `None`, `sensing_state["radar_available"]` remains `False`, and `fused_tracks` remains `()`.
- **Explicit Analytical Labels:** Interactive propagation estimates populate `link_states["geometric_estimate"]` with `"source": "geometric_estimate"` and `"verified": False`, while 3D mesh sensing populates `sensing_state["geometric_sensing"]` with `"source": "geometric_3d_mesh_sensing"`.
- **No Fake Dropout Fill:** When `TELEMETRY_DROPOUT` activates (`t = 0.5..1.75 s`), `feature_meta["telemetry_available"]` switches to `False`, `geom_est_primary_snr_db` becomes `None`, and RF history features pass `None` cleanly to `CausalPropagationPredictor`.
