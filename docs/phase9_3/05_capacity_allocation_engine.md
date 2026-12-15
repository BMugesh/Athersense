# Phase 9.3 — Capacity-Constrained Allocation Engine

Implemented in [fleet_optimizer.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_3/fleet_optimizer.py) and [orchestrator.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_3/orchestrator.py).

## 1. Capacity Enforcement Mechanics

- Every `GnbResourceState` defines discrete capacity `max_drones` (`2` per default Munich gNB).
- **Pre-Gate Safety Alignment (`_uav_gnb_switch_eligible`):** Prevents the capacity solver from scheduling a `SWITCH_LINK` for a mid-flight cooldown-locked or sub-threshold-confidence UAV whose handover would immediately be bounced back onto the congested tower by `DeterministicSafetyGate`. High-confidence switch-eligible UAVs cleanly absorb offloads instead.
- **Overflow Degradation:** When an outage reduces total active capacity below fleet size ($N > \sum C_{\text{active}}$, e.g. `N=6` with 1 tower failed -> capacity `4`), virtual overflow slots spread unavoidable overload without crashing while flagging `CAPACITY_EXCEEDED` cleanly.

## 2. Verified Contention Elimination

- Across 32 benchmark episodes per policy (`N = 2, 3, 4, 6`), capacity violations dropped from **`626`** (`INDEPENDENT_REACTIVE`) and **`200`** (`COOPERATIVE_NO_ML`) / **`97`** (`COOPERATIVE_PHASE86_ML`) to **`24`** (all `24` occurring exclusively when `gNB_primary` failed in `N=6` leaving only 4 capacity slots for 6 UAVs; `0` violations across all `N=2..10` nominal scaling episodes).
