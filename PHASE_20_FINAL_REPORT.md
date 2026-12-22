# Phase 20 — Scientific Research Strengthening Final Report

**Date**: 2026-12-22  
**Verdict**: **PASS**

All three known scientific limitations were rigorously investigated via deterministic, non-destructive, zero-leakage experiments (`simulation/phase20_scientific_strengthening.py`, runtime `87.89 s`):

1. **Stage 20A (Unseen-Layout SNR Generalization)**: Diagnosed `76%–94%` feature reliance on absolute room power (`cur_rssi_dbm` + `cur_snr_db`). Shift-invariant Delta-SNR models cut unseen-layout MAE by `-0.40 to -0.73 dB` (`p <= 0.0075`) and eliminate the `-82 dBm` interference collapse (`11.14 → 1.86 dB` MAE), though persistence (`1.53 dB` at `1000 ms`) remains best on clean unseen rooms — honestly documented.
2. **Stage 20B (Conformal Coverage Under Shift)**: Shift-invariant Delta-RF residuals + strictly causal rolling-window ACI restore **`90.1%–90.8%`** coverage across `250/500/1000 ms` AND under `-82 dBm` interference (vs `0.29%–4.31%` collapse of absolute-RF split-conformal!).
3. **Stage 20C (Sensing vs. Communication Trade-Off)**: Diagnosed single-link serving-bias observability loss (`F1 = 0.2448`). Quantified the 6-policy Pareto frontier; passive `MULTI_AP_CSI_SENSING` restores **`F1 = 0.9008`** at **`51.38 dB` SNR parity** (`-0.0057 dB`, `p_holm = 0.754`, `0` outages).

Deliverables: `PHASE_20_SNR_GENERALIZATION_REPORT.md`, `PHASE_20_CONFORMAL_CALIBRATION_REPORT.md`, `PHASE_20_SENSING_COMMUNICATION_TRADEOFF.md`, `PHASE_20_GENERALIZATION_BENCHMARK.json`, `PHASE_20_ABLATION_RESULTS.csv`, `PHASE_20_STATISTICAL_ANALYSIS.md`, `PHASE_20_FINAL_REPORT.md`.

**Verdict**: **PASS**
