# 02. Environmental Sensing Verification Report

**Audit Date:** 2026-12-15  
**Scope:** Signal/SNR measurement, multipath/delay, ISAC radar DSP, EKF/CI target tracking, 3D Munich mesh visibility & reflection probing, multi-node ISAC fusion, and hardware vs simulation ground truth.  
**Overall Environmental Sensing Status:** `PARTIAL` (Sionna RT & Cached DSP `PASS`; Real-world RF Hardware `NOT IMPLEMENTED`; Phase 8.8 Analytical Formula `PARTIAL`)

> **CRITICAL REALITY DISTINCTION:** AetherSense does **NOT** interface with any physical RF transceiver, software-defined radio (SDR), phased-array antenna hardware, radar front-end, LiDAR, camera, or GPS receiver. Every environmental observation originates from either **NVIDIA Sionna RT 28 GHz GPU/CPU ray-tracing**, **OFDM radar signal synthesis derived from cached Sionna RT paths**, or **deterministic 3D triangle-mesh ray-casting + analytical FSPL formulas**.

---

## 1. Per-Component Sensing Verification Matrix

| Component | Inputs Received | Origin & Provenance | Processing Mechanism | Output Produced | Physical / Mathematical Validity | Verdict |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Offline Sionna RT Channel (`DynamicChannelSimulator`, `channel_feature_extractor.py`)** | Munich 3D building scene, UAV 3D poses/velocities, 2x16 codebooks, `28 GHz`, `100 MHz` | **Simulated (Sionna `PathSolver`)** | Ray-traced specular + diffracted CIR/CFR across 64 subcarriers; link budget (`P_tx - pathloss + gain - noise_dbm`) | 56-col CSV/NPZ (`snr_proxy_db`, `los_available`, `rms_delay_spread_ns`, `doppler_hz`, `beam_snrs_db [2x16]`) | **Valid:** GPU solve reproduces LoS->NLoS `19.617 dB` SNR drop and `20m->61m` `9.401 dB` FSPL drop | `PASS` (Simulated) |
| **Live Sionna Single-Point Verifier (`DefaultSionnaSinglePointRunner`)** | Target `(x,y,z)`, `DigitalTwinSession` visibility summary | **Simulated on-demand (Sionna GPU RT)** | Solves single pose (`~9.72s` cold, `~5.731s` warm, `~243 MB` GPU RAM) | `primary_los`, `backup_los`, `primary_snr_db`, `visibility_agreement`, `delay_spread_ns` | **Partial Bug:** `primary/backup_snr_db` & LoS match 3D mesh 4/4 probes, but `delay_spread_ns` reads wrong key and always returns `0.0` | `PARTIAL` |
| **ISAC OFDM Radar DSP + EKF Tracker (`HardenedDualNodeDsp`, `HardenedMultiSensorTracker`)** | Cached `RCSSolver` CIR paths/Dopplers + AoA (`cached_sionna_obs.pkl`) | **Synthesized from Sionna `RCSSolver` + noise** | 64-subcarrier x 16-symbol OFDM radar grid -> 2D FFT Range-Doppler -> OS-CFAR -> Bartlett/MUSIC AoA -> EKF+CI | `TrackedTarget` `(pos, vel, cov, track_status, sensor_contribution)` | **Valid within cache:** `2.3866 m` pos RMSE (`4.8142 m` max), `4.3412 m/s` vel RMSE over 21 frames (`17/21` confirmed; 3-frame M/N=4/5 warmup) | `PASS` (Cached RT) |
| **3D Geometric Visibility & Reflection (`MultiPrismBuildingModel`, `GeometricVisibilityKernel`, `ReflectionKernel`)** | 3D `(x,y,z)` positions & gNB coords against Munich mesh (`2,366` components, `38,934` triangles, `8,366` facades) | **Inferred geometrically from static 3D mesh** | Möller–Trumbore ray-triangle intersection, obstacle AABB clearance, single-bounce specular facade search | `status (LOS/NLOS/INVALID_GEOMETRY)`, `blocker`, `dist_to_obstruction_m`, `reflection_candidates` | **Valid:** `Neues_Rathaus` (`32.46 m`), `Dallmayr` (`103.22 m` low vs `LOS` high alt), shadow edge transition at `x=-8 -> -14 m` | `PASS` (Static 3D Mesh) |
| **Multi-Node ISAC Fusion (`CovarianceAwareMultiNodeFusion`)** | `truth_entities`, active gNBs (`gNB_primary`, `gNB_backup`, `gNB_east`), `include_clutter_ghost` | **Synthesized analytically (NOT Sionna RT)** | Geometric visibility + range + additive Gaussian noise (`rng.normal`); SNR = `28 - 20log10(d/25) - 16*NLOS` | Raw detections + Chi-squared Mahalanobis-gated CI fused tracks | **Artificially clean:** `0.53–1.05 m` pos error; suppresses 2 clutter ghosts (`11 raw -> 3 tracks`), zero tracks on all-gNB outage | `PARTIAL` (Analytical only) |

---

## 2. Realistic Environmental & Fault Scenario Test Results

All tests below were executed in [audit_01_datasets_and_sensing.py](file:///c:/Mugi/Projects/Athersense/audit_2026_12_15/audit_01_datasets_and_sensing.py) and persisted in [evidence_01_datasets_and_sensing.json](file:///c:/Mugi/Projects/Athersense/audit_2026_12_15/evidence_01_datasets_and_sensing.json).

| Test ID | Scenario | Input (Synthetic / Cached) | Expected Outcome | Actual Observed Result | Status | Evidence Location |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **SENS-01** | Clear Line-of-Sight (Plaza) & Roof Clearance | `[12.0, 52.0, 18.0]` (`clear_los_plaza`); `[-26, 62, 8]` vs `[..., 45]` (`Dallmayr` roof) | LoS in plaza; NLoS low behind `Dallmayr`, LoS high above roof | Plaza: `LOS`, `40.97 m`, `2` refl; Low: `NLOS (Dallmayr, 103.22 m)`; High: `LOS` | `PASS` | `evidence_01` L799–833 |
| **SENS-02** | Physical Obstruction & Shadow-Edge Sweep | `x` swept `[12, 4, -2, -8, -14, -20, -28]` across `Neues_Rathaus` edge | Deterministic LoS -> NLoS transition at building edge | `LOS` for `x in [12..-8]`; `NLOS (Neues_Rathaus)` for `x in [-14..-28]` | `PASS` | `evidence_01` L806–905 |
| **SENS-03** | Live GPU Sionna RT LoS vs NLoS & Distance Attenuation | Live `DefaultSionnaSinglePointRunner`: LoS `[12,52,18]` vs NLoS `[-26,62,8]`; 20m vs 61m probes | Physical SNR attenuation on NLoS blockage and 3x range increase | NLoS drops **`19.617 dB`** (`22.459 -> 2.842 dB`); 20m->61m drops **`9.401 dB`** (`26.469 -> 17.068 dB`); `4/4` vis agreement. **`delay_spread_ns=0.0` (bug)** | `PARTIAL` | `evidence_01` L908–957 |
| **SENS-04** | Heldout ISAC Radar Trajectory Tracking (`21` Sionna RCS frames) | `p8_3_1_heldout_backup_viable_blockage` cached dual-node frames | Reconstruct 3D UAV position/velocity via DSP + EKF+CI | `pos_rmse=2.3866 m`, `pos_max=4.8142 m`, `vel_rmse=4.3412 m/s`, `17/21` tracked (`BOTH:9, COAST:3, PRIM:3, BK:2`; `NONE` on frames 0–2 & 8) | `PASS` | `evidence_01` L958–995 |
| **SENS-05** | Temporary Sensor Failure, High Noise (`15 dB`) & Out-of-Order Frame | 5 empty radar frames after frame 5; `+15 dB` noise jitter; out-of-order timestamp | Graceful coasting -> track drop; reduced/no bogus tracks on stale timestamp | Empty frames coast `LOST` x2 then prune `[]`; OOO frame returns `0` tracks | `PASS` | `evidence_01` L996–1010 |
| **SENS-06** | Corrupted / Missing Target Geometry | `NaN` coords, negative `z`, `None` target | Explicit invalid status instead of silent garbage output | All 3 return `"INVALID_GEOMETRY"`, `dist=null`, `reflection_candidates=0` | `PASS` | `evidence_01` L848–868 |
| **SENS-07** | Multi-Node Clutter Ghost Rejection & Total Sensor Outage | `UAV_01..03` + clutter ghosts (`11` raw obs); then all 3 gNBs `OUTAGE` | Reject non-associated clutter; return `0` tracks on total outage | `11` raw -> `3` fused tracks (`2` ghosts suppressed, err `0.534–1.048 m`); all outage -> `0` obs, `0` tracks | `PASS` (analytical) | `evidence_01` L1012–1025 |

---

## 3. Sensing Limitations & Temporal/Spatial Blind Spots

1. **Zero Physical Environment Awareness:** Dynamic objects (moving vehicles, cranes, foliage, pedestrians, rain attenuation) NOT in the static `munich_mesh_geometry.npz` (`munich-mesh-2366m-38934t-711df398abe1`) cannot be sensed in live geometric mode. Moving obstacles only exist if manually scripted into `RCSSolver`/Sionna offline generation.
2. **Real-Time Live Sionna Latency (`~5.73s` / point):** GPU ray tracing takes `5.731s` warm (`9.72s` cold), making `250ms` (4 Hz) real-time closed-loop ray tracing infeasible on a single GPU; thus `DigitalTwinSession` relies on pre-baked caches (`PAIRED_CACHE_LIVE`) or analytical/geometric approximations (`INTERACTIVE_GEOMETRIC_TWIN` and `MultiDroneNetworkSession`).
3. **CFAR / EKF 3-Frame Cold Start:** `M/N = 4/5` confirmation means newly appearing UAVs (`frames 0, 1, 2`) have `track_status = "NONE"` for the first `0.75s` (observed in `SENS-04`), and mid-flight NLoS interruptions (`frame 8`) can briefly drop a confirmed track before re-acquisition (`frame 9`).
4. **Telemetry Delay Spread Bug:** In `DefaultSionnaSinglePointRunner`, `sionna_verification_service.py#L225-L227` drops real RMS delay spread by looking up `"delay_spread_ns"` instead of `"rms_delay_spread_ns"`.
