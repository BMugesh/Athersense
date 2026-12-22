# Phase 9.4 Autonomous 7-Act Network Demonstration Guide

## 1. Reproducible Execution Command

```powershell
C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe simulation\phase9_4_demo.py
```

Generated artifacts under `simulation/outputs/phase9_4/`:
- `phase9_4_demo_timeline.json`: Complete tick-by-tick record (24 ticks, `dt = 0.25 s`, seed `2026`).
- `phase9_4_demo_kpis.json`: Aggregate 7-Act KPIs, runtime health report, and paired same-seed comparison vs `STATIC_ALLOCATION` and `REACTIVE_SELECTION`.
- `phase9_4_demo_decision_report.md`: Human-readable decision log with safety-gate and counterfactual provenance.

## 2. What Each Act Proves

1. **Act 1 — Normal Network (ticks 1–4):** Open-corridor 4-UAV initialization across Munich geometry (`max_drones = 2` on `gNB_primary`). Fleet optimizer balances initial load with zero unnecessary handovers.
2. **Act 2 — Environmental Change (ticks 5–6):** Dynamic 3D obstacle `DEMO_DYNAMIC_WALL` sweeps toward the `gNB_primary` propagation corridor, altering physical visibility and sensor-estimated geometry (`DynamicObstacleVisibilityKernel`).
3. **Act 3 — Early Prediction (ticks 7–8):** Frozen Phase 8.6 ensemble (`CausalPropagationPredictor` via `BatchedPhase86Predictor`) detects rising blockage/degradation risk ahead of link collapse using strictly causal operational features.
4. **Act 4 — Autonomous Network Decision (ticks 9–10):** `FleetWideOptimizer` scores candidate `(gNB, beam)` alternatives under global fairness/capacity weights; `DeterministicSafetyGate` enforces confidence, dwell, cooldown, and peer-separation bounds.
5. **Act 5 — Network Adaptation (ticks 11–12):** Atomic version-checked state commit transitions affected UAVs to backup/tertiary gNBs via `LinkManager.apply_action()`.
6. **Act 6 — Measurable Outcome (ticks 13–15):** `CounterfactualVerifier` compares post-switch SNR against staying on the prior gNB (accounting for `gnb_switch_cost_db`) alongside offline isolated truth evaluation.
7. **Act 7 — Failure & Recovery (ticks 17–24):** `UAV_01` onboard GNSS/IMU sensor dropout (ticks 17–19) and `gNB_primary` outage (ticks 17–20), followed by restoration at tick 21, verify cooperative ISAC continuity (`CONFIRMED` tracks without truth fallback), safety-bounded rerouting, and clean recovery.

## 3. Operational vs. Evaluation Truth Separation

Every tick record inside `phase9_4_demo_timeline.json` explicitly splits:
- `operational_estimated_state` (`ground_truth_used_operationally: false`): Sensor-derived fused tracks, causal features, Phase 8.6 predictions, optimizer choices, and safety-gate verdicts.
- `isolated_evaluation_truth` (`provenance: "EVALUATION_TRUTH_ONLY"`): Offline post-step truth SNRs, tracking RMSE, and fairness computed strictly for reporting.
