# Phase 9.3 — Receding-Horizon Predictive Planning Engine

Implemented in [predictive_planner.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_3/predictive_planner.py).

## 1. Respecting Model Horizon Limits

- `CausalPropagationPredictor` supports a validated **1.0-second** horizon (`horizon_s = 1.0`). Phase 9.3 NEVER claims direct multi-second ML prediction beyond 1.0 s.
- Instead, `RecedingHorizonPlanner` evaluates offsets `horizon_offsets_s = (0.5, 1.0, 1.5)` with explicit per-step provenance:
  - `offset_s == 1.0`: uses **`phase86_1s_direct`** when `prediction_valid=True` and telemetry is fresh.
  - `offset_s != 1.0` (or when ML disabled/invalid): uses **`kinematic_geometric_rollout`** via `GeometricVisibilityKernel` over causal `(pos + vel * tau)` trajectory with monotonically inflating uncertainty $\sigma(\tau) = \sqrt{\sigma_0^2 + (0.5 a_{\text{unc}} \tau^2 + \sigma_{\text{vel}}\tau)^2}$.
- **Receding-Horizon Execution:** Only step-1 approved actions are executed; full plans are recomputed cleanly at each subsequent tick (`test_13_and_14`).

## 2. Invalid / OOD Prediction Guard

If `prediction_valid=False` (NaN/Inf/out-of-domain features), `ml_invalid_or_ood=True`, `ml_used=False`, and `DeterministicSafetyGate` enforces `PREDICTION_VALIDITY_GATE` blocking speculative predictive switches (`test_10_11_and_12`).
