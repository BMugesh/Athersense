# AetherSense Research Edition — Research Methodology

## Central Research Question
Can predictive AI-driven wireless intelligence anticipate simulated communication degradation and adapt simulated beam, serving-cell, or access-point decisions before link quality becomes unacceptable?

## Experimental Design
- **Domain A (Urban UAV 28 GHz)**:
  - Pre-registered Phase 9.4 suite (`2,575` episodes across `D1–D8`, `N=2..10`, `6` policies, `8` ablations, disjoint seed blocks `2001–2030` primary, `3001–3005` scaling, `4001–4015` ablations).
  - Phase 8.6 causal splits (`train=561`, `val=135`, `dyn_test=320`, `heldout_test=17`; `0` trajectory overlap).
  - Note: Phase 11 `DomainSnrCalibrator` (`n_train=1,454`, `n_test=1,450`) is evaluated standalone and **not** promoted into the default live Phase 9.4 predictor.
- **Domain B (Indoor 5 GHz Wi-Fi CSI)**:
  - Strictly disjoint room-layout & seed splits (`train`: `LIVING_ROOM`, `SMART_OFFICE`, `INDUSTRIAL_BAY` seeds `11–14`, `n=1,392`; `val`: seed `15`, `n=348`; `cal`: seed `16`, `n=348`; `unseen_trajectories`: seeds `21–23`, `n=1,044`; `unseen_layouts`: `CONFERENCE_ROOM`, `CORRIDOR_LAB` seeds `31–33`, `n=696`).
  - Process-stable deterministic seeding via `zlib.crc32`.
  - Adverse evaluation suite (Phases 15 & 20C): `6` matched cases × `5` seeds `301–305` (`30` episodes/policy), including dynamic steel door, AP transmit-power drop/outage, dense 5-person occupancy, and `-75..-80 dBm` co-channel interference.

## Statistical Methods
- **Independent Experimental Units**: Episode-level aggregates for control benchmarks (preventing within-episode timestep pseudoreplication).
- **Inference**: Paired two-sided Wilcoxon signed-rank tests, bootstrap 95% CIs (`4,000–10,000` resamples), paired Cohen's `d`, Wilson 95% CIs on conformal coverage, and **Holm-Bonferroni** step-down multiple-comparison correction.
