# PHASE 8.5.2 — BASELINE PROPAGATION PREDICTION REPORT

## 1. Interpretable Baseline Suite (Zero Real-Time Control Injection)
Implemented under [`network_intelligence/phase8_5/propagation/baseline_predictors.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/propagation/baseline_predictors.py) & [`propagation_evaluation.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/propagation/propagation_evaluation.py).
All models train strictly on `split == "train"` (`n = 283`) and evaluate out-of-sample on unseen trajectories (`n = 198` combined `val + dyn_test + heldout_test`, plus standalone untouched `heldout_test` `n = 17`). **`runtime_control_injected = false`** per Stage 8.5.2 runtime restriction.

## 2. Geometric Blockage 1.0 s Ahead (`target_geom_nlos_next_1s`, Unseen `n = 198`, Positives = `93`)

| Model | Precision | Recall | F1 | ROC-AUC | PR-AUC | Brier | ECE | False Warn Rate | Mean Lead Time | Latency (ms/sample) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Persistence** (`1 - current_geom_los`) | 0.9506 | 0.8280 | 0.8851 | 0.8949 | 0.8679 | 0.1010 | 0.1010 | 0.0381 | None | — |
| **Logistic Regression** | 0.8438 | **0.8710** | 0.8571 | **0.9636** | **0.9615** | 0.0868 | **0.0575** | 0.1429 | **0.375 s** | **0.00726** |
| **Calibrated Random Forest** | 0.9059 | 0.8280 | 0.8652 | 0.9584 | 0.9608 | **0.0851** | 0.0891 | 0.0762 | 0.250 s | 0.16789 |

## 3. Untouched Held-Out Scenario (`p8_3_1_heldout_backup_viable_blockage`, `n = 17`, Positives = `6`)

| Model | Precision | Recall | F1 | ROC-AUC | PR-AUC | Brier | ECE | False Warn Rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Heldout Persistence** | 0.6667 | 0.3333 | 0.4444 | 0.6212 | 0.4575 | 0.2941 | 0.2941 | 0.0909 |
| **Heldout Logistic Regression** | **1.0000** | 0.3333 | **0.5000** | **0.9545** | **0.9151** | **0.1432** | **0.1929** | **0.0000** |

**Observation:** Persistence cannot warn before blockage onset (`lead_time = None`) and suffers severe ROC-AUC drop on the held-out scenario (`0.6212`), whereas Logistic Regression preserves `0.9545` ROC-AUC / `0.9151` PR-AUC, cuts Brier error by `51%`, and provides `0.375 s` average transition lead time — though `recall = 0.3333` at probability threshold `0.50` highlights that probability threshold calibration on small held-out sets (`n = 17`) requires larger multi-trajectory validation before closing any control loop.

## 4. Verified Future RF SNR (`target_rf_snr_db_next`, Genuine Sionna Labels Only, `n = 180`)

| Model | MAE (dB) | RMSE (dB) | $R^2$ |
|---|---:|---:|---:|
| **Persistence** (`prev_verified_snr_db`) | 4.3072 | 8.0885 | 0.4688 |
| **Ridge** (Geometry + Past Verified SNR) | 4.4238 | **6.4131** | **0.6661** |
