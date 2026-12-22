# AetherSense Research Edition — System Architecture

## High-Level Architecture
Single FastAPI backend (`backend/main.py`) serving three isolated subsystems plus the built React 19 + TypeScript 2D SPA (`dashboard/dist/`):

1. **Urban UAV 28 GHz Pipeline** (`backend/api/routes.py` → `backend/services/runtime_service.py`)
   - `DynamicObstacleVisibilityKernel` + cached Sionna RT trajectories + analytical 3D mesh visibility
   - Cooperative EKF + Covariance Intersection (`network_intelligence/phase9_2/`)
   - Frozen Phase 8.6 causal predictor bundle (`simulation/outputs/phase8_6/phase8_6_predictors.joblib`)
   - Phase 9.3 fleet optimizer + receding horizon planner + `DeterministicSafetyGate` + `CounterfactualVerifier`
   - Real-time stream: `WS /ws/telemetry?mode=full|delta`
2. **Indoor 5 GHz Wi-Fi CSI Pipeline** (`backend/api/indoor_routes.py` → `backend/services/indoor_service.py` → `indoor_wifi/`)
   - Strictly isolated models, layouts, physics, and state
   - Physics engine: direct + single-bounce image-source specular wall reflections, multi-segment Doppler, Fresnel human shadowing, linear-mW `interference_dbm`
   - Sensing/tracking: `CsiMovementDetector` + `MultiObjectEkfTracker`
   - Zero-GT live control: operational candidate optimizer receives EKF-derived `est_actors` only (`ground_truth_accessed_in_control: false`)
   - Lifecycle FSM: `INITIALIZED` → `RUNNING` ↔ `PAUSED` → `STOPPED` (`409 Conflict` guards)
   - Real-time stream: `WS /api/indoor/ws`
3. **Research Artifacts & Experiment Store** (`backend/api/research_routes.py` → `backend/services/experiment_store.py`)
   - Read-only Phase 8.6 / 9.3 / 9.4 / 12–21 JSON evidence endpoints
   - File-backed JSON registry (`simulation/outputs/experiments/`) conforming to `PHASE_21_EXPERIMENT_REGISTRY_SCHEMA.json`
4. **Frontend 2D Application** (`dashboard/src/`)
   - Strictly 2D Canvas + SVG (no Three.js/WebGL dependencies)
   - Routes: `/`, `/uav`, `/indoor`, `/how-it-works`, `/research`, `/about` (plus `/simulations` → `/uav`)

## Ground-Truth Isolation Boundaries
- **Operational Inputs**: Sensor observations, noisy CSI frames, EKF-derived tracks, and past-only causal feature vectors (`snr_delta_1 = obs_snr[t] - obs_snr[t-1]`).
- **Evaluation / Overlay Only**: Simulator truth entities, future labels (`t+h`), counterfactual stay evaluations, and `coverage_grid` (`provenance: "GROUND_TRUTH_SIMULATION_OVERLAY"`).
- **Automated Guards**: `tests/test_phase21_reproducibility_and_isolation.py`, `tests/test_phase16_backend_consolidation.py`, `tests/test_phase18_e2e_and_negative.py`.
