# Phase 8.2 — Multi-Target EKF Tracking Report (`PHASE8_2_TRACKING_REPORT.md`)

## 1. Tracker Design (`sensing/tracking/`)
- **State & Measurement Model:** 6-state Constant-Velocity EKF (`x = [x, y, z, vx, vy, vz]^T`) with analytical $4\times 6$ Jacobian for `[R, theta, phi, v_r]^T`, Joseph-form covariance update, and wrapped azimuth innovations.
- **Data Association & Lifecycle:** Hungarian GNN (`linear_sum_assignment`) with Mahalanobis gating ($\chi^2 \le 30.0$, Cartesian sanity gate $20.0\text{ m}$), `3/4` M/N confirmation, `min_birth_snr_db = 4.5 dB`, and up to `6` frames of occlusion coasting (`LOST`) before deletion.

## 2. CLEAR MOT & Velocity Recovery Across Scenarios

| Scenario | MOTA | IDF1 | IDSW | FRAG | Confirmed Track Pos RMSE (m) | Confirmed Track 3D Vel RMSE (m/s) | False Confirmed Tracks |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `p8_traj_01_single_approach` | `0.905` | `0.950` | `0` | `1` | `1.016` | `2.182` | `0` |
| `p8_traj_02_single_recession` | `0.905` | `0.950` | `0` | `1` | `0.946` | `1.449` | `0` |
| `p8_traj_03_lateral_crossing` | `0.905` | `0.950` | `0` | `1` | `1.399` | `1.340` | `0` |
| `p8_traj_04_hovering_drone` | `0.381` | `0.552` | `0` | `1` | `0.625` | `2.781` | `0` |
| `p8_traj_05_los_to_nlos` | `0.913` | `0.955` | `0` | `1` | `1.102` | `1.159` | `0` |
| `p8_traj_06_multi_drone_crossing` | `0.881` | `0.937` | `0` | `2` | `1.409` | `1.434` | `0` |

- **Noise Rejection:** Despite `2.86` raw CFAR false alarms/frame, M/N confirmation eliminated **100%** of random false tracks (`fp_tracks = 0` across all 6 episodes).
- **3D Velocity Recovery:** Even though single-frame Doppler observes only radial velocity $v_r$, the 6-state EKF recovers full 3D velocity with **`1.16–2.18 m/s` RMSE** on moving targets.
- **CV-EKF vs. CA-EKF (`p8_traj_06`):** Both achieve `MOTA = 0.881`, `IDF1 = 0.937`, `IDSW = 0`; 6-state CV-EKF achieves lower position (`1.409 m` vs `1.471 m`) and velocity (`1.434 m/s` vs `1.686 m/s`) RMSE than 9-state CA-EKF.

![GT vs Estimated Tracks 2D](../../simulation/outputs/phase8_2/04_gt_vs_estimated_positions_2d.png)
![3D Trajectory Comparison](../../simulation/outputs/phase8_2/05_3d_trajectory_comparison.png)
![Multi-Target Tracking Timeline](../../simulation/outputs/phase8_2/06_multi_target_tracking_timeline.png)
