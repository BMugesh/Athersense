# Phase 9.2 — Multi-Drone Architecture Report

## 1. Purpose & Scope

Phase 9.2 extends the Phase 9.1 single-UAV Causal Digital Twin Intelligence Pipeline into a **cooperative, sensor-derived multi-UAV network intelligence architecture** while strictly isolating simulation ground truth (`truth_entities`) to the read-only evaluation branch.

> **Sensing Provenance Note:** No physical hardware RF/radar receivers exist in this repository. All gNB ISAC detections and UAV onboard GNSS/IMU observations are **simulated** over Munich 3D building geometry (`GeometricVisibilityKernel`, `ReflectionKernel`, `BeamCodebook`).

## 2. Architecture Flow

### 2.1 Operational Path (Zero Ground-Truth Access)

```
Simulated Sensors (gNB ISAC detections + UAV onboard GNSS/IMU observations)
  │
  ▼
SensorToTrackPipeline (network_intelligence/phase9_2/sensor_to_track.py)
  │  • Validates schema, NaN/Inf, bounds, velocity magnitude
  │  • Filters duplicates, stale (> max_staleness_s), future/OOO arrivals
  ▼
CooperativeTrackFusionEngine (network_intelligence/phase9_2/cooperative_fusion.py)
  │  • 6-state CV EKF + sequential KF update
  │  • Covariance Intersection (sensing.fusion.track_fusion.covariance_intersection_fuse) on conflicts
  │  • Strict 5-state lifecycle: TENTATIVE -> CONFIRMED (M/N) -> COASTING -> STALE -> EXPIRED
  │  • Physics-only self-cluster reflection ghost suppression
  ▼
CooperativeNetworkCoordinator (network_intelligence/phase9_2/cooperative_coordinator.py)
  │  • Runtime leakage guard: _assert_no_truth_leakage()
  │  • Resolves UAV estimates solely from valid fused tracks / onboard obs
  │  • Explicit unavailable fallback (never falls back to truth_entities)
  │  • Analytical link estimates (estimate_geometric_link_for_gnb) + Phase 8.6 CausalPropagationPredictor
  │  • Safety-eligible, capacity-respecting multi-gNB matching (max_drones cap)
  │  • Uncertainty-aware inter-UAV separation constraint
  ▼
DeterministicSafetyGate (network_intelligence/phase8_6/safety_gate.py)
  │  • Validates SWITCH_LINK, CHANGE_BEAM, HANDOVER_PREPARE, RETURN_TO_PREFERRED, MAINTAIN
  ▼
LinkManager.apply_action() + CounterfactualVerifier (network_intelligence/phase8_6/counterfactual_verifier.py)
```

### 2.2 Isolated Evaluation Path (Simulator Truth Only)

```
truth_entities (InteractiveEntityController)
  │
  ▼
evaluate_fusion_and_network_against_truth / OracleReferenceAllocator (evaluation_harness.py)
  │  • Track precision, recall, position/velocity RMSE, duplicate rate, stale rate, ID switches
  │  • True post-decision SNR, outages, evaluation-only Oracle upper bound
```

## 3. Data Dependency Classification

| Data Element | Classification | Consumer |
|---|---|---|
| gNB ISAC detections (`MultiNodeSensorObservation`) | Simulated Live Observation | `SensorToTrackPipeline`, `CooperativeTrackFusionEngine` |
| UAV onboard GNSS/IMU (`UavSensorObservation`) | Simulated Live Observation | `SensorToTrackPipeline`, `CooperativeNetworkCoordinator` |
| Fused track state & 6x6 covariance (`FusedEnvironmentalTrack`) | Fused Estimate | `CooperativeNetworkCoordinator`, `CoordinatedResourceAllocator` |
| Geometric 16-beam SNR (`GeometricLinkEstimate`) | Derived Estimate | `CooperativeNetworkCoordinator` |
| Phase 8.6 predictions (`blockage_prob`, `degradation_prob`, `predicted_snr_db`) | Inferred Estimate | `CooperativeNetworkCoordinator`, `DeterministicSafetyGate` |
| `truth_entities` (`InteractiveEntityController.step_all`) | Simulation Truth | Sensor synthesis & `evaluation_harness.py` **only** |
| Missing UAV track after sensor dropout | Unavailable | Explicit `UNAVAILABLE` / `HOLD_DEGRADED` status |
