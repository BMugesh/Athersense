# Phase 12 — Repository Audit & Inventory

**Date**: 2026-12-22  
**Workspace**: `c:\Mugi\Projects\Athersense`  
**Base Commit**: `75d6d803c358f535bf559ba92019421325ff2959` (`first commit`)  
**Frozen Baseline Branch / Tag**: `phase10-0-baseline` / `phase10.0-baseline` (`1b0da995f879a1dcbbdd2637367153185abf4c66`)

---

## 1. Repository Structure & Active Subsystems

| Area | Key Modules | Role & Status |
|---|---|---|
| **Backend API (`backend/`)** | `main.py`, `api/routes.py`, `api/indoor_routes.py`, `api/research_routes.py`, `schemas/api_models.py`, `services/runtime_service.py`, `services/indoor_service.py` | FastAPI REST + `/ws/telemetry` serving UAV, Indoor Wi-Fi, and read-only Research artifacts. **Working**; Indoor service lacks full lifecycle (`start/pause/resume/stop`), WebSocket, and persistent experiment storage. |
| **Urban UAV Pipeline (`network_intelligence/`, `sensing/`, `controller/`, `agents/`)** | Phase 8.1–8.9 ISAC/GNSS/IMU/EKF/Sionna, Phase 9.2 cooperative fusion, Phase 9.3 fleet optimizer & horizon planner, Phase 9.3.3 stability/resilience, Phase 9.4 6-policy 8-scenario benchmark & 7-act demonstrator | **Working & Verified** (`61/61` SHA-256 baseline artifacts match Phase 10.1 manifest). Phase 11 standalone `domain_calibration.py` kept separate from live predictor. |
| **Indoor Wi-Fi CSI (`indoor_wifi/`)** | `contracts.py`, `environments.py`, `physics_csi.py`, `trajectories.py`, `sensing_tracking.py`, `prediction.py`, `control.py`, `benchmark.py` | Independent 5 GHz OFDM CSI simulator (5 room layouts, 3 training / 2 held-out, EKF tracking, RF & PyTorch GRU forecasting, AP/beam control). **Working**; audit identified 4 concrete scientific improvements queued for Phases 13–16 (detailed below). |
| **ML Models (`models/`)** | `model_registry.py`, `LEGACY_MODEL_STATUS.md`, `feature_engineering.py`, `degradation_predictor.py`, `saved/` (15 files), `simulation/outputs/phase8_6/phase8_6_predictors.joblib`, `simulation/outputs/phase11/phase8_6_geometric_snr_calibration.json` | Frozen Phase 4/7 legacy baselines explicitly classified (`RETIRED`, `DEPRECATED_SUPERSEDED`, `LEGACY_CLIPPED_ONLY`, `LEGACY_BASELINE`). Phase 8.6 bundle is the active UAV predictor. |
| **Frontend (`dashboard/`)** | React 19 + TypeScript 5.9 + Vite 6 + Vitest 5; 6 routes (`/`, `/uav`, `/indoor`, `/how-it-works`, `/research`, `/about`, plus `/simulations -> /uav` redirect) | **Working** (`typecheck`, `lint`, `5 files / 13 tests`, production build PASS). Strictly 2D Canvas + SVG (no Three.js/WebGL). |
| **Datasets (`datasets/`, `simulation/outputs/phase8_6/`)** | `dynamic_drone_channel_dataset.csv` (424 rows), `phase7/expanded_dynamic_dataset.csv` (616 rows), `phase8_6/propagation_phase8_6_dataset.csv` (1,033 rows), `phase8/ground_truth/phase8_1_ground_truth.csv` (149 rows), `static_channel_baseline.csv` (2 rows) | **Clean**: `0` exact duplicate rows, `0` train/eval trajectory overlaps. |
| **Tests (`tests/`, `dashboard/src/test/`)** | 243 collected backend `pytest` tests + 13 frontend `vitest` tests | Baseline execution recorded in `PHASE_12_TEST_RESULTS.json`. |
| **Documentation & Reports** | `README.md`, `docs/` (Phase 7–9.4), `PHASE_10_1_FINAL_REPORT.md`, `PHASE_10_2_FINAL_REPORT.md`, `audit_2026_12_15/` | Comprehensive prior evidence preserved untouched. |

---

## 2. Environment & Toolchain

- **Active Conda Python**: `C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe` (`Python 3.11.18`)
- **System Python**: `Python 3.13.9` (not used for Sionna/PyTorch RT tests)
- **Node.js / npm**: `v24.12.0` / `11.6.2`
- **Secret Scan**: `0` hits across all modified and untracked source/config/report files; no `.env` or credential files present.

---

## 3. Git Working Tree Status (Pre-Commit Audit)

- Total porcelain entries: `157` (`106` untracked files totaling `9,574,049` bytes, mostly Phase 9.4 JSON benchmark outputs ~8.3 MB and Phase 10–11 frontend/indoor modules).
- Deletions reflect the intentional Phase 10.1 migration from the legacy 3D Three.js frontend to the strictly 2D dual-domain React frontend (`dashboard/src/simulation/*`, `Simulation3DView.tsx`, old 3-page layout).
- `.gitignore` properly excludes `__pycache__/`, `*.py[cod]`, `.pytest_cache/`, `node_modules/`, `dashboard/dist/`, `.env*`, `.DS_Store`, `Thumbs.db`.
- Notice `simulation/outputs/phase10_1/baseline_manifest.json` previously hashed 3 `dashboard/dist/*` files which naturally changed on Vite rebuild; all **61/61 scientific artifacts** (`models/saved/`, `datasets/`, `simulation/outputs/phase8_6/`, `simulation/outputs/phase9_4/`) match their exact SHA-256 hashes.

---

## 4. Scientific & Engineering Issues Discovered During Audit (Queued for Phases 13–16)

1. **Indoor Forecasting Feature Leakage (`indoor_wifi/prediction.py:267`)**: `snr_delta_1 = last_valid_snr - snr_hist[-1]` subtracts the previous tick's noiseless `gt_snr` instead of the previous tick's observed noisy `obs_snr`. Fix scheduled in **Phase 14**.
2. **Indoor Control Horizon Hardcoding (`indoor_wifi/control.py:159,195`)**: `optimize_indoor_candidates` hardcodes `horizon_s = 0.5` s instead of accepting the configured horizon (`0.25 / 0.5 / 1.0` s). Fix scheduled in **Phase 13**.
3. **Indoor Doppler Reflection Segment (`indoor_wifi/physics_csi.py:327`)**: Moving-human Doppler perturbation inspects only `p.segments[0]`, omitting the second bounce segment on specular reflected paths. Fix scheduled in **Phase 13**.
4. **Indoor Seed Determinism (`indoor_wifi/prediction.py:220`, `benchmark.py:161`)**: Uses Python's salted `hash(...)` rather than a process-stable digest (`zlib.crc32`). Fix scheduled in **Phase 13**.
5. **Indoor Live Ground-Truth Isolation (`backend/services/indoor_service.py:518`)**: Passes `cur_actors_for_obs_snr=actors` (GT actor positions) to `optimize_indoor_candidates` instead of EKF-tracked estimates/observed link SNR. Fix scheduled in **Phase 16**.
6. **Indoor Benchmark Adverse Regime Gap (`indoor_wifi/benchmark.py`)**: Baseline room SNR is 31–59 dB with `outage_snr_db = 5.0` and `REACTIVE` threshold `14.0` dB, so `STATIC == REACTIVE`, `PDR ≈ 1.0`, and `fairness = 1.0` across all policies. Fix scheduled in **Phase 13 & 15**.
7. **Indoor Lifecycle & Experiment Persistence (`backend/api/indoor_routes.py`, `backend/services/`)**: Missing `start/pause/resume/stop`, `/ws/indoor`, and persistent experiment storage endpoints. Scheduled in **Phase 16**.
8. **Legacy `los_to_nlos` Runtime Warning**: `backend/services/runtime_service.py:149` still loads legacy Phase 4 `los_to_nlos` for historical replay compatibility, triggering a `DeprecationWarning` from `models/model_registry.py`. Preserved intentionally with explicit documentation.
9. **Phase 8.6 Small `heldout_test` Split**: `simulation/outputs/phase8_6/dataset_manifest.json` reports `heldout_test = 17` rows (while `dyn_test = 320`, `val = 135`, `train = 561`). Disclosed transparently and evaluated carefully in **Phase 14**.

---

## 5. Missing-Value & Integrity Summary (Datasets)

- `datasets/dynamic_drone_channel_dataset.csv`: 424 rows, 0 missing, 0 duplicates, 0 train/eval overlap.
- `datasets/phase7/expanded_dynamic_dataset.csv`: 616 rows, 0 missing, 0 duplicates, 0 train/eval overlap.
- `simulation/outputs/phase8_6/propagation_phase8_6_dataset.csv`: 1,033 rows, 0 duplicates, 0 train/eval overlap; missing values are structural (`geom_obstruction_dist_m`: 690 when no obstacle intersects ray; `prev_*` / `*_4` history features: 55 at trajectory start ticks; `target_rf_*`: 28 `geometric_only_no_rf_label` rows; `min_reflection_excess_delay_ns`: 23 when no reflection exists).
- `datasets/phase8/ground_truth/phase8_1_ground_truth.csv`: 149 rows, 0 duplicates, 0 train/eval overlap; `gt_obstruction_distance_m`: 143 missing when unobstructed.
- `datasets/static_channel_baseline.csv`: 2 rows, 0 missing, 0 duplicates.
