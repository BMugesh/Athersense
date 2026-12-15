# Historical Integrity Log

## Legacy 190-File Baseline (Stage 8.5.2)
- Manifest: [`simulation/outputs/phase8_5_2/historical_checksums_baseline.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_2/historical_checksums_baseline.json)
- Pre-Stage-8.5.3 Verification: **`190 / 190` unchanged (`changed_or_missing: []`)**
- Post-Phase-9.0 Final Verification: **`190 / 190` unchanged (`changed_or_missing: []`)**

## Extended Pre-Stage-8.5.3 Baseline (207 Files)
- Manifest: [`simulation/outputs/phase8_5_3/pre_execution_checksums.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_3/pre_execution_checksums.json)
- Includes all 190 legacy files plus 17 Stage 8.5.1/8.5.2 output artifacts (`munich_mesh_geometry.npz`, `propagation_dataset.csv`, `dsp_cache/*`, etc.).
- Policy: Historical datasets, saved models under `models/saved/`, and phase reports prior to Stage 8.5.3 are strictly read-only. All new artifacts are written under phase-specific directories (`phase8_5_3/`, `phase8_6/`, `phase8_7/`, `phase8_8/`, `phase8_9/`, `phase9_0/`).
