# Phase 8.1 — Validation & Performance Report (`PHASE8_1_VALIDATION_REPORT.md`)

## 1. Phase 8.0 Findings Re-Verification
- `sionna.rt.rcs` (`TR38901SensingTarget`, `ConstantRCSSensingTarget`, `RCSSolver`, `InteractionType.SENSING = 16`) verified directly in `aethersense-rt` (`sionna-rt==2.2.1`, `mitsuba==3.9.1`, `drjit==1.5.0`, Mitsuba variant `cuda_ad_mono_polarized`).
- Verified one subtle Sionna RT 2.2.1 behavior during `reset_targets()`: `scene.remove(target_id)` removes the `SceneObject` but retains `{target_id}-material` in `scene.radio_materials`. `MonostaticSensingSimulator.reset_targets()` explicitly removes unused target materials so targets can be swapped across episodes with `scene_loads_count == 1`.

## 2. Dataset Statistics & Physical Consistency (`datasets/phase8/reports/phase8_1_quality_report.json`)

| Metric | Value |
| :--- | :--- |
| **Scenarios / Episodes** | `6` (`3` train, `1` val, `2` test; disjoint trajectories) |
| **Ground-Truth Rows** | `149` (`0` duplicates, `0` ordering errors, `100%` building clearance valid) |
| **Raw Observation Paths** | `143` (100% of `143` LoS-visible target-frames matched; `6` obstructed frames in `p8_traj_05` produced `0` direct paths) |
| **Range-from-Delay MAE ($c\tau/2$ vs GT Range)** | **`3e-6 m`** (`0.000003 m`) |
| **Doppler MAE (RCSSolver vs GT Analytical)** | **`0.0001 Hz`** |
| **NPZ Storage Size per Episode** | `12.69 – 36.91 KB` (zero full `16x16x256x416` tensors stored) |

### Episode Breakdown

| Trajectory ID | Split | Target Model(s) | Frames | Valid Paths | Warm Time / Frame |
| :--- | :---: | :--- | :---: | :---: | :---: |
| `p8_traj_01_single_approach` | `train` | `uav-small-size` | 21 | 21 | `2.028 s` |
| `p8_traj_02_single_recession` | `train` | `uav-large-size` | 21 | 21 | `2.048 s` |
| `p8_traj_03_lateral_crossing` | `val` | `uav-small-size` | 21 | 21 | `2.066 s` |
| `p8_traj_04_hovering_drone` | `train` | `constant-rcs` ($\sigma=0.2\text{ m}^2$) | 21 | 21 | `2.062 s` |
| `p8_traj_05_los_to_nlos` | `test` | `uav-large-size` | 23 | 17 | `1.593 s` |
| `p8_traj_06_multi_drone_crossing` | `test` | `uav-small-size` + `uav-large-size` | 21 | 42 | `2.314 s` |

## 3. Computational & Hardware Performance (RTX 4050 6 GB, Windows 11)
- **Scene Loads Across All 6 Episodes:** `1` (`cold_init_s = 5.227 s`, including `2` static `PathSolver` clutter paths).
- **Mean Warm Simulation Time:** **`2.018 s / frame`**, total runtime `272.70 s` (`4m 33s`).
- **Memory Usage:** CPU RSS = `811.82 MB`; GPU VRAM (`nvidia-smi`) = `475 MiB / 6141 MiB`.

## 4. Visual Verification
- `datasets/phase8/reports/phase8_1_gt_trajectories_2d.png`
- `datasets/phase8/reports/phase8_1_raw_sensing_observables.png`
