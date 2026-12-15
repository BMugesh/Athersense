# Phase 9.1 Performance & Regression Report

**Date:** 2026-12-15  
**Source Artifacts:** [phase9_1_benchmarks.json](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase9_1/phase9_1_benchmarks.json), [phase9_1_evidence.json](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase9_1/phase9_1_evidence.json)

---

## 1. Latency & Resource Benchmarks

All measurements recorded in [phase9_1_benchmark.py](file:///c:/Mugi/Projects/Athersense/simulation/phase9_1_benchmark.py) inside conda env `aethersense-rt` (`dt_s = 0.25 s` tick budget = `250.0 ms`):

| Metric | Interactive Healthy (`12` ticks) | Interactive Blockage (`20` ticks) | Paired Cache Heldout (`21` ticks) | Audit Pre-Phase 9.1 Baseline |
| :--- | :--- | :--- | :--- | :--- |
| **Per-Tick Total (`mean / p95 / max`)** | `28.442 / 48.854 / 75.279 ms` | `43.574 / 54.440 / 58.370 ms` | `91.048 / 111.988 / 116.229 ms` | Interactive previously skipped AI & controller (`~5 ms`); paired single predict was `~82 ms` |
| **Phase 8.6 AI Inference (`mean / p95 / max`)** | `10.488 / 12.766 / 12.887 ms` | **`11.112 / 14.224 / 18.805 ms`** | **`11.637 / 15.210 / 15.321 ms`** | **`81.97 ms`** before Cython/NumPy fast evaluator |
| **Decision Controller (`mean / p95 / max`)** | `0.402 / 0.541 / 0.558 ms` | `0.494 / 0.835 / 0.903 ms` | `0.496 / 0.761 / 0.833 ms` | Sub-millisecond deterministic rules |
| **Delta WS Frame Max Size** | `5,802 B` | **`6,232 B`** (`< 10,240 B` limit) | **`6,058 B`** (`< 10,240 B` limit) | `3,846 B` (paired) |
| **Memory RSS (`start -> end`)** | `521.88 MB -> 602.71 MB` across all 4 benchmark sessions (`+80.83 MB` delta) | — | — | CPU load `548.5%` |

---

## 2. Network Intelligence Performance Metrics

| Scenario | Mean SNR No-Intervention vs Achieved | Worst-Case Min SNR No-Int vs Achieved | Outages (`< 0 dB`) | gNB Switches | Counterfactual Verified Gain |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Interactive Healthy (`2.0 dB` jitter)** | Healthy throughout (`> 31 dB`) | Healthy | `0` (`0.0 s`) | **`0`** | `CHANGE_BEAM` `IMPROVED` (`+15.323 dB`) |
| **Interactive `Neues_Rathaus` Blockage** | `20.608 dB` -> **`28.879 dB`** (**`+8.270 dB`**) | `8.693 dB` -> **`26.922 dB`** (**`+18.229 dB`**) | `0` (`0.0 s`) | **`1`** (`seq=12`, armed at `seq=10`) | `SWITCH_LINK` **`IMPROVED`** (`actual=27.451` vs `cf=1.916 dB`, **`+25.535 dB`** gain) |
| **Paired Cache (`p8_3_1_heldout`)** | Proactive recovery on `gNB_backup` | `6.75 dB -> 28.56 dB` | — | **`1`** (`seq=12`, armed at `seq=8`) | `SWITCH_LINK` **`IMPROVED`** (`+10.599 dB` CF gain) |

---

## 3. Historical Data & Model Integrity

- `simulation/outputs/phase8_5_2/historical_checksums_baseline.json`: **`190/190` unchanged (`changed=[], missing=[]`)**.
- `simulation/outputs/phase8_5_3/pre_execution_checksums.json`: **`207/207` unchanged (`changed=[], missing=[]`)**.
- `audit_2026_12_15/`: completely preserved and unmodified.
