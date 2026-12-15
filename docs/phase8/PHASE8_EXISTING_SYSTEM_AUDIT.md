# Phase 8.0 — Existing System Audit (`PHASE8_EXISTING_SYSTEM_AUDIT.md`)

**Audit Date:** 2026-12-13  
**Baseline State:** Phase 7 completed (`21` passing `pytest` tests; `424` Phase 3 rows across `8` trajectories; `616` Phase 7 rows across `16` trajectories; `vite build` green).

---

## 1. Inventory of Existing Modules & Verified Capabilities

| Subsystem | Inspected Files | Actual Implementation |
| :--- | :--- | :--- |
| **Configuration** | `configs/default_config.json`, `simulation/simulation_config.py` | Dataclass config (`AetherSenseConfig`): Munich scene at `28 GHz`, `100 MHz` bandwidth, `64` subcarriers, `2` gNBs (`gNB_primary` at `[8.5, 21.0, 27.0]`, `30 dBm`; `gNB_backup` at `[-45.0, 105.0, 28.0]`, `28 dBm`), `4x4` isotropic `V`-pol `PlanarArray`, `1x1` RX array, `PathSolver` (`max_depth=2`, `samples_per_src=10000`, `synthetic_array=True`), `16`-beam codebook (`8` az `[-70°, +70°]` $\times$ `2` zen `[84°, 96°]`). |
| **Scene & Geometry** | `simulation/scene_utils.py` | Loads `rt.scene.munich`, extracts `BuildingObstacle` AABBs and 2D convex-hull footprints (`extract_2d_map_geometry`), performs vectorized 6-ray Mitsuba mesh collision checks (`validate_trajectory_geometry`). Notably defines `INTERACTION_LABELS[16] = "SENSING"`, though no sensing solver is called yet. |
| **Trajectory Engine** | `simulation/trajectory_generator.py`, `simulation/phase7_expanded_dataset.py` | Waypoint kinematic sampler (`linear`, `hover`, `accelerate`, `decelerate`, `curved` quadratic Bezier) generating `timestamp_s`, `(drone_x, drone_y, drone_z)`, `(velocity_x, velocity_y, velocity_z)`, `speed_mps`, `heading_rad`, `accel_mps2`, `flight_phase` for a single UE per trajectory. |
| **Channel Simulator & Features** | `simulation/dynamic_channel_simulator.py`, `simulation/channel_feature_extractor.py`, `simulation/doppler_analyzer.py` | Batched two-pass `PathSolver`: Pass 1 (`max_depth=0`) for direct LoS truth; Pass 2 (`max_depth=2`, specular + diffraction) for `cir`, `cfr`, `doppler`, `interactions`. Computes isotropic SNR/link-quality proxies and `16`-beam gains/SNRs via `BeamCodebook.evaluate_cfr()`. **Strictly models TX-to-UE communication links; no target RCS scattering or radar signal processing.** |
| **Datasets** | `datasets/dynamic_drone_channel_dataset.{csv,npz}`, `datasets/phase7/expanded_dynamic_dataset.{csv,npz}` | Comm-only time-series telemetry (`424` Phase 3 rows, `616` Phase 7 rows) + `beam_snrs_db` `(N, 2, 16)`. No target ground-truth tables or radar IQ/Range-Doppler cubes. |
| **AI Prediction** | `models/feature_engineering.py`, `models/degradation_predictor.py`, `models/model_registry.py`, `models/training/`, `models/phase7_benchmark.py` | Strictly causal windowing (`history_steps=4`, `48` tabular features, `29` sequence channels). Persistence, Logistic/Ridge, RF, HistGB, and `PyTorchGRUWrapper` predicting comm degradation, outage, LoS-to-NLoS, link quality, future SNR, and delay spread. **Cannot detect or track external targets.** |
| **Controllers** | `controller/beam_manager.py`, `controller/link_manager.py`, `controller/predictive_controller.py`, `controller/reactive_controller.py`, `controller/phase7_benchmark.py` | `BeamCodebook` (16 steering vectors aligned with Sionna `PlanarArray`), `LinkManager` (dwell=2, cooldown=3, hysteresis=2 dB), deterministic `PredictiveController` and `ReactiveController`. Note: Phase 7 showed predictive improves mean SNR (`20.58` vs `19.81 dB`) but has higher outage (`2.25 s` vs `1.25 s`) and switches (`41B/24L` vs `21B/5L`). |
| **Supervisory Agents** | `agents/state.py`, `agents/channel_analyst.py`, `agents/prediction_analyst.py`, `agents/strategy_agent.py`, `agents/recovery_agent.py`, `agents/supervisor.py`, `agents/workflows.py` | 5-node deterministic LangGraph `StateGraph` (`3.26 ms` mean), decoupled from real-time control loop, `llm_in_critical_loop = False`. Expects comm snapshots only (`SupervisoryState`). |
| **Backend & Dashboard** | `backend/main.py`, `backend/api/routes.py`, `backend/schemas/api_models.py`, `backend/services/runtime_service.py`, `dashboard/src/` | FastAPI REST + `/ws/telemetry` (350 ms cadence, `RLock`-guarded, async Sionna thread with `409` duplicate guard). React + Vite + HTML5 Canvas 2D digital twin (`OverviewBar`, `DigitalTwinMap`, `ChannelCharts`, `PredictionPanel`, `ControlPanel`, `AgentPanel`, `ExperimentsPanel`). |
| **Tests** | `tests/test_*.py` | 21 passing automated tests covering simulation, leakage, models, controllers, agents, backend, and Phase 7 demo. |

---

## 2. Classification for Phase 8 ISAC Integration

### 1. Directly Reusable (As-Is or Thin Wrappers)
- `simulation/scene_utils.py`: `load_munich_scene`, `extract_building_obstacles`, `extract_2d_map_geometry`, `validate_trajectory_geometry` (reusable to ensure multi-drone target trajectories never collide with Munich buildings or each other).
- `simulation/trajectory_generator.py`: `WaypointSegment`, `TrajectorySpec`, `sample_trajectory` (reusable directly to generate independent ground-truth trajectories for multiple sensing target drones).
- `simulation/simulation_config.py`: `GnbConfig`, `LinkBudgetConfig`, `load_config` pattern (extendable with an optional `SensingConfig` dataclass without breaking existing fields).
- `controller/beam_manager.py`: `BeamCodebook` steering matrix `W` and Sionna `PlanarArray` element position alignment (reusable for RX spatial beamforming / angle scanning).
- `models/degradation_predictor.py`: `PyTorchGRUWrapper` (reusable architecture for future drone trajectory prediction once fed tracked state histories `[x, y, z, vx, vy, vz]`).
- `dashboard/src/components/DigitalTwinMap.jsx`: World-to-pixel canvas transform, Munich building polygon renderer, gNB markers, and trail plotting.

### 2. Requires Modification / Extension (Additive Only)
- `configs/default_config.json` & `simulation_config.py`: Add an optional `sensing` configuration block (target RCS type, waveform subcarriers/OFDM symbols, CFAR $P_{\text{fa}}$, EKF process/measurement noise) while preserving all existing keys.
- `backend/schemas/api_models.py`, `backend/api/routes.py`, `backend/services/runtime_service.py`: Add optional sensing snapshot fields / `/api/sensing/*` endpoints and an independent `SensingRuntimeService` (or optional `sensing` sub-object in `/api/snapshot`) so comm-only mode still works if sensing is disabled or fails.
- `agents/state.py` & agent nodes: Extend `SupervisoryState` with an optional `sensing_snapshot` field so `ChannelAnalyst` / `NetworkStrategyAgent` / `SupervisoryCoordinator` can consume validated track summaries when present.
- `dashboard/src/`: Add optional sensing overlay layers (ground truth vs. detected targets, velocity vectors, Range-Doppler heatmap panel) gated on presence of sensing telemetry.

### 3. Missing (Must Be Built New in Phase 8.1+)
- **Sensing Simulator (`sensing/target_simulator.py`):** Multi-drone `TR38901SensingTarget` / `ConstantRCSSensingTarget` scene injection, `sionna.rt.rcs.RCSSolver` + background clutter `PathSolver` execution, and ground-truth registry.
- **OFDM Radar Signal Model (`sensing/ofdm_radar.py`):** Wideband CFR-to-OFDM Range-Doppler-Angle cube synthesis (including thermal noise $N_0$, self-interference/static clutter suppression, TX/RX array steering).
- **Detection, Localization & Tracking (`sensing/detector.py`, `sensing/localizer.py`, `sensing/tracker.py`):** 2D OS/CA-CFAR detector, parabolic/subspace range-Doppler-AoA estimator, polar-to-Cartesian `(x, y, z)` localization, GNN/Hungarian data association, and Constant-Velocity Extended Kalman Filter (EKF) multi-target tracker.
- **Sensing Validation & Ground-Truth Pipeline (`sensing/evaluation.py`):** $P_d$, $P_{\text{fa}}$, Range/Position/Velocity RMSE, MOTA/IDF1/ID-switches, and leakage-free trajectory splitting.

### 4. Must Remain Untouched
- Existing Phase 2–7 simulation scripts (`dynamic_channel_simulator.py`, `dataset_generator.py`, `phase7_expanded_dataset.py`).
- All historical datasets (`datasets/dynamic_drone_channel_dataset.*`, `datasets/phase7/*`, `datasets/*baseline*`).
- All saved models and reports (`models/saved/*`, `models/phase7/*`, `controller/evaluation/*`, `controller/phase7/*`, `docs/research/*`).
- All existing REST endpoint paths/schemas and the 21 existing `pytest` tests.
