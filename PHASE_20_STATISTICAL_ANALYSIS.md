# Phase 20 — Statistical Analysis Summary

**Date**: 2026-12-22

- **Experimental Units**:
  - Stages 20A/20B: `n = 696` unseen-layout observations (`2` held-out layouts × `4` scenarios × `3` seeds × `29` causal ticks); paired absolute-error Wilcoxon tests compare identical `(layout, scenario, seed, tick)` points.
  - Stage 20C: `n = 30` independent matched episodes (`6` cases × `5` seeds `301–305`); correlated within-episode timesteps are aggregated to episode means before paired Wilcoxon + Holm-Bonferroni testing (avoiding pseudoreplication).
- **Pre-Registered Separation**:
  - `train`: `LIVING_ROOM`, `SMART_OFFICE`, `INDUSTRIAL_BAY` seeds `11–14` (`n=1,392`).
  - `val` (hybrid shrinkage λ tuning only): seed `15` (`n=348`).
  - `cal` (conformal quantile calibration only): seed `16` (`n=348`).
  - `unseen_trajectories`: seeds `21–23` (`n=1,044`).
  - `unseen_layouts` (final eval, untouched during tuning/calibration): `CONFERENCE_ROOM`, `CORRIDOR_LAB` seeds `31–33` (`n=696`).
- **Key Multiple-Comparison-Corrected Results**:
  - Stage 20A `Delta-RF` beats `Abs-RF` at `250 ms` (`-0.482 dB`, `p = 6.36e-17`), `500 ms` (`-0.730 dB`, `p = 3.58e-23`), and `1000 ms` (`-0.397 dB`, `p = 0.00747`). Still trails persistence (`1.53 dB` at `1000 ms`).
  - Stage 20B `delta_rf_causal_aci` achieves `90.8% / 90.7% / 90.1%` coverage (Wilson 95% CI covers `90.0%` at all three horizons!) vs `0.29%–4.31%` collapse for `abs_rf_split_conformal` under `-82 dBm` interference.
  - Stage 20C `MULTI_AP_CSI_SENSING` maintains SNR parity with `FULL_COMM_PRIORITY` (`-0.0057 dB`, `p_holm = 0.754`) while boosting F1 from `0.2448 → 0.9008`.
- **Machine-Readable Table**: `PHASE_20_ABLATION_RESULTS.csv`
