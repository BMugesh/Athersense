# 11. AetherSense Overall Technical Acceptance Report

**Audit Date:** 2026-12-15  
**Environment:** `C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe` (Python `3.11.18`, PyTorch `2.15.0+cpu`, scikit-learn `1.9.1`, Sionna RT GPU)  
**Overall System Verdict:** **`PARTIAL` — Working Research Prototype / Digital Twin Showcase; NOT Production-Ready**

---

## 1. Subsystem Acceptance Matrix

| Subsystem | Status | Key Evidence Summary |
| :--- | :--- | :--- |
| **1. Backend Architecture** | `PARTIAL` | Clean layered design (`FastAPI`, `DigitalTwinSession`, `phase8_4..8_8`, `LangGraph`), but has split/duplicate control loops and broken cross-module glue (`01_backend_architecture_report.md`) |
| **2. Environmental Sensing** | `PARTIAL` | **Real RF hardware `NOT IMPLEMENTED`.** GPU Sionna RT (`PASS`, `~5.73s`), cached OFDM DSP+EKF (`PASS`, `2.387 m` RMSE), 3D Munich mesh (`PASS`, `8,366` facades), live verify `delay_spread_ns=0.0` bug (`PARTIAL`) |
| **3. AI Model Inventory & Prediction** | `PARTIAL` | Phase 8.6 (`1.0s` `blockage_1s` F1 `0.9838`, `future_snr_1s` RMSE `3.34 dB` vs Persist `8.10`) `PASS` offline; Phase 4 `future_delay_spread_ns` GRU (`R²=-0.47..-0.69`) & `los_to_nlos` (`15.6%` FPR) `FAIL`/`PARTIAL`; empty-dict `0.99` conf bug |
| **4. Network Intelligence & Optimization** | `PASS` (Recovery) / `PARTIAL` (Overall) | Scenarios A–G all behave soundly; counterfactual gains `+4.5` to `+27.0 dB` when using real Phase 8.6 predictions; Phase 8.4 orchestrator neutered in Twin by `deg_prob * 0.0` |
| **5. Digital Twin & Simulation Engine** | `PARTIAL` | `PAIRED_CACHE_LIVE` replays + injects faults + predicts (`with 15m bug`); `INTERACTIVE_GEOMETRIC_TWIN` omits radar, AI inference, and decisions (`FAIL`) |
| **6. Multi-Drone Coordination (Phase 8.8)** | `PARTIAL` | Load offloading reduces max gNB load `3->2` and `4->2` on gNB outage, but uses analytical pathloss and passes `truth_entities` instead of `fused_tracks` to the allocator |
| **7. Backend API & WebSockets** | `PARTIAL` | `21/21` GET endpoints, WebSocket `full` (`42.9 KB`) / `delta` (`3.8 KB`), and 12-request concurrency (`12/12` `200 OK`) `PASS`; no auth, wildcard CORS, silent `200` on missing UAV despawn |
| **8. Historical Regression & Integrity** | `PASS` (Tests/Hashes) | `111/111` pytest passed; `190/190` and `207/207` SHA-256 checksums intact (`evidence_04`) |

---

## 2. Exact Datasets Used in AetherSense (Verified Inventory)

| Dataset / Artifact Path | Purpose | Size / Columns | Splits / Trajectories | Provenance & Characteristics |
| :--- | :--- | :--- | :--- | :--- |
| [datasets/static_channel_baseline.csv](file:///c:/Mugi/Projects/Athersense/datasets/static_channel_baseline.csv) & Phase 2 multiposition/NLOS CSVs (`4` files) | Static/multiposition & diffraction power benchmarks | `2`, `38`, `38`, `8`, `4` rows | Fixed receivers | Offline Sionna RT Munich static probes (Phase 1–2); `nan_cells` present where no paths exist |
| [datasets/dynamic_drone_channel_dataset.csv](file:///c:/Mugi/Projects/Athersense/datasets/dynamic_drone_channel_dataset.csv) (+ `.npz`) | Phase 3/4 channel ML training & Phase 5 evaluation | `424` rows x `56` cols; `npz` includes `[424, 2, 16]` beam SNRs | `8` trajectories: `train=5 (265)`, `val=1 (47)`, `test=2 (112)` | Sionna RT 28 GHz (`dt=0.25s`), `snr_proxy_db` `[-13.758, 19.973]`, `los_fraction=0.6651`, `0` NaNs |
| [datasets/phase7/expanded_dynamic_dataset.csv](file:///c:/Mugi/Projects/Athersense/datasets/phase7/expanded_dynamic_dataset.csv) (+ `.npz`) | Phase 7 generalization & expanded controller benchmark | `616` rows x `56` cols; `npz` includes `[616, 2, 16]` beams | `16` trajectories across 8 scenario families: `train=8 (310)`, `val=2 (66)`, `test=6 (240)` | Sionna RT 28 GHz (`dt=0.25s`), `snr_proxy_db` `[-13.996, 23.196]`, `los_fraction=0.6591`, `0` NaNs |
| [datasets/phase8/ground_truth/phase8_1_ground_truth.csv](file:///c:/Mugi/Projects/Athersense/datasets/phase8/ground_truth/phase8_1_ground_truth.csv) + `phase8_1_observations_summary.csv` + `.npz` | Phase 8.1 ISAC radar ground truth & monostatic/bistatic returns | `149` GT rows (`33` cols), `143` obs rows (`15` cols) | `6` trajectories: `train=3 (63)`, `val=1 (21)`, `test=2 (65/59)` | Sionna RT `RCSSolver` radar backscattering + ground-truth kinematics |
| `simulation/outputs/phase8_3_1/cached_sionna_obs.pkl` & `phase8_4/cached_comm_scenarios.pkl` | Paired twin ISAC + dual-gNB comms replay scenarios | `5` radar scenarios (`145` total GT rows); `3` paired comm scenarios (`27`, `25`, `21` steps, `[T,2,16]` beams) | Held-out & demo scenarios (`p8_3_1_heldout_backup_viable_blockage`, etc.) | Cached offline Sionna `PathSolver` + `RCSSolver` outputs |
| [simulation/outputs/phase8_5_2/propagation/propagation_dataset.csv](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_2/propagation/propagation_dataset.csv) | Phase 8.5.2 geometry + propagation training | `481` rows x `37` cols | `13` trajectories: `train=7`, `val=3`, `dyn_test=2`, `heldout_test=1` | Munich 3D mesh geometry + Sionna RT RF labels |
| [simulation/outputs/phase8_6/propagation_phase8_6_dataset.csv](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_6/propagation_phase8_6_dataset.csv) | **Primary Phase 8.6 1.0s Causal ML dataset** | `1,033` complete rows (of `1,149` raw) x `53` cols (`1,403` NaNs for missing `prev_*` / `rf_label`) | `29` disjoint trajectories (`0` overlap): `train=15 (561)`, `val=5 (135)`, `dyn_test=8 (320)`, `heldout_test=1 (17)` | Provenance mix: `552` Phase 7 Sionna RT, `392` Phase 3 Sionna RT, `61` Phase 8.4 cached RT, `28` geom-only (`missing_rf_label`) |
| [simulation/outputs/phase8_5_2/geometry/munich_mesh_geometry.npz](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_2/geometry/munich_mesh_geometry.npz) | Static urban Munich 3D geometry kernel | `2,366` building components, `38,934` triangles, `8,366` extracted facades | Version `munich-mesh-2366m-38934t-711df398abe1` | Extracted from Sionna/Mitsuba Munich scene (`NaN` rows handled cleanly) |

---

## 3. Explicit Answers to All 14 Final Acceptance Questions

1. **Does AetherSense actually sense environmental conditions, and what exactly can it sense?**  
   **Partially (simulation/geometry only, no physical hardware).** Given a 3D environment model and simulated/cached RF waveforms, it senses LoS vs NLoS building blockages (identifying named blockers like `Neues_Rathaus` and `Dallmayr`), distance to obstruction, reflection facade candidates, SNR, RMS delay spread, Doppler frequency, and UAV 3D position/velocity via OFDM Range-Doppler CFAR + Bartlett/MUSIC AoA + EKF tracking (`2.39 m` RMSE). It **cannot** sense real physical radio signals or unmodeled dynamic objects (trucks, trees, weather, real interference).
2. **Are observations measured, simulated, or inferred?**  
   **Zero real-world measurements.** Observations come from three synthetic layers: (a) **GPU/CPU NVIDIA Sionna RT simulations** (cached datasets & on-demand single-point probes); (b) **DSP signal-processing inference** over synthetic OFDM frames derived from cached Sionna `RCSSolver` returns; and (c) **3D geometric ray-casting + analytical FSPL formulas** (`INTERACTIVE_GEOMETRIC_TWIN` and `phase8_8`).
3. **Does the AI genuinely perform inference using trained models?**  
   **Yes** in both `models/saved/` (Phase 4 RF, Logistic, Ridge, PyTorch GRU) and `phase8_6_predictors.joblib` (HistGB, Calibrated RF, GBR, Ridge) — when actually called. By contrast, `ClosedLoopOrchestrator`, `AutonomousRecoveryController`, `SafetyGate`, `CoordinatedResourceAllocator`, `KalmanRolloutPredictor`, and `agents/*.py` (`llm_in_critical_loop = False`) are **deterministic rules/filters**, and `GruTrajectoryPredictor` has no trained weights.
4. **What exactly does each AI model predict?**  
   - **Phase 4 (`models/saved/`, `t + 0.25 s`):** binary `degradation_label`, binary `outage_label`, binary `los_to_nlos` transition, continuous `future_snr_db`, continuous `link_quality_proxy`, continuous `future_delay_spread_ns` (unloaded/broken).  
   - **Phase 8.6 (`phase8_6_predictors.joblib`, `t + 1.00 s`):** `blockage_1s` prob, `rf_degradation_1s` prob, `rf_outage_1s` prob, continuous `future_snr_1s` (dB), continuous `link_quality_1s` (`[0, 1]`).
5. **How far into the future can its predictions be evaluated?**  
   **`0.25 s` (1 step)** for Phase 4 models (and tested at `1.00 s` / 4 steps via horizon shift, where `future_snr_db` R² drops `0.91 -> 0.65`), and **`1.00 s` (4 steps @ `dt=0.25s`)** natively for Phase 8.6 models. `KalmanRolloutPredictor` rolls out kinematic trajectories at `0.25 s`, `0.50 s`, and `1.00 s`.
6. **How accurate are its predictions on unseen data?**  
   - **Phase 8.6 (`all_unseen`, `n=472/446`, `h=1.0s`):** `blockage_1s` F1=`0.9838` (AUC `0.9980`, ECE `0.0170`, **`100%` pre-event recall `42/42`** vs Persistence F1=`0.8702`); `rf_degradation_1s` F1=`0.9579` (drops to prec=`0.40`, `25%` FPR on 1-traj `heldout_test n=16`); `rf_outage_1s` F1=`0.8213` (`50%` pre-event recall); `future_snr_1s` MAE=`1.84 dB`, RMSE=`3.34 dB`, R²=`0.904` (vs Persistence RMSE=`8.10 dB`); `link_quality_1s` R²=`0.877` (`-0.341` on `heldout_test`).  
   - **Phase 4 (`models/saved/`, `h=0.25s`):** `degradation` F1=`0.9615` P3 / `0.9524` P7 with **`0.0` pre-event recall**; `los_to_nlos` precision collapses to **`0.1081`** (`15.64%` FPR) on Phase 7; `future_snr_db` MAE=`2.20`/`1.98 dB` (worse MAE than Persistence `1.42`/`1.31 dB`); `future_delay_spread_ns` GRU **fails (`R² = -0.47` P3, `-0.69` P7)**.
7. **Can it identify when the current communication path is deteriorating?**  
   **Yes.** Both deterministic thresholds (`<10 dB` / `<0 dB` / SNR slope / beam degradation) and Phase 8.6 ML (`blockage_1s`, `rf_degradation_1s`) detect ongoing deterioration—and Phase 8.6 warns `~1.0 s` before geometry blockage hits (`pre_event_recall = 1.0`, `t=2.0 s` before `t=3.0 s` drop in `E2E-01`). However, `DigitalTwinSession` zeroes out `deg_prob * 0.0` for `ClosedLoopOrchestrator`.
8. **Can it identify and evaluate alternative communication paths?**  
   **Yes.** Evaluates 16 beams per gNB across primary and backup gNBs (plus `gNB_east` in Phase 8.8), checks geometric/Sionna LoS viability (`primary_los_viable`, `backup_los_viable`), and applies switching costs (`beam=1.5 dB`, `gnb=4.0 dB`), hysteresis (`2.0 dB`), min-dwell (`2`), and cooldown (`3`).
9. **Does it make decisions based on predicted network conditions?**  
   **Mixed (`AutonomousRecoveryController` = Yes; Twin `ClosedLoopOrchestrator` = Broken; `INTERACTIVE_GEOMETRIC_TWIN` = No).** In `E2E-01`, `AutonomousRecoveryController` uses Phase 8.6 `blockage_prob=0.9725` at `seq=8` to trigger `HANDOVER_PREPARE` early before SNR drops; `ClosedLoopOrchestrator` stays blind because `deg_prob` is multiplied by `0.0`; Phase 4 `PredictiveController` reacts proactively to `los_to_nlos` but over-switches on Phase 7 (`10` vs `1` reactive).
10. **Does rerouting produce measurable improvements in simulation?**  
    **Yes, when predictions are accurate:** Recovery controller counterfactuals verify **`+4.55 dB` to `+27.0 dB`** gains over staying on the failing path (`E2E-01..03`, `NET-B`, `NET-C`). Conversely, outdated Phase 4 ML increases outage steps (`5` vs `2` reactive) and drops tail p10 SNR (`8.78` vs `10.48 dB`) on Phase 7 (`evidence_03` L530–547).
11. **Does the complete sensing-to-prediction-to-decision pipeline work?**  
    **Only in `PAIRED_CACHE_LIVE` replay + recovery mode (`E2E-01..03`), and even there with feature-wiring defects (`nearest_building_dist_m=15.0`, `deg_prob * 0.0`).** In `INTERACTIVE_GEOMETRIC_TWIN`, AI inference and decisions do not run at all; in `MultiDroneNetworkSession`, sensing tracks are bypassed in favor of `truth_entities` inside resource allocation.
12. **Component Maturity Classification:**  
    - **Close to Production-Ready (Simulation/Service Layer):** Munich 3D `MultiPrismBuildingModel` & `GeometricVisibilityKernel`, `SafetyPolicyConfig`/`SafetyGate`, `CounterfactualVerifier`, thread-safe FastAPI/WebSocket server skeleton (missing auth), ISAC CFAR/EKF+CI (`PASS` on cached RT).  
    - **Experimental:** Phase 8.6 `CausalPropagationPredictor` & `AutonomousRecoveryController`, Phase 8.8 `MultiDroneNetworkSession` (analytical ISAC), `SupervisoryAgentWorkflow`.  
    - **Simulated-Only (No Hardware):** All Sionna RT channels (`DynamicChannelSimulator`, `DefaultSionnaSinglePointRunner`), all OFDM radar returns.  
    - **Incomplete / Defective:** `DigitalTwinSession._build_staged_tick` (`deg_prob * 0.0`, `15.0 m` hardcoding), `INTERACTIVE_GEOMETRIC_TWIN` (no AI/sensing/decision), `sionna_verification_service.py` (`delay_spread_ns` key bug), `predictive_models.py` (in-sample threshold optimization & empty-dict `0.99` confidence), `stress_and_benchmarks.py` (misspelled keys).  
    - **Broken / Dead:** `future_delay_spread_ns_pytorch_gru.pt` (`R² < 0`), `GruTrajectoryPredictor` (no trained weights), Phase 4 `future_snr_db`/`link_quality` unclipped Ridge OOD extrapolation (`±1.39e7 dB`).
13. **Five Most Important Technical Weaknesses:**  
    1. **Self-inflicted ML poisoning & feature hardcoding in `DigitalTwinSession` (`digital_twin_session.py#L893-L942`):** multiplies `deg_prob` by `0.0`, hardcodes `15.0 m` building/facade distances (`±0.241` blockage prob error), and runs no AI/decisions in `INTERACTIVE_GEOMETRIC_TWIN`.  
    2. **Silent overconfidence & unclipped OOD extrapolation (`evidence_02`):** Phase 8.6 returns `confidence=0.99` on `{}` empty inputs via silent median imputation; Phase 4 Ridge models blow up to `±1.39e7 dB` / `±6.17e5`.  
    3. **Multi-node sensing-to-decision bypass & analytical channel proxy (`multi_drone_network.py#L218`):** `CoordinatedResourceAllocator` uses `truth_entities` instead of `fused_tracks`, and radar/RF paths use analytical `28 - 20log10(d/25) - 16*NLOS` rather than Sionna RT.  
    4. **Key mismatch & threshold leakage bugs:** `sionna_verification_service.py#L225` reads `"delay_spread_ns"` instead of `"rms_delay_spread_ns"` (`0.0` always); `predictive_models.py#L422` fits thresholds on in-sample train probabilities (`0.25` vs `0.05` OOF); `stress_and_benchmarks.py` misnames 4 input keys (`5.059 dB` shift).  
    5. **Legacy Phase 4 instability & zero-auth API:** Unloaded `future_delay_spread_ns` GRU (`R²=-0.69`), `los_to_nlos` (`15.6%` clear FPR causing `10` switches on Phase 7), `0` physical hardware drivers, unauthenticated REST endpoints, and `despawn(nonexistent)=200`.
14. **What MUST Be Fixed Before AetherSense Can Be Confidently Demonstrated?**  
    1. Fix `digital_twin_session.py#L893-L942`: pass real computed `nearest_building_dist_m`, `nearest_facade_dist_m`, `accel_mps2`, `visibility_transition_rate_hz`, `prev_doppler_hz`, `prev_backup_los`, and wire real `p86_pred` probabilities (remove `* 0.0`!)—or consolidate into a single recovery controller.  
    2. Wire geometric/analytical SNR + `CausalPropagationPredictor` + `AutonomousRecoveryController` into `INTERACTIVE_GEOMETRIC_TWIN` so flying/blocking a drone live actually produces predictions and rerouting decisions.  
    3. Switch `sionna_verification_service.py#L225-L227` from `"delay_spread_ns"` to `"rms_delay_spread_ns"`.  
    4. Add strict input validation/missingness confidence decay + physical output clipping (`SNR [-30, 50] dB`, `LQ [0, 1]`) in both Phase 4 and Phase 8.6 inference wrappers, and re-tune Phase 8.6 thresholds using OOF GroupKFold (`predictive_models.py#L422`).  
    5. Pass `fused_tracks` (not `truth_entities`) into `CoordinatedResourceAllocator` (`multi_drone_network.py#L218`), fix misspelled keys in `stress_and_benchmarks.py#L231-L248`, retire/retrain `future_delay_spread_ns_pytorch_gru.pt` & Phase 4 `los_to_nlos`, and return `404` on missing entity despawn + add API auth if exposed beyond localhost.
