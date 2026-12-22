# Phase 21 — Regression & Isolation Test Report

**Date**: 2026-12-22  
**Suite**: `tests/test_phase21_reproducibility_and_isolation.py`

Protected invariants:
1. `test_frozen_phase10_scientific_artifact_hashes_intact`: SHA-256 check across all `61/61` frozen Phase 10.1 scientific artifacts (`models/saved/`, `datasets/`, `simulation/outputs/phase8_6/`, `simulation/outputs/phase9_4/`).
2. `test_indoor_layout_splits_disjoint_and_deterministic`: Disjoint train/held-out room layouts + bit-identical feature windows across repeated deterministic runs.
3. `test_indoor_snr_delta_feature_has_no_gt_leakage`: Verifies `snr_delta_1` strictly equals `cur_obs_snr_db[t] - cur_obs_snr_db[t-1]` under high noise (`3.0 dB`), differing measurably from noiseless ground-truth SNR delta.
4. `test_phase21_manifest_and_schema_integrity`: Validates `PHASE_21_DATASET_MANIFEST.json` flags (`real_hardware == False`, `layout_split_disjoint == True`, `train_eval_trajectory_overlap == []`).
