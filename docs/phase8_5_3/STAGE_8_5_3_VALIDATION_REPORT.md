# Stage 8.5.3 — Integration & Reliability Hardening Validation Report

## 1. Workstream Summary & Acceptance Gates

| Workstream | Scope | Evidence | Status |
|---|---|---|---|
| **A — Unified State Integrity** | Audited `DigitalTwinSession -> Geometry -> Motion -> Sensing -> Fusion -> Prediction -> Decision -> Verification -> Frontend`; added `HardenedStateEstimator` rejecting out-of-order comm updates (`comm_age < 0`), unified `coord_frame="munich_enu_m"`, provenance tags, `boot_epoch` WS reset handling, and physical velocity/coordinate consistency in `backendAdapter.ts` & `TelemetryStrip.tsx`. | [`state_integrity.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/adapters/state_integrity.py), [`digital_twin_session.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/session/digital_twin_session.py), [`backendAdapter.ts`](file:///c:/Mugi/Projects/Athersense/dashboard/src/api/backendAdapter.ts) | **PASS** |
| **B — Predictor Reliability** | Investigated `0.3333` held-out recall (`n=17`, `6` positives); proved fixed `0.50` threshold misses pre-blockage LoS frames (`p=0.1576..0.3967`). Added OOF train+val cost-sensitive threshold (`C_fn=5, C_fp=1`) + causal forward ray-probe features (`proj_geom_nlos_0_5s`, `proj_geom_nlos_1_0s`, `proj_obstruction_ratio`). Held-out recall rises `0.3333 -> 1.0000` (`ROC-AUC=1.0000`, `ECE=0.0601`). | [`reliability_analysis.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/propagation/reliability_analysis.py), [`predictor_reliability_report.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_3/predictor_reliability_report.json) | **PASS** |
| **C — Cache Correctness** | Upgraded `SafeDspDetectionCache` with full 20-char SHA-256 validity keys hashing observation digests (target roster, trajectories, sensor geometry, timestamps), waveform/CFAR/AoA/clutter config, and fault signatures + `CacheEntryMetadata` freshness + explicit invalidation. | [`dsp_cache_adapter.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/adapters/dsp_cache_adapter.py) | **PASS** |
| **D — Geometry & Motion** | Implemented `extract_vertical_facades_from_mesh` on `MeshComponentStore` yielding **`8,366`** real multi-wing/courtyard vertical facades (resolving `Neues_Rathaus` inner courtyard reflections in `2.41 ms`); added `<=0.05 s` fixed sub-stepping in `motion_integrator.py` achieving `< 1e-4 m` `SMOOTH_TURN` parity across `dt=0.10/0.25/0.50 s`. | [`multi_prism_model.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/multi_prism_model.py), [`motion_integrator.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/session/motion_integrator.py) | **PASS** |
| **E — Complete Integration** | Full deterministic replay, FastAPI `/api/snapshot` + WS `/ws/telemetry?mode=delta`, `97/97` pytest pass, `190/190` legacy checksums unchanged, frontend `tsc` & Vite build pass (`7.87 s`). | [`test_stage_8_5_3_hardening.py`](file:///c:/Mugi/Projects/Athersense/tests/phase8_5_3/test_stage_8_5_3_hardening.py) | **PASS** |

## 2. Verification Metrics
- **`pytest -q`**: **`97 passed in 123.15s`** (`91` historical/8.5.1/8.5.2 + `6` Stage 8.5.3).
- **Historical Integrity**: **`190 / 190` unchanged (`changed_or_missing: []`)**.
- **Frontend Build**: `tsc --noEmit` exit `0`; `vite build` in `7.87 s`.
- **Unseen Evaluation (`n=198`, 93 positives)**:
  - Persistence: F1 `0.8851`, ROC-AUC `0.8949`, ECE `0.1010`, Lead Time `None`.
  - Enhanced Causal LR (`thr=0.50`): Precision `0.9783`, Recall `0.9677`, F1 `0.9730`, ROC-AUC `0.9937`, PR-AUC `0.9894`, Brier `0.0163`, ECE `0.0226`, Lead Time `0.625 s` mean (`1.000 s` max).
  - Robustness under 25% missingness + 0.20σ noise: Recall `0.9355`, F1 `0.9062`, ROC-AUC `0.9759`.
