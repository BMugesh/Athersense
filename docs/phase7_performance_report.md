# AetherSense Phase 7 — Performance & Latency Report

## 1. Measured Component Latencies (RTX 4050 6 GB, Python 3.11)

| Component | Mean Latency | Notes |
| :--- | :---: | :--- |
| **Sionna RT Full Trajectory Simulation** | `17.26 – 36.09 s` per trajectory | 31–59 steps @ `dt=0.25 s` (~0.55–0.61 s/step) on RTX 4050 |
| **Causal Feature Extraction (`build_causal_dataset` + scaling)** | `0.9366 ms / step` | Includes rolling window & kinematic projection |
| **Multi-Task ML Inference (5 models)** | `0.3611 ms / step` | Degradation, Outage, Link Quality, LoS-to-NLoS, Future SNR |
| **Predictive Controller Decision (`PredictiveController.step`)** | `0.0241 ms / step` | p95 = `0.0455 ms` |
| **Reactive Controller Decision (`ReactiveController.step`)** | `0.0152 ms / step` | p95 = `0.0115 ms` |
| **End-to-End Control Step (FE + ML + Decision)** | **`1.3218 ms / step`** | Well within `250 ms` (`dt=0.25 s`) real-time budget |
| **LangGraph 5-Agent Supervisory Workflow** | `3.259 ms / run` | Decoupled from fast control loop |
| **FastAPI `/api/snapshot` REST** | `8.871 ms` | Full state serialization |
| **Backend Process RSS Memory** | `356.56 MB` | With loaded datasets, models, and FastAPI app |

## 2. Key Clarification vs. Phase 5 Report
Phase 5 reported `0.231 ms` (or `0.031 ms` in JSON) controller latency, which measured **only** `PredictiveController.step()`. When causal feature extraction (`0.937 ms`) and 5-model ML inference (`0.361 ms`) are included, total per-step latency is **`1.322 ms`**, still >180x faster than the 250 ms control interval.
