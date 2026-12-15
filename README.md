# AetherSense

**An Agentic AI Framework for 6G Integrated Sensing, Predictive Network Control and Self-Healing Digital Twins**

AetherSense is an integrated research prototype combining NVIDIA Sionna RT 28 GHz urban ray tracing, dynamic drone mobility simulation, causal machine learning channel forecasting, deterministic predictive beam/link control, a 5-agent LangGraph supervisory workflow, a FastAPI REST/WebSocket backend, and a React + HTML5 Canvas 2D Digital Twin dashboard.

> **Research Scope**: AetherSense is a ray-tracing simulation and algorithmic prototype. It does not claim real-world RF hardware validation, certified UAV flight safety, or full 3GPP compliance.

---

## Project Structure

- `configs/default_config.json` — Central configuration for Munich scene, dual gNBs, 16-beam codebook, link-budget abstraction, ML horizons, and controller hysteresis.
- `simulation/` — Phase 1–2 historical scripts (preserved) plus Phase 2 audit (`resolve_phase2_discrepancies.py`) and Phase 3 dynamic trajectory engine, Doppler vs. geometry analyzer, multi-antenna feature extractor, and batched GPU simulator.
- `datasets/` — Historical static datasets (preserved) plus `dynamic_drone_channel_dataset.csv`, `dynamic_drone_channel_dataset.npz`, and `dataset_quality_report.json`.
- `models/` — Causal zero-leakage feature engineering, 5 model families (Persistence, Logistic/Ridge, Random Forest, HistGradientBoosting, PyTorch GRU), training/evaluation pipelines, and saved artifacts.
- `controller/` — 16-beam steering codebook, link state manager (dwell/cooldown/hysteresis), deterministic `PredictiveController`, `ReactiveController`, `NoInterventionBaseline`, and evaluation suite.
- `agents/` — 5-agent LangGraph supervisory workflow (`ChannelAnalyst`, `PredictionAnalyst`, `NetworkStrategyAgent`, `MonitoringRecoveryAgent`, `SupervisoryCoordinator`) running locally without mandatory external API keys.
- `backend/` — FastAPI REST & WebSocket (`/ws/telemetry`) backend decoupled from asynchronous Sionna simulation jobs.
- `dashboard/` — React + Vite + HTML5 Canvas 2D Digital Twin UI.
- `tests/` — `pytest` unit and end-to-end integration tests.
- `docs/` — Architecture, simulation methodology, dataset, model evaluation, controller evaluation, and scientific limitations.

---

## Reproducible Execution (`aethersense-rt` Conda environment)

```powershell
# 1. Run end-to-end pipeline (Phase 2 audit, ML training, Controller evaluation, Agent verification)
#    Use --mode smoke (fast) or --mode full; add --skip-sim to reuse datasets/dynamic_drone_channel_dataset.csv
C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe run_aethersense.py pipeline --mode full --skip-sim

# 2. To regenerate the full Sionna RT dynamic dataset from scratch (uses GPU batching & trajectory caching):
C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe simulation\dataset_generator.py --mode full

# 3. Run automated unit & integration tests
C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe -m pytest -v

# 4. Build frontend (if modified) and start FastAPI backend + Digital Twin UI on http://127.0.0.1:8000
Push-Location dashboard; npm run build; Pop-Location
C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe run_aethersense.py serve --host 127.0.0.1 --port 8000
```

For Vite hot-reload frontend development alongside the backend, run `npm run dev` inside `dashboard/` (`http://localhost:5173`, proxying `/api` and `/ws` to port `8000`).
