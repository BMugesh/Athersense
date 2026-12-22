# Phase 15 — Scientific Benchmarking Final Report

**Date**: 2026-12-22  
**Verdict**: **PASS**

---

## 1. Objectives
Establish reproducible, paired, multiple-comparison-corrected scientific benchmark evidence across BOTH wireless domains (Urban UAV 28 GHz and Indoor Wi-Fi 5 GHz CSI) using matched scenarios/seeds, fair baseline policies, controlled ablations, and strictly zero ground-truth access inside operational control loops.

## 2. Existing Baseline
- **UAV (Phase 9.4)**: `2,575` episodes preserved untouched in `simulation/outputs/phase9_4/`. Previously lacked Holm-Bonferroni correction across the 120-comparison primary family.
- **Indoor (Phase 11)**: `indoor_wifi/outputs/indoor_wifi_benchmark_report.json` preserved untouched; previously tested benign SNR regimes (`31–59 dB`) where `STATIC == REACTIVE` and `0` outages occurred across all policies, and passed GT `actors` into `cur_actors_for_obs_snr`.

## 3. Changes Made
- Built `simulation/phase15_benchmark.py` running `270` newly executed matched Indoor episodes (`6` cases × `5` seeds `301–305` × `9` policy/ablation variants) using strictly causal EKF `est_actors` inside control (`strict_no_gt_in_control = true`), deterministic `zlib.crc32` seeding, and three adverse regimes (`DENSE_OCCUPANCY` + `-80 dBm` interference, unseen `CONFERENCE_ROOM:DOOR_OBSTRUCTION` + `-78 dBm`, unseen `CORRIDOR_LAB:AP_DEGRADATION` + `-75 dBm`).
- Applied **Holm-Bonferroni step-down correction** across both Indoor (`9` comparisons) and frozen UAV Phase 9.4 (`120` pairwise comparisons across `D1–D8` × `5` baselines × `3` core metrics).

## 4. Files Created
- `simulation/phase15_benchmark.py`
- `PHASE_15_BENCHMARK_RESULTS.json`
- `PHASE_15_ABLATION_RESULTS.json`
- `PHASE_15_STATISTICAL_ANALYSIS.json`
- `PHASE_15_FINAL_REPORT.md`

## 5. Scientific Results — Indoor Wi-Fi (Adverse + Standard Regimes, `n = 30` Paired Episodes)
| Policy | Mean SNR (dB) | P10 SNR (dB) | Min SNR (dB) | PDR | Throughput (Mbps) | Fairness | Outage Steps | Mean Switches | EKF RMSE (m) |
|---|---|---|---|---|---|---|---|---|---|
| `STATIC` | `35.71` | `21.05` | `16.12` | `0.9092` | `106.33` | `0.9830` | **`128`** | `0.00` | `0.3177` |
| `REACTIVE` | `42.40` | `30.50` | `23.80` | `0.9901` | `117.35` | `0.9985` | `0` | `0.90` | `0.3177` |
| `GREEDY_NON_COOP` | `51.39` | `47.27` | `41.12` | `1.0000` | `119.92` | `1.0000` | `0` | `3.47` | `0.3177` |
| `COOPERATIVE_REACTIVE` | `51.39` | `47.27` | `41.12` | `1.0000` | `119.92` | `1.0000` | `0` | `3.47` | `0.3177` |
| **`FULL_INDOOR_AETHERSENSE`** | **`51.35`** | **`47.22`** | **`41.01`** | **`1.0000`** | **`119.91`** | **`1.0000`** | **`0`** | `3.77` | `0.3177` |

### Paired Statistical Comparisons (Holm-Bonferroni Adjusted, Experimental Unit = Episode)
| Comparison (`B - A`) | Mean Diff | `p_raw` | `p_holm` | Cohen's `d` |
|---|---|---|---|---|
| `FULL` vs `STATIC` Mean SNR | **`+15.65 dB`** | `1.71e-6` | **`1.53e-5`** | `+2.10` |
| `FULL` vs `STATIC` P10 SNR | **`+26.18 dB`** | `1.70e-6` | **`1.53e-5`** | `+2.48` |
| `FULL` vs `REACTIVE` Mean SNR | **`+8.96 dB`** | `1.71e-6` | **`1.53e-5`** | `+7.62` |
| `FULL` vs `REACTIVE` P10 SNR | **`+16.73 dB`** | `1.71e-6` | **`1.53e-5`** | `+3.89` |
| `FULL` vs `ABL_NO_REFLECTIONS` Mean SNR | **`+0.71 dB`** | `1.71e-6` | **`1.53e-5`** | `+0.58` |
| `FULL` vs `COOPERATIVE_REACTIVE` Mean SNR | `-0.04 dB` | `0.050` | `0.200` (n.s.) | `-0.38` |
| `FULL` vs `ABL_NO_SAFETY_GATE` Switches | `-0.07` | `0.317` | `0.570` (n.s.) | `-0.18` |
| `FULL` vs `ABL_NO_UNCERTAINTY_PENALTY` Mean SNR | `-0.02 dB` | `0.285` | `0.570` (n.s.) | `-0.18` |

**Honest Findings**:
- In adverse indoor regimes (dynamic metal door, AP degradation/outage, dense occupancy, `-75..-80 dBm` interference), `FULL_INDOOR_AETHERSENSE` eliminates all `128` outage device-steps suffered by `STATIC` and gains `+8.96 dB` mean / `+16.73 dB` P10 SNR over `REACTIVE` (`p_holm = 1.53e-5`), with single-bounce wall reflections adding `+0.71 dB` (`p_holm = 1.53e-5`).
- Under 250 ms discrete stepping with strong AP diversity, `FULL` achieves parity with `COOPERATIVE_REACTIVE` (`-0.04 dB`, n.s.) and exhibits the expected **sensing-vs-communication coupling** (`movement_f1` `0.27` on `FULL` vs `0.84` on `STATIC`) because switching off disturbed links reduces human disturbance observed on the active serving link.

## 6. Scientific Results — Urban UAV Phase 9.4 (Holm-Bonferroni Consolidation)
- Corrected family size: **`120`** paired comparisons (`D1–D8` × `5` baselines × `{min_snr_db, mean_snr_db, capacity_violations}`).
- **`86 / 120`** comparisons remain statistically significant after Holm-Bonferroni correction (`p_holm < 0.05`).
- In `D8_COMBINED_ADVERSE`, `FULL_AETHERSENSE` raises `min_snr_db` by **`+45.21 dB`** (`d = 4.93`, `p_holm < 1e-6`) vs `STATIC`, `REACTIVE`, and `PREDICTIVE_NON_COOPERATIVE`.

## 7. Known Limitations
- All experiments are software simulations; no physical RF hardware measurements.
- Phase 9.4 frozen artifacts were analyzed read-only (`frozen_artifacts_modified = false`).

## 8. Verdict
**PASS**
