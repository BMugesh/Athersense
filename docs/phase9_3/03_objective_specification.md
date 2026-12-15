# Phase 9.3 — Mathematical Objective Specification

Implemented in [objective.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_3/objective.py).

## 1. Utility Normalization

Instantaneous effective SNR $s_{\text{eff}}$ is mapped onto $[0, 1]$ using a risk-averse concave function (`snr_to_normalized_utility`), penalizing sub-10 dB links sharply while compressing diminishing returns above ~25 dB:

$$u(s) = 0.65 \sqrt{c(s)} + 0.35 \, c(s), \qquad c(s) = \text{clip}\!\left(\frac{s - 0.0}{32.0 - 0.0},\, 0,\, 1\right)$$

## 2. Multi-Objective Function

$$J = w_1 \cdot \text{FleetLinkUtility} + w_2 \cdot \text{WorstCaseLinkUtility} - w_3 \cdot \text{MeanOutageRisk} - w_4 \cdot \text{CapacityViolationPenalty} - w_5 \cdot \text{MeanHandoverCost} - w_6 \cdot \text{MeanPredictedRisk} - w_7 \cdot \text{AllocationInstability} - w_8 \cdot \text{MeanUncertaintyPenalty} + w_9 \cdot J_{\text{Jain}}$$

| Weight | Value | Role |
|---|---:|---|
| `w1_fleet_link_utility` | `1.00` | Aggregate normalized fleet link quality |
| `w2_worst_case_utility` | `0.70` | Strong protection of the weakest UAV (`min_i u_i`) |
| `w3_outage_risk` | `1.25` | Continuous soft barrier near/below outage & reactive SNR floor (`10 dB`) |
| `w4_capacity_violation` | `3.50` | Severe penalty above gNB `max_drones` limits |
| `w5_handover_cost` | `0.22` | Prevents churn when switching gain is small |
| `w6_predicted_risk` | `0.65` | Integrates valid Phase 8.6 blockage/degradation & horizon risk |
| `w7_allocation_instability` | `0.14` | Penalizes repeated gNB switches within cooldown window (`< 6` steps) |
| `w8_uncertainty_penalty` | `0.35` | Penalizes high `position_std_m`, `TENTATIVE`/`COASTING`, stale age, or invalid ML |
| `w9_fairness_bonus` | `0.20` | Rewards high Jain's Fairness Index $J_{\text{Jain}} = \frac{(\sum u_i)^2}{N \sum u_i^2}$ |

## 3. Hard vs. Soft Constraints

- **Hard Constraints** (`hard_constraint_violations`): `OUTAGE` tower assignment, inter-UAV `UNCERTAINTY_SEPARATION_GATE` violations (`< 8.0 m`), `DeterministicSafetyGate` rules, and capacity limits (overflow only triggered when $N > \sum C_{\text{active}}$). Never traded away for soft utility.
