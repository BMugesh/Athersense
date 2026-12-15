# Phase 8.3.1 — Stage A: Baseline Audit of Phase 8.3 Sensing & Fusion

**Audit Date:** 2026-12-13  
**Audited Revision Artifacts:** `simulation/outputs/phase8_3/phase8_3_validation_report.json`, `simulation/outputs/phase8_3/phase8_3_demo_traces.json`  
**Audited Code Modules:** `sensing/detection/cfar.py`, `sensing/dsp/range_doppler_processor.py`, `sensing/dsp/received_signal_model.py`, `sensing/localization/cartesian_localizer.py`, `sensing/bistatic/bistatic_dsp.py`, `sensing/bistatic/bistatic_validation.py`, `sensing/fusion/multi_sensor_association.py`, `sensing/fusion/track_fusion.py`, `sensing/tracking/track_manager.py`, `sensing/tracking/ekf_tracker.py`, `sensing/tracking/data_association.py`, `sensing/evaluation/tracking_metrics.py`, `sensing/advisory/blockage_advisory.py`, `sensing/advisory/comm_integration.py`.

---

## 1. Reproduced Baseline Configurations & Random Seeds
From `sensing/bistatic/bistatic_validation.py` and `sensing/bistatic/bistatic_config.py`:
- **Seeds:** `seed = 42` (`OfdmWaveformGenerator`, `ReceivedSignalModel`, `SensingSolverConfig`), bistatic frame seed offset `+5000`.
- **Waveform:** `fc = 28.0 GHz`, `B = 100 MHz`, `df = 240 kHz`, `N_sc = 416`, `M = 256` pulses, `PRI = 60 us`, `dt = 0.25 s`, `tx_mode = "boresight_beam"`.
- **Ray Tracer:** Sionna RT 2.2.1 `RCSSolver(max_depth=2, los=True, specular_reflection=True, synthetic_array=True)` + cached `PathSolver(max_depth=1)` static clutter.
- **CFAR:** `CfarConfig(method="os_cfar", pfa=1e-5, guard_range=2, guard_doppler=2, train_range=6, train_doppler=6, train_stride=2, os_quantile=0.75, cluster_detections=True)`, `dof_per_cell = 32`. Monostatic `min_range_m = 4.0`, bistatic `min_range_m = 55.0`.
- **Tracker Lifecycle (`MultiSensorFusionTracker`):** `confirm_m = 3, confirm_n = 4`, `max_missed_tentative = 2`, `max_missed_confirmed = 8`, `min_birth_snr_db = 4.5 dB`, Cartesian gate `20.0 m`, Mahalanobis gate `30.0` (mono) / `35.0` (bi), AoA-only fallback `d2_ang <= 16.0` (`max_angle_gate_deg = 15.0`).

---

## 2. Exact Baseline Measurements Preserved
| Scenario | Mono FP/fr | Bi FP/fr | Unique Fused Tracks | Real GT Targets | `tp_tracks` | `fp_tracks` (track-frames) | MOTA | IDF1 | Continuity | Pos RMSE (m) | IDSW |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Demo 1 (`p8_3_demo1_obstructed_drone`) | 3.5556 | 3.2222 | 5 | 1 | 23/27 | 31 | -0.3333 | 0.4938 | 0.8519 | 3.1073 | 1 |
| Demo 2 (`p8_3_demo2_two_node_crossing`) | 3.5263 | 4.0526 | 5 | 2 | 34/38 | 33 | 0.0263 | 0.6476 | 0.8947 | 0.7200 | 0 |
| Demo 3 (`p8_3_demo3_blockage_advisory`) | 3.5600 | 3.0800 | 5 | 1 | 22/25 | 47 | -1.0000 | 0.4681 | 0.8800 | 3.6685 | 0 |

---

## 3. Forensic Root Causes Identified

### Issue 1: Definition of `fp_tracks` vs. Unique False Confirmed Tracks
- In `sensing/evaluation/tracking_metrics.py`, `fp_tracks` counts **unmatched track-frame occurrences** (`sum_frame len(unmatched snapshots)`), whereas `unique_confirmed_track_ids` enumerates **distinct published track IDs**.
- Both metrics degraded severely because Phase 8.3 spawned **3–4 false confirmed tracks per scenario**:
  - Demo 1 (`5` published tracks for `1` GT target): `FUS_002` (15 frames), `FUS_006` (9 frames), `FUS_007` (3 frames — split of `FUS_001`), `FUS_008` (2 frames).
  - Demo 2 (`5` published tracks for `2` GT targets): `FUS_003` (16 frames), `FUS_007` (10 frames), `FUS_008` (7 frames).
  - Demo 3 (`5` published tracks for `1` GT target): `FUS_003` (16 frames), `FUS_005` (12 frames), `FUS_006` (9 frames), `FUS_009` (10 frames).

### Issue 2: Elevated CFAR False Alarms (`3.1–4.1 FP/frame`) and Non-Physical Ghost Detections
Direct diagnostic inspection of Demo 2 (`max_depth=2`) Range-Doppler maps revealed:
1. **OS-CFAR `chi2` Multi-Antenna Threshold Under-Estimation (`cfar.py:124-126`)**: For `dof_per_cell = 32` (`16` non-coherent RX elements), `CfarDetector2D` uses the asymptotic ratio `chi2.ppf(1 - pfa, 32) / chi2.ppf(0.75, 32) = 71.13 / 36.19 = 1.965` (`2.93 dB`). Because the training window uses `train_stride = 2` on `2x2` oversampled Hann-windowed bins (`ENBW = 1.5`), effective independent training count is small (`~16–20`), so downward fluctuations in the 75th-percentile sample estimate cause pure thermal noise peaks at `SNR = 3.39–3.40 dB` to cross threshold `2–3 times/frame` across the ~240,000-cell RD surface.
2. **2-Bounce Wall Reflections (`chain=[1,16]` / `[16,1]`) at `3.3–4.1 dB`**: Multi-bounce reflections (`max_depth=2`) produce persistent low-SNR echoes (e.g., `L_bi = 230.7 m`, `fd = 195 Hz`, `3.65 dB`), whereas direct UAV targets in open LoS measure `11.0–15.5 dB`. With `min_birth_snr_db = 4.5 dB` and no minimum track confirmation SNR or `z >= 0` physical altitude bound, weak clutter/bounce peaks and back-lobe AoA ambiguities localized underground (`z = -14.3 m`, `-27.2 m`, `-37.6 m`) or south of `gNB_primary` (`y = -46..-74 m`), spawning `FUS_006` and `FUS_009`.

### Issue 3: Permissive Confirmation (`3/4`) and Excessive Coasting (`max_missed_confirmed = 8`)
1. `confirm_m = 3, confirm_n = 4` allowed noisy spikes (`min_birth_snr_db = 4.5 dB`) plus 2 weak fallback associations (even a single `1-hit` sensor update within `20 m`!) to confirm into persistent ghost tracks (e.g., `FUS_006` in Demo 1 had `1 PRIMARY_ONLY` + `8 COASTING` frames; `FUS_006` in Demo 3 had `1 BACKUP_ONLY` + `8 COASTING` frames!). Wait: why did `FUS_006` confirm with 1 published `PRIMARY_ONLY` frame? Because it accumulated 3 weak hits while `TENTATIVE` over frames `8..11`, confirmed on frame `11` at `z = -14.3 m`, then immediately lost signal and **published `LOST` coasting frames for 8 consecutive frames (`max_missed_confirmed = 8`)**, inflating `fp_tracks` by `+8` to `+12` track-frames per ghost!
2. In Demo 2, `FUS_003` latched onto persistent `[16, 1]` wall-bounce bistatic reflections (`12 BACKUP_ONLY` updates at `(40.3, 131.9)`), illustrating why unvalidated `BACKUP_ONLY` tracks built on invalid/high-residual bistatic ellipsoids or unvalidated multipath bounces survive without physical kinematic consistency.

### Issue 4: Exact Root Cause of Demo 1 Late-Turn Tracking Drift (`FUS_001` & Split `FUS_007`)
Tracing `FUS_001` frame by frame from `phase8_3_demo_traces.json`:
- `f=10..11` (`t=2.50..2.75 s`): Accurate lock at `[-12.4, 65.6, 9.3]`, `v = [-9.6, -3.0, -0.2]`.
- `f=12..14` (`t=3.00..3.50 s`): Drone enters Neues Rathaus shadow (`m_los=False`); `FUS_001` coasts linearly West (`-14.8 -> -19.6 m`).
- `f=15..21` (`t=3.75..5.25 s`): Drone turns sharply North at `f=18` (`[-20, 62] -> [-17, 69.5]`). `gNB_backup` provides `BACKUP_ONLY` updates (`aoa_only`), but bearing-only updates from NW `[-45, 105]` cannot rapidly arrest the westward EKF velocity prior, leaving `FUS_001` at `[-23.4, 66.2]` with `vx = -4.9 m/s` at `f=21`.
- `f=22` (`t=5.50 s`): Primary LoS recovers (`GT = [-16.0, 72.0, 10.0]`), while `FUS_001` predicts West to `[-24.6, 66.2]`. Among `7` primary CFAR detections (`md=7`, inflated by OS-CFAR noise/clutter!), a spurious detection at `[-29.3, 76.7, 11.7]` (`7.4 m` from `FUS_001` prediction) is closer than the real drone (`10.4 m` East), **hijacking `FUS_001` West to `-32.7 m`** while the true drone detections at `[-16, 72]` spawn duplicate track **`FUS_007`**.

### Issue 5: Coupling Between Caution Advisory & Handover in Demo 3
Inspecting Demo 3 advisories at `t = 3.25..3.75 s`:
- `BlockageAdvisoryGenerator` evaluated `blk = 0.714..1.0` AND `bk_los = 0.0` (the predicted `+0.5 s` target location was behind Neues Rathaus relative to **both** gNBs!), yet still raised a single boolean `recommended_caution = True`.
- `step_controller_with_sensing_advisory` directly injected `max(eff_los_loss_prob, 1.0)` into `PredictiveController`, causing an early handover at `t = 3.5..3.75 s` onto `gNB_backup` before backup SNR exceeded primary SNR (`-1.41 dB` lower mean SNR). Advisory state severity (`NORMAL / CAUTION / CRITICAL`) and handover viability checks were not cleanly separated.

---

## 4. Audit Summary: Planned Phase 8.3.1 Remediations
1. **Stage B (`cfar.py` / hardened CFAR + Track Lifecycle)**:
   - Calibrate finite-sample multi-DOF OS-CFAR / CA-CFAR threshold scaling (and optional dual-pass noise calibration) to cut pure thermal/sidelobe FPs from `3.5/frame` to `< 0.5/frame` without blinding `11–15 dB` drone echoes.
   - Enforce physically justified altitude/position domain bounds (`z_est in [-1, 150] m`, valid TX-to-RX propagation ellipse) and non-infinite speed/acceleration innovation checks (not dropping maneuvering drones up to `35 m/s` / `15 m/s^2`).
   - Compare M/N confirmation policies (`3/4`, `4/5`, `5/7`) cleanly keeping single-node confirmability, add `min_birth_snr_db` / confirmation SNR quality floors, cap `COASTING` snapshot duration & inflate uncertainty monotonically so dead/hijacked tracks cannot broadcast stale positions or steal detections.
2. **Stage C (Fusion Hardening)**:
   - Explicit sensor-type & covariance tagging (`SensorObservationPacket`), calibrated sensor-specific measurement covariances (`R_mono`, `R_bi`), strict cross-sensor Cartesian + bistatic-ellipsoid consistency gating, and Covariance Intersection (`track_fusion.py`) when tracking independently before fusing.
3. **Stage D (Three-State Advisory Separation)**:
   - Distinct `NORMAL`, `CAUTION`, and `CRITICAL` advisory states with `estimated_time_to_blockage_s`, `primary_link_degradation_forecast`, `backup_link_quality`, `handover_margin_db`, `cooldown_remaining_s`, and explicit `handover_recommended` flag decoupled from `CAUTION`.
