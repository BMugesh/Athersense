# Phase 9.1 Interactive Geometric Twin Validation

**Date:** 2026-12-15  
**Evidence File:** [phase9_1_evidence.json](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase9_1/phase9_1_evidence.json)

---

## 1. Execution Parity Verification (`INTERACTIVE_GEOMETRIC_TWIN`)

Across all executed ticks in `INTERACTIVE_GEOMETRIC_TWIN`:
1. Entity kinematics advance deterministically (`_entity_controller.step_all(dt_s)`).
2. `MultiPrismBuildingModel` & `ReflectionKernel` compute 3D ray LoS/NLoS status (`8,366` Munich facades, `2,366` components), blocker ID (`Neues_Rathaus`), nearest AABB & facade distances, and 1st-order specular reflection candidates.
3. `estimate_geometric_link_for_gnb` evaluates 28 GHz FSPL, LoS/NLoS + reflection powers, `BeamCodebook` 16-beam array patterns, Doppler, and delay spread (`source="geometric_estimate"`, `verified=False`).
4. `FaultInjector` perturbs geometric SNR, LoS, dropout, and confidence cleanly.
5. `build_phase8_6_causal_feature_row` builds full causal features without `15.0 m` placeholders.
6. `CausalPropagationPredictor` executes live Phase 8.6 inference in `~11.1 ms/tick`.
7. `AutonomousRecoveryController` + `DeterministicSafetyGate` select and execute safe beam/link actions and evaluate outcomes via `CounterfactualVerifier`.

---

## 2. Measured Blockage Trajectory Walkthrough (`Neues_Rathaus` Crossing)

Trajectory: `[12.0, 62.0, 12.0]` -> `[-24.0, 62.0, 12.0]` (`dt = 0.25 s`, `20` steps):

| Seq | Time (s) | Pos `x` (m) | `pLoS` / `bLoS` | Est. Primary / Backup SNR (dB) | `blockage_prob` | Serving gNB | Action | Counterfactual Outcome |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| **1** | `0.25` | `+11.75` | `True / True` | `31.404 / 25.071` | `0.0008` | `gNB_primary` | `CHANGE_BEAM` (B12) | — |
| **2** | `0.50` | `+11.00` | `True / True` | `31.289 / 25.153` | `0.0007` | `gNB_primary` | `MAINTAIN` | `CHANGE_BEAM` `IMPROVED` (`+14.17 dB`) |
| **6** | `1.50` | `+3.25` | `True / True` | `30.462 / 25.168` | `0.0003` | `gNB_primary` | `CHANGE_BEAM` (B13) | Prior `IMPROVED` |
| **10** | `2.50` | `-6.75` | `True / True` | `29.012 / 26.171` | **`0.7552`** *(Pre-onset warning!)* | `gNB_primary` | **`HANDOVER_PREPARE`** | `CHANGE_BEAM` `IMPROVED` (`+4.61 dB`) |
| **11** | `2.75` | `-9.25` | `True / True` | `28.031 / 26.558` | **`0.6862`** | `gNB_primary` | `HANDOVER_PREPARE` | Prior `IMPROVED` |
| **12** | `3.00` | `-11.75` | `False / True` | `8.893 / 26.922` | **`0.6796`** | **`gNB_backup`** (B11) | **`SWITCH_LINK`** | Prior `IMPROVED` |
| **16** | `4.00` | `-21.26` | `False / True` | `8.756 / 27.451` | `0.9956` | `gNB_backup` (B11) | `MAINTAIN` | **`SWITCH_LINK` `IMPROVED` (`actual=27.451` vs `cf=1.916 dB`, `cf_gain=+25.535 dB`)** |

**Net Trajectory Performance (`blockage_snr_improvement`):**
- Mean SNR without rerouting: **`20.608 dB`** vs with AI+Safety handover: **`28.879 dB`** (**`+8.270 dB` mean gain**).
- Minimum SNR without rerouting: **`8.693 dB`** vs with handover: **`26.922 dB`** (**`+18.229 dB` worst-case floor gain**), `0` outage steps (`< 0 dB`).
