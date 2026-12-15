# AetherSense Phase 7 — Repository & Scientific Audit Report

**Audit Date:** 2026-12-13  
**Scope:** Full inspection of `simulation/`, `models/`, `controller/`, `agents/`, `backend/`, `dashboard/`, `datasets/`, and `tests/`.  
**Baseline Test Status:** All 12 existing `pytest` tests pass in `aethersense-rt` (Python 3.11.18, Sionna RT 2.2.1, Mitsuba 3.9.1, RTX 4050 6 GB).

---

## 1. Verification of Historical Phase 2–6 Claims

| Claimed Result | Verified in Repo? | Notes |
| :--- | :--- | :--- |
| Phase 3: 8 trajectories, 424 samples (5 train / 1 val / 2 test), 0 dup timestamps, 0 ordering errors | **Yes** | Confirmed in `datasets/dataset_quality_report.json` and `dynamic_drone_channel_dataset.csv`. |
| Phase 4 (+250 ms): Degradation RF F1=0.9615, AUC=0.9952; GRU F1=0.9714? | **Partially** | Confirmed in `models/saved/evaluation_report.json`: RF F1=0.9615, AUC=0.9952; **GRU F1=0.9623, AUC=0.9959** (HGB F1=0.9709). Note: Persistence baseline itself achieves F1=0.9615. |
| Phase 4 (+250 ms): Outage RF F1=0.7353, Recall=0.8929, AUC=0.9507 | **Yes** | Confirmed. However, **Persistence achieves F1=0.8214**, outperforming RF, LR, HGB, and GRU on F1. |
| Phase 4 (+250 ms): Link-quality Ridge MAE=0.0418, RMSE=0.0680, R²=0.9106 | **Yes** | Confirmed. Persistence MAE=0.0304, RMSE=0.0715, R²=0.9012. |
| Phase 4 (+250 ms): Future SNR Ridge MAE=2.1965 dB, RMSE=3.4294 dB | **Yes** | Confirmed. Persistence MAE=1.4175 dB, RMSE=3.3230 dB, R²=0.9160 (beats ML). |
| Phase 4 (+250 ms): Future delay-spread GRU MAE=40.47 ns, RMSE=55.71 ns, R²=-0.4738 | **Yes** | Confirmed. Caused by unstandardized nanosecond regression targets in PyTorch GRU. |
| Phase 5 (106 steps): No-intervention 6.00s / 11.73 dB / 297.91 Mbps; Reactive 0.50s / 17.28 dB / 425.63 Mbps; Predictive 0.50s / 17.95 dB / 439.18 Mbps | **Yes** | Confirmed in `controller/evaluation/controller_evaluation_report.json`. |
| Phase 5: Controller latency 0.231 ms | **Clarified** | `docs/controller_evaluation.md` states `0.231 ms`; JSON report records `0.031 ms`. Both measure **only** `PredictiveController.step()` decision logic, excluding feature extraction and ML inference. |
| Phase 6: 5-agent LangGraph workflow, FastAPI + WS, React + Vite dashboard, 12 tests | **Yes** | Confirmed. Dashboard uses real backend telemetry and distinguishes live Sionna jobs from dataset replay. |

---

## 2. Audit Findings

### Major Findings

1. **AUDIT-001 — Persistence Baseline Dominance at +250 ms & Unstandardized GRU Targets**
   - At `dt = 0.25 s`, channel degradation and outage states are strongly autocorrelated over 1 step. Consequently, the persistence baseline matches or beats ML models on raw F1 for `degradation` (0.9615) and `outage` (0.8214 vs RF 0.7353), and beats ML on `future_snr_db` MAE (1.42 dB vs Ridge 2.20 dB).
   - `los_to_nlos` has only 2 positive events in the 104-window test split, making single-split F1/AUC estimates statistically fragile.
   - `pytorch_gru` fails on `future_delay_spread_ns` (`R² = -0.4738`) because targets are unstandardized (`~10–200 ns`).
   - **Action:** Standardize GRU regression targets in Phase 7, expand the dataset with diverse trajectories and transition events, and evaluate across +250 ms, +500 ms, and +1000 ms horizons.

2. **AUDIT-002 — Codebook Elevation/Zenith Angle Mismatch**
   - `configs/default_config.json` lists `elevation_angles_deg: [95.0, 115.0]`, while `DynamicChannelSimulator` and `AetherSenseRuntimeService` hardcode `zenith_angles_deg=(84.0, 96.0)`.
   - **Action:** Wire `DynamicChannelSimulator` and `AetherSenseRuntimeService` to read `config.codebook.elevation_angles_deg`, and set `default_config.json` to `[84.0, 96.0]` to match the existing Phase 3/5 NPZ artifacts consistently.

3. **AUDIT-003 — Decision-Only vs End-to-End Controller Latency**
   - `controller_evaluation.py` precomputes `build_causal_dataset()` and `predict_with_candidate()` in batch before the control loop, so `decision.latency_ms` excludes feature engineering and ML inference.
   - **Action:** Measure and report both decision-only latency and full end-to-end per-step latency separately in Phase 7.

4. **AUDIT-004 — `horizon_steps` Coupling in `projected_distance_h_m`**
   - `build_causal_dataset()` computes `projected_distance_h_m` using `horizon_steps * dt_est`. Passing `horizon_steps=1` during inference would mismatch a model trained at `horizon_steps > 1`.
   - **Action:** Support explicit `projection_horizon_steps` in `build_causal_dataset()` for causal inference.

### Moderate Findings

5. **AUDIT-005 — Switching Costs Not Deducted from Measured Evaluation Throughput/SNR**
   - `beam_switch_cost_db` and `gnb_switch_cost_db` are used in controller decision logic but not applied as actual handover interruption/loss in `controller_evaluation.py`.
   - **Action:** Add a handover-penalty sensitivity benchmark in Workstream D.

6. **AUDIT-006 — Missing Telemetry Coerced to `0.0 dB` in Agents**
   - `strategy_agent.py` and `recovery_agent.py` convert `None` `measured_snr_db` to `0.0 dB`.
   - **Action:** Handle `None` / non-finite SNR explicitly as missing telemetry.

7. **AUDIT-007 — WebSocket Auto-Reconnect & Concurrent Simulation Job Guard**
   - `dashboard/src/api/client.js` lacks WebSocket reconnection on disconnect; `runtime_service.py` does not reject concurrent `new_simulation` GPU jobs.
   - **Action:** Add bounded exponential-backoff reconnect in `client.js` and a `409`/guard for concurrent Sionna jobs in `runtime_service.py`.

8. **AUDIT-008 — Hardcoded Predictive Controller Thresholds & Asymmetric Handover Cost**
   - `PredictiveController` embeds tuned thresholds (`0.44`, `0.90`, `14.0 dB`, `1.5 dB` effective switch cost on `los_loss_warning`).
   - **Action:** Perform threshold sensitivity analysis across expanded scenarios in Workstream D7.

### Informational Findings

9. **AUDIT-009:** `degradation_label` and `outage_label` are defined on isotropic element-0 CFR, whereas controllers operate on 16-beam steered SNRs.
10. **AUDIT-010:** `validate_trajectory_geometry` validates 1.0 m clearance against modeled Munich meshes, not real-world aviation safety.
