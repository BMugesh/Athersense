# Phase 20B — Conformal Calibration Under Distribution Shift Report

**Date**: 2026-12-22  
**Target Nominal Coverage**: `90.0%` (`alpha = 0.10`, calibrated on `seed=16`, `n_cal = 348`, **zero test-set peeking**)

## Comparative Results Across Distribution Shifts (`n = 696` Unseen-Layout Points)

| Horizon | Method | Unseen-Layout Cov (Width) | `-82 dBm` Intf + Unseen Cov (Width) |
|---|---|---|---|
| `250 ms` | `abs_rf_split_conformal` | `77.87%` (`4.94 dB`) | **`0.29%`** (`4.94 dB`) *(collapse)* |
| `250 ms` | `delta_rf_split_conformal` | **`90.66%`** (`4.83 dB`) | **`90.66%`** (`4.83 dB`) |
| `250 ms` | `delta_rf_lolo_shift_inflated` | `98.28%` (`9.42 dB`) *(wide)* | `98.28%` (`9.42 dB`) |
| `250 ms` | **`delta_rf_causal_aci`** | **`90.80%`** (`4.45 dB`) | **`90.80%`** (`4.45 dB`) |
| `500 ms` | `abs_rf_split_conformal` | `89.22%` (`8.99 dB`) | **`2.30%`** (`8.99 dB`) *(collapse)* |
| `500 ms` | `delta_rf_split_conformal` | `92.96%` (`9.03 dB`) | `92.96%` (`9.03 dB`) |
| `500 ms` | `delta_rf_lolo_shift_inflated` | `99.57%` (`18.64 dB`) *(wide)* | `99.57%` (`18.64 dB`) |
| `500 ms` | **`delta_rf_causal_aci`** | **`90.66%`** (`7.69 dB`) | **`90.66%`** (`7.69 dB`) |
| `1000 ms` | `abs_rf_split_conformal` | `84.48%` (`10.46 dB`) | **`4.31%`** (`10.46 dB`) *(collapse)* |
| `1000 ms` | `delta_rf_split_conformal` | **`90.37%`** (`10.97 dB`) | **`90.37%`** (`10.97 dB`) |
| `1000 ms` | `delta_rf_lolo_shift_inflated` | `99.14%` (`23.94 dB`) *(wide)* | `99.14%` (`23.94 dB`) |
| `1000 ms` | **`delta_rf_causal_aci`** | **`90.09%`** (`11.09 dB`) | **`90.09%`** (`11.09 dB`) |

## Key Finding & Scientific Caveat
- Switching nonconformity scores to **shift-invariant Delta-SNR residuals** combined with **strictly causal rolling-window ACI** (`delta_rf_causal_aci`, consuming only residuals delayed past `h_steps`) restores nominal **`90.1%–90.8%`** empirical coverage across ALL three horizons **and** under simultaneous `-82 dBm` interference — with *tighter* intervals than absolute split-conformal at `250 ms` and `500 ms`.
- Leave-one-layout-out (`LOLO`) multiplicative inflation (`1.95×–2.18×`) yields overly wide intervals (`18.6–23.9 dB`) and is not recommended.
- **Caveat**: Empirical success here stems from shift invariance to additive SNR/interference offsets; formal finite-sample 90% guarantees still do **not** hold under arbitrary non-exchangeable distribution shift (e.g., radically different room physics or moving-body attenuation laws).
