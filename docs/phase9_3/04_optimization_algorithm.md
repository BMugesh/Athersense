# Phase 9.3 — Global Optimization Algorithm

Implemented in [fleet_optimizer.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_3/fleet_optimizer.py).

## 1. Two-Stage Exact + Bounded Swap Formulation

1. **Canonical Input Ordering:** UAVs are sorted strictly alphabetically by `uav_id` inside `build_fleet_optimization_snapshot()` before solver construction, guaranteeing bit-identical invariance to caller list order (`test_33_and_34`).
2. **Stage 1 — Slot-Expanded Exact Bipartite Assignment (`scipy.optimize.linear_sum_assignment`):**
   - Each active gNB $g$ with capacity $C_g$ expands into $C_g$ individual capacity slots $(g, 0)\dots(g, C_g - 1)$ (plus overflow slack slots penalized by `-35.0` when $N > \sum C_g$).
   - Vulnerability weighting `vuln_boost = 1.0 + max(0.0, 0.75 - best_avail)` ensures fragile/edge UAVs win prime LoS slots rather than being starved by well-served drones (`test_05_and_06`).
   - Deterministic tie-breaking `-1e-4 * slot_k - 1e-6 * g_idx` balances tied fleet loads symmetrically.
3. **Stage 2 — Bounded Deterministic Swap Refinement:**
   - Bounded (`min(32, max(4, 2*N))` outer steps, guarded by `max_solver_ms=150.0 ms`) 1-move capacity-feasible shifts and pairwise 2-swaps evaluating the full non-linear objective `evaluate_fleet_objective()` (`worst_case_utility` + `Jain`).
   - Accepts strictly improving swaps (`J_new > J_old + 1e-6`) with zero added hard violations.
4. **Hysteresis Stability Guard:**
   - Retains the existing feasible allocation (`retained_current_plan=True`) unless net improvement beats `+1e-6` or initial bootstrap occurs.

## 2. Optimality Gap Verification

On small fleets ($N=4, G=3$), `FleetWideOptimizer.compute_exact_small_fleet_optimum()` enumerates all capacity-feasible gNB combinations cleanly; verified **`optimizer_gap <= 1e-4`** (`0.0` exact match) in `test_04`.
