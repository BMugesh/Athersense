# AetherSense Research Edition — Consolidated Benchmark Report

*Each domain and phase is reported separately — incompatible metrics are never merged into a single score.*

## 1. Urban UAV 28 GHz (Frozen Phase 9.4 + Phase 15 Holm-Bonferroni)
- **Primary `N=4`, 30 paired seeds (`D8_COMBINED_ADVERSE`)**:
  - `STATIC`: Mean `13.83 dB`, Min `-30.00 dB`, `16.00` outages, `60.00` cap violations
  - `REACTIVE`: Mean `25.59 dB`, Min `-30.00 dB`, `2.00` outages, `36.80` cap violations
  - `FULL_AETHERSENSE`: Mean **`26.13 dB`**, Min **`15.21 dB`**, **`0.00` outages**, `0.03` cap violations
- **Holm-Bonferroni across `120` pairwise comparisons**: **`86 / 120`** significant (`p_holm < 0.05`); `D8 min_snr` vs `STATIC`, `REACTIVE`, and `PREDICTIVE_NON_COOPERATIVE`: **`+45.21 dB`** (`d = 4.93`, `p_holm < 1e-6`).
- **Phase 8.6 Frozen Models (`dyn_test`)**: `blockage_1s` F1 `0.9838` (ECE `0.0152`, lead `0.637 s`); `rf_degradation_1s` F1 `0.9579` (ECE `0.0247`); `rf_outage_1s` F1 `0.8213` (ECE `0.0390`).

## 2. Indoor 5 GHz Wi-Fi CSI — Phase 15 Adverse Benchmark (`n = 30` Paired Episodes, Zero-GT Control)
- `STATIC`: Mean `35.71 dB`, P10 `21.05 dB`, PDR `0.9092`, **`128` outage steps**
- `REACTIVE`: Mean `42.40 dB`, P10 `30.50 dB`, PDR `0.9901`, `0` outages
- `FULL_INDOOR_AETHERSENSE`: Mean **`51.35 dB`**, P10 **`47.22 dB`**, PDR **`1.0000`**, **`0` outages** (`+15.65 dB` mean / `+26.18 dB` P10 vs `STATIC`, `p_holm = 1.53e-5`; `+8.96 dB` mean vs `REACTIVE`, `p_holm = 1.53e-5`).
- Wall reflections ablation: `+0.71 dB` mean SNR (`p_holm = 1.53e-5`).

## 3. Phase 20 Scientific Strengthening
### 3.1 Stage 20A — Unseen-Layout SNR Generalization (`n = 696`, Zero Leakage)
| Horizon | Persistence MAE | Abs-RF MAE (`-82 dBm` Intf) | Delta-Ridge MAE (`-82 dBm` Intf) | Delta-RF MAE (`-82 dBm` Intf) |
|---|---|---|---|---|
| `250 ms` | **`0.91 dB`** | `1.44 dB` (`7.81 dB`) | `1.02 dB` (`1.02 dB`) | `0.96 dB` (`0.96 dB`) |
| `500 ms` | **`1.18 dB`** | `2.08 dB` (`9.10 dB`) | `1.41 dB` (`1.41 dB`) | `1.35 dB` (`1.35 dB`) |
| `1000 ms` | **`1.53 dB`** | `2.40 dB` (`11.14 dB`) | `1.86 dB` (`1.86 dB`) | `2.00 dB` (`2.00 dB`) |

### 3.2 Stage 20B — Conformal Calibration (`90%` Target Coverage)
- `abs_rf_split_conformal` (`1000 ms`): `84.48%` unseen layout; collapses to **`0.29%–4.31%`** under `-82 dBm` interference!
- **`delta_rf_causal_aci`**: **`90.80%` (`250 ms`, `4.45 dB`) / `90.66%` (`500 ms`, `7.69 dB`) / `90.09%` (`1000 ms`, `11.09 dB`)** on BOTH unseen layouts and `-82 dBm` interference!

### 3.3 Stage 20C — Sensing vs. Communication Pareto Frontier
- `STATIC`: `35.71 dB`, `128` outages, F1 `0.8328`
- `FULL_COMM_PRIORITY`: `51.39 dB`, `0` outages, F1 `0.2448`
- `SENSING_AWARE_BALANCED`: `48.94 dB`, `0` outages, F1 `0.5676`
- **`MULTI_AP_CSI_SENSING`**: **`51.38 dB`**, **`0` outages**, F1 **`0.9008`** (`-0.0057 dB` vs `FULL_COMM`, `p_holm = 0.754`)

## 4. Runtime Performance
- `GET /api/health` p95: `12.98 ms`
- `POST /api/network/multi/step (N=4)` p95: `112.45 ms`
- `POST /api/indoor/step (1 tick)` p95: `167.30 ms`
- WebSocket first-frame: `13.33 ms` (UAV), `10.99 ms` (Indoor)
- **Preserved `N=10` thermal baseline**: **`258.64 ms` p95** (`+8.6 ms` over `250 ms` target under uncooled laptop thermal throttling).
