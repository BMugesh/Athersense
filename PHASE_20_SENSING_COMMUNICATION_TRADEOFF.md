# Phase 20C — Movement Sensing vs. Communication Trade-Off Report

**Date**: 2026-12-22  
**Source**: `PHASE_20_GENERALIZATION_BENCHMARK.json` (`6` room/scenario cases × `5` matched seeds = `30` episodes per policy)

## 1. Root-Cause Diagnosis
`FULL_COMM_PRIORITY` (Phase 15 `FULL_INDOOR_AETHERSENSE`) lowers primary-link movement F1 (`0.2448` vs `0.8328` `STATIC`) **not** because the detector malfunctions, but because the communication optimizer steers Client 0 onto clean APs/beams *away from moving human bodies*, removing CSI disturbance observability (causing false negatives on the serving link while `FPR = 0.000`).

## 2. Multi-Objective Pareto Frontier
Objective: `J = w_c · comm_cost + w_s · sensing_cost + w_h · handover_cost + w_r · risk_cost`

| Policy | Mean SNR (dB) | P10 SNR (dB) | Outages | Mean Switches | Movement F1 | Prec / Rec | FPR | EKF RMSE (m) |
|---|---|---|---|---|---|---|---|---|
| `STATIC` | `35.71` | `21.05` | **`128`** | `0.00` | `0.8328` | `0.985 / 0.721` | `0.0115` | `0.3177` |
| `REACTIVE` | `42.40` | `30.50` | `0` | `0.90` | `0.6518` | `0.978 / 0.489` | `0.0115` | `0.3177` |
| `FULL_COMM_PRIORITY` | **`51.39`** | **`47.27`** | **`0`** | `3.77` | `0.2448` | `1.000 / 0.139` | `0.0000` | `0.3177` |
| `SENSING_AWARE_BALANCED` | `48.94` | `42.31` | `0` | `2.30` | `0.5676` | `0.974 / 0.401` | `0.0115` | `0.3177` |
| `SENSING_PRIORITY` | `47.32` | `38.94` | `2` | `1.70` | `0.6421` | `0.977 / 0.478` | `0.0115` | `0.3177` |
| **`MULTI_AP_CSI_SENSING`** | **`51.38`** | **`47.26`** | **`0`** | `3.77` | **`0.9008`** | `0.987 / 0.829` | `0.0115` | `0.3177` |

## 3. Paired SNR Differences vs `FULL_COMM_PRIORITY` (Holm-Bonferroni Adjusted)
- `STATIC` vs `FULL_COMM`: **`-15.68 dB`** (`p_holm = 6.83e-6`)
- `SENSING_AWARE_BALANCED` vs `FULL_COMM`: **`-2.45 dB`** (`p_holm = 6.83e-6`)
- `SENSING_PRIORITY` vs `FULL_COMM`: **`-4.07 dB`** (`p_holm = 6.83e-6`)
- **`MULTI_AP_CSI_SENSING` vs `FULL_COMM`**: **`-0.0057 dB`** (`p_holm = 0.754`, statistically indistinguishable!)

## 4. Scientific Conclusion
When sensing is restricted to the *single active communication link*, a genuine Pareto trade-off exists (`+0.32` F1 costs `-2.45 dB` mean SNR in `SENSING_AWARE_BALANCED`). **Decoupling passive CSI observation across all visible APs (`MULTI_AP_CSI_SENSING`)** eliminates the trade-off inside the simulator: preserving full communication SNR (`51.38 dB`, `0` outages) while lifting movement detection F1 from **`0.2448 → 0.9008`** (`+0.656` F1, `FPR = 1.15%`).
*(Disclosure: Real Wi-Fi hardware requires multi-AP CSI capture support/overhead not modeled here.)*
