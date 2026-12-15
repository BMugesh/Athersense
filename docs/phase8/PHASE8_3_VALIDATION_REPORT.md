# Phase 8.3 — Validation Report & Honest Scientific Assessment

## 1. Execution & Hardware Resource Summary
Executed via `C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe sensing/bistatic/bistatic_validation.py` on Windows 11 with NVIDIA RTX 4050 Laptop GPU (6 GB VRAM), Sionna RT 2.2.1, Mitsuba 3.9.1, and Dr.Jit 1.5.0:
- **Munich Scene Loads (`scene_loads_count`)**: `1` (loaded once and reused across all 5 dual-node scenarios).
- **Total Validation Runtime**: `727.23 s` (~12.1 min end-to-end including ray tracing, DSP, fusion, trajectory AI training/testing, and Demo 3 comm simulation).
- **Memory Footprint**: `3024.11 MB` CPU RSS; `345.0 MB` used / `6141.0 MB` total GPU VRAM (`5576.0 MB` free).
- **Real-Time Fusion Latency**: `1.084 ms` to `3.120 ms` per frame (CPU), comfortably below the `250 ms` frame interval.

All quantitative results below come directly from `simulation/outputs/phase8_3/phase8_3_validation_report.json`.

---

## 2. Scenario Detection, Localization & Fusion Tracking Benchmarks

### Table 1 — Dual-Node Detection & Tracking Summary
| Scenario | Split | Mono `Pd` | Bi `Pd` | Primary Pos RMSE (m) | Backup Pos RMSE (m) | **Fused Pos RMSE (m)** | Primary Vel RMSE (m/s) | **Fused Vel RMSE (m/s)** | Fused ID Switches | Track Continuity (Prim / Fused) |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| `p8_3_demo1_obstructed_drone` | test | 0.5556 (LoS 0.8824) | 0.4074 (LoS 0.6471) | 2.7004 | 3.2433 | 3.1073 | 4.1733 | 6.2551 | 1 | 0.7037 -> **0.8519** |
| `p8_3_demo2_two_node_crossing` | test | **1.0000** | **1.0000** | 1.3499 | 5.3949 | **0.7200** | 2.0193 | **1.2581** | **0** | 0.8947 -> 0.8947 |
| `p8_3_demo3_blockage_advisory` | test | 0.5200 (LoS 0.8125) | 0.4800 (LoS 0.7500) | 2.5001 | 2.4085 | 3.6685 | 2.8264 | 3.0576 | **0** | 0.8000 -> **0.8800** |
| `p8_3_train_curved_plaza` | train | **1.0000** | **1.0000** | 5.3425 | 6.6211 | **3.8235** | 10.4215 | **8.8254** | 2 | 0.9048 -> 0.9048 |
| `p8_3_train_primary_only_nw` | train | 0.8667 | 0.2000 | 3.2377 | 2.2288 | **1.0346** | 6.8387 | **0.6506** | **0** | 0.4667 -> **0.6000** |

> **Important Metric Caveat**: In `bi_localization`, `pos_3d_rmse_m` (`4.47 m`, `2.86 m`, `1.88 m`, `2.25 m`, `1.88 m` across the 5 scenarios) accurately measures world-frame Cartesian localization error against ground truth. However, because `bistatic_validation.py` calls the legacy monostatic `compute_localization_metrics` helper, the legacy `range_rmse_m` and `azimuth_rmse_deg` subfields compare bistatic path-sum `L_bi` and `gNB_backup`-frame azimuth against `gNB_primary`-referenced ground truth columns (`gt_range_m`, `gt_azimuth_deg`), so those legacy polar subfields should not be read as raw bistatic calibration errors.

### Key Findings Across the Three Requested Demonstrations

#### Demo 1 — Obstructed Drone (`p8_3_demo1_obstructed_drone`, `simulation/outputs/phase8_3/demo1_obstructed_drone.png`)
- **Primary Blind Spot Recovery**: When the drone entered the Neues Rathaus NW shadow (`t = 3.0..5.25 s`), primary-only tracking dropped out at `t = 4.5..5.75 s` (`track_continuity = 0.7037`), whereas multi-sensor fusion maintained track continuity across the blockage window (`track_continuity = 0.8519`, `tp_tracks = 23/27` vs `19/27`), receiving `10 BOTH`, `11 PRIMARY_ONLY`, `9 BACKUP_ONLY`, and `24 COASTING` updates.
- **Honest Limitation**: Neither node achieved `pd_nlos > 0` for standalone 3D-ellipsoid matched detections when primary direct LoS was blocked (`pd_nlos = 0.0`), and unconfirmed residual CFAR clutter detections (`~3.2–3.5 FP/frame`) spawned spurious ghost tracks (`fp_tracks = 31`, `MOTA = -0.3333`) plus drift (`up to 20 m` late error) after deep shadow turning. The backup node improves continuity but **does not eliminate all NLoS blind spots or false clutter tracks**.

#### Demo 2 — Two-Node Crossing Tracking (`p8_3_demo2_two_node_crossing`, `simulation/outputs/phase8_3/demo2_two_node_fusion.png`)
- Both `gNB_primary` and `gNB_backup` achieved `Pd = 1.000` (`38/38`) across both crossing UAVs without using any ground-truth IDs during association or tracking.
- **Fusion Accuracy Gain**: Sequential dual-node EKF fusion cut 3D position RMSE to **`0.7200 m`** (a **46.7% reduction** vs. `1.3499 m` primary-only and an **86.7% reduction** vs. `5.3949 m` backup-only), reduced 3D velocity RMSE to **`1.2581 m/s`** (vs. `2.0193 m/s` primary-only and `6.3638 m/s` backup-only), and maintained **`0` ID switches** with `34 BOTH`, `6 PRIMARY_ONLY`, `14 BACKUP_ONLY` sensor updates.
- Remaining flaw: `fp_tracks = 33` (`MOTA = 0.0263`) from dual-sensor clutter birth remains a key tuning item (e.g., higher `min_birth_snr_db` or tighter clutter filtering).

#### Demo 3 — Predictive Network Intelligence (`p8_3_demo3_blockage_advisory`, `demo3_trajectory_ai_and_blockage_advisory.png`)

##### A. Causal Trajectory Prediction Benchmark (`split == "train"` vs `split == "test"`)
| Horizon | Train / Test Windows | Constant Velocity RMSE (m) | Constant Accel RMSE (m) | KF Rollout RMSE (m) | PyTorch GRU RMSE (m) |
|---|---:|---:|---:|---:|---:|
| **250 ms** | 60 / 133 | 1.5109 | **1.4971** | 1.5109 | 1.9559 |
| **500 ms** | 52 / 120 | 2.4246 | **2.3608** | 2.4246 | 3.3919 |
| **1000 ms** | 36 / 94 | 4.5490 | **4.3718** | 4.5490 | 6.9077 |

- **Scientific Conclusion**: With limited training trajectories (`36–60` windows), the PyTorch GRU overfits and **underperforms** the simpler kinematic baselines by `29%–51%` across every horizon. Per Phase 8.3 acceptance criteria, **CA and KF Rollout are retained** rather than promoting the GRU.

##### B. Blockage Advisory & Communication Controller Comparison
| Strategy | Caution Advisories | Outage Duration (s) | Degradation Duration (s) | Mean SNR (dB) | P10 SNR (dB) | Mean Throughput (Mbps) | Beam / Link Switches | False Interventions |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `comm_only_predictive` | N/A | 0.25 | 0.25 | **19.8278** | **11.4166** | **457.24** | 2 / 0 | 0 |
| `sensing_assisted_predictive` | **3** | 0.25 | 0.50 | 18.4224 | 11.3224 | 445.19 | 3 / 2 | 0 |

- **Honest Behavior**: `BlockageAdvisoryGenerator` emitted `3` uncertainty-gated warnings starting at `t = 3.25 s` (`0.75 s` before the `t = 4.00 s` blockage corner) with `0` false interventions (`degradation` occurred within the 2-step window). However, triggering an earlier link handover at `t = 3.5–3.75 s` temporarily switched onto a lower-SNR `gNB_backup` beam (`-1.41 dB` lower mean SNR, `+0.25 s` longer degradation duration) before settling after the corner. Consistent with Phase 7 findings, early predictive handover trades average SNR for early handover readiness and is not universally superior.

---

## 3. Acceptance Checklist & Known Limitations
1. Physical bistatic delay/Doppler equations verified analytically and in Sionna RT 2.2.1 `RCSSolver`.
2. Dual-leg TX-to-target and target-to-RX visibility evaluated independently without leakage.
3. Cross-sensor Hungarian pairing + sequential EKF + Covariance Intersection (`mean_ci_cov_trace = 46.376` on curved plaza) executed without GT IDs.
4. Trajectory prediction causally evaluated; analytical KF/CA beats small-sample GRU and is kept.
5. Comm-only controller and Phase 2–7 / 8.1 / 8.2 baselines remain completely intact.
6. **Known Limitations**:
   - Dual-sensor CFAR clutter birth (`min_birth_snr_db = 4.5 dB`, `pfa = 1e-5`) elevates track `FP` counts (`fp_tracks = 31–57` in several runs), hurting `MOTA`.
   - When both direct paths are occluded by Munich buildings, backup specular reflections exhibit positive excess range that cannot be inverted without wall-geometry priors, so coverage is not universal.
   - Five synthetic episodes remain a compact research benchmark rather than statistical proof of arbitrary urban generalization.
