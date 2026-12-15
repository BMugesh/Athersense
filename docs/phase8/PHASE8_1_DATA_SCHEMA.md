# Phase 8.1 — Data Schema (`PHASE8_1_DATA_SCHEMA.md`)

All Phase 8.1 outputs reside under `datasets/phase8/` without modifying any Phase 2–7 files.

## 1. Ground-Truth Schema (`datasets/phase8/ground_truth/phase8_1_ground_truth.csv`)

| Column | Type | Description |
| :--- | :--- | :--- |
| `scenario_id`, `trajectory_id`, `split`, `scenario_type` | `str` | Episode identifiers and strict trajectory-level split (`train`/`val`/`test`) |
| `frame_id`, `timestamp_s` | `int`, `float` | Uniform frame index and timestamp ($\Delta t = 0.25\text{ s}$) |
| `target_id`, `target_model`, `trajectory_type`, `flight_phase` | `str` | Persistent target ID (`uav_01`, `uav_02`) and RCS/motion metadata |
| `pos_x_m`, `pos_y_m`, `pos_z_m` | `float` | True 3D center coordinates (m) |
| `vel_x_mps`, `vel_y_mps`, `vel_z_mps` | `float` | True 3D velocity vector (m/s) |
| `accel_x_mps2`, `accel_y_mps2`, `accel_z_mps2` | `float` | 3D finite-difference acceleration ($\text{m/s}^2$) |
| `speed_mps`, `heading_rad` | `float` | Scalar speed and horizontal heading |
| `gt_range_m`, `gt_radial_vel_mps`, `gt_expected_doppler_hz` | `float` | True range, radial velocity, and monostatic Doppler |
| `gt_azimuth_phi_deg`, `gt_zenith_theta_deg`, `gt_elevation_deg` | `float` | World-frame spherical angles from `gNB_primary` |
| `gt_los_visible`, `gt_obstruction_distance_m` | `bool`, `float\|NaN` | Independent Mitsuba ray-cast direct-path visibility |
| `min_clearance_valid` | `bool` | Verified $> 1.0\text{ m}$ building clearance |

## 2. Compact Observation Archive (`datasets/phase8/observations/{trajectory_id}_observations.npz`)

Instead of materializing `16x16x256x416` tensors (`~218 MB/frame`), each episode `.npz` (`12.7–36.9 KB`) stores:
- `frame_timestamps_s`: `(F,)` float64
- `frame_path_counts`: `(F,)` int64
- `path_frame_id`: `(P_total,)` int64
- `cir_ant_coeffs`: `(P_total, 16, 16)` complex64 (antenna-resolved RX $\times$ TX path coefficients)
- `path_delays_s`: `(P_total,)` float64
- `path_dopplers_hz`: `(P_total,)` float64
- `path_theta_r_deg`, `path_phi_r_deg`: `(P_total,)` float64
- `clutter_delays_s`: `(P_clutter,)` float64 & `clutter_cir_ant_coeffs`: `(16, 16, P_clutter)` complex64

A flat summary CSV (`datasets/phase8/observations/phase8_1_observations_summary.csv`) records per-path delays, Doppler, angles, gain, and `provenance_target_id` (simulator metadata only, never treated as radar detection).
