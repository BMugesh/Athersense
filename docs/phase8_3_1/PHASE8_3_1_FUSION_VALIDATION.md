# Phase 8.3.1 — Stage C: Multi-Sensor Fusion Hardening & Validation

**Implemented Classes:** `AnnotatedDetection`, `HardenedMultiSensorTracker`, `CovarianceIntersectionFusionRunner`, `_evaluate_bistatic_geometry_errors`

---

## 1. Measurement Geometry & Identity Integrity
- Monostatic (`DetectionRecord`, `rx_node_id="gNB_primary"`) and bistatic (`BistaticDetectionRecord`, `rx_node_id="gNB_backup"`) packets remain strictly typed via `AnnotatedDetection`, never conflating monostatic `R = c*tau/2` with bistatic path-sum `L_bi = c*tau = R_tx + R_rx`.
- Corrected Phase 8.3's bistatic reporting bug: `_evaluate_bistatic_geometry_errors` compares `est_bistatic_path_length_m` and `est_bistatic_doppler_hz` against exact bistatic ground truth relative to `(gNB_primary, gNB_backup)` alongside 3D world-frame RMSE.
- Measured bistatic localization accuracy across all 5 scenarios:
  - **Bistatic Path-Sum RMSE:** `0.1419 m` (Demo 3), `0.1503 m` (Held-Out), `0.1544 m` (Demo 2), `0.2060 m` (Fast Crossing), `1.2092 m` (Demo 1).
  - **Bistatic Doppler RMSE:** `1.17 Hz` – `4.50 Hz`.
  - **Bistatic 3D World Pos RMSE:** `1.88 m` – `4.43 m`.

---

## 2. Sensor-Covariance Association & Out-of-Sequence Safety
- **Tightened Cross-Sensor Consistency (`_pair_cross_sensor_births`)**: Requires timestamp alignment `<= 0.05 s`, bistatic path-sum discrepancy `|L_pred - L_bi| <= 10.0 m`, and 3D Cartesian distance `<= 12.0 m` (down from `18.0 m`).
- **Confirmed-Only Bearing Fallback**: Bistatic `aoa_only` updates (for specular NLoS reflections) are restricted strictly to already `CONFIRMED`/`LOST` tracks (`d2_ang <= 12.0`, `snr_db >= 5.5 dB`), preventing multipath ghosts from spawning or confirming standalone false tracks.
- **Out-of-Sequence Guard**: Delayed frames arriving out of timestamp order (`raw_dt < 0.0`) are safely dropped rather than predicting backward.

---

## 3. Primary vs. Backup vs. Sequential EKF vs. Covariance Intersection (CI)

| Scenario | Metric | Primary-Only | Backup-Only | Track-Level CI | **Sequential EKF (Adaptive)** |
|---|---|---:|---:|---:|---:|
| **Demo 1** (`obstructed_drone`) | Pos RMSE (m) / Cont / MOTA | 3.108 / 0.074 / 0.000 | — / 0.000 / 0.000 | 3.108 / 0.074 / 0.000 | **1.798 / 0.593 / 0.482** |
| **Demo 2** (`two_node_crossing`) | Pos RMSE (m) / Cont / MOTA | 0.956 / 0.421 / 0.421 | 3.177 / 0.605 / 0.342 | 1.826 / 0.711 / 0.395 | **0.696 / 0.790 / 0.526** |
| **Demo 3** (`blockage_advisory`) | Pos RMSE (m) / Cont / MOTA | — / 0.000 / 0.000 | 0.940 / 0.360 / -0.040 | 0.940 / 0.360 / -0.040 | **0.411 / 0.600 / 0.200** |
| **Held-Out** (`tight_crossing_fast`) | Pos RMSE (m) / Cont / MOTA | 1.402 / 0.177 / -0.029 | 4.315 / 0.529 / **0.529** | 1.903 / **0.529** / 0.265 | **0.665** / 0.412 / 0.088 |
| **Held-Out** (`backup_viable`) | Pos RMSE (m) / Cont / MOTA | 2.536 / 0.143 / 0.048 | — / 0.000 / 0.000 | 2.536 / 0.143 / 0.048 | **2.387 / 0.810 / 0.714** |

### Uncertainty Calibration & CI Analysis
- **Sequential EKF vs. CI:** Sequential EKF combines raw range/Doppler/AoA innovations tightly (`0.41–0.70 m` on open tracks; **0.810** continuity on `backup_viable` where standalone Backup had `0.0`), whereas `CovarianceIntersectionFusionRunner` produces conservative fused covariance (`mean_ci_cov_trace = 14.621` on Demo 2, `30.231` on `tight_crossing_fast`) that guarantees consistency when cross-sensor noise correlation is unknown (`mean_pos_nees = 0.869` on Demo 1 and `0.876` on `backup_viable`; higher `16.67` on Demo 2 indicates residual cross-sensor/AoA optimism under `R_k` scaling).
- **Sensor Contributions (Demo 2 / Held-Out Backup-Viable):** Demo 2 used `27 BOTH, 9 BACKUP_ONLY, 2 PRIMARY_ONLY, 2 COASTING`; Held-Out Backup-Viable used `9 BOTH, 5 PRIMARY_ONLY, 2 BACKUP_ONLY, 3 COASTING`.
