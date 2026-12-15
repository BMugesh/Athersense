# PHASE 8.5.2 — PROPAGATION DATASET REPORT

## 1. Objective & Leakage Prevention Rules
[`propagation_dataset.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/propagation/propagation_dataset.py) constructs an immutable, trajectory-grouped dataset separating strictly causal geometric/kinematic features at time $t$ from lookahead visibility transitions (`target_geom_nlos_next_1s`, 4 steps / 1.0 s) and genuinely measured Sionna RT RF labels (`target_rf_snr_db_next`, `target_rf_degradation_next`).

**Strict Non-Fabrication & Provenance Rules Enforced:**
- Historical RF observations fed into features use `t - 1` (`prev_verified_snr_db`, `prev_verified_los`), never step `t` or `t + k`.
- Geometric lookback visibility transitions (`visibility_transition_rate_hz`) evaluate only steps `[t - 4, t]`.
- Rows lacking Sionna RT RF outputs (`p8_3_demo2_two_node_crossing`, `p8_3_1_tight_crossing_fast` in `cached_sionna_obs.pkl` without companion comm cache) keep `target_rf_snr_db_next = NaN` and `missing_rf_label = True` — zero synthetic RF labels derived from geometry alone.

## 2. Dataset Version, Schema & Split Breakdown
Generated at [`simulation/outputs/phase8_5_2/propagation/propagation_dataset.csv`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_2/propagation/propagation_dataset.csv) ([`dataset_manifest.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_2/propagation/dataset_manifest.json)):
- **Environment Version:** `munich-mesh-2366m-38934t-711df398abe1`
- **Horizon:** `4` steps (`1.0 s`)
- **Total Raw Rows / Complete-Horizon Rows:** `533` / **`481`** across **`13`** unique Munich trajectories
- **Trajectory-Grouped Splits:**
  - `train`: **`283`** rows
  - `dyn_test` (Phase 3 test trajectories): **`104`** rows
  - `val`: **`77`** rows
  - `heldout_test` (`p8_3_1_heldout_backup_viable_blockage`): **`17`** rows
- **Label Provenance Counts:**
  - `sionna_rt_phase3_dataset`: **`392`**
  - `sionna_rt_cached_phase8_4`: **`61`**
  - `geometric_only_no_rf_label` (`missing_rf_label=True`): **`28`**
- **Verified Leakage Checks:**
  - `duplicate_session_seq_rows`: **`0`**
  - `train_heldout_trajectory_overlap`: **`[]`** (zero trajectory or session overlap)
