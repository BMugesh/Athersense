# AetherSense Research Edition — User Guide

## Navigation (6 Routes)
1. **Home (`#/`)**: Platform overview, dual-domain entry cards (`UAV Intelligence` & `Indoor Intelligence`), live backend connectivity status, and simulation-only disclosures.
2. **UAV Intelligence (`#/uav`, legacy `#/simulations` redirects here)**: Interactive 2D Munich urban canvas (`125` buildings, `3` gNBs, multi-UAV fleet). Four modes: `Live Multi-UAV`, `Live Twin Session`, `Recorded Replay`, and `Phase 9.4 7-Act Demo`. Inspect `AI Predict`, `Optimize` (`Proposed` vs `Approved`), `Metrics & B/A` (`COUNTERFACTUAL ESTIMATE`), and the bottom `Auditable Intelligence Pipeline Timeline`.
3. **Indoor Intelligence (`#/indoor`)**: 2D room floor plan with `5` layouts (`3` training, `2` held-out unseen), `8` scenarios (including `DOOR_OBSTRUCTION`, `AP_DEGRADATION`, `DENSE_OCCUPANCY`), synthetic 30-subcarrier OFDM CSI amplitude/phase charts, EKF tracking, co-channel interference selector (`Off`, `-82`, `-78`, `-72 dBm`), `ZERO-GT CONTROL` badge, and deterministic SafetyGate decision log.
4. **How It Works (`#/how-it-works`)**: Accessible 2D explanation contrasting reactive vs. predictive wireless adaptation.
5. **Research & Validation (`#/research`)**: Three evidence tabs loaded directly from saved backend JSON artifacts:
   - `UAV Research (Phase 8.6 / 9.3 / 9.3.3 / 9.4)`
   - `Indoor Research (indoor_wifi/)`
   - `Phase 12–21 Evidence & Runs` (includes Phase 14 generalization, Phase 15 adverse benchmark, **Phase 20A/20B/20C**, **Phase 21 manifest**, and persisted Experiment Runs)
6. **About (`#/about`)**: Research motivation, boundaries, and simulation-only scope.

## Interpreting Labels Honestly
- `SIMULATED RF ENVIRONMENT` / `SIMULATED CSI` — software-generated signals (no physical RF hardware).
- `ZERO-GT CONTROL` — live optimizer/controller never accesses ground-truth human/entity positions.
- `COUNTERFACTUAL ESTIMATE` — modeled stay-on-previous-link baseline, not a simultaneous physical measurement.
