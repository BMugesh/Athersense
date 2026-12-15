# 05. Network Intelligence & Path Optimization Report

**Audit Date:** 2026-12-15  
**Scope:** Path quality estimation, candidate discovery, obstruction/congestion-aware rerouting, handover hysteresis/cooldown, counterfactual outcome verification, and ML vs Reactive/No-Intervention ablations.  
**Overall Network Optimization Status:** `PARTIAL` (Recovery controller + counterfactuals + ping-pong guards `PASS`; Twin dual-loop & Phase 4 ML over-switching `PARTIAL`/`FAIL`)

---

## 1. Controlled Scenario Tests (Scenarios A–G)

Executed in [audit_03_network_intelligence_and_twin.py](file:///c:/Mugi/Projects/Athersense/audit_2026_12_15/audit_03_network_intelligence_and_twin.py) and logged in [evidence_03_network_intelligence_and_twin.json](file:///c:/Mugi/Projects/Athersense/audit_2026_12_15/evidence_03_network_intelligence_and_twin.json) (all scenarios use controlled synthetic inputs to isolate controller logic):

| Test ID | Scenario | Initial State & Input | Controller Decision & Path | Actual Simulated Outcome | Verdict | Evidence |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **NET-A** | **Healthy Path** | Primary SNR healthy across 10 steps | `MAINTAIN` on `gNB_primary` all 10 steps (`0` gNB switches, `0` beam switches) | Zero unnecessary switching; stable link preserved | `PASS` | `evidence_03` L3–20 |
| **NET-B** | **Increasing Degradation** | Primary degrades `20 -> -2 dB`; Backup `19.0 dB` | `SWITCH_LINK -> gNB_backup` at step 3 (`prim=12.0 dB` before `-1 dB` outage) | Achieved mean **`18.60 dB`** vs **`7.55 dB`** NoIntervention (`+11.05 dB` mean; CF gain **`+20.0 dB`**, `IMPROVED`) | `PASS` | `evidence_03` L21–135 |
| **NET-C** | **Obstacle Affects Current Path** | `prim=18 -> 17.5 -> -2.5..-4 dB`; Backup `23.0 dB` + high `blockage_prob` | Predictive `SWITCH_LINK -> gNB_backup` at step 2 **before** SNR drop (`17.5 dB -> -2.5 dB`) | Actual `23.0 dB` vs CF `-3.0 dB`; CF gain **`+27.0 dB`** (`IMPROVED / CONTROLLER_SUCCESS`) | `PASS` | `evidence_03` L136–216 |
| **NET-D** | **Better Alternative Path** | Current path `7.0 dB`; alternative `gNB_backup = 24.0 dB` | `SWITCH_LINK -> gNB_backup` | Instant step-up from `7.0 dB` to `24.0 dB` | `PASS` | `evidence_03` L217–222 |
| **NET-E** | **Multi-Path Trade-offs & gNB Outage** | 4 UAVs (`UAV_04` `EMERGENCY`), 3 gNBs nominal -> then `gNB_east = OUTAGE` | `CoordinatedResourceAllocator` offloads `UAV_02` (then `UAV_03` on East outage) from congested `gNB_primary` to `gNB_backup` | Max gNB load reduced **`3 -> 2`** nominal (`mean_margin = 44.75` vs `45.59 dB` greedy) and **`4 -> 2`** on East outage (`43.57` vs `45.31 dB`). *Reads `truth_entities`* | `PARTIAL` | `evidence_03` L223–366 |
| **NET-F** | **All Available Paths Degraded** | `prim = -8.5 dB`, backup non-viable | Proposed & selected `RECOVERY_MODE` on `gNB_primary` (`safety_approved=True`) | Avoids fruitless ping-pong when no viable alternative exists | `PASS` | `evidence_03` L367–376 |
| **NET-G** | **Rapid Environmental Oscillation** | Alternating `22.0 / 4.0 dB` for 16 steps | `SWITCH_LINK` (step 1), holds via dwell/cooldown (`COOLDOWN_HOLD`), bounded `RETURN_TO_PREFERRED` (step 6), `SWITCH_LINK` (step 11) | Bounded to **3 gNB switches** and **3 beam switches** in 16 oscillation steps | `PASS` | `evidence_03` L377–479 |

---

## 2. Unseen Dataset Controller ML Ablation (`PredictiveController` vs `Reactive` vs `Zeroed-ML`)

Executed in `audit_03_network_intelligence_and_twin.py` using actual saved Phase 4 `models/saved/` on held-out Sionna RT test sets (`evidence_03` L481–558):

| Dataset Split (`steps`) | Policy Variant | Mean SNR (dB) | p10 SNR (dB) | Outage Steps (`<0 dB`) | Degradation Steps (`<10 dB`) | gNB Switches | Beam Switches | Audit Finding |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Phase 3 Test (`106`)** | `NoInterventionBaseline` | `11.7300` | `-1.4920` | `24` | `51` | `0` | `0` | Baseline without control |
| **Phase 3 Test (`106`)** | `ReactiveController` | `17.2821` | `8.2415` | `2` | `13` | `1` | `6` | Clean single handover |
| **Phase 3 Test (`106`)** | `PredictiveController` (Real ML) | **`17.9507`** | **`9.4356`** | `2` | **`11`** | `2` | `9` | ML adds `+0.67 dB` mean & `+1.19 dB` p10 SNR vs Reactive |
| **Phase 3 Test (`106`)** | `PredictiveController` (Zeroed ML) | `17.4199` | `8.2415` | `2` | `13` | `2` | `8` | Without real ML, loses p10 gain |
| **Phase 7 Unseen (`222`)** | `NoInterventionBaseline` | `13.1825` | `-0.1109` | `25` | `97` | `0` | `0` | Baseline without control |
| **Phase 7 Unseen (`222`)** | `ReactiveController` | `18.6181` | **`10.4807`** | **`2`** | **`20`** | **`1`** | **`9`** | More reliable tail protection than Phase 4 ML |
| **Phase 7 Unseen (`222`)** | `PredictiveController` (Real ML) | **`19.5380`** | `8.7771` | `5` *(worse)* | `27` *(worse)* | `10` *(excessive)* | `16` | **REGRESSION:** Phase 4 `los_to_nlos` (`15.64%` FPR) causes 10 gNB switches and more outages! |
| **Phase 7 Unseen (`222`)** | `PredictiveController` (Zeroed ML) | `18.6181` | `10.4807` | `2` | `20` | `1` | `9` | Reverts to Reactive performance |

**Crucial Insight:** While Phase 4 ML slightly improves **Phase 3 test** (`mean +0.67 dB`, `p10 +1.19 dB`), it **degrades unseen Phase 7 reliability** (`p10 8.78 vs 10.48 dB`, outages `5 vs 2`, switches `10 vs 1`) because the `los_to_nlos` LogisticRegression emits high false positives under domain shift. Conversely, Phase 8.6 `AutonomousRecoveryController` + `CausalPropagationPredictor` on `p8_3_1_heldout_backup_viable_blockage` (`evidence_03` L660–728) issues proactive `HANDOVER_PREPARE` at `t=2.0..2.75 s` (`blk_prob=0.9725..0.9962` while primary SNR is still `18.10 -> 17.61 dB`) and executes `SWITCH_LINK -> gNB_backup` cleanly at `t=3.0 s` (`prim=6.75 dB -> bk=28.19 dB`), while `ClosedLoopOrchestrator` simultaneously misses the pre-blockage warning because `deg_prob` is multiplied by `0.0`!
