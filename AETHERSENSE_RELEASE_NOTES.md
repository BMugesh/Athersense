# AetherSense Research Edition — Release Notes (`1.0.0-research`)

**Date**: 2026-12-22

## Highlights (Phases 12–24)
- **Codebase Stabilization (Phase 12)**: Committed baseline (`f2b777e`), verified `61/61` frozen SHA-256 scientific artifacts, `0` secrets, `243/243` backend `pytest` + `13/13` frontend `vitest`.
- **Simulation Fidelity (Phase 13)**: Multi-segment Doppler on specular bounces, linear-mW `interference_dbm` & AP Tx-power offset, horizon propagation, 3 new indoor scenarios (`DOOR_OBSTRUCTION`, `AP_DEGRADATION`, `DENSE_OCCUPANCY`), `zlib.crc32` determinism, centralized dual-domain catalogue.
- **Scientific Strengthening (Phases 14 & 20)**:
  - Fixed `snr_delta_1` GT leakage in `indoor_wifi/prediction.py`.
  - Diagnosed & mitigated unseen-layout SNR shift via shift-invariant Delta-SNR models (`11.14 → 1.86 dB` MAE under `-82 dBm` interference).
  - Restored nominal `90%` conformal coverage under room & interference shift (`90.1%–90.8%` with `delta_rf_causal_aci` vs `0.29%–4.31%` collapse of absolute-RF split-conformal).
  - Mapped the 6-policy sensing-vs-communication Pareto frontier; `MULTI_AP_CSI_SENSING` lifts movement F1 from `0.2448 → 0.9008` at `51.38 dB` SNR parity (`-0.0057 dB`, `p_holm = 0.754`).
- **Benchmarking & Reproducibility (Phases 15 & 21)**: Adverse-regime Indoor paired benchmark (`FULL` `0` vs `STATIC` `128` outages, `p_holm = 1.53e-5`), Holm-Bonferroni correction across `120` UAV Phase 9.4 comparisons (`86/120` significant), frozen dataset manifest, Draft 2020-12 experiment schema, machine-readable CSV/JSON bundles, and automated isolation/determinism tests.
- **Backend & Frontend (Phases 16–18, 22)**: Zero-GT live Indoor control, Indoor lifecycle FSM + `/api/indoor/ws`, persistent Experiment Store, `GET /api/research/phase20-21`, `ZERO-GT CONTROL` badge, interference selector, and full `Phase 12–21 Evidence & Runs` Research tab.

## Known Limitations / Pending
- Phase 19 live human usability study remains **`PENDING`** (`0 / 3–5` external human participants).
- `N=10` UAV runtime remains `258.64 ms` p95 on the reference uncooled laptop (`+8.6 ms` above `250 ms` target).
- Simulation-only — no physical RF hardware validation.
