# Dataset Documentation

## Historical Static Datasets (Preserved Unchanged)

- `datasets/static_channel_baseline.csv`: Initial 2-row LoS vs. NLoS baseline.
- `datasets/multiposition_channel_dataset.csv`: 38-position static dataset (25 LoS + 13 NLoS candidates, specular-only).
- `datasets/multiposition_channel_dataset_diffraction.csv`: 38-position paired baseline vs. diffraction dataset.
- `datasets/final_nlos_interaction_power_analysis.csv` & `datasets/final_nlos_receiver_comparison.csv`: Interaction-level diffraction power fraction analysis for `UE_0031`–`UE_0034`.

## Dynamic Time-Series Dataset (Phase 3)

- **Primary CSV**: `datasets/dynamic_drone_channel_dataset.csv`
- **Compressed Array Bundle**: `datasets/dynamic_drone_channel_dataset.npz` (includes `beam_gains` and `beam_snrs_db` of shape `(424, 2, 16)` across both gNBs and all 16 codebook beams)
- **Quality Report**: `datasets/dataset_quality_report.json`

### Summary Statistics (Full Simulation, `dt_s = 0.25 s`)

- **Total Samples**: 424 rows across 8 independent trajectories
- **Trajectory-Grouped Splits**:
  - `train` (5 trajectories, 265 samples): `traj_01_west_shadow_entry`, `traj_02_nlos_to_los_recovery`, `traj_03_east_canyon_turn`, `traj_04_plaza_los_patrol`, `traj_05_shadow_oscillation`
  - `val` (1 trajectory, 47 samples): `traj_06_vertical_climb_val`
  - `test` (2 trajectories, 112 samples): `traj_07_test_west_transition`, `traj_08_test_east_descent`
- **Channel Regimes & Labels**:
  - Direct LoS available: `66.51%` (`0.6651`)
  - Multipath detected: `100.0%` (`1.0`, diffraction enabled)
  - Degradation label positive: `33.49%` (`0.3349`)
  - Operational outage label positive (`snr_proxy_db < 0 dB`): `18.16%` (`0.1816`)
- **Integrity Checks**:
  - Geometry clearance (`geom_ok`): `True` for all 8 trajectories and both gNBs
  - Duplicate timestamps: `0`
  - Temporal ordering errors: `0`
  - Invalid/infinite coordinates or numeric values: `0`
  - Max speed: `18.77 m/s`
  - Reproducibility SHA-256 prefix: `46c8c145a4ef22aa`
