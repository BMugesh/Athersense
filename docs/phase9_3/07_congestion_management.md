# Phase 9.3 — Congestion Management & Initial Tick-1 Bootstrap

Implemented in [predictive_planner.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_3/predictive_planner.py) and [orchestrator.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_3/orchestrator.py).

## 1. Predictive Congestion Anticipation (`forecast_fleet_congestion`)

Tracks both unconstrained instantaneous demand (`unconstrained_demand_now`) and 1-second horizon-adjusted demand (`projected_demand_1s`) per active gNB, flagging `congestion_detected` and `congested_gnbs` inside `OptimizationDecisionRecord`.

## 2. Solving the Phase 9.2 Tick-1 Capacity Spike Honestly

- **Phase 9.2 Root Cause:** On tick 1, external tracks are strictly `TENTATIVE` (`confirm_m=2` M/N lifecycle), capping fusion track certainty at `<= 0.58 < 0.60`. Because all UAVs started on `gNB_primary`, `SafetyGate` blocked tick-1 `SWITCH_LINK`, causing load `N` on tick 1.
- **Phase 9.3 Resolution:**
  1. Tracks remain honestly `TENTATIVE` on tick 1 (`test_15_and_16` verifies `confirmed == 0`).
  2. When fresh valid onboard `GNSS_IMU` telemetry is available, `is_initial_bootstrap=True` evaluates `max(track.conf, onboard.conf * 0.90)` for initial tower assignment (`INITIAL_ASSIGN`) through `DeterministicSafetyGate`, balancing fleets of `N = 2, 3, 4, 6, 8, 10` on tick 1 with **0 capacity violations** whenever capacity permits.
  3. If onboard telemetry and confirmed tracks are absent, no bootstrap occurs (`HOLD_DEGRADED`, zero truth fallback).
