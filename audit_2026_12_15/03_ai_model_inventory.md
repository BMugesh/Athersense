# 03. AetherSense AI Model Inventory

**Audit Date:** 2026-12-15  
**Scope:** Complete inventory of all ML/DL models vs statistical/filtering/rule-based components across the AetherSense backend.

---

## 1. Genuine Trained AI/ML Models vs Non-AI Mathematical/Rule-Based Systems

A strict boundary is drawn between **genuine trained ML/DL models** loaded from fitted checkpoints and **deterministic mathematics, Kalman filters, or rule-based heuristics**:

| Category | Components | Is it Trained AI? | Mechanism |
| :--- | :--- | :--- | :--- |
| **Trained ML (Phase 4/7)** | `degradation_random_forest.joblib`, `outage_random_forest.joblib`, `link_quality_ridge_regression.joblib`, `los_to_nlos_logistic_regression.joblib`, `future_snr_db_ridge_regression.joblib`, `future_delay_spread_ns_pytorch_gru.pt` | **YES** (scikit-learn + PyTorch) | Fitted on `datasets/dynamic_drone_channel_dataset.csv` (`train=265`, `val=47`, `test=112`) |
| **Trained ML (Phase 8.6)** | `simulation/outputs/phase8_6/phase8_6_predictors.joblib` (`blockage_1s`, `rf_degradation_1s`, `rf_outage_1s`, `future_snr_1s`, `link_quality_1s`) | **YES** (scikit-learn Pipelines & Calibrated RF) | Fitted on `propagation_phase8_6_dataset.csv` (`train=561`, `val=135`, `dyn_test=320`, `heldout_test=17`) |
| **Dead / Unloaded Models** | `GruTrajectoryPredictor` (`sensing/prediction/trajectory_predictor.py`); `future_delay_spread_ns_pytorch_gru.pt` & `future_delay_spread_regressor.pt` | **Trained/Defined, Unused** | `GruTrajectoryPredictor` has 0 `.pt` weights (`gru_used_in_runtime=false`); delay-spread GRU is excluded by `AetherSenseRuntimeService` |
| **Statistical / State Filters** | `HardenedMultiSensorTracker` (EKF+CI), `CovarianceAwareMultiNodeFusion` (CI), `KalmanRolloutPredictor` (CV/CA rollouts) | **NO** (Bayesian / Kinematic) | Linearized constant-velocity / constant-acceleration state-space equations; zero learned weights |
| **Deterministic Rule Engines** | `ClosedLoopOrchestrator`, `AdaptiveDecisionEngine`, `AutonomousRecoveryController`, `SafetyGate`, `CoordinatedResourceAllocator`, `PredictiveController`, `agents/*.py` (`LangGraph`) | **NO** (Deterministic Rules / Utility Search) | Analytical link-margin equations, argmax utility scoring with hysteresis/cooldown, and Python `if/else` graphs (`llm_in_critical_loop = False`) |

---

## 2. Detailed Model Inventory

### 2.1 Phase 4 Saved Models (`models/saved/`)

- **Training Dataset:** `datasets/dynamic_drone_channel_dataset.csv` (`424` rows, `8` trajectories, `dt = 0.25 s`: `train=5` traj / `265` rows, `val=1` / `47`, `test=2` / `112`).
- **Preprocessing & Features:** `models/feature_engineering.py` (`CausalPreprocessor`), zero-leakage causal lag windows (`history_steps = 4`): **48 tabular features** (`tabular`) or **29 sequence features x 4 steps** (`sequence`). Preprocessing stats saved in `models/saved/preprocessor.json`.
- **Training Script & Registry:** `models/training/train_predictors.py`, loaded via `models/model_registry.py` into `AetherSenseRuntimeService` (`horizon_ms = 250`, single 0.25s step).

| Model Artifact (`models/saved/`) | Architecture (`class`) | Target Output | Normalization / Imputation | Known Runtime Limitations |
| :--- | :--- | :--- | :--- | :--- |
| `degradation_random_forest.joblib` | `RandomForestClassifier` (`sklearn`) | Binary `degradation_label` at `t + 0.25s` (`SNR < 10.0 dB` or `DS > 200 ns`) | Causal preprocessor | `pre_event_recall = 0.0` (0/2 on Phase 3 test, 0/5 on Phase 7 test); acts like smoothed persistence |
| `outage_random_forest.joblib` | `RandomForestClassifier` (`sklearn`) | Binary `outage_label` at `t + 0.25s` (`SNR < 0.0 dB` or invalid) | Causal preprocessor | `pre_event_recall = 0.40` (Phase 3), `0.1429` (Phase 7); `clear_false_alarm_rate = 0.1408` on Phase 3 test |
| `los_to_nlos_logistic_regression.joblib` | `LogisticRegression` (`sklearn`) | Binary LoS->NLoS transition at `t + 0.25s` | Causal preprocessor + StandardScaler | Severe class imbalance (`2` pos Phase 3, `5` pos Phase 7): precision drops to `0.1081` (`15.64%` clear FPR) on Phase 7, causing excessive switching |
| `future_snr_db_ridge_regression.joblib` | `Ridge` (`sklearn`) | Continuous `snr_proxy_db` at `t + 0.25s` | Causal preprocessor | **No output clipping:** predicts **`+13,889,165.0 dB`** / **`-13,889,099.0 dB`** on `±1e6` OOD inputs |
| `link_quality_ridge_regression.joblib` | `Ridge` (`sklearn`) | Continuous `link_quality_proxy` at `t + 0.25s` | Causal preprocessor | **No `[0, 1]` clipping:** test min `-0.028` (Phase 3) and OOD **`+616,619.375` / `-616,618.5`** |
| `future_delay_spread_ns_pytorch_gru.pt` | `PyTorchGRUWrapper` (`CompactChannelGRU`, `torch`) | Continuous `rms_delay_spread_ns` at `t + 0.25s` | Sequence tensor `(N, 4, 29)` | **Broken / Unloaded:** R² = **`-0.4738`** (Phase 3) and **`-0.6938`** (Phase 7); saturated around `22.87 ns` even on extreme OOD inputs; ignored by runtime |

### 2.2 Phase 8.6 Causal Propagation Bundle (`simulation/outputs/phase8_6/phase8_6_predictors.joblib`)

- **Training Dataset:** `simulation/outputs/phase8_6/propagation_phase8_6_dataset.csv` (`1,033` complete rows, `29` disjoint trajectories, `dt = 0.25 s`: `train=15` / `561`, `val=5` / `135`, `dyn_test=8` / `320`, `heldout_test=1` / `17`).
- **Training & Inference:** `network_intelligence/phase8_6/predictive_models.py` (`CausalPropagationPredictor`), loaded in `DigitalTwinSession`.
- **Target Horizon:** **`h = 4` steps (`1.00 s` ahead)**.
- **Input Dimensionality:** 26 causal kinematic, 3D geometry/visibility, forward trajectory probe (`proj_geom_nlos_0_5s`, `proj_geom_nlos_1_0s`, `proj_obstruction_ratio`), and previous verified RF history features.

| Sub-Model Key in Bundle | Underlying Estimator | Target (`t + 1.0 s`) | Saved Decision Threshold | Known Implementation Defects & Limitations |
| :--- | :--- | :--- | :--- | :--- |
| `blockage_1s` | `Pipeline` (`SimpleImputer(median)` + `HistGradientBoostingClassifier`) | `target_geom_nlos_next_1s` / Sionna blockage | `0.25` | Threshold tuned on **in-sample training probabilities** (`0.25`), whereas 5-fold GroupKFold OOF optimum was `0.05` (clipped `0.20`); silent median imputation returns `confidence=0.99` on empty dict `{}` |
| `rf_degradation_1s` | `CalibratedClassifierCV` (RandomForest + isotonic/sigmoid calibration) | `target_rf_degradation_next` | `0.45` | Strong on `dyn_test` (`0.9749` F1), drops on 1-trajectory `heldout_test` (`prec=0.40`, `F1=0.5714`, `clear_FPR=0.25`) |
| `rf_outage_1s` | `CalibratedClassifierCV` | `target_rf_outage_next` | `0.20` | `pre_event_recall = 0.50` (`13/26` on `all_unseen`); `heldout_test` has `0` positive outage samples |
| `future_snr_1s` | `Pipeline` (`GradientBoostingRegressor`) | `target_rf_snr_db_next` | N/A | Bounds outputs more stably than Ridge (`11.518 dB` on OOD extreme), though `stress_and_benchmarks.py` misnames 4 keys causing up to `5.059 dB` shift |
| `link_quality_1s` | `Pipeline` (`Ridge`) | `target_rf_lq_next` | N/A | Clipped to `[0.0, 1.0]` at inference in `CausalPropagationPredictor`; negative R² (`-0.3405`) on `heldout_test` (`n=16`) |
| **Runtime Inference Latency** | 5-model ensemble single-step `predict_step(dict)` | All 5 outputs | N/A | Measured **`81.97 ms/step`** (mean) — fits inside `250 ms` tick budget (`~33%` of step interval) |

### 2.3 ISAC Trajectory Predictors (`sensing/prediction/trajectory_predictor.py`)

| Predictor | Architecture / Method | Weights / State | Runtime Usage | Audit Finding |
| :--- | :--- | :--- | :--- | :--- |
| `KalmanRolloutPredictor` (CV / CA) | Analytical constant-velocity & constant-acceleration rollout | Stateless kinematic matrices | **Active in sensing** | Zero error on linear-kinematic windows (`cv_rmse_3d_m = 0.0` at 0.25/0.50/1.00s on `p8_3_1_heldout_backup_viable_blockage`) |
| `GruTrajectoryPredictor` | Heuristic linear/GRU wrapper | Zero trained `.pt` weights in repo | **`False` (`gru_used_in_runtime`)** | Untrained / unused fallback (`3.7673 m` 3D RMSE at `1.0s` horizon on heldout test) |
