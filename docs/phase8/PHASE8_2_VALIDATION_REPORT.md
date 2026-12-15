# Phase 8.2 — Consolidated Validation Report (`PHASE8_2_VALIDATION_REPORT.md`)

## 1. Validation Gates Summary

| Gate | Requirement | Verified Result |
| :--- | :--- | :--- |
| **Gate 1** | Waveform & Sionna array steering consistency | `B_occ = 99.84 MHz`, `R_max = 624.57 m`; rotated 4x4 steering vector cosine similarity = `1.000000` |
| **Gate 2** | Known-target range & Doppler recovery | Controlled targets `(60m, +750Hz)`, `(85m, -1200Hz)`, `(45m, 0Hz)` recovered within `<0.2m`, `<5Hz` |
| **Gate 3** | Noise calibration & clutter suppression | Empirical/theoretical thermal noise ratio = `1.0000`; `mti_mean_sub` rejects +20dB clutter & 30dB SIC leak |
| **Gate 4** | CFAR empirical $P_{\text{fa}}$ | Target `1.0e-4` $\to$ measured `1.51e-4` over `1,210,368` noise-only cells |
| **Gate 5** | AoA & 3D localization | `0.71–2.00 m` raw 3D position RMSE across all 6 scenarios (`0.02–0.07 m` range RMSE) |
| **Gate 6** | Single-target EKF tracking | `MOTA = 0.905–0.913`, `IDF1 = 0.950–0.955`, `IDSW = 0`, `fp_tracks = 0` on moving/occluded targets |
| **Gate 7** | Multi-target crossing identity preservation | `p8_traj_06`: `MOTA = 0.881`, `IDF1 = 0.937`, **`IDSW = 0`**, tracked 3D pos RMSE = `1.41 m`, vel RMSE = `1.43 m/s` |
| **Gate 8** | Automated tests & preservation | All Phase 2–7, 8.1, and 8.2 `pytest` tests passing; historical files untouched |

## 2. Computational Cost & Memory (CPU NumPy/SciPy DSP, RTX 4050 Host)
- **Per-Frame Pipeline Latency (`736.9 ms/frame` total):** Signal synthesis `136.5 ms` + Range-Doppler FFT `312.5 ms` + strided 2D OS-CFAR `286.4 ms` + AoA & 3D localization `1.1 ms` + EKF tracking `0.4 ms`.
- **Peak Process Memory:** `654.32 MB` RSS (incremental per-frame processing; zero full `16x16x256x416` tensors stored).

## 3. Known Limitations
1. **Six-Episode Scope:** The 6 Phase 8.1 episodes validate basic operation, not broad multi-environment generalization.
2. **MTI Hover Trade-off:** `mti_mean_sub` reduces hovering-drone $P_d$ to `0.476` unless an empty-scene static reference is available (`Pd = 1.000`).
3. **NLoS Blindness Behind Neues Rathaus:** Monostatic `gNB_primary` achieves $P_d = 0.000$ during deep building occlusion (to be addressed via Phase 8.3 bistatic `gNB_backup` fusion).
4. **4×4 Array Angular Quantization:** `2°` grid / $25^\circ$ physical beamwidth causes cross-range RMSE to grow to `5.16 m` at `120 m`.
