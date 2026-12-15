# Phase 8.4.7 — Multipath Ghost Safety Audit

**Date:** 2026-12-14  
**Data Artifacts:** [ghost_and_calibration_audit.json](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_4_7/ghost_and_calibration_audit.json), [ghost_filter_eval.json](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_4_7/ghost_filter_eval.json)

---

## 1. Confirmed Multipath Ghost Inventory Across Scenarios

A confirmed track (`CONFIRMED`) is **not** automatically a real target. Auditing all Phase 8.3.1 / 8.4 cached scenarios against ground-truth trajectories (`err > 12.0 m`) identified the following false confirmed multipath ghost tracks:

| Scenario | Ghost Track IDs | Contributing Sensor(s) | Error to GT (m) | `pos_std_m` | Geometric Visibility from Reporting Sensor |
|---|---|---|---:|---:|---|
| **Demo 1** (`obstructed_drone`) | `HFUS_007` (2 frames) | `PRIMARY_ONLY` | 16.6–17.1 | 6.64–7.54 | Occluded at `f=25` (`vis_prim=False`) |
| **Demo 2** (`two_node_crossing`) | `HFUS_011` (10 frames) | `BACKUP_ONLY`, `COASTING` | 44.5–60.0 | 5.46–8.96 | Occluded at `f=11..14` (`vis_back=False`) |
| **Demo 3** (`blockage_advisory`) | `HFUS_004` (6 fr), `HFUS_005` (4 fr) | `BACKUP_ONLY`, `COASTING` | 54.5–69.1 / 124.5–132.8 | 6.83–14.64 | **100% occluded (`vis_back=False` on all active frames)** |
| **Held-Out** (`backup_viable`) | `HFUS_005` (2 frames, `err=10.5–11.4 m`) | `PRIMARY_ONLY` | 10.5–11.4 | 5.89–6.00 | Residual single-sensor split near `f=19..20` |
| **Tight Crossing Fast** | `HFUS_007` (11 frames) | `BACKUP_ONLY`, `BOTH`, `PRIMARY_ONLY` | 42.1–54.1 | 4.17–7.67 | Occluded at `f=6`, open-plaza specular mirror echo `f=7..11` |

---

## 2. How Ghosts Could Influence Downstream Closed-Loop Control

1. **Baseline vulnerability:** `orchestrator.py:137` and `decision_engine.py:67,145` previously indexed `fused_tracks[0]` blindly. While `HFUS_001` happened to occupy index `0` in Demos 1–3, any real-track deletion during prolonged NLoS promotes a ghost (`HFUS_004`, `HFUS_005`, `HFUS_011`) to index `0`, corrupting:
   - `HardenedBlockageAdvisoryGenerator` ray-casts and `backup_los_prob`
   - `_select_sensing_schedule` (`pos_std_m >= 3.5 m` triggers permanent `PRIORITY_HIGH_CONF` `eta_s = 0.08` bandwidth overhead)
   - Trajectory-aware beam tie-breaking (`predicted_trajectory_m[250]`).

---

## 3. Controlled Geometric & Sensor-Agreement Ghost Filter Evaluation

Implemented `filter_and_rank_tracks` in [safety_and_verification.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_4/safety_and_verification.py) without weakening `HardenedMultiSensorTracker` confirmation thresholds:

| Scenario | Total Ghost Frames | Rejected Ghost Frames | Remaining Ghost Frames | True Track Frames Falsely Rejected |
|---|---:|---:|---:|---:|
| `p8_3_demo1_obstructed_drone` | 2 | 1 | 1 | **0** |
| `p8_3_demo2_two_node_crossing` | 10 | 6 | 4 (open/coasting) | **0** |
| `p8_3_demo3_blockage_advisory` | 10 | 6 (all active) | 4 (`COASTING`, ranked last) | **0** |
| `p8_3_1_heldout_backup_viable_blockage` | 0 | 0 | 0 | **0** |
| `p8_3_1_tight_crossing_fast` | 11 | 1 (`f=6`) | 10 (open-plaza mirror ghost) | **0** |

**Key Limitation Documented:** Geometric LoS consistency rejects 100% of active occluded-wall ghosts (`HFUS_004`, `HFUS_005` in Demo 3) with **0 false rejections of true targets**, but cannot reject an **unoccluded two-bounce specular mirror ghost** placed inside open plaza space (`HFUS_007` in `tight_crossing_fast` `f=7..11`, where `vis_prim=True, vis_back=True` at `42–52 m` error). Resolving specular mirror ghosts requires multi-bounce facade-reflection modeling (deferred to Phase 8.5).
