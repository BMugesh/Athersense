# Phase 16 — Backend Architecture

**Date**: 2026-12-22

## Architecture Overview

AetherSense runs a single modular FastAPI application (`backend/main.py`) hosting three logically isolated subsystems plus static SPA serving (`dashboard/dist/`):

1. **Urban UAV 28 GHz Subsystem** (`backend/api/routes.py` → `backend/services/runtime_service.py`)
   - Manages Multi-UAV dynamic simulation, Digital Twin lifecycle sessions (`TwinRuntimeAdapter`), Recorded Sionna RT replay, Phase 9.4 7-Act demonstrator, and `/ws/telemetry` (`full` and `delta` modes).
2. **Indoor Wi-Fi 5 GHz CSI Subsystem** (`backend/api/indoor_routes.py` → `backend/services/indoor_service.py`)
   - Strictly isolated from UAV state, models, and datasets.
   - Thread-safe (`threading.Lock`) stateful runtime with explicit lifecycle FSM (`INITIALIZED` → `RUNNING` ↔ `PAUSED` → `STOPPED`), `boot_epoch`, monotonic `sequence_id`, bounded deques (`history maxlen=60`, `decision_log maxlen=60`), and `/api/indoor/ws` streaming.
   - **Zero ground-truth leakage into live control**: Operational candidate optimization receives EKF-derived `est_actors` and `tracks` exclusively (`ground_truth_accessed_in_control: false`); ground truth is isolated under `isolated_ground_truth_actors` and `coverage_grid.provenance = "GROUND_TRUTH_SIMULATION_OVERLAY"`.
3. **Research Artifacts & Persistent Experiment Store** (`backend/api/research_routes.py` → `backend/services/experiment_store.py`)
   - Serves read-only Phase 8.6 / 9.3 / 9.3.3 / 9.4 artifacts (`/api/research/uav-artifacts`) and Phase 12–15 evidence bundles (`/api/research/phase12-19`).
   - File-backed JSON experiment registry under `simulation/outputs/experiments/` with regex ID validation, path-traversal protection, domain/status whitelists, and bounded trace arrays (`MAX_TRACES = 200`).

## Safety & Operational Boundaries
- Simulation-only local server (`real_hardware: false` across all domain endpoints).
- Deterministic SafetyGate executes strictly outside LLM loops.
- Bounded memory structures prevent slow WebSocket clients or long runs from leaking RAM.
