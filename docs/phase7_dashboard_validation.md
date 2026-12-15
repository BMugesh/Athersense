# AetherSense Phase 7 — Dashboard Integration Validation

## 1. Component-to-Data-Source Audit

| Dashboard Component | Backend Source | Verification |
| :--- | :--- | :--- |
| `OverviewBar.jsx` | `snapshot.simulation`, `drone`, `channel`, `prediction`, `controller` | Explicitly displays `LIVE SIONNA JOB` vs `DATASET REPLAY` via `simulation.is_live_simulation`. |
| `DigitalTwinMap.jsx` | `/api/map/geometry`, `/api/trajectories`, `snapshot.history`, `drone`, `controller` | Renders real Munich building polygons from `munich_2d_map.json`, gNB coordinates, LoS/NLoS trail, and serving beam azimuth. |
| `ChannelCharts.jsx` | `snapshot.history` | Plots real Sionna SNR, delay spread, and predictive vs reactive vs baseline SNR traces. |
| `PredictionPanel.jsx` | `snapshot.prediction` | Displays real ML probabilities (`degradation_prob`, `outage_prob`, `los_to_nlos_prob`), horizon, model name, and feature drivers. |
| `ControlPanel.jsx` | `snapshot.controller`, `decisions`, `events` | Shows 16-beam SNRs, serving gNB/beam, switch counts, and decision reasons. |
| `AgentPanel.jsx` | `snapshot.agents` | Renders all 5 LangGraph agent summaries and supervisory alert tier (`GREEN`/`AMBER`/`RED`). |
| `ExperimentsPanel.jsx` | `/api/experiments/summary` | Displays Phase 3/4/5 historical evaluation artifacts (`dataset_quality_report.json`, `evaluation_report.json`, `controller_evaluation_report.json`). |

## 2. Build & Integrity Verification
- `npm run build` (`vite build`) completed in `1.03 s` with 0 errors (`dist/assets/index-cV65rIOO.js`, `250.26 kB`).
- Zero fabricated or hardcoded telemetry in `dashboard/src/`.
