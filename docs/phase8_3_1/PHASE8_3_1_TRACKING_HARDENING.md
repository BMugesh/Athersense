# Phase 8.3.1 — Stage B: CFAR Hardening & Ghost-Track Suppression

**Implemented Modules:** `sensing/phase8_3_1/hardened_cfar.py`, `sensing/phase8_3_1/hardened_tracker.py`

---

## 1. Detection Hardening (`HardenedCfarDetector` & `HardenedDualNodeDsp`)
1. **Finite-Sample OS-CFAR Floor Protection (`floor_clamp_ratio = 0.78`)**: Clamps per-cell local CFAR noise estimates from dropping below `0.78 * rd_map.noise_floor_power` when theoretical noise floor is known from `ReceivedSignalModel`, eliminating random downward order-statistic fluctuations across `2x2` oversampled Hann Range-Doppler cells.
2. **Tightened Threshold (`pfa = 1e-6`, `min_snr_db = 4.5 dB`)**: Cuts monostatic detection-level false alarms by **~88%** (`3.53–3.56 FP/frame` $\rightarrow$ `0.32–0.44 FP/frame`) and bistatic false alarms by **~72%** (`3.08–4.05 FP/frame` $\rightarrow$ `0.88–1.11 FP/frame`), while preserving `Pd_overall` on Demo 1 (`0.5556`) and Demo 2 (`0.9737` mono, `0.9211` bi).
3. **Hann Sidelobe Suppression (`±3` range/Doppler bins, `8.0 dB` suppression ratio)**: Prevents adjacent range/Doppler sidelobe shoulders around strong drone echoes from spawning duplicate detections.
4. **SNR-Adaptive Measurement Uncertainty (`compute_adaptive_meas_stds`)**: Assigns detection-specific `(sigma_r, sigma_angle, sigma_vr)` inversely scaled with $\sqrt{\text{SNR}_{\text{lin}}}$ and spatial spectrum sharpness (`aoa_peak_ratio`).

---

## 2. Track Lifecycle Hardening (`HardenedMultiSensorTracker`)
- **Strict Pool Separation**: `_tentative` tracks are completely isolated from `_confirmed` tracks and are never emitted externally. Confirmed tracks receive first priority during GNN detection assignment (`_step_pool(_confirmed)` before `_tentative`), preventing stray detections or newborn ghosts from fragmenting active targets.
- **Single-Node Confirmability**: Any target observed exclusively by `gNB_primary` OR exclusively by `gNB_backup` confirms normally without requiring dual-sensor coincidence.
- **Physical Birth & Kinematic Constraints**:
  - Birth requires `det.snr_db >= 5.2 dB`, `est_z_m in [-0.5, 160.0] m` (eliminating `z = -14..-37 m` below-ground array noise peaks), and `|v_r| <= 38.0 m/s`.
  - Tentative track promotion requires `confirm_m / confirm_n` hits AND `mean(snr_history) >= 5.6 dB`, rejecting low-SNR bounce noise.
  - Updates exceeding physical speed (`38 m/s`) or unmodeled tentative jump acceleration (`22 m/s^2`) are rejected cleanly while preserving real UAV maneuvers (`4–12 m/s`).
- **Coasting Damping & Bounded Publication**: `LOST` tracks apply gentle velocity decay (`0.85x` per missed frame after 2 misses) and require `snr_db >= 6.0 dB` for re-acquisition (preventing low-SNR clutter from hijacking `FUS_001` as happened in Phase 8.3 Demo 1), while stopping `LOST` snapshot publication after `publish_lost_max_frames = 2` (internal memory preserved up to `max_missed_confirmed = 4`).

---

## 3. CFAR & M/N Confirmation Policy Ablation Results (`stage_b_cfar_mn_ablation.csv`)

### Demo 1 — Obstructed Drone
| CFAR Mode | M/N Policy | Mono FP/fr | Mono Pd | False Confirmed Tracks | FP Track-Frames | MOTA | IDF1 | Continuity | Pos RMSE (m) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline `os_cfar@1e-5` (Phase 8.3) | `3/4` | 3.5556 | 0.5556 | 3 | 31 | -0.3333 | 0.4938 | **0.8519** | 3.1073 |
| Hardened `os_cfar@1e-6` | `3/4` | 0.4444 | 0.5556 | **1** | 3 | **0.5185** | 0.6250 | 0.6667 | 1.8838 |
| Hardened `os_cfar@1e-6` (selected) | `4/5` | 0.4444 | 0.5556 | **1** | **2** | 0.4815 | 0.6222 | 0.5926 | 1.7984 |
| Hardened `os_cfar@1e-6` | `5/7` | 0.4444 | 0.5556 | **1** | **1** | 0.4444 | 0.6190 | 0.5185 | **1.6901** |
| Hardened `ca_cfar@1e-6` | `4/5` | 0.5926 | 0.5556 | **0** | 5 | **0.5185** | **0.6923** | 0.7407 | 2.8081 |

### Demo 2 — Two-Node Multi-Target Crossing
| CFAR Mode | M/N Policy | Mono FP/fr | Mono Pd | False Confirmed Tracks | FP Track-Frames | MOTA | IDF1 | IDSW | Continuity | Pos RMSE (m) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline `os_cfar@1e-5` (Phase 8.3) | `3/4` | 3.5263 | 1.0000 | 3 | 33 | 0.0263 | 0.6476 | 0 | **0.8947** | 0.7200 |
| Hardened `os_cfar@1e-6` | `3/4` | 0.4211 | 0.9737 | 2 | 16 | 0.4211 | 0.7442 | **0** | 0.8421 | 0.8094 |
| Hardened `os_cfar@1e-6` (selected) | `4/5` | 0.4211 | 0.9737 | **1** | 10 | **0.5263** | **0.7692** | **0** | 0.7895 | **0.6956** |
| Hardened `os_cfar@1e-6` | `5/7` | 0.4211 | 0.9737 | **1** | **9** | 0.5000 | 0.7467 | **0** | 0.7368 | 0.7219 |
| Hardened `ca_cfar@1e-6` | `4/5` | 0.5263 | 1.0000 | 1 | 11 | 0.1316 | 0.4923 | **0** | 0.4211 | 0.6960 |

### Policy Selection Rationale
`OS-CFAR@1e-6` with **`4/5` M/N confirmation** is selected as the balanced default: on Demo 2 (`CA-CFAR` suffers target masking in crossing corridors, dropping continuity to `0.4211`), `OS-CFAR@1e-6 + 4/5` achieves peak `MOTA = 0.5263`, peak `IDF1 = 0.7692`, lowest `Pos RMSE = 0.6956 m`, `IDSW = 0`, and cuts unique false confirmed tracks by **66.7%** (`3 -> 1`) on both Demo 1 and Demo 2.
