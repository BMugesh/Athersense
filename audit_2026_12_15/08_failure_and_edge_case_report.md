# 08. Failure, Edge-Case & Stress Testing Report

**Audit Date:** 2026-12-15  
**Scope:** Missing AI bundles, empty/NaN/corrupted inputs, zero/single candidate paths, temporary radar sensor failures, injected telemetry/sensor faults, and supervisory agent timeout/exception isolation.  
**Overall Failure & Edge-Case Status:** `PARTIAL`

---

## 1. Edge-Case & Failure Mode Test Results

Executed in [audit_01](file:///c:/Mugi/Projects/Athersense/audit_2026_12_15/audit_01_datasets_and_sensing.py), [audit_02](file:///c:/Mugi/Projects/Athersense/audit_2026_12_15/audit_02_ai_models_and_prediction.py), and [audit_04](file:///c:/Mugi/Projects/Athersense/audit_2026_12_15/audit_04_api_and_e2e.py).

| Test ID | Component | Failure / Edge Scenario | Expected Behavior | Actual Observed Result | Status | Evidence Location |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **EDGE-01** | `CausalPropagationPredictor` | **AI bundle unavailable** (`nonexistent_bundle.joblib`) | Graceful fallback without crash, clearly labeled fallback provenance | `available=false`; returns `provenance="persistence_fallback"`, `confidence=0.55`, clear (`blk=0.10, snr=20.0`), blocked (`blk=0.85, snr=-5.0`) | `PASS` | `evidence_04` L416–440 |
| **EDGE-02** | `CausalPropagationPredictor` | **Completely empty feature dict `{}`** | Flag invalid/insufficient input or drop confidence | **SILENT OVERCONFIDENCE:** `SimpleImputer(median)` fills all 26 features, outputs `blk=0.0056`, `snr=16.788`, **`confidence=0.99`**, `provenance="phase8_6_causal_ml"` | `FAIL` | `evidence_02` L1302–1312 |
| **EDGE-03** | Phase 4 Ridge Regressors & Phase 8.6 | **Extreme OOD inputs (`±1e6` / corrupted magnitudes)** | Bounded/clipped physical predictions or OOD warning | Phase 4 `future_snr_db`: **`+13,889,165 / -13,889,099 dB`**; `link_quality`: **`±616,619`**. Phase 8.6: `snr=11.518`, `conf=0.9855` | `FAIL` | `evidence_02` L673–744, 1291–1301 |
| **EDGE-04** | `AutonomousRecoveryController` & `CoordinatedResourceAllocator` | **Single candidate gNB** (`["gNB_primary"]`, `-4 dB` blocked) & **Empty `gnbs=[]`** | Hold safe recovery mode on single gNB; return 0 assignments for empty gNB list | Single gNB -> `RECOVERY_MODE` (`gNB_primary`); Empty `gnbs=[]` -> `0` assignments without crash | `PASS` | `evidence_04` L441–445 |
| **EDGE-05** | `AutonomousRecoveryController` | **All-`NaN` `beam_snrs_t` + `comm_stale=True`** | No NaN propagation; maintain safe posture | `selected_action="RECOVERY_MODE"`, `serving_gnb_after="gNB_primary"`, `cur_snr_db=null`, `safety_approved=true` | `PASS` | `evidence_04` L446–451 |
| **EDGE-06** | `DigitalTwinSession` + `FaultInjector` | **Combined `TELEMETRY_DROPOUT` (`0.75..1.75s`) + `SENSOR_CONFIDENCE_DEGRADATION` (`1.0..2.0s`)** | Correctly expose `comm_available=false`, `comm_stale=true`, stabilize decisions, then recover at `t>=2.0s` | During dropout: `comm_available=false, comm_stale=true` (`MAINTAIN`/`CHANGE_BEAM`); at `t=1.75s` `comm_available=true`; at `t=2.0s` active faults `[]` and transitions cleanly to `HANDOVER_PREPARE` | `PASS` | `evidence_04` L452–546 |
| **EDGE-07** | `HardenedMultiSensorTracker` | **5 empty radar frames** & **out-of-order timestamp** | Coast briefly then prune dead track; reject stale frame | Coasts `LOST` x2 frames then prunes `[]`; OOO frame returns `0` tracks | `PASS` | `evidence_01` L996–1010 |
| **EDGE-08** | `MultiNodeISAC` + `CoordinatedResourceAllocator` | **Total outage of all 3 gNBs** | Return zero tracks and zero assignments without crash | `raw_obs=0`, `fused_tracks=0`, `assignments=0` | `PASS` | `evidence_01` L1022–1024 |
| **EDGE-09** | `GeometricVisibilityKernel` | **NaN coords, negative `z`, `None` target** | Return invalid status cleanly | Returns `"INVALID_GEOMETRY"` (`dist=null`) on all 3 | `PASS` | `evidence_01` L848–868 |
| **EDGE-10** | `SupervisoryAgentWorkflow` | **Simultaneous `PredictionAgent=TIMEOUT` & `NetworkStrategyAgent=RAISE`** | Isolate faults, fallback safely, flag escalation | `failed_agents=["PredictionAgent","NetworkStrategyAgent"]`, `deterministic_fallback_used=true`, `approved_action="MAINTAIN"`, `escalation_required=true` | `PASS` | `evidence_04` L547–555 |

---

## 2. Summary Assessment

Deterministic safety rails (all-NaN guards, empty gNB lists, fault injection flags, radar coasting, LangGraph fault isolation, missing-bundle fallback) are well-hardened and passed (`EDGE-01, 04–10`). The glaring weakness is **ML input validation** (`EDGE-02, EDGE-03`): neither Phase 4 `Ridge` models nor Phase 8.6 `CausalPropagationPredictor` validate input schema completeness or numeric bounds, leading to `±1.39e7 dB` blowups (Phase 4) or silent `confidence=0.99` predictions from an empty `{}` dict (Phase 8.6).
