# System Architecture

AetherSense separates **real-time deterministic control** from **out-of-loop supervisory intelligence**:

1. **Simulation & Sensing Layer (`simulation/`):** Loads the Munich 3D scene (`28 GHz`, `100 MHz`, `64` subcarriers), validates 3D building clearance via Mitsuba GPU ray intersection, and computes per-step LoS, multipath CIR/CFR, Doppler, and 16-beam SNRs.
2. **Causal Feature & ML Layer (`models/`):** Extracts 48 strictly causal tabular features and 29-channel sequence windows (`history_steps = 4`) with training-only `CausalPreprocessor` scaling.
3. **Deterministic Control Layer (`controller/`):** Evaluates `NoInterventionBaseline`, `ReactiveController`, and `PredictiveController` under `min_dwell_steps = 2`, `cooldown_steps = 3`, and `hysteresis_db = 2.0 dB`.
4. **Supervisory Agent Layer (`agents/`):** Five-node LangGraph workflow (`ChannelAnalyst`, `PredictionAnalyst`, `NetworkStrategyAgent`, `MonitoringRecoveryAgent`, `SupervisoryCoordinator`) operating asynchronously/out-of-loop (`3.26 ms` mean).
5. **Digital Twin Backend & UI (`backend/`, `dashboard/`):** FastAPI REST + `/ws/telemetry` WebSocket server and React + Vite + HTML5 Canvas 2D digital twin.

![System Architecture](figures/01_system_architecture.png)
