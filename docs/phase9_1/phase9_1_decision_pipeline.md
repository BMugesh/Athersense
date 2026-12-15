# Phase 9.1 Sensing-to-Decision Pipeline Restoration

**Date:** 2026-12-15  
**Primary Modules:** [digital_twin_session.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/session/digital_twin_session.py), [recovery_controller.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/recovery_controller.py), [safety_gate.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/safety_gate.py)

---

## 1. Elimination of Duplicate Decision Loops & Poisoned `deg_prob * 0.0`

Previously, `DigitalTwinSession.PAIRED_CACHE_LIVE` executed `ClosedLoopOrchestrator` on `_link_state` while multiplying `degradation_prob * 0.0`, and separately executed `AutonomousRecoveryController` on `_recovery_link_state`.

In Phase 9.1:
1. **`ClosedLoopOrchestrator` (Observer Role):** Executed in `PAIRED_CACHE_LIVE` strictly in non-mutating `"advisory_only"` (or `"dry_run"`) mode on a read-only copy of `LinkState`, receiving the **real** Phase 8.6 predictions (`deg_prob`, `out_prob`, `blockage_prob`, `predicted_snr_db`, `predicted_link_quality`). Its unified state snapshot, radar EKF track list, reflection ghost assessments, and adaptive sensing cadence remain intact without issuing competing link switches.
2. **`AutonomousRecoveryController` (Single Authoritative Decision Engine):** Owns the single authoritative `LinkState` (`self._recovery_link_state`, aliased to `self._link_state`) in **both** `PAIRED_CACHE_LIVE` and `INTERACTIVE_GEOMETRIC_TWIN`. Top-level `decisions["selected_action"]`, `decisions["executed"]`, `link_states["serving_gnb_id"]`, and `link_states["serving_beam_idx"]` all originate from this single source.

---

## 2. Deterministic SafetyGate & Counterfactual Enforcement

- **Confidence Bug Fix:** `recovery_controller.py` previously evaluated `prediction.get("confidence", 0.5) or 0.5`, which turned an explicit `0.0` confidence into `0.5`. Now handles `None` explicitly and locks invalid predictions (`valid=False`) to `0.0` confidence.
- **Validity Gate (`PREDICTION_VALIDITY_GATE`):** `DeterministicSafetyGate.evaluate(..., prediction_valid=...)` blocks any speculative `HANDOVER_PREPARE`, `SWITCH_LINK`, or `RETURN_TO_PREFERRED` proposal when an AI forecast is invalid/OOD (when current link is not in critical outage).
- **Physical Viability, Hysteresis & Dwell:** Verified in `phase9_1_evidence.json`:
  - During `interactive_blockage_handover`: `seq=10` arms `HANDOVER_PREPARE` (`blk_prob=0.7552`); `seq=12` executes `SWITCH_LINK -> gNB_backup` (`26.922 dB` vs `8.893 dB` primary); `seq=16` completes 4-step counterfactual evaluation (`IMPROVED`, `cf_gain=+25.535 dB`).
  - During `paired_cache_live_heldout` (`seq=20–21`): `SafetyGate` emits `RETURN_HYSTERESIS_GATE` rejection (`29.71 dB` lacks `+3.0 dB` hysteresis over `28.68 dB` backup) preventing ping-pong switching.
  - During `healthy_negative_control` (with `2.0 dB` jitter fault): `0` unnecessary gNB handovers across 12 ticks.
