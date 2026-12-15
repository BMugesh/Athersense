# Phase 9.2 — Ground-Truth Leakage Analysis & Elimination

## 1. Audit Findings (Stage A Discovery)

Prior to Phase 9.2, the Phase 8.8 multi-drone pipeline (`network_intelligence/phase8_8/`) contained two critical ground-truth leakage paths into operational allocation and tracking:

1. **Direct Truth Entity Leakage (`network_intelligence/phase8_8/multi_drone_network.py#L217-L226`):**
   - `MultiDroneNetworkSession.step()` previously passed `entities=truth_entities` directly into `CoordinatedResourceAllocator.allocate_coordinated(...)` and `CoordinatedResourceAllocator.allocate_nearest_baseline(...)`.
   - Operational gNB assignments, beam selections, FSPL, LoS flags, and link margins were evaluated from exact simulator ground truth rather than fused sensing tracks.

2. **Indirect Oracle Track-ID & Reference Target Leakage (`network_intelligence/phase8_8/multi_node_isac.py`):**
   - `CovarianceAwareMultiNodeFusion.generate_sensor_observations()` embedded `associated_target_hint=eid` on every raw ISAC detection, and `fuse_observations()` minted oracle track IDs via `tid = f"TRK_{hint}"`.
   - `MultiDroneNetworkSession.step()` constructed `ref_targets = [(e["entity_id"], e["position"]) for e in truth_entities]` and passed `reference_positions=ref_targets` into `fuse_observations()`, which forwarded exact simulator coordinates into `ReflectionKernel.assess_track_reflection_evidence(..., reference_targets=reference_positions)`.

## 2. Resolution & Enforcement Controls

| Leakage Vector | Fix Applied | Verification |
|---|---|---|
| Allocator consuming `truth_entities` | [multi_drone_network.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_8/multi_drone_network.py) constructs `sensed_entities` solely from `CooperativeTrackFusionEngine` / `CovarianceAwareMultiNodeFusion` / noisy UAV onboard estimates (`provenance="estimated_sensing"`). | `test_06_ground_truth_isolation_invariance` |
| Direct truth pass into `CoordinatedResourceAllocator` | [resource_coordinator.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_8/resource_coordinator.py) enforces `_reject_truth_leakage(entities)` rejecting `ground_truth`, `truth`, `oracle` keys and raw `EntityController` snapshots with `ValueError("ground_truth_leakage_detected...")`. | `test_06_ground_truth_isolation_invariance` |
| Coordinator priority / feature leakage | [cooperative_coordinator.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_2/cooperative_coordinator.py) enforces `_assert_no_truth_leakage()`. | Automated guard |
| Oracle `TRK_{hint}` & `reference_targets` | [multi_node_isac.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_8/multi_node_isac.py) sets `associated_target_hint=None`, associates track IDs kinematically (`TRK_001`..), and computes self-reflection checks only against multi-node clusters (`len(c) >= 2`). | `test_multi_drone_multi_gnb_isac_fusion_and_ghost_suppression` |
| Missing observation silent truth fallback | When no valid track or onboard observation exists, [cooperative_coordinator.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_2/cooperative_coordinator.py) returns explicit `UNAVAILABLE` / `HOLD_DEGRADED` with rejection `UNAVAILABLE_OBSERVATION_NO_TRUTH_FALLBACK`. | `test_07_no_observations_never_falls_back_to_truth` |
