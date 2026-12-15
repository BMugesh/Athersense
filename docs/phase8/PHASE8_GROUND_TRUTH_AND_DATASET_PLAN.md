# Phase 8.0 — Ground Truth & Dataset Plan (`PHASE8_GROUND_TRUTH_AND_DATASET_PLAN.md`)

## 1. Ground-Truth Schema

Every sensing simulation step stores an independent ground-truth table (`ground_truth_targets.csv` / `.parquet` or `.npz`) generated **exclusively from kinematics and independent geometry occlusion rays**, completely decoupled from `RCSSolver` detections:

| Field | Type | Definition |
| :--- | :--- | :--- |
| `scenario_id` | `str` | Scenario taxonomy identifier (e.g., `ISAC_CROSSING_2UAV`) |
| `frame_id` | `int` | Uniform discrete frame index ($t_k = k \cdot \Delta t$, $\Delta t = 0.25\text{ s}$) |
| `timestamp_s` | `float` | Simulation time in seconds |
| `target_id` | `str` | Unique persistent drone ID (`uav_01`, `uav_02`, ...) |
| `target_class` | `str` | `'uav-small-size'` or `'uav-large-size'` (TR 38.901) |
| `trajectory_id` | `str` | Trajectory split identifier (`isac_train_*`, `isac_val_*`, `isac_test_*`) |
| `split` | `str` | `'train'`, `'val'`, or `'test'` |
| `pos_x_m`, `pos_y_m`, `pos_z_m` | `float` | True 3D center coordinates in Munich world frame |
| `vel_x_m`, `vel_y_m`, `vel_z_m` | `float` | True 3D velocity vector (m/s) |
| `accel_mps2` | `float` | Scalar acceleration magnitude ($\text{m/s}^2$) |
| `heading_rad` | `float` | Horizontal flight heading $\operatorname{atan2}(v_y, v_x)$ |
| `gt_range_m` | `float` | True Euclidean distance $\|\mathbf{p}_{\text{target}} - \mathbf{p}_{\text{gNB}}\|_2$ |
| `gt_radial_vel_mps` | `float` | True radial velocity $\mathbf{v} \cdot (\mathbf{p}_{\text{target}} - \mathbf{p}_{\text{gNB}}) / R$ |
| `gt_theta_deg`, `gt_phi_deg` | `float` | True world-frame zenith & azimuth angles from `gNB_primary` |
| `gt_los_visible` | `bool` | Independent `PathSolver(max_depth=0)` / Mitsuba ray occlusion check (building-free LoS to `gNB_primary`) |
| `min_building_clearance_m` | `float` | Verified $> 1.0\text{ m}$ clearance via `validate_trajectory_geometry()` |

**Strict Leakage Rule:** Detection, localization, and tracking algorithms receive **only** the noisy synthesized radar cube $Y[k, m, n_{\text{rx}}]$ and static sensor pose $\mathbf{p}_{\text{gNB}}$. Ground-truth fields are accessed **only** by the offline evaluator and trajectory-forecasting training targets.

---

## 2. Planned Target Trajectory Taxonomy

Reusing `simulation/trajectory_generator.py` (`TrajectorySpec`, `WaypointSegment`) and `validate_trajectory_geometry()`, Phase 8.1–8.2 will construct **12–16 sensing episodes** covering:

1. **Single-Drone Scenarios:**
   - Approaching radial flight (positive Doppler) in open plaza LoS.
   - Receding radial flight (negative Doppler) in open plaza LoS.
   - Tangential / cross-range flight ($v_r \approx 0\text{ Hz}$ Doppler stress test).
   - Low-speed (`3–5 m/s`) vs. high-speed (`18–25 m/s`) and low/high altitude (`4 m` vs. `22 m`).
   - Temporary hover ($v = 0\text{ m/s}$, static clutter ambiguity stress test).
2. **Multi-Drone Scenarios (2 to 4 simultaneous UAVs):**
   - **Crossing trajectories** (two drones crossing in X–Y at separated altitudes or separated velocities—tests Range-Doppler resolution & ID-switch resistance).
   - **Parallel formation flight** (closely spaced targets within $3\text{--}5\text{ m}$—tests OS-CFAR target masking).
   - **Mixed-size targets** (`uav-large-size` $-5.85\text{ dBsm}$ alongside `uav-small-size` $-12.81\text{ dBsm}$—tests dynamic range & weak-target detection).
3. **Occlusion & LoS/NLoS Scenarios:**
   - Drone entering shadow behind Neues Rathaus (`gt_los_visible: True -> False -> True`), testing track coasting and re-acquisition.
   - East canyon deep NLoS multipath ghost echoes (`max_depth=2` target-building reflections).
4. **Joint ISAC Comm + Sensing Scenario:**
   - Cooperative comm drone UE + 1–2 non-cooperative intruding/nearby sensing drones flying in the same Munich corridor.

---

## 3. Train / Val / Test Split Strategy (Zero Leakage)
- Splits are grouped strictly by **episode/trajectory ID** (`split` in `{'train', 'val', 'test'}`).
- Crossing, high-speed, and occlusion episodes are explicitly reserved in `test` to verify generalization of CFAR/tracker/AI trajectory predictors without spatial-temporal memorization.
- Data cubes ($Y$ or compressed Range-Doppler maps) are stored separately under `datasets/phase8/` (never touching `datasets/` Phase 3 or `datasets/phase7/`).
