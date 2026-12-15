# AetherSense Phase 9.0 — Subsystem & Frontend Performance Reports

---

## 1. Prediction Validation Summary ([`PHASE_8_6_VALIDATION_REPORT.md`](file:///c:/Mugi/Projects/Athersense/docs/phase8_6/PHASE_8_6_VALIDATION_REPORT.md))

- **Dataset Integrity:** `1,033` rows across `29` Munich trajectories (`train=561`, `dyn_test=320`, `val=135`, `heldout_test=17`), `0` duplicate `(session_id, sequence_id)` rows, `0` trajectory overlap between training and evaluation.
- **Label Purity:** Genuine Sionna RT RF labels kept strictly separate (`missing_rf_label == False`) from geometric-only visibility approximations.
- **Causal Out-of-Sample Gains over Persistence Baselines:**
  - **Blockage 1.0 s:** `HistGradientBoosting` F1 `0.9838`, ROC-AUC `0.9980`, ECE `0.0152`, Lead Time `0.6369 s` (held-out F1 `1.000` vs Persistence `0.4444`).
  - **RF Degradation 1.0 s:** `CalibratedRandomForest` F1 `0.9579`, ROC-AUC `0.9923`, ECE `0.0247` (vs Persistence `0.7493`).
  - **RF Outage 1.0 s:** `CalibratedRandomForest` F1 `0.8213`, ROC-AUC `0.9616` (vs Persistence `0.7374`).
  - **Future SNR 1.0 s:** `GradientBoostingRegressor` RMSE `3.3415 dB`, $R^2=0.9042$ (58.8% lower RMSE than Persistence `8.1028 dB`).
  - **Link Quality:** `Ridge_LinkQuality` $R^2=0.8767$.
  - **Beam Suitability:** `CausalTrendRanker` Top-1 `0.9216`, Top-3 `0.9542` (vs Persistence `0.9020` / `0.9477`).

---

## 2. Recovery & Safety Gate Validation Summary

- [`DeterministicSafetyGate`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/safety_gate.py) enforces minimum prediction confidence, verified backup link viability (`backup_los_viable`), switching hysteresis, dwell time, cooldown timers, and recovery timeout.
- [`AutonomousRecoveryController`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/recovery_controller.py) supports `MAINTAIN`, `CHANGE_BEAM`, `HANDOVER_PREPARE`, `SWITCH_LINK`, `RECOVERY_MODE`, `COOLDOWN_HOLD`, `RE_EVALUATE`, `RETURN_TO_PREFERRED` with atomic rollback on execution faults.
- [`CounterfactualVerifier`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/counterfactual_verifier.py) verified `+5.044 dB` counterfactual gain (`CONTROLLER_SUCCESS`, `IMPROVED`) during the Phase 9.0 Munich handover demo.

---

## 3. Multi-Node & Multi-Drone Validation ([`PHASE_8_8_VALIDATION_REPORT.md`](file:///c:/Mugi/Projects/Athersense/docs/phase8_8/PHASE_8_8_VALIDATION_REPORT.md))

- Three Munich gNBs (`gNB_primary`, `gNB_backup`, `gNB_east`) and dynamic multi-drone fleets (`UAV_01..UAV_04+`).
- `CovarianceAwareMultiNodeFusion` keeps `raw_sensor_observations` distinct from `fused_tracks` and `ground_truth_entities`, suppresses clutter/duplicate ghosts (`suppressed_ghost_or_dup_count >= 1`), and handles gNB health degradation (`DEGRADED`, `OUTAGE`).
- `CoordinatedResourceAllocator` offloads overloaded gNBs (`coordinated_max_gnb_load = 2` vs greedy nearest-gNB baseline `3`) while maintaining `44.78 dB` mean link margin.

---

## 4. End-to-End Stress & Latency Profile ([`PHASE_8_9_STRESS_AND_VALIDATION_REPORT.md`](file:///c:/Mugi/Projects/Athersense/docs/phase8_9/PHASE_8_9_STRESS_AND_VALIDATION_REPORT.md))

- **20 / 20 Scenarios Passed** (`S01_open_los` through `S20_long_duration_integrated`).
- **Stress Suite Passed:** agent timeout & exception isolation, malformed/negative-altitude command rejection, repeated command idempotency, 6-UAV outage spawn/despawn stress, fault-keyed DSP cache invalidation, async Sionna verification contention, and WebSocket `full` (`32.4 KB`) / `delta` (`3.8 KB`) disconnect & reconnect recovery.
- **Latency Budgets Met (4 Hz / `250 ms` tick cadence):** `simulation_tick p95 = 115.11 ms`, `end_to_end_decision p95 = 71.91 ms`, `agent_orchestration p95 = 4.72 ms`, `geometry_check p95 = 0.75 ms`, `recovery_controller p95 = 0.50 ms`, `process_rss = 1357.4 MB`.

---

## 5. Frontend Build & Rendering Architecture Report

- **Build & Type Verification:** `tsc --noEmit` exits `0`; `vite build` produces `dist/assets/index-MWdAkbz-.js` (`945.24 kB`, gzip `256.03 kB`) and CSS (`15.76 kB`) in `5.27 s`.
- **Rendering Safeguards Verified in Code ([`Simulation3DView.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/components/simulation/Simulation3DView.tsx), [`Simulation2DView.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/components/simulation/Simulation2DView.tsx)):**
  - Adaptive particle tiers (`60k` / `20k` / `6k`) dynamically reallocate GPU point buffers without remounting the WebGL context.
  - WebGL `webglcontextlost` recovery handler + one-click `2D` canvas fallback (`renderModeFallback`).
  - Complete Three.js geometry/material disposal on unmount (`scene.traverse`).
  - Multi-gNB (`gNB_primary`, `gNB_backup`, `gNB_east`) + multi-UAV particle entities + active serving-gNB beam highlight driven solely by `/ws/telemetry` and `/api/snapshot`.
