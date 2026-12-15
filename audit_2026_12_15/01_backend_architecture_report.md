# 01. AetherSense Backend Architecture Verification Report

**Audit Date:** 2026-12-15  
**Scope:** Backend subsystems, information flow, historical phases, disconnected modules, duplicates, placeholders, and unused models (excluding frontend/dashboard/CSS/UI).  
**Overall Architecture Status:** `PARTIAL`

---

## 1. End-to-End Information Flow Architecture

AetherSense is structured as a multi-phase research and engineering stack centered on a Munich 28 GHz UAV urban wireless digital twin (`configs/default_config.json`: 28 GHz, 100 MHz bandwidth, 64 subcarriers, `dt_s = 0.25 s`, `gNB_primary` at `[8.5, 21.0, 27.0]`, `gNB_backup` at `[-45.0, 105.0, 28.0]`, 4x4 planar arrays). In practice, three distinct runtime paths operate concurrently across the backend:

```text
[PATH A: PAIRED_CACHE_LIVE (DigitalTwinSession + ClosedLoop + Recovery)]
  Offline Sionna RT Cache (.pkl/.npz) + FaultInjector
     --> HardenedDualNodeDsp (OFDM Radar) + HardenedMultiSensorTracker (EKF + CI)
     --> MultiPrismBuildingModel + GeometricVisibilityKernel + ReflectionKernel (3D Mesh)
     --> [Split 1] Stage 8.4 ml_forecast  [DEFECT: deg_prob * 0.0, out_prob = 0.0, pred_snr = cur_snr]
            --> ClosedLoopOrchestrator / AdaptiveDecisionEngine
     --> [Split 2] CausalPropagationPredictor (p86_feats) [DEFECT: nearest_building/facade_dist = 15.0m]
            --> AutonomousRecoveryController + SafetyGate + CounterfactualVerifier
            --> AetherSenseRuntimeService Snapshot / FastAPI & WebSocket API

[PATH B: INTERACTIVE_GEOMETRIC_TWIN (DigitalTwinSession)]
  User Waypoint/Speed Commands --> Kinematic UAV Update
     --> MultiPrismBuildingModel (Geometric LoS/NLoS + Analytical FSPL)
     --> LiveSionnaRunner (On-demand /api/twin/verify async single-point GPU RT probe)
     --> [DEFECT: No radar sensing, no AI inference (predictions=None), no decisions (decisions=None)]

[PATH C: MULTI_DRONE_NETWORK (Phase 8.8 MultiDroneNetworkSession)]
  Multi-UAV Kinematics (3 gNBs) --> CovarianceAwareMultiNodeFusion (Analytical FSPL-18dB + Gaussian noise)
     --> CoordinatedResourceAllocator  [DEFECT: Reads truth_entities instead of fused_tracks]
     --> Deterministic Multi-UAV Beam/gNB Allocation + Snapshot Telemetry
```

---

## 2. Backend Module & Subsystem Inventory

| Subsystem | Primary Modules / Entrypoints | Intended Purpose | Verified Runtime Status | Verdict |
| :--- | :--- | :--- | :--- | :--- |
| **Offline RT Simulation & Dataset Pipeline** | `simulation/dynamic_channel_simulator.py`, `channel_feature_extractor.py`, `dataset_generator.py`, `phase7_expanded_dataset.py`, `scene_utils.py` | 28 GHz Sionna RT `PathSolver` & `RCSSolver` dataset generation on Munich scene | Generates Phase 1–3, Phase 7, Phase 8.1, and cached Phase 8.3.1/8.4 `.csv/.npz/.pkl` artifacts | `PASS` |
| **Phase 4/7 Predictive ML Stack** | `models/feature_engineering.py`, `degradation_predictor.py`, `model_registry.py`, `training/train_predictors.py`, `phase7_benchmark.py` | Causal 48-feature & 29x4 sequence forecasting (`h=250ms` primary) | Trained models exist in `models/saved/`; weak pre-event lead time & regression OOD instability | `PARTIAL` |
| **Phase 5/7 Link Controllers** | `controller/predictive_controller.py`, `reactive_controller.py` | Cost-aware beam/gNB switching vs reactive/no-intervention baselines | Hysteresis/dwell/cooldown execute; Phase 7 ML errors trigger excess switches vs reactive | `PARTIAL` |
| **Phase 8.1–8.3.1 ISAC Radar DSP & Tracking** | `sensing/sensing_simulator.py`, `dsp/`, `detection/cfar.py`, `localization/aoa_estimator.py`, `fusion/track_fusion.py`, `phase8_3_1/hardened_*` | Dual-node monostatic+bistatic OFDM radar DSP (OS-CFAR, Bartlett/2D-MUSIC, EKF+CI) | Verified on cached Sionna `RCSSolver` frames (`2.3866 m` pos RMSE); 3-frame init delay | `PASS` (on cached RT) / `PARTIAL` (no hardware RF) |
| **Phase 8.4 Closed-Loop Orchestrator** | `network_intelligence/phase8_4/orchestrator.py`, `decision_engine.py`, `state_estimator.py`, `safety_and_verification.py` | 7-stage RF/sensing/ML orchestration (`StateEstimator` -> `AdaptiveDecisionEngine`) | Runs inside `DigitalTwinSession`, but receives poisoned zeroed ML probs | `PARTIAL` |
| **Phase 8.5 Digital Twin & 3D Geometry** | `network_intelligence/phase8_5/geometry/*`, `adapters/*`, `session/digital_twin_session.py`, `verification/sionna_verification_service.py` | 3D Munich mesh visibility (`8,366` facades), reflection probing, fault injection, async Sionna probe | GPU Sionna live probe runs (`~5.73s` warm); twin wires broken features & lacks interactive AI | `PARTIAL` |
| **Phase 8.6 Causal ML & Autonomous Recovery** | `network_intelligence/phase8_6/predictive_models.py`, `safety_gate.py`, `recovery_controller.py`, `counterfactual_verifier.py` | 1.0s ahead blockage/degradation/outage/SNR/LQ prediction + deterministic recovery + counterfactual verification | Strong offline metrics (`0.9838` blk F1); empty-dict silent median imputation & in-sample threshold tuning | `PARTIAL` |
| **Phase 8.8 Multi-Drone Network** | `network_intelligence/phase8_8/multi_drone_network.py`, `multi_node_isac.py`, `resource_coordinator.py` | 3-gNB, multi-UAV covariance-aware fusion & congestion-aware resource allocation | Congestion offload works (`max_load` 3->2), but uses `truth_entities` and analytical formula instead of Sionna RT | `PARTIAL` |
| **LangGraph Supervisory Agents** | `agents/channel_analyst.py`, `sensing_agent.py`, `prediction_analyst.py`, `strategy_agent.py`, `recovery_agent.py`, `coordinator.py`, `supervisor.py`, `workflows.py` | 3-level hierarchical adjudication and fault isolation | Deterministic rule-based `StateGraph` (`llm_in_critical_loop = False`); fault isolation verified | `PASS` (deterministic) |
| **FastAPI & WebSocket Backend** | `backend/main.py`, `backend/api/routes.py`, `backend/schemas/api_models.py`, `backend/services/runtime_service.py` | Thread-safe REST & WS telemetry control plane | Routes operational; wildcard CORS, no auth, two unmerged state loops (`TwinRuntimeAdapter` + legacy simulator) | `PARTIAL` |

---

## 3. Critical Architectural Findings: Disconnects, Duplicates, Placeholders & Dead Models

| Finding ID | Type | Exact Location | Technical Description & Impact |
| :--- | :--- | :--- | :--- |
| **ARCH-01** | **Broken Integration (ML Poisoning)** | `network_intelligence/phase8_5/session/digital_twin_session.py#L935-L942` | `_build_staged_tick` multiplies `p86_pred["degradation_prob"]` by **`0.0`**, hardcodes `out_prob: 0.0`, sets `pred_snr_db` to current `primary_snr_db`, and still labels `"provenance": "phase8_6_causal_ml"`. Meanwhile lines `893-919` pass hardcoded `15.0` for `nearest_building_dist_m` and `nearest_facade_dist_m`, `0.0` for `accel_mps2` and `visibility_transition_rate_hz`, and `None` for `prev_doppler_hz` and `prev_backup_los`. |
| **ARCH-02** | **Duplicate Decision Loops** | `network_intelligence/phase8_5/session/digital_twin_session.py#L940-L1050` | `DigitalTwinSession.PAIRED_CACHE_LIVE` executes BOTH Phase 8.4 `ClosedLoopOrchestrator` (fed zeroed ML probs) AND Phase 8.6 `AutonomousRecoveryController` (fed real `p86_pred`) on every tick. |
| **ARCH-03** | **Incomplete Integration (Interactive Twin)** | `network_intelligence/phase8_5/session/digital_twin_session.py#L1070-L1143` | `INTERACTIVE_GEOMETRIC_TWIN` computes geometric LoS and FSPL only: `comm_available=False`, `radar_available=False`, `predictions.phase8_6_forecast=None`, `decisions.selected_action=None`. Moving a drone interactively does NOT trigger radar, AI prediction, or link decisions. |
| **ARCH-04** | **Broken Key Name (Delay Spread Zeroed)** | `network_intelligence/phase8_5/verification/sionna_verification_service.py#L225-L227` | Live Sionna single-point verification reads `primary_feats.get("delay_spread_ns", 0.0)` and `backup_feats.get("delay_spread_ns", 0.0)`, whereas `extract_link_features_for_receiver` returns `"rms_delay_spread_ns"`. Every live verification probe therefore reports `primary_delay_spread_ns=0.0` and `backup_delay_spread_ns=0.0`. |
| **ARCH-05** | **Bypassed Sensing in Multi-Drone Allocator** | `network_intelligence/phase8_8/multi_drone_network.py#L217-L222` | `CoordinatedResourceAllocator.allocate_coordinated(...)` receives `entities=truth_entities` rather than EKF `fused_tracks`, bypassing the `CovarianceAwareMultiNodeFusion` sensing output except for `track_uncertainties`. |
| **ARCH-06** | **Misspelled Feature Keys in Benchmark Script** | `network_intelligence/phase8_9/stress_and_benchmarks.py#L231-L248` | Passes `"backup_snr_db"`, `"drone_speed_mps"`, `"drone_altitude_m"`, `"tx_dist_m"` instead of `"prev_backup_snr_db"`, `"speed_mps"`, `"altitude_m"`, `"distance_to_gnb_m"`. Verified in `evidence_02` to shift `predicted_snr_db` by up to `5.059 dB`. |
| **ARCH-07** | **Unused / Broken AI Models** | `sensing/prediction/trajectory_predictor.py`; `models/saved/future_delay_spread_ns_pytorch_gru.pt` | (1) `GruTrajectoryPredictor` has zero `.pt` weights in the repo (`gru_used_in_runtime = false`); only `KalmanRolloutPredictor` runs. (2) `future_delay_spread_ns_pytorch_gru.pt` achieves negative R² (`-0.4738` Phase 3, `-0.6938` Phase 7) and is excluded by `AetherSenseRuntimeService`. |
| **ARCH-08** | **Zero-LLM "Agentic" Layer** | `agents/*.py` | Despite using `langgraph`, `llm_in_critical_loop = False` everywhere: all 5 specialist agents, coordinator, and supervisor are purely deterministic `if/else` Python heuristics. |
| **ARCH-09** | **No Auth / Open CORS** | `backend/main.py`, `backend/api/routes.py` | All REST/WebSocket control endpoints (`/api/simulation/*`, `/api/twin/*`, `/api/network/multi/*`) lack authentication, rate limits, or role checks, and `allow_origins=["*"]` is enabled. |
