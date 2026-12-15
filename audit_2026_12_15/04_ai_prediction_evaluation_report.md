# 04. AI Prediction Accuracy, Calibration & Reliability Report

**Audit Date:** 2026-12-15  
**Scope:** Unseen-split predictive evaluation, transition lead-time analysis, calibration, baseline comparisons (`PersistenceBaseline`), horizon decay, OOD/NaN robustness, and data leakage / overfitting audit.  
**Overall AI Prediction Status:** `PARTIAL` (Phase 8.6 `blockage_1s` & `future_snr_1s` `PASS` offline; Phase 4 `future_delay_spread_ns` & `los_to_nlos` `FAIL`/`PARTIAL`; Twin integration `FAIL`)

---

## 1. Phase 4 Saved Models Evaluation (Horizon = 250 ms, `models/saved/`)

Executed directly in [audit_02_ai_models_and_prediction.py](file:///c:/Mugi/Projects/Athersense/audit_2026_12_15/audit_02_ai_models_and_prediction.py) using causal features on held-out Phase 3 test (`n=104`) and strictly unseen Phase 7 test (`n=216`) + unseen full Phase 7 (`n=552`, excludes trajectories overlapping other splits if any — zero split overlap with Phase 3):

| Test ID | Task / Model | Split (`n`) | AI Metrics | Persistence Baseline | Transition Pre-Event Recall (`warned/total`) | Verdict & Limitation |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **PRED-P4-01** | `degradation` (`RandomForest`) | Phase 3 Test (`104`) | Acc `0.9615`, F1 `0.9615`, AUC `0.9952`, ECE `0.0425` | Acc `0.9615`, F1 `0.9615`, AUC `0.9615` | **`0.0` (`0/2`)**, Clear FPR `0.0` | `PARTIAL`: Never warns ahead of transition; matches persistence accuracy |
| **PRED-P4-02** | `degradation` (`RandomForest`) | Phase 7 Test (`216`) | Acc `0.9630`, F1 `0.9524`, AUC `0.9897`, ECE `0.0389` | Acc `0.9583`, F1 `0.9467`, AUC `0.9553` | **`0.0` (`0/5`)**, Clear FPR `0.0` | `PARTIAL`: Strong ongoing classification, zero anticipatory warning |
| **PRED-P4-03** | `outage` (`RandomForest`) | Phase 3 Test (`104`) / Phase 7 Test (`216`) | P3: F1 `0.7353` (AUC `0.9507`) <br> P7: F1 `0.8608` (AUC `0.9765`) | P3: F1 **`0.8214`** <br> P7: F1 `0.8250` | P3: `0.40` (`2/5`, FPR `0.1408`) <br> P7: `0.1429` (`1/7`, FPR `0.0`) | `PARTIAL`: Loses to Persistence F1 on Phase 3 (`0.7353` vs `0.8214`) and Phase 7 All (`0.7333` vs `0.7853`) |
| **PRED-P4-04** | `los_to_nlos` (`LogisticRegression`) | Phase 3 Test (`104`) / Phase 7 Test (`216`) | P3: Prec `0.20`, Rec `0.50`, F1 `0.2857` <br> P7: Prec **`0.1081`**, Rec `0.80`, F1 **`0.1905`**, ECE `0.1506` | `F1 = 0.0` | P3: `0.50` (`1/2`, FPR `0.0392`) <br> P7: `0.80` (`4/5`, **FPR `0.1564`**) | `FAIL` for autonomous switching: `15.64%` clear-sky false alarm rate causes controller over-switching |
| **PRED-P4-05** | `future_snr_db` (`Ridge`) | Phase 3 Test (`104`) / Phase 7 Test (`216`) | P3: MAE `2.1965`, RMSE `3.4294`, R² `0.9106` <br> P7: MAE `1.9797`, RMSE `3.0841`, R² `0.9050` | P3: MAE **`1.4175`**, RMSE **`3.3230`**, R² **`0.9160`** <br> P7: MAE **`1.3099`**, RMSE `3.2910` | N/A | `PARTIAL`: Worse MAE than Persistence on all 3 splits; **OOD blows up to `±1.389e7 dB`** |
| **PRED-P4-06** | `link_quality` (`Ridge`) | Phase 3 Test (`104`) / Phase 7 Test (`216`) | P3: MAE `0.0418`, R² `0.9106` <br> P7: MAE `0.0553`, R² `0.8444` | P3: MAE **`0.0304`**, R² `0.9012` <br> P7: MAE **`0.0304`**, R² **`0.8538`** | N/A | `PARTIAL`: Worse MAE than Persistence; unclipped outputs (`-0.028` on P3 test; `±6.166e5` OOD) |
| **PRED-P4-07** | `future_delay_spread_ns` (`PyTorchGRUWrapper`) | Phase 3 Test (`104`) / Phase 7 Test (`216`) | P3: MAE `40.47`, RMSE `55.71`, **R² `-0.4738`** <br> P7: MAE `39.64`, RMSE `53.63`, **R² `-0.6938`** | P3: MAE **`13.14`**, RMSE **`31.86`**, **R² `0.5181`** <br> P7: RMSE **`33.70`**, R² `0.3312` | N/A | `FAIL`: Severely worse than persistence, outputs collapsed in `[0, 22.9 ns]` (unloaded by runtime) |

### Phase 4 Horizon Shift Check (`h=4 / 1000 ms` on Phase 3 Test, `n=98`)
When Phase 4 models (trained for `250 ms`) are tested against `1000 ms` targets (`evidence_02` L517–671): `future_snr_db` drops from `R² = 0.9106` to `0.6472` (`RMSE = 6.8632 dB` vs Persistence `8.0254 dB`), `link_quality` drops from `0.9106` to `0.6215`, `degradation` F1 drops from `0.9615` to `0.8462` (`pre_event_recall = 0.0` on `0/8`), and `future_delay_spread_ns` remains negative (`R² = -0.4343`).

---

## 2. Phase 8.6 Causal ML Bundle Evaluation (Horizon = 1.00 s)

Evaluated across disjoint trajectory splits (`train_eval_overlap = []`, `unique_dt_s_values = [0.25]`) in `evidence_02` L746–1313:

| Test ID | Target (`t+1.0s`) | Split | `n` (`pos`) | AI Performance | Persistence Baseline | Pre-Event Recall (`warn/tot`) | Verdict |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **PRED-P86-01** | `blockage_1s` (`thr=0.25`) | `all_unseen` | `472 (213)` | Acc `0.9852`, F1 **`0.9838`**, AUC `0.9980`, ECE `0.0170` | F1 `0.8702`, AUC `0.8840`, ECE `0.1081` | **`1.0` (`42/42`)**, Clear FPR `0.004` | `PASS` (Offline unseen) |
| **PRED-P86-02** | `blockage_1s` (`thr=0.25`) | `dyn_test` / `heldout_test` | `320 (156)` / `17 (6)` | `dyn`: F1 `0.9841`, ECE `0.0151` <br> `held`: F1 **`1.0`**, ECE `0.0543` | `dyn`: F1 `0.8750` <br> `held`: F1 `0.4444` | `dyn`: **`1.0` (`30/30`)** <br> `held`: **`1.0` (`4/4`)**, FPR `0.0` | `PASS` (Small `heldout n=17`) |
| **PRED-P86-03** | `rf_degradation_1s` (`thr=0.45`) | `all_unseen` / `heldout_test` | `446 (182)` / `16 (2)` | `all`: F1 **`0.9579`**, AUC `0.9923`, ECE `0.0257` <br> `held`: **Prec `0.40`**, Rec `1.0`, F1 **`0.5714`**, ECE `0.1657` | `all`: F1 `0.7493` <br> `held`: F1 `0.0` | `all`: **`1.0` (`49/49`)**, FPR `0.0179` <br> `held`: `1.0` (`2/2`), **FPR `0.25`** | `PARTIAL` (25% FPR on `heldout`) |
| **PRED-P86-04** | `rf_outage_1s` (`thr=0.20`) | `all_unseen` | `446 (99)` | Acc `0.9170`, Prec `0.7870`, Rec `0.8586`, F1 **`0.8213`**, AUC `0.9616`, ECE `0.0443` | F1 `0.7374`, AUC `0.8312`, ECE `0.1166` | **`0.50` (`13/26`)**, Clear FPR `0.0156` | `PARTIAL` (`heldout` had `0` outages) |
| **PRED-P86-05** | `future_snr_1s` (`GBR`) | `all_unseen` / `heldout_test` | `446` / `16` | `all`: MAE **`1.8378`**, RMSE **`3.3415`**, R² **`0.9042`** <br> `held`: MAE `1.5014`, RMSE `2.1999`, R² `0.6636` | `all`: MAE `4.5117`, RMSE `8.1028`, R² `0.4368` <br> `held`: R² `-1.619` | N/A | `PASS` (Beats persistence by `+4.76 dB` RMSE) |
| **PRED-P86-06** | `link_quality_1s` (`Ridge`) | `all_unseen` / `heldout_test` | `446` / `16` | `all`: MAE `0.0458`, RMSE `0.0773`, R² `0.8767` <br> `held`: MAE `0.0612`, RMSE `0.1098`, **R² `-0.3405`** | N/A | N/A | `PARTIAL` (Overfit/shift on `heldout`) |

---

## 3. Data Leakage, Threshold Contamination, OOD & Runtime Fidelity Audit

1. **Zero Train/Test Trajectory Overlap Verified:** `dataset_audit.train_eval_overlap = []` across the `29` trajectories (`1,033` rows) in `propagation_phase8_6_dataset.csv`; time deltas uniform at `0.25 s`.
2. **In-Sample Threshold Selection Contamination (`FAIL`):** `network_intelligence/phase8_6/predictive_models.py#L421-L425` fits `pipe.fit(X_tr, y_tr)` and selects `opt_thr` on **`tr_probs = pipe.predict_proba(X_tr)[:, 1]`** (in-sample training probabilities). Audit verification (`evidence_02` L765–769) confirmed `saved_blockage_threshold = 0.25 == insample_train_opt_threshold (0.25)`, whereas 5-fold GroupKFold OOF optimum was `0.05` (clipped to `0.20`). Using in-sample tree probabilities underestimates false-negative uncertainty and biases threshold selection.
3. **OOD & Empty-Input Silent Overconfidence (`FAIL`):** Calling `CausalPropagationPredictor.predict_step({})` (zero features provided) silently fills every feature via `SimpleImputer(strategy="median")` and returns `predicted_snr_db=16.788`, `blockage_prob=0.0056`, and **`confidence=0.99`**, still stamped `"provenance": "phase8_6_causal_ml"`. Even with extreme out-of-range numeric inputs (`evidence_02` L1291–1301), it outputs `confidence=0.9855`.
4. **Runtime Feature Poisoning (`FAIL`):**
   - `DigitalTwinSession._build_staged_tick` hardcodes `nearest_building_dist_m = 15.0` and `nearest_facade_dist_m = 15.0`, which shifted `blockage_prob` by up to **`0.2411`** (`24.1` percentage points!) and `predicted_snr_db` by **`0.402 dB`** (`evidence_02` L1284–1288). Even worse, line `936` multiplies `degradation_prob` by `0.0` before sending `ml_forecast` to `ClosedLoopOrchestrator`!
   - `network_intelligence/phase8_9/stress_and_benchmarks.py#L231-L248` passes misspelled feature names, shifting `predicted_snr_db` by up to **`5.059 dB`**.
