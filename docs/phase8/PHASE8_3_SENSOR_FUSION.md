# Phase 8.3 — Multi-Sensor Data Association & Track Fusion

## 1. Architecture Overview
`sensing/fusion/` combines independent detections from `gNB_primary` (monostatic `DetectionRecord`) and `gNB_backup` (bistatic `BistaticDetectionRecord`) without any access to ground-truth IDs or visibility flags.

```mermaid
flowchart LR
    M["Monostatic Detections (R, theta_m, phi_m, v_r)"] --> G1["GNN EKF Update (Primary)"]
    B["Bistatic Detections (L_bi, theta_b, phi_b, v_bi)"] --> G2["Bistatic GNN / AoA-Only Update (Backup)"]
    G1 --> S["Sequential 6-State EKF State [x,y,z,vx,vy,vz]"]
    S --> G2
    G2 --> L["M/N Lifecycle & Sensor Contribution Label"]
    M -. Unmatched .-> X["Cross-Sensor Hungarian Pairing (t_diff <= 50ms)"]
    B -. Unmatched .-> X
    X --> T["New Tentative Tracks"]
```

## 2. Multi-Sensor Data Association (`multi_sensor_association.py`)
1. **Track-to-Monostatic Update**: Reuses `associate_detections_gnn` with 4-DOF Mahalanobis gating (`d^2 <= 30.0`) and `20.0 m` Cartesian fallback gate.
2. **Track-to-Bistatic Update (`associate_bistatic_to_tracks`)**: Evaluates the exact 4D bistatic innovation $\mathbf{y} = [L_{\text{bi}}, \theta_{\text{rx}}, \phi_{\text{rx}}, v_{\text{bi}}]^T - h_{\text{bi}}(\hat{\mathbf{x}}^-)$ with analytical Jacobian $\mathbf{H}_{\text{bi}} \in \mathbb{R}^{4 \times 6}$ (`bistatic_h_and_jacobian`).
   - If the 4D Mahalanobis distance $d_{\text{full}}^2 \le 35.0$ and $z_{\text{est}} \ge -5.0\text{ m}$, the match uses `full_bistatic` mode.
   - **NLoS Specular Excess-Delay Fallback (`aoa_only`)**: When a bistatic path arrives via a valid building reflection, $L_{\text{bi}}$ carries positive excess path length while the RX arrival angles $(\theta_{\text{rx}}, \phi_{\text{rx}})$ remain tightly consistent (or if a direct path hits residual sidelobes). If angular innovation satisfies $d_{\text{ang}}^2 \le 16.0$ (within $15^\circ$ gate and $\text{SNR} \ge 5\text{ dB}$), `aoa_only` mode updates the 2-DOF bearing rows of $\mathbf{H}_{\text{bi}}$, bounding cross-range drift without pulling range onto an NLoS ghost.
3. **Cross-Sensor Birth (`associate_mono_to_bistatic_detections`)**: Unmatched monostatic and bistatic detections within `max_time_diff_s <= 0.05 s` are paired by Hungarian assignment on consistent predicted bistatic sum-length and Cartesian separation (`max_bistatic_sum_diff_m = 12.0 m`, `max_cart_dist_m = 18.0 m`) before spawning single-sensor tentative tracks. This prevents duplicate track creation when two crossing drones appear simultaneously on both sensors.

## 3. Track Fusion & Consistency (`track_fusion.py`)
- **Sequential Measurement-Level EKF (`MultiSensorFusionTracker`)**: Because independent measurement noise at `gNB_primary` and `gNB_backup` RX antennas is uncorrelated conditional on the shared drone state $\mathbf{x}_k$, sequential Joseph-form EKF updates preserve positive-definite covariance without double-counting prior state information. Each `FusedTrackSnapshot` explicitly records `sensor_contribution` in `{"BOTH", "PRIMARY_ONLY", "BACKUP_ONLY", "COASTING"}`.
- **Covariance Intersection (`covariance_intersection_fuse`)**: Implemented for track-level fusion across separate single-sensor EKF tracks (`mono_tracker` and `backup_only_tracker`) when cross-correlation between process-noise histories is unknown, solving $\min_{\omega \in [0,1]} \operatorname{tr}\!\big((\omega \mathbf{P}_1^{-1} + (1-\omega)\mathbf{P}_2^{-1})^{-1}\big)$.
