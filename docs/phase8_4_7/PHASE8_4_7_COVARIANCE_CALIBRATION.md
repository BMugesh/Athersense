# Phase 8.4.7 — Covariance Calibration & Demo 2 NEES (`16.67`) Investigation

**Date:** 2026-12-14  
**Source Data:** [ghost_and_calibration_audit.json](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_4_7/ghost_and_calibration_audit.json), `sensing/phase8_3_1/experiment_runner.py:328-336`

---

## 1. Root Cause of Demo 2 NEES = `16.672`

Phase 8.3.1 reported `mean_pos_nees = 16.672` on `p8_3_demo2_two_node_crossing` vs. `0.869` on Demo 1 and `0.876` on Held-Out. Separating **true-target tracks (`err <= 12.0 m`)** from **confirmed multipath ghost tracks (`err > 12.0 m`)** reveals the exact cause:

| Scenario | All-Track Seq Mean NEES | True-Target Seq Mean NEES | Ghost-Track Mean NEES | Seq Median NEES | True-Target CI Mean NEES |
|---|---:|---:|---:|---:|---:|
| `p8_3_demo1_obstructed_drone` | 0.869 | **0.262** (`n=16`) | 5.731 (`n=2`) | 0.188 | 0.180 |
| `p8_3_demo2_two_node_crossing` | **16.672** | **0.120** (`n=30`) | **66.329** (`n=10`, `HFUS_011`) | 0.133 | 0.431 |
| `p8_3_demo3_blockage_advisory` | 25.881 | **0.047** (`n=15`) | 64.631 (`n=10`, `HFUS_004/005`) | 0.066 | 0.034 |
| `p8_3_1_heldout_backup_viable_blockage` | 0.876 | **0.876** (`n=19`) | — (`n=0`) | 0.370 | 1.520 |
| `p8_3_1_tight_crossing_fast` | 41.689 | **0.095** (`n=14`) | 94.626 (`n=11`, `HFUS_007`) | 0.187 | 0.108 |

**Finding:** For 3-DOF position NEES ($\chi^2_3$, expected value `3.0`), sequential EKF with SNR-adaptive `R_k` (`compute_adaptive_meas_stds`) is **consistent and slightly conservative** on all true targets (`0.047–0.876`, median `0.066–0.370`). The `16.672` figure on Demo 2 was driven **100% by `HFUS_011`** (`44.5–60.0 m` multipath ghost error divided by `5.46–8.96 m` EKF `pos_std_m`, yielding per-frame ghost NEES `63.4–87.9`).

---

## 2. Sequential Adaptive Covariance vs. Track-Level CI vs. Decision Confidence

| Approach | True-Target Accuracy (`MOTP` / RMSE) | Continuity | Covariance Consistency | Observed Trade-Off |
|---|---|---|---|---|
| **Sequential Adaptive EKF (`HardenedMultiSensorTracker`)** | Best (`0.36–1.87 m` MOTP) | Best (`0.59–0.81`) | Consistent on true targets (`0.05–0.88` NEES); fails only when a ghost confirms (`66.3` NEES) | Tighter covariance; higher continuity under single-sensor partial occlusion (`0.810` vs `0.143` on Held-Out) |
| **Track-Level Covariance Intersection (`CI`)** | Coarser (`0.92–3.03 m` MOTP) | Lower (`0.07–0.71`) | Conservative (`mean_ci_cov_trace = 14.62` Demo 2, `30.23` Tight Crossing); `true_ci_nees = 0.03–1.52` | Prevents cross-sensor double-counting, but drops continuity when either single-sensor tracker loses confirmation |
| **Decision-Confidence Calibration (`HardenedSensingAdvisory`)** | — | — | `conf = 1 / (1 + 0.1 * pos_std) * (0.55 if LOST else 1.0)` | Lower covariance does not guarantee lower true error if the track is a multipath ghost (`HFUS_011` had `pos_std = 5.3 m`, `err = 45.3 m`) |

**Conclusion:** Covariance calibration must be paired with **ghost-track rejection** (`filter_and_rank_tracks`), because a well-calibrated Kalman covariance around a two-bounce reflection still reports high confidence around the wrong physical location.
