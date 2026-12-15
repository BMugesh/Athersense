# Phase 8.1 — Implementation Documentation (`PHASE8_1_IMPLEMENTATION.md`)

## 1. Overview
Phase 8.1 implements the **Monostatic ISAC Sensing Simulator** and **Independent Ground-Truth Engine** under the new `sensing/` package, preserving all Phase 2–7 modules, datasets, models, and APIs untouched.

## 2. Implemented Modules

| Module | Responsibility |
| :--- | :--- |
| `sensing/config.py` | Integrates `configs/default_config.json` (`load_config()`) with `SensingWaveformConfig` (28 GHz, 100 MHz, $\Delta f = 240\text{ kHz}$, 416 subcarriers, 256 pulses, $60\;\mu\text{s}$ PRI), `SensingTargetSpec`, `SensingSolverConfig`, and `SensingConfig`. |
| `sensing/target_models.py` | Factory supporting `uav-small-size` (TR 38.901 model 1), `uav-large-size` (TR 38.901 model 2), and `constant-rcs`. Raises `ValueError` on unsupported models without silent substitution. |
| `sensing/target_manager.py` | Enforces unique persistent `target_id`s, registers `SensingTarget` objects in `rt.Scene`, and updates 3D positions/velocities in-place across frames. |
| `sensing/observation_models.py` | Defines `SensingPathRecord` and `SensingFrameObservation`. Stores compact `(num_rx_ant, num_tx_ant, num_valid_paths)` CIR coefficients, delays, Dopplers, angles, and static clutter CIR (`< 40 KB/episode`), with on-demand `synthesize_frame_cfr()` per frame. Explicitly separates simulator `provenance_target_id` from radar detection. |
| `sensing/sensing_simulator.py` | `MonostaticSensingSimulator`: loads Munich once (`gNB_primary` at `[8.5, 21.0, 27.0]`, $4\times 4$ `PlanarArray` TX/RX), caches static clutter (`PathSolver`), swaps targets across episodes cleanly (removing orphaned `{tid}-material` entries), and runs `sionna.rt.rcs.RCSSolver` per frame. |
| `sensing/ground_truth/trajectory_generator.py` | Independent trajectory engine supporting 10 motion types (`stationary`, `cv_approach`, `cv_recession`, `lateral_crossing`, `diagonal_movement`, `vertical_movement`, `hovering_drone`, `multiple_crossing_drones`, `los_to_nlos_transition`, `nlos_to_los_transition`) and the 6-scenario Phase 8.1 suite. |
| `sensing/ground_truth/visibility_checker.py` | Independent Mitsuba `ray_intersect` LoS occlusion checker (`gt_los_visible`, `obstruction_distance_m`) and 3D building clearance validator (`min_clearance_valid`). |
| `sensing/ground_truth/ground_truth_manager.py` | Combines independent kinematics, visibility, and clearance into validated ground-truth tables. |
| `sensing/ground_truth/dataset_generator.py` | End-to-end Phase 8.1 dataset generator writing to `datasets/phase8/`. |
| `sensing/utils/coordinate_utils.py`, `validation_utils.py` | World-frame spherical/Cartesian transforms, Doppler physics, GT validation, and CPU/GPU memory telemetry (`psutil`, `nvidia-smi`). |

## 3. Coordinate & Mathematical Conventions
- **World Frame:** Munich Cartesian `(X=East, Y=North, Z=Up)` in meters.
- **Spherical Angles (matching Sionna `Paths.theta_r`, `Paths.phi_r`):**
  - Zenith $\theta = \arccos(\Delta z / R) \in [0^\circ, 180^\circ]$ (`elevation = 90° - theta`).
  - Azimuth $\phi = \operatorname{atan2}(\Delta y, \Delta x) \in [-180^\circ, 180^\circ]$.
- **Radial Velocity & Doppler Sign:** $v_r = \mathbf{v} \cdot \hat{u}$ where $\hat{u} = (\mathbf{p}_{\text{target}} - \mathbf{p}_{\text{sensor}}) / R$. Approaching targets have $v_r < 0$ and $f_D = -2 f_c v_r / c > 0$.
- **Waveform Design Parameters (Initial Baseline):**
  - $\Delta R = c / (2B) = 1.499\text{ m}$; $R_{\max} = c / (2\Delta f) = 624.57\text{ m}$.
  - $\text{CPI} = 256 \times 60\;\mu\text{s} = 15.36\text{ ms}$; $\Delta v = 0.3485\text{ m/s}$; $v_{\max} = \pm 44.61\text{ m/s}$; $N_0 = -87.0\text{ dBm}$.

## 4. Target Model & Phase 8.1 Limitations
- `TR38901SensingTarget` models rigid-body translation only (no propeller micro-Doppler).
- `RCSSolver` excludes target diffraction and diffuse scattering (`max_depth = 1` used in Phase 8.1).
- Phase 8.1 implements **only** physical sensing simulation and independent ground truth; target detection (CFAR), AoA estimation, and EKF tracking are reserved for Phase 8.2.
