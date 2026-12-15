# Phase 9.1 Architecture & Data-Flow Restoration

**Date:** 2026-12-15  
**Scope:** End-to-end restoration of sensing -> feature extraction -> Phase 8.6 causal AI inference -> safety-gated network decision -> action application -> counterfactual verification across `PAIRED_CACHE_LIVE` and `INTERACTIVE_GEOMETRIC_TWIN`.

---

## 1. Before vs. After Architecture

### Defects Diagnosed (Audit `audit_2026_12_15/`)
1. `digital_twin_session.py` multiplied `p86_pred["degradation_prob"]` by `0.0`, hardcoded `out_prob = 0.0`, passed current SNR instead of predicted SNR into `ClosedLoopOrchestrator`, and dropped `"doppler_hz"` / `"backup_los_available"` from `raw_comm_obs`.
2. `digital_twin_session.py` hardcoded `nearest_building_dist_m = 15.0`, `nearest_facade_dist_m = 15.0`, `accel_mps2 = 0.0`, `visibility_transition_rate_hz = 0.0`, `prev_doppler_hz = None`, `prev_backup_los = None`.
3. `DigitalTwinSession.PAIRED_CACHE_LIVE` maintained two independent `LinkState` instances mutated separately by `ClosedLoopOrchestrator` and `AutonomousRecoveryController`.
4. `DigitalTwinSession.INTERACTIVE_GEOMETRIC_TWIN` skipped 3D mesh feature wiring, geometric beam estimation, Phase 8.6 AI inference (`phase8_6_forecast`), and decision control (`selected_action = None`).
5. `CausalPropagationPredictor.predict_step` used `SimpleImputer(strategy="median")` silently without validity/bounds checks, outputting `confidence = 0.99` on an empty `{}` dictionary or OOD values.
6. `AutonomousRecoveryController` evaluated `prediction.get("confidence", 0.5) or 0.5` (coercing explicit `0.0` confidence to `0.5`) and `DeterministicSafetyGate` lacked an explicit `prediction_valid` check.
7. `DefaultSionnaSinglePointRunner` queried `"delay_spread_ns"` instead of `"rms_delay_spread_ns"`, reporting `0.0` delay spread.

### Restored Unified Data Flow

```text
PAIRED_CACHE_LIVE (Sionna Cache + FaultInjector)
   OR
INTERACTIVE_GEOMETRIC_TWIN (Kinematic EntityController + GeometricVisibilityKernel + ReflectionKernel + FaultInjector)
   |
   +--> [Shared Feature Pipeline] geometric_link_estimator.py::build_phase8_6_causal_feature_row()
   |       - MultiPrismBuildingModel exact nearest_building_dist_m & nearest_facade_dist_m
   |       - State-history finite-difference accel_mps2
   |       - Past-only visibility_transition_rate_hz
   |       - Causal <= t observation history (prev_snr, prev_los, prev_doppler_hz, prev_backup_los)
   |       - Velocity-projected forward rays (proj_geom_nlos_0_5s, proj_geom_nlos_1_0s)
   |
   +--> [Stage C] CausalPropagationPredictor.predict_step()
   |       - Exact sklearn weights preserved; compiled Cython/NumPy fast evaluator (~11 ms)
   |       - Schema completeness, finite checks, domain bounds, output bounds & timestamps
   |       - Outputs blockage_prob, degradation_prob, outage_prob, predicted_snr_db,
   |         predicted_link_quality, valid, confidence, feature_availability
   |
   +--> [Stage D] Complementary Observer + Single Authoritative Safety-Gated Controller
   |       - Paired mode: ClosedLoopOrchestrator runs strictly as non-mutating observer ("advisory_only")
   |         receiving true p86_pred (no * 0.0) and read-only LinkState copy
   |       - Both modes: AutonomousRecoveryController + DeterministicSafetyGate own the single
   |         authoritative LinkState, evaluate beams/gNBs + viability + hysteresis/dwell/cooldown +
   |         prediction_valid gate, execute approved actions, and verify via CounterfactualVerifier
   |
   +--> Immutable TwinSnapshot -> DeltaSerializer (< 10 KB budget, observed max ~6.2 KB)
```

---

## 2. Modified & Added Modules

| File | Role | Backwards Compatibility |
| :--- | :--- | :--- |
| [geometric_link_estimator.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/propagation/geometric_link_estimator.py) | Shared Phase 8.6 causal feature builder & first-principles 28 GHz geometric + 1st-order reflection 16-beam estimator (`source="geometric_estimate"`, `verified=False`) | Additive module |
| [predictive_models.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/predictive_models.py) | Input schema/domain validation, validity flag, coverage-weighted confidence, metadata timestamps, and bit-exact compiled Cython/NumPy single-row evaluator (`max_err <= 1.1e-16`) | Untouched trained `.joblib` weights & metric compatibility |
| [safety_gate.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/safety_gate.py) | Added `prediction_valid: bool = True` & `PREDICTION_VALIDITY_GATE` | Default `True` preserves legacy callers |
| [recovery_controller.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/recovery_controller.py) | Fixed `0.0 or 0.5` coercion bug; ignores invalid/OOD predictions for proactive actions and routes `prediction_valid` to `SafetyGate` | Preserves API & records |
| [digital_twin_session.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/session/digital_twin_session.py) | Removed `deg_prob * 0.0` and `15.0 m` hardcoding; shared causal feature wiring + history rollback; single authoritative `LinkState`; full pipeline in `INTERACTIVE_GEOMETRIC_TWIN` while preserving unmeasured RF/radar `None`/`False`/`()` invariants | Passes all historical Phase 8.5–9.0 tests |
| [sionna_verification_service.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/verification/sionna_verification_service.py) | Fixed `"rms_delay_spread_ns"` fallback lookup | Backward-compatible mock keys |
