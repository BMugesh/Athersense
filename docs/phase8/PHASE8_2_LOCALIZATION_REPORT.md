# Phase 8.2 — 3D Localization & AoA Report (`PHASE8_2_LOCALIZATION_REPORT.md`)

## 1. Rotated `PlanarArray` Steering Verification
Auditing `datasets/phase8/observations/` revealed that `gNB_primary` (`rx.look_at([26, 75, 10])`) rotates the $4\times 4$ `PlanarArray` by `orientation = [72.04°, 16.67°, 0°]` (`R_z(alpha) @ R_y(beta)`). Using world-rotated element coordinates $\mathbf{p}_{\text{world}} = \mathbf{p}_{\text{local}} R^T$ and positive phase $\exp(+j 2\pi \mathbf{p}_{\text{world}} \hat{\mathbf{u}})$ matches Sionna RT 2.2.1 CIR phases with cosine similarity **`1.000000`**.

## 2. Localization Metrics Across Scenarios (`Bartlett`, `2°` angular grid)

| Scenario | Matched | Range RMSE (m) | Azimuth RMSE (°) | Elevation RMSE (°) | 3D Pos RMSE (m) | Doppler RMSE (Hz) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `p8_traj_01_single_approach` | 21 | `0.063` | `1.049` | `1.007` | `1.994` | `2.811` |
| `p8_traj_02_single_recession` | 21 | `0.038` | `1.002` | `1.044` | `1.338` | `1.390` |
| `p8_traj_03_lateral_crossing` | 16 | `0.069` | `0.858` | `0.946` | `1.763` | `3.677` |
| `p8_traj_04_hovering_drone` | 10 | `0.018` | `0.788` | `0.576` | `0.707` | `3.051` |
| `p8_traj_05_los_to_nlos` | 14 | `0.067` | `1.425` | `0.733` | `1.156` | `3.264` |
| `p8_traj_06_multi_drone_crossing` | 41 | `0.047` | `1.041` | `1.079` | `1.999` | `1.907` |

- **Bartlett vs. FB-Smoothed 2D MUSIC (`p8_traj_06`):** `Bartlett` (`1.999 m` 3D RMSE) and `2D MUSIC` (`1.988 m` 3D RMSE) perform equivalently here because targets are already separated in Range-Doppler, leaving a single dominant spatial source per RD bin on the $4\times 4$ array.
- **Controlled Range Sweep (`uav-small-size`):** Range RMSE scales from `0.005 m` (`30 m`) to `0.105 m` (`120 m`), while 3D Position RMSE scales from `0.005 m` (`30 m`) $\to$ `1.406 m` (`90 m`) $\to$ `5.160 m` (`120 m`) due to angular grid quantization ($\sim 1^\circ\text{--}2^\circ \times R$).

![AoA Angle Spectra](../../simulation/outputs/phase8_2/03_aoa_angle_spectra.png)
![Localization RMSE vs Range](../../simulation/outputs/phase8_2/08_localization_rmse_vs_range.png)
