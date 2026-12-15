# Phase 9.2 — Cooperative Allocation Implementation

Implemented in [cooperative_coordinator.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_2/cooperative_coordinator.py).

## 1. Single Authoritative Coordinator

`CooperativeNetworkCoordinator` acts as the single authoritative multi-UAV network controller (`threading.RLock()` protected), combining:

- **Sensor-Only State Resolution (`_resolve_operational_uav_states`)**:
  - Maps registered UAVs to `CONFIRMED` -> `COASTING` -> `TENTATIVE` tracks or fresh onboard telemetry within `max_telemetry_age_s=1.5s`.
  - Unobserved / `STALE` / missing UAVs enter explicit `UNAVAILABLE` / `HOLD_DEGRADED` status — never falling back to `truth_entities`.
- **Causal Propagation & Phase 8.6 Integration**:
  - Builds strictly causal feature rows via `build_phase8_6_causal_feature_row` (`geometric_link_estimator.py`) over sensor-estimated `(pos, vel)` and executes `CausalPropagationPredictor.predict_step()` (pre-trained bundle SHA-256 `b545babd3c1ff41772fdb666f8762ad38da6f0446011966189092f46499a325f`, unchanged).
  - Applies uncertainty penalty `min(6.0, 0.35 * pos_std)` and valid-prediction blockage/degradation risk weighting to per-gNB utility scores.
- **Safety-Eligible Cooperative Capacity Assignment**:
  - Evaluates `_can_offload(uav_id)` (`effective_confidence >= min_action_confidence` and cooldown clear) before scheduling congestion offloads across active gNBs (`max_drones` cap), keeping low-confidence/pinned UAVs on their active gNB while high-confidence UAVs absorb offloads cleanly (`test_12_and_13`).
- **Action Commitment & Counterfactual Verification**:
  - Validated actions execute via `LinkManager.apply_action()`.
  - Executed gNB switches register a pending counterfactual record verified on the subsequent tick via `CounterfactualVerifier.verify()` (`test_19_and_20`).
