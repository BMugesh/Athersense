# AetherSense System Architecture

AetherSense is a modular research prototype implementing an end-to-end 6G predictive wireless network intelligence loop and interactive 2D digital twin.

## Integrated Pipeline

```
URBAN ENVIRONMENT (Munich Scene, 28 GHz)
       |
       v
SIONNA RT PROPAGATION ENGINE (simulation/dynamic_channel_simulator.py)
       |  - Dual gNB support (gNB_primary, gNB_backup)
       |  - 4x4 PlanarArray with synthetic_array=True
       |  - Dedicated LoS verification (max_depth=0) + Multipath/Diffraction (max_depth=2)
       v
DYNAMIC CHANNEL FEATURE EXTRACTION (simulation/channel_feature_extractor.py)
       |  - CIR/CFR extraction, RMS delay spread, Doppler metrics
       |  - 16-beam codebook evaluation on multi-antenna CFR
       |  - Documented link-budget SNR/RSSI proxy abstraction
       v
TIME-SERIES DATASET GENERATION (simulation/dataset_generator.py)
       |  - 8 validated urban drone trajectories (train / val / test splits)
       |  - CSV + compressed NPZ + quality report + 2D building footprints
       v
AI CHANNEL PREDICTION ENGINE (models/)
       |  - Strictly causal sliding-window feature builder (zero future leakage)
       |  - Persistence, Logistic/Ridge, Random Forest, HistGradientBoosting, PyTorch GRU
       |  - Multi-task & multi-horizon forecasting (degradation, outage, link quality, LoS loss, SNR, delay spread)
       v
PREDICTIVE NETWORK CONTROLLER (controller/)
       |  - Deterministic control loop (LLM excluded from real-time decisions)
       |  - 16-beam codebook steering + primary/backup gNB handover
       |  - Dwell time, cooldown, hysteresis, switching-cost checks, safety fallback
       v
SUPERVISORY AGENTIC AI (agents/)
       |  - 5-agent LangGraph StateGraph (Channel, Prediction, Strategy, Recovery, Coordinator)
       |  - Runs offline/locally with zero mandatory API keys
       v
BACKEND API (backend/)
       |  - FastAPI REST + WebSocket /ws/telemetry
       |  - Asynchronous background Sionna job runner decoupled from HTTP handlers
       v
INTERACTIVE 2D DIGITAL TWIN DASHBOARD (dashboard/)
       - React + HTML5 Canvas 2D map, live/replay charts, prediction, control & agent panels
```

## Key Architectural Principles

1. **Separation of Control Authority**: Real-time beam selection and handover are executed solely by deterministic algorithms (`PredictiveController`, `ReactiveController`) with hard dwell/cooldown/hysteresis constraints. The LangGraph multi-agent system operates strictly in a supervisory, analytical, and advisory role.
2. **Causal Integrity**: Feature construction in `models/feature_engineering.py` enforces strict causal windowing (`<= t` predicting `t + h`), train-only scaler/imputer fitting (`CausalPreprocessor`), and trajectory-grouped splitting (`train`, `val`, `test`).
3. **Physical Traceability**: Beam-domain evaluations in Phase 5 do not fabricate synthetic gains; all 16 beam SNRs are computed directly from Sionna RT complex multi-antenna frequency responses (`Paths.cfr()`).
