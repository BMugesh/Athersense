# Phase 9.3 — Existing Optimization Architecture Audit (Stage A Baseline)

## 1. Audited Components

- [cooperative_coordinator.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_2/cooperative_coordinator.py) (`CooperativeNetworkCoordinator`)
- [cooperative_fusion.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_2/cooperative_fusion.py) (`CooperativeTrackFusionEngine`)
- [sensor_to_track.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_2/sensor_to_track.py) (`SensorToTrackPipeline`)
- [resource_coordinator.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_8/resource_coordinator.py) (`CoordinatedResourceAllocator`)
- [safety_gate.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/safety_gate.py) (`DeterministicSafetyGate`)
- [counterfactual_verifier.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/counterfactual_verifier.py) (`CounterfactualVerifier`)
- [link_manager.py](file:///c:/Mugi/Projects/Athersense/controller/link_manager.py) (`LinkManager`)
- [geometric_link_estimator.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/propagation/geometric_link_estimator.py)
- [predictive_models.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/predictive_models.py) (`CausalPropagationPredictor`)

## 2. Diagnostic Answers to Stage A Questions

1. **Why cooperative mean SNR was lower than independent allocation (`Phase 9.2`):** `INDEP_*` ignored `max_drones=2` capacity constraints (`max_gnb_load = 3, 4, 6` at `N = 3, 4, 6`), packing the whole fleet onto `gNB_primary`, whereas `COOP_*` respected gNB capacity limits and offloaded excess UAVs to secondary/tertiary towers (`gNB_backup`, `gNB_east`) with lower path SNR.
2. **Why `COOP_WITH_PHASE86_ML` matched `COOP_NO_ML` mean SNR in benchmark episodes:** On healthy LoS plaza segments, Phase 8.6 `blockage_prob < 0.35`, yielding zero predictive penalty (`-10 * max(0, blk_p - 0.35) = 0`), while `Phase 9.2` lacked explicit receding-horizon rollout and capacity-congestion lookahead.
3. **Why tick-1 gNB load temporarily reached `N` before track confirmation:** In `Phase 9.2`, new fusion tracks start `TENTATIVE` (`confidence <= 0.58 < 0.60`), while every UAV starts at default `serving_gnb_idx = 0` (`gNB_primary`). `SafetyGate` rejected tick-1 `SWITCH_LINK` below `0.60` confidence, keeping all `N` UAVs on `gNB_primary` until track confirmation at tick 2.
4. **Capacity representation:** Previously sequential greedy load counters `loads[gi] < g_caps[gi]` — no fleet-wide combinatorial assignment or overflow fairness balancing.
5. **Global utility vs local decisions:** Phase 9.2 ranked UAVs individually and picked greedy best slots; it did not maximize a joint fleet objective `J` balancing aggregate utility, worst-case UAV protection, and Jain's fairness.
6. **Iteration-order sensitivity:** Tie-breaking inside greedy priority sorting was sensitive to UAV iteration order when priorities and current SNRs matched.
7. **Atomic constraint enforcement:** If `SafetyGate` rejected a downstream UAV's handover in Phase 9.2, earlier UAVs' capacity slots were not re-optimized atomically, nor was snapshot staleness checked prior to commit.
8. **Future planning:** Phase 9.2 used single-step 1s predictions only inside per-UAV local score penalties without receding-horizon planning or multi-UAV predictive congestion anticipation.
9. **Uncertainty handling:** Uncertainty deducted `min(6.0, 0.35 * pos_std)` uniformly without lifecycle-tier penalties (`TENTATIVE` vs `CONFIRMED` vs `COASTING`) or nonlinear outage risk amplification.
10. **Handover stability:** Enforced via `handover_hysteresis_db`, `gnb_switch_cost_db`, `beam_switch_cost_db`, and `LinkManager` dwell/cooldowns. Phase 9.3 retains these hard gates while optimizing joint (gNB, beam) choices cleanly.
