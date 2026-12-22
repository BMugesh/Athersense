# Phase 14 — AI Generalization, Uncertainty & Calibration Report

**Date**: 2026-12-22  
**Verdict**: **PASS**  
*(All frozen Phase 4, Phase 8.6, Phase 9.4, and Phase 11 artifacts preserved unmodified. Subtle `snr_delta_1` leakage fixed in `indoor_wifi/prediction.py`; unseen-layout generalization, split-conformal 90% intervals, reliability bins, Brier/ECE, and noise/dropout/interference robustness evaluated cleanly.)*

---

## 1. Objectives
Evaluate whether AetherSense's predictive models genuinely generalize beyond their training trajectories and environments, quantify prediction uncertainty and probability calibration honestly, and stress-test robustness under adverse sensing/channel shifts.

## 2. Existing Baseline & Audit Findings
- **UAV Phase 8.6 (`phase8_6_predictors.joblib`)**: Trained on `munich-mesh-2366m-38934t-711df398abe1` (`train=561`, `val=135`, `dyn_test=320`, `heldout_test=17` — zero trajectory overlap). Standalone Phase 11 `DomainSnrCalibrator` (`n_train=1,454`, `n_test=1,450`) remains separate from the live Phase 9.4 predictor.
- **Indoor Wi-Fi (`indoor_wifi/prediction.py`)**: Phase 12 audit caught `snr_delta_1 = last_valid_snr - snr_hist[-1]` subtracting previous-tick noiseless `gt_snr` instead of previous-tick observed `obs_snr`. Fixed in Phase 13/14 so causal feature vectors never read ground truth.

## 3. Changes Made
1. Fixed `snr_delta_1` in `indoor_wifi/prediction.py` to use `obs_snr_hist[-1]` (strictly causal noisy observation).
2. Added `noise_std_db`, `packet_drop_prob`, `delay_prob`, `interference_dbm` parameters to `build_indoor_forecasting_dataset()` plus process-stable `zlib.crc32` seeding.
3. Created `simulation/phase14_generalization_eval.py` computing full binary classification metrics (Precision, Recall, F1, FPR, FNR, ROC-AUC, Brier, ECE, 10-bin reliability diagrams), regression metrics (MAE, RMSE, R², residual mean/std), split-conformal 90% prediction intervals (`seed=15`, `n_cal=348`), and unseen-layout robustness shifts.

## 4. Files Modified / Created
- Modified: `indoor_wifi/prediction.py`
- Created: `simulation/phase14_generalization_eval.py`, `PHASE_14_MODEL_COMPARISON.json`, `PHASE_14_PREDICTION_CALIBRATION.json`, `PHASE_14_GENERALIZATION_REPORT.md`

## 5. Scientific Evidence — Indoor Wi-Fi (Post-Leakage-Fix, `zlib.crc32` Deterministic)
Split sizes: `train = 1,392` (`LIVING_ROOM`, `SMART_OFFICE`, `INDUSTRIAL_BAY`, seeds `11–14`), `calibration = 348` (seed `15`), `unseen_trajectories = 1,044` (seeds `21–23`), `unseen_layouts = 696` (`CONFERENCE_ROOM`, `CORRIDOR_LAB`, seeds `31–33`).

### 5.1 Multi-Horizon Obstruction Classification
| Horizon | Split | Persistence F1 | RF F1 (AUC / Brier / ECE) | PyTorch GRU F1 |
|---|---|---|---|---|
| `250 ms` | Unseen Trajectories | `0.9039` | **`0.9213`** (`0.9899` / `0.0371` / `0.0283`) | `0.9214` |
| `250 ms` | Unseen Layouts | `0.9348` | **`0.9379`** (`0.9870` / `0.0449` / `0.1014`) | `0.9237` |
| `500 ms` | Unseen Trajectories | `0.8232` | **`0.9010`** (`0.9799` / `0.0558` / `0.0351`) | `0.8848` |
| `500 ms` | Unseen Layouts | `0.8795` | **`0.9174`** (`0.9790` / `0.0504` / `0.0810`) | `0.9038` |
| `1000 ms` | Unseen Trajectories | `0.6942` | **`0.8327`** (`0.9504` / `0.0905` / `0.0399`) | `0.8260` |
| `1000 ms` | Unseen Layouts | `0.7875` | **`0.8690`** (`0.9583` / `0.0775` / `0.0567`) | `0.7786` |

### 5.2 Multi-Horizon SNR Regression & Split-Conformal 90% Interval Coverage
| Horizon | Split | Obs. Persistence MAE (R²) | RF MAE (R²) | GRU MAE (R²) | Conformal 90% Cov (Width) |
|---|---|---|---|---|---|
| `250 ms` | Unseen Traj. | `1.1950` (`0.8962`) | **`0.7047`** (`0.9370`) | `0.9278` (`0.9350`) | **`92.15%`** (`5.40 dB`) |
| `250 ms` | Unseen Layouts | **`0.9085`** (`0.8636`) | `1.4441` (`0.6949`) | `1.3232` (`0.7733`) | `79.31%` (`5.40 dB`) |
| `500 ms` | Unseen Traj. | `1.7407` (`0.7599`) | **`1.0946`** (`0.8751`) | `1.3449` (`0.8739`) | **`91.38%`** (`7.73 dB`) |
| `500 ms` | Unseen Layouts | **`1.1764`** (`0.7146`) | `2.0818` (`0.4438`) | `2.0962` (`0.4264`) | `87.64%` (`7.73 dB`) |
| `1000 ms` | Unseen Traj. | `2.4852` (`0.5592`) | **`1.6372`** (`0.7908`) | `1.8243` (`0.7916`) | **`90.42%`** (`11.05 dB`) |
| `1000 ms` | Unseen Layouts | **`1.5309`** (`0.4522`) | `2.3965` (`0.0998`) | `2.4396` (`0.2294`) | `85.34%` (`11.05 dB`) |

### 5.3 Robustness Under Shift (RF on Unseen Layouts)
| Perturbation | `500 ms` F1 (SNR MAE) | `1000 ms` F1 (SNR MAE) |
|---|---|---|
| Clean baseline (`0.8 dB`, `4%` drop) | `0.9174` (`2.08 dB`) | `0.8690` (`2.40 dB`) |
| Elevated noise (`2.5 dB`, `4%` drop) | `0.9132` (`2.42 dB`) | `0.8687` (`3.06 dB`) |
| High packet drop (`0.8 dB`, `25%` drop) | `0.8821` (`2.09 dB`) | `0.8275` (`2.51 dB`) |
| Co-channel interference (`-82 dBm`) | `0.9136` (`9.10 dB`) | `0.8638` (`11.14 dB`) |

**Key Scientific Finding**: Obstruction classification generalizes strongly across unseen room layouts and stays robust to noise, 25% packet drops, and `-82 dBm` interference shifts. Conversely, **absolute SNR regression** under layout shift or unmodeled interference trails persistence and shows conformal under-coverage (`79.3%–87.6%` vs `90%` target) — motivating relative SNR-delta targets or domain-adaptive calibration in future research.

## 6. Scientific Evidence — Urban UAV Phase 8.6 (Read-Only Audit)
| Task | Selected Model | `dyn_test` F1 / MAE | Brier | ECE | `heldout_test` Note |
|---|---|---|---|---|---|
| `blockage_1s` | `HistGradientBoosting` | F1 **`0.9838`** (mean lead `0.637 s`) | `0.0152` | `0.0152` | `n=17` (`6` pos, F1 `1.00`, ECE `0.0543`) |
| `rf_degradation_1s` | `CalibratedRandomForest` | F1 **`0.9579`** | `0.0269` | `0.0247` | `n=16` (`2` pos, F1 `0.5714`, ECE `0.1982`) |
| `rf_outage_1s` | `CalibratedRandomForest` | F1 **`0.8213`** | `0.0612` | `0.0390` | `n=16` (`0` pos; AUC undefined) |
| `future_snr_1s` | `GradientBoostingRegressor` | MAE `1.84 dB` (R² `0.9042`, Sionna scale) | — | — | Standalone Phase 11 calibrator: `10.67 -> 2.27 dB` MAE (`n=1,450`) on geometric scale |

## 7. Known Limitations
- UAV `heldout_test` has only `17` rows (`16` complete for RF labels, `0` outage positives); rely primarily on `dyn_test` (`n=320–446`) and Phase 9.4 30-seed paired benchmarks.
- Phase 11 `DomainSnrCalibrator` is verified separately and **not** promoted silently into the default live Phase 9.4 predictor.
- All experiments are simulation-only.

## 8. Verdict
**PASS**
