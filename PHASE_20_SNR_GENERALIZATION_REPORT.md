# Phase 20A — Indoor Unseen-Layout SNR Generalization Report

**Date**: 2026-12-22  
**Source**: `PHASE_20_GENERALIZATION_BENCHMARK.json` (`simulation/phase20_scientific_strengthening.py`)

## 1. Root-Cause Diagnosis
Absolute-SNR `RandomForestRegressor` exhibited `2.40 dB` MAE on unseen layouts (`1000 ms`, vs `1.53 dB` persistence) and collapsed to **`11.14 dB` MAE** under `-82 dBm` co-channel interference because:
- **Layout SNR range shift**: Training rooms span `37.40 dB` (`INDUSTRIAL_BAY`) to `50.43 dB` (`SMART_OFFICE`); unseen rooms sit at `43.42 dB` (`CONFERENCE_ROOM`) and `39.76 dB` (`CORRIDOR_LAB`).
- **Feature memorization**: `cur_rssi_dbm` + `cur_snr_db` dominate **`76.2%–94.3%`** of split importance (`250 ms`: `56.5% + 37.8%`; `500 ms`: `64.5% + 21.8%`; `1000 ms`: `66.6% + 9.5%`), tying predictions directly to training-room absolute power levels.

## 2. Shift-Invariant Delta-SNR Alternatives (`y_delta = y_snr_future - cur_obs_snr_db`)
Dropping `cur_snr_db` and `cur_rssi_dbm` and predicting residual SNR change `ΔSNR` makes predictions **100% invariant to additive baseline/interference shifts**:

| Horizon | Persistence MAE (R²) | Abs-RF MAE (R²) | Delta-Ridge MAE (R²) | Delta-RF MAE (R²) | Delta-HGB MAE (R²) | `-82 dBm` Intf Abs-RF → Delta-Ridge |
|---|---|---|---|---|---|---|
| `250 ms` | **`0.9085`** (`0.864`) | `1.4441` (`0.695`) | `1.0230` (`0.853`) | `0.9620` (`0.850`) | `1.0774` (`0.815`) | `7.81 → 1.02 dB` |
| `500 ms` | **`1.1764`** (`0.715`) | `2.0818` (`0.444`) | `1.4133` (`0.687`) | `1.3520` (`0.659`) | `1.5743` (`0.577`) | `9.10 → 1.41 dB` |
| `1000 ms` | **`1.5309`** (`0.452`) | `2.3965` (`0.100`) | `1.8567` (`0.407`) | `1.9998` (`0.271`) | `2.1269` (`0.189`) | `11.14 → 1.86 dB` |

Paired Wilcoxon tests (`Delta-RF` vs `Abs-RF`, unseen layouts, `n=696`):
- `250 ms`: **`-0.482 dB`** (`p = 6.36e-17`, `d = -0.349`, `62.1%` improved)
- `500 ms`: **`-0.730 dB`** (`p = 3.58e-23`, `d = -0.359`, `67.7%` improved)
- `1000 ms`: **`-0.397 dB`** (`p = 0.00747`, `d = -0.138`, `57.3%` improved)

## 3. Honest Outcome (Criterion B)
Although shift-invariant Delta-SNR models cut unseen-layout error sharply and eliminate the `-82 dBm` interference collapse (`11.14 → 1.86 dB` MAE), **none beat simple observed-SNR persistence (`1.53 dB` at `1000 ms`) on clean unseen-layout scalar SNR**. Therefore, scalar cross-room SNR prediction should default to **observed persistence or uncertainty-gated Delta-Ridge**, while obstruction classification (`F1 = 0.8690`) carries the primary predictive signal.
