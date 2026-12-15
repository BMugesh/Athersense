# PHASE 8.5.2 — VALIDATION & ACCEPTANCE GATES

## Acceptance Gates Assessment

| Gate | Requirement Summary | Status | Independent Evidence |
|---|---|---|---|
| **Gate 1 — Geometry Fidelity** | Root cause found; concave/multi-part geometry added; primary gNB courtyard discrepancy resolved; `>= 95%` Sionna validation ray agreement | **PASS** | `munich_2d_map.json` `ConvexHull` + uniform `max_z=85m` root cause proved; refined mesh asset reaches **`100.0%` (`29/29`)** on validation matrix + **`100.0%` (`200/200`)** on random ROI rays (`PRIMARY_COURTYARD_OK=True`); real RTX 4050 GPU smoke confirms `visibility_agreement=True` |
| **Gate 2 — Continuous Interactive Twin** | Deterministic integration (`CV`, `CA`, `WAYPOINT`, `SMOOTH_TURN`), validated sequenced commands, rollback & replay | **PASS** | All kinematics & limits tested in [`test_interactive_twin_and_commands.py`](file:///c:/Mugi/Projects/Athersense/tests/phase8_5_2/test_interactive_twin_and_commands.py); interactive 2-entity tick `p50=8.32 ms`; bit-exact replay verified |
| **Gate 3 — Particle World Integration** | Session-driven state, real API controls (`/api/twin/command`, `reset`, `step`, `verify`), 60k/20k/6k/2D preserved, zero fake telemetry | **PASS** | Verified in `OrchestrationWorkspace.tsx` (`Twin Ctrl` tab), [`test_api_ws_and_dsp_cache.py`](file:///c:/Mugi/Projects/Athersense/tests/phase8_5_2/test_api_ws_and_dsp_cache.py), `tsc --noEmit` & Vite `6.07 s` build; WS delta `max=3,889 B < 10 KB` |
| **Gate 4 — Predictive Propagation Foundation** | Leakage-free dataset, strict provenance, persistence vs ML baselines on unseen/held-out data, non-control | **PASS** | `481` complete rows (`13` trajectories), `0` dupes, `0` train/heldout overlap; LR achieves `0.9636` ROC-AUC / `0.9545` held-out ROC-AUC (`runtime_control_injected=False`) |
| **Gate 5 — Paired-Cache Performance** | Sub-stage DSP profiled; safe optimization implemented without compromising accuracy or freshness metadata | **PASS** | Granular profile of RD/OS-CFAR/AoA bottlenecks (`1,590.1 ms` cold); `SafeDspDetectionCache` yields **`43.98x` p50 speedup** (`36.16 ms`) with `exact_track_and_decision_parity=True` |
| **Gate 6 — Historical Regression** | Existing + new tests pass, frontend build passes, historical SHA-256 unchanged | **PASS** | `pytest -q`: **`91 passed`**; `tsc` & Vite pass; `190/190` SHA-256 unchanged (`changed_or_missing: []`) |

## Evidence & Provenance Classification
- **Analytical Geometry Tests:** Synthetic courtyard/hole, L-notch, roof tower, grazing, and empty/invalid cases (`test_concave_and_multi_prism_geometry.py`).
- **Mesh-Derived Pure-NumPy Geometry:** Extracted 38,934 Munich triangles (`munich_mesh_geometry.npz`, runtime zero Sionna/Mitsuba AST imports).
- **Live Mitsuba / Real Sionna RT GPU Outputs:** 29-ray + 200-ray cross-validations (`sionna_validation_report.json`) + RTX 4050 `ASYNC_SIONNA_VERIFY` smoke test (`stage_8_5_2_performance_results.json`, `visibility_agreement=True`, `241.0 MB` VRAM).
- **Historical Measured Simulation Outputs:** Immutable Phase 3 & Phase 8.3.1/8.4 Sionna datasets backing `propagation_dataset.csv` and `PAIRED_CACHE_LIVE`.
- **Offline Baseline Predictions:** Non-control Logistic Regression, Calibrated RF, and Ridge vs. Persistence (`baseline_evaluation_results.json`).
