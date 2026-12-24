# AetherSense

**Predictive, Environment-Aware Wireless Intelligence for 6G Urban UAVs & Indoor Wi-Fi Sensing**

![AetherSense Home Overview](docs/images/ui_home.png)

> **In plain English:** High-frequency wireless signals (like 6G mmWave and 5 GHz Wi-Fi) are easily blocked by buildings, walls, and moving people. Most networks wait until a connection drops—and react too late. **AetherSense** is a software-simulated research platform that *senses* the physical environment, *predicts* signal drops before they happen, and *proactively* switches beams or backup access points under strict deterministic safety rules.

> **Research Scope:** AetherSense (`1.0.0-research`) is a **ray-tracing simulation and algorithmic prototype**. It does **not** claim real-world RF hardware validation, certified UAV flight safety, or full 3GPP compliance. See [Limitations & Scope](AETHERSENSE_LIMITATIONS.md) for full details.

---

## Why AetherSense?

| Traditional Reactive Networks | AetherSense Predictive Digital Twin |
|---|---|
| Wait for SNR/signal to collapse before reacting | Forecasts signal degradation **250–1000 ms ahead** |
| Blind to physical geometry & obstacles | Uses **physics-based ray tracing** & **Wi-Fi CSI sensing** |
| Prone to ping-pong switching & outages | Enforces **deterministic dwell, cooldown, and hysteresis** safety gates |
| Black-box decisions | **Auditable timeline** + offline 5-agent supervisory explanations |

---

## Two Wireless Domains in One Digital Twin

AetherSense applies the same **Predict → Optimize → Adapt → Verify** loop across two independent wireless domains, each with its own physics, datasets, and validation benchmarks.

### 1. Urban 6G UAV Digital Twin (28 GHz)
Drones flying through an urban canyon (Munich 3D scene) experience sudden Line-of-Sight (LoS) blockages from buildings. AetherSense simulates 28 GHz propagation with **NVIDIA Sionna RT**, tracks UAV positions via Integrated Sensing and Communication (ISAC), forecasts link degradation, and steers a 16-beam codebook or hands over between 3 base stations (`gNB_primary`, `gNB_backup`, `gNB_east`) before an outage occurs.

| Live 2D Digital Twin Workspace (`#/uav`) | 28 GHz Urban Ray-Tracing Scenario |
|---|---|
| ![AetherSense UAV Digital Twin](docs/images/ui_uav.png) | ![Munich Urban Simulation Scenario](docs/research/figures/02_urban_simulation_scenario.png) |

### 2. Indoor 5 GHz Wi-Fi CSI Sensing & Adaptation
Without using any cameras, AetherSense analyzes simulated **Channel State Information (CSI)** across 30 OFDM subcarriers to detect human movement, estimate trajectories with an Extended Kalman Filter (EKF), and adaptively switch Wi-Fi Access Points—all while enforcing **Zero Ground-Truth (GT) leakage** in the real-time controller.

![AetherSense Indoor Wi-Fi CSI Digital Twin](docs/images/ui_indoor.png)

---

## How It Works

![AetherSense System Architecture](docs/research/figures/01_system_architecture.png)

1. **Sense & Simulate (`simulation/`, `indoor_wifi/`)**:
   - **UAV (28 GHz)**: NVIDIA Sionna RT `2.2.1` ray tracing on a Munich urban mesh with dual/triple gNBs, 4×4 planar arrays, LoS/NLoS multipath, and Doppler shifts.
   - **Indoor (5 GHz)**: Multi-AP Wi-Fi CSI amplitude/phase simulator across multiple room layouts (`SMART_OFFICE`, unseen layouts, door obstruction, AP degradation, and dense occupancy).
2. **Causal AI Forecasting (`models/`)**:
   - Strictly causal sliding-window features (zero future leakage) across 5 model families: Persistence, Logistic/Ridge Regression, Random Forest, HistGradientBoosting, and PyTorch GRU.
   - Shift-invariant **Delta-SNR** and **Causal Adaptive Conformal Inference (ACI)** maintain calibrated uncertainty even when rooms or interference levels change.
3. **Deterministic Safety-Gated Control (`controller/`)**:
   - **No LLM in the real-time loop.** Beam steering and handover decisions are executed deterministically by `PredictiveController` with hard dwell time, cooldown, hysteresis, and safety-gate checks.
4. **Supervisory Agents & Research Dashboard (`agents/`, `backend/`, `dashboard/`)**:
   - A 5-agent **LangGraph** workflow (`ChannelAnalyst`, `PredictionAnalyst`, `NetworkStrategyAgent`, `MonitoringRecoveryAgent`, `SupervisoryCoordinator`) runs locally without mandatory external API keys to explain events and recommend recovery strategies.
   - A **FastAPI + WebSocket** backend streams live telemetry to the **React + Vite + HTML5 Canvas** dashboard, including a dedicated **Research & Validation** view (`#/research`).

| Multi-Horizon Model Comparison | Predictive vs. Reactive SNR Control |
|---|---|
| ![Model Comparison](docs/research/figures/09_model_comparison.png) | ![Predictive vs Reactive SNR](docs/research/figures/14_predictive_vs_reactive_snr.png) |

![AetherSense Research and Validation View](docs/images/ui_research.png)

---

## Key Verified Results (Simulation-Only)

- **UAV Predictive Control**: Eliminates or drastically shortens blockage-induced outages compared to reactive and no-intervention baselines across paired urban trajectories.
- **Unseen-Layout Indoor Generalization**: Shift-invariant Delta-SNR models reduce prediction MAE from `11.14 dB` to `1.86 dB` under `-82 dBm` interference.
- **Calibrated Uncertainty Under Shift**: `delta_rf_causal_aci` maintains `90.1%–90.8%` empirical coverage under room and interference shifts (where standard split-conformal collapses to `0.29%–4.31%`).
- **Multi-AP CSI Sensing**: Fusing multiple APs lifts human movement detection F1 from `0.2448` to `0.9008` at `51.38 dB` SNR parity (`0` outages), with robustness characterized across noise, dropout, geometry, and sync skew in [Phase 24 Multi-AP Robustness Report](PHASE_24_MULTIP_AP_CSI_ROBUSTNESS_REPORT.md).

---

## Quick Start

### Prerequisites
- **Python 3.11** (tested with `3.11.18` in Conda/venv)
- **Node.js 20+** and `npm` (only needed if rebuilding the frontend; pre-built assets are included in `dashboard/dist` if built locally)

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Launch the Digital Twin UI & Backend
```bash
# Build the frontend (if not already built)
cd dashboard && npm ci && npm run build && cd ..

# Start FastAPI backend + Digital Twin dashboard
python run_aethersense.py serve --host 127.0.0.1 --port 8000
```
Open **`http://127.0.0.1:8000`** in your browser to explore:
- **Home (`#/`)** — Guided overview & domain selector
- **UAV Digital Twin (`#/uav`)** — Live 28 GHz urban drone simulation & replay
- **Indoor Intelligence (`#/indoor`)** — Live 5 GHz Wi-Fi CSI sensing & zero-GT control
- **Research & Validation (`#/research`)** — Full benchmark tables & Phase 12–21 evidence

*(For frontend hot-reload development, run `npm run dev` inside `dashboard/` at `http://localhost:5173`, which proxies `/api` and `/ws` to port `8000`.)*

### 3. Run the Reproducible Pipeline & Tests
```bash
# Run end-to-end pipeline (reuses cached Sionna dataset via --skip-sim)
python run_aethersense.py pipeline --mode full --skip-sim

# Run backend & integration test suite
python -m pytest -v

# Run frontend typecheck, lint, and unit tests
cd dashboard && npm run typecheck && npm run lint && npm test
```

For full clean-start reproduction instructions, see [AETHERSENSE_REPRODUCIBILITY_GUIDE.md](AETHERSENSE_REPRODUCIBILITY_GUIDE.md).

---

## Repository Structure

```text
Athersense/
├── configs/                 # Central scene, gNB, codebook, ML, and controller configs
├── simulation/              # Sionna RT 28 GHz engine, trajectory generator, Phase 24 robustness scripts
├── indoor_wifi/             # 5 GHz Wi-Fi CSI simulator, EKF tracker, zero-GT adaptive controller
├── datasets/                # Cached dynamic UAV channel datasets, manifests, and quality reports
├── models/                  # Causal feature engineering, 5 ML/DL model families, saved artifacts
├── controller/              # 16-beam steering codebook, Predictive/Reactive controllers, safety gates
├── agents/                  # 5-agent offline LangGraph supervisory workflow
├── backend/                 # FastAPI REST & WebSocket telemetry server + experiment store
├── dashboard/               # React + Vite + TypeScript + HTML5 Canvas 2D Digital Twin UI
├── tests/                   # Pytest unit, isolation, hash-integrity, and E2E integration tests
├── docs/                    # Architecture, methodology, evaluation docs, and README figures
└── AETHERSENSE_*.md         # Release notes, limitations, reproducibility guide & acceptance report
```

---

## Documentation & Release Reports

- [System Architecture](docs/architecture.md)
- [Simulation Methodology](docs/simulation_methodology.md)
- [Model Evaluation](docs/model_evaluation.md)
- [Controller Evaluation](docs/controller_evaluation.md)
- [Reproducibility Guide](AETHERSENSE_REPRODUCIBILITY_GUIDE.md)
- [Release Notes (`1.0.0-research`)](AETHERSENSE_RELEASE_NOTES.md)
- [Limitations & Scope](AETHERSENSE_LIMITATIONS.md)
- [Final Acceptance Report (Phases 19–24)](AETHERSENSE_PHASE_19_24_FINAL_ACCEPTANCE_REPORT.md)
