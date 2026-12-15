# Phase 9.1 Automated & Historical Regression Test Results

**Date:** 2026-12-15  
**Python Environment:** `C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe` (Python `3.11.18`, pytest `9.2.0`)  
**Combined Repository Run:** **`123 passed in 251.03s (0:04:11)`** (`0` failed, `0` skipped)

---

## 1. Phase 9.1 Suite Results (`simulation/tests/phase9_1/test_phase9_1_restoration.py`)

Isolated run output: **`12 passed in 40.10s`** (also verified as `[100%]` inside the full `123 passed` run):

| Test # | Test Function | Verified Scope | Result |
| :---: | :--- | :--- | :---: |
| **1** | `test_01_healthy_communication_interactive_twin` | Clear Munich plaza in `INTERACTIVE_GEOMETRIC_TWIN`; real non-15.0m geometry distances, unmeasured RF `None`, `phase8_6_causal_ml` `valid=True`, stays on `gNB_primary` | **PASS** |
| **2** | `test_02_progressive_signal_degradation` | UAV enters `Neues_Rathaus` shadow; `primary_los_geometric`, `primary_estimated_snr_db`, `link_quality`, `blockage_prob`, `predicted_snr_db` respond consistently | **PASS** |
| **3** | `test_03_predictive_blockage_detection_before_onset` | Strictly causal pre-onset warning fires at `warn_seq < onset_seq` while still LoS; `source_observation_timestamp_s <= prediction_timestamp_s` | **PASS** |
| **4** | `test_04_intelligent_alternative_path_selection` | Backup path evaluated & `SWITCH_LINK -> gNB_backup` approved only when physically viable (`backup_los_geometric=True`, SNR > 20 dB) | **PASS** |
| **5** | `test_05_post_rerouting_validation_and_counterfactual` | Counterfactual evaluator confirms `IMPROVED`, `counterfactual_gain_db > 10 dB`, switching cost `4.0 dB` tracked | **PASS** |
| **6** | `test_06_no_unnecessary_switching_with_minor_fluctuations` | Healthy plaza + `2.0 dB` fluctuation (`LINK_QUALITY_DEGRADATION`) -> `0` gNB switches | **PASS** |
| **7** | `test_07_missing_observation_handling_no_false_confidence` | `{}` -> `valid=False`, `confidence=0.0`; `TELEMETRY_DROPOUT` sets `telemetry_available=False`, `missing_rf_features=True`, blocks `SWITCH_LINK` | **PASS** |
| **8** | `test_08_invalid_ood_prediction_cannot_trigger_autonomous_action` | Negative distance / `1e6` OOD -> `valid=False`, `confidence=0.0`; controller holds `MAINTAIN` on `gNB_primary` | **PASS** |
| **9** | `test_09_safety_gate_enforces_physical_viability_and_stale_blocks` | Occluded backup & `prediction_valid=False` explicitly rejected (`PREDICTION_VALIDITY_GATE`, `BACKUP_VIABILITY_GATE`) | **PASS** |
| **10** | `test_10_simulation_mode_parity_and_unified_pipeline` | Both `PAIRED_CACHE_LIVE` & `INTERACTIVE_GEOMETRIC_TWIN` run geometry/sensing, Phase 8.6 AI, single authoritative controller & counterfactuals; `deg_prob * 0.0` eliminated | **PASS** |
| **11** | `test_11_temporal_consistency_and_state_history` | Monotonic sequence/timestamps, `accel_mps2` finite-diff, dynamic Doppler (`> 100 Hz`), `visibility_transition_rate_hz > 0` | **PASS** |
| **12** | `test_12_session_pause_resume_and_delta_budget` | Pause -> resume keeps temporal/controller state intact with single decision loop & `< 10,240 B` delta frames | **PASS** |

---

## 2. Historical Regression Suites Preserved (`111/111` Passed)

- `sensing/tests/*`: `29/29` passed (`CFAR`, `MUSIC/Bartlett AoA`, `EKF+CI`, `Phase 8.1-8.3.1`).
- `tests/phase8_4/*`, `phase8_5_1/*`, `phase8_5_2/*`, `phase8_5_3/*`, `phase8_6/*`, `phase8_7/*`, `phase8_8/*`, `phase8_9/*`, `phase9_0/*`, `tests/test_*`: `82/82` passed (including `test_session_ticks_non_blocking_and_failure_isolated` `< 50 ms`, `test_phase8_9_all_20_scenarios_stress_and_budgets`, `test_phase9_demonstration_e2e`).
- Historical SHA-256 baselines verified after implementation: `190/190` legacy files + `207/207` pre-stage-8.5.3 files unchanged.
