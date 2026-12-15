# Phase 9.2 — Performance Measurements

Measured from [phase9_2_benchmark.py](file:///c:/Mugi/Projects/Athersense/simulation/phase9_2_benchmark.py) and persisted in [phase9_2_benchmark_results.json](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase9_2/phase9_2_benchmark_results.json) without `tracemalloc` overhead in timed loops.

## 1. Per-Tick Runtime Scaling (`COOP_WITH_PHASE86_ML`)

| Fleet Size `N` | Mean Tick Time (ms) | Mean vs `COOP_NO_ML` (ms) | Overhead of Phase 8.6 Inference + Features |
|---:|---:|---:|---:|
| 2 | 83.416 | 46.019 | +37.397 ms (~18.7 ms/UAV) |
| 3 | 144.046 | 96.608 | +47.438 ms (~15.8 ms/UAV) |
| 4 | 172.085 | 105.362 | +66.723 ms (~16.7 ms/UAV) |
| 6 | 185.481 | 126.031 | +59.450 ms (~9.9 ms/UAV) |

## 2. Sub-Stage Breakdown & Memory (`N=3` Dropout Episode & `N=6` Memory Sample)

- **Sensor Fusion Mean Latency (`N=3`)**: `8.127 ms / tick`
- **Cooperative Allocation + Inference Mean Latency (`N=3`)**: `45.488 ms / tick`
- **Total End-to-End Tick Latency (`N=3`)**: Mean `83.398 ms`, p95 `108.165 ms` (well within `dt = 250 ms` 4 Hz budget)
- **Representative Traced Python Peak Allocation (`N=6`, 6 ticks)**: `0.669 MB` incremental allocation above loaded predictor/geometry state.
- **Phase 8.9 Stress & Latency Budget Suite**: Verified passing across all 20 scenarios and latency budgets (`test_phase8_9_all_20_scenarios_stress_and_budgets`).
