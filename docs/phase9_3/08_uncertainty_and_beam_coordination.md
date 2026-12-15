# Phase 9.3 — Uncertainty-Aware Robust Optimization & Beam/gNB Coordination

Implemented in [objective.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_3/objective.py) and [fleet_optimizer.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_3/fleet_optimizer.py).

## 1. Uncertainty-Aware Penalties & Conservation (`Stage G`)

`compute_uav_uncertainty_penalty()` aggregates position covariance (`pos_std_m / 10.0`), track lifecycle tier (`CONFIRMED: 0.0`, `ONBOARD_ONLY: 0.12`, `TENTATIVE: 0.25`, `COASTING: 0.35`, `STALE: 0.90`, `UNAVAILABLE: 1.0`), telemetry staleness age, and missing/invalid ML risk. Horizon rollouts attenuate uncertain extrapolated SNR estimates by $1 / (1 + 0.12 \sigma(\tau))$. `STALE` and `UNAVAILABLE` UAVs are excluded from switching and hold safely without accessing simulator truth (`test_20_21_and_22`).

## 2. Coordinated Joint (gNB, Beam) Optimization (`Stage H`)

For every candidate `(uav, gnb_idx)`, `_select_best_beam()` evaluates all 16 beams in `BeamCodebook` against `serving_beam_idx`, `beam_switch_cost_db` (`1.5 dB`), and beam dwell (`steps_since_beam_switch >= 2`):
- When staying on `serving_gnb_idx` and best beam gain `<= beam_switch_cost_db`, it retains `serving_beam_idx` cleanly (`MAINTAIN`), eliminating micro-churn rejections.
- When switching gNB or clearing beam hysteresis (`test_18_and_19`), `(gNB, beam)` utilities enter the fleet-wide optimization matrix jointly.
