# AetherSense Research Edition — Scientific & Technical Limitations

1. **Simulation-Only Platform**: No physical UAVs, SDRs, phased-array antennas, Wi-Fi NICs, or real-world RF measurements are connected or validated. All CSI waveforms and ray-tracing channels are synthetic.
2. **UAV `N=10` Runtime Limitation**: On the reference uncooled Windows laptop (`12` logical CPUs, `15.23 GB` RAM), `ResilientMultiDroneSession` at `N=10` reached **`258.64 ms` p95** (`+8.6 ms` above the `250 ms` target) under thermal throttling. Not superseded.
3. **Indoor Unseen-Layout Scalar SNR Regression**: Even shift-invariant Delta-SNR models (`1.86 dB` MAE Ridge at `1000 ms`) trail observed-SNR persistence (`1.53 dB` MAE) on clean unseen rooms. Obstruction classification (`F1 = 0.8690`) carries the primary cross-room predictive benefit.
4. **Conformal Coverage Under Arbitrary Shift**: While `delta_rf_causal_aci` achieves `90.1%–90.8%` empirical coverage under additive room/interference shifts, finite-sample guarantees do **not** hold under arbitrary non-exchangeable physical shifts (e.g., radically different attenuation physics).
5. **Sensing-vs-Communication Coupling**: Single-link communication steering drops serving-link `movement_f1` to `0.2448` (`FULL_COMM_PRIORITY` vs `0.8328` `STATIC`). `MULTI_AP_CSI_SENSING` resolves this in simulation (`F1 = 0.9008`), but physical multi-AP CSI capture requires hardware synchronization and backhaul overhead not modeled here.
6. **Indoor Ray-Tracing Scope**: 2D floor-plan model covers direct + single-bounce specular wall reflections only (no 3D ceiling/floor scattering or diffraction). Auxiliary ranging detections feed the EKF tracker; pure device-free CSI-only localization is **not** claimed.
7. **UAV Phase 8.6 Small `heldout_test` Split**: `heldout_test` contains only `17` rows (`16` complete for RF labels, `0` outage positives).
8. **Phase 11 `DomainSnrCalibrator` Status**: Standalone adapter (`MAE 10.67 → 2.27 dB` on geometric scale); **not** active in the default live Phase 9.4 predictor.
9. **Pending Human Usability Study**: Phase 19 has **`0 / 3–5`** external human participants completed (`PENDING`).
