# Phase 9.2 — Multi-UAV Benchmark Results

**Benchmark Script:** [phase9_2_benchmark.py](file:///c:/Mugi/Projects/Athersense/simulation/phase9_2_benchmark.py)  
**Evidence JSON:** [phase9_2_benchmark_results.json](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase9_2/phase9_2_benchmark_results.json)  
**Configuration:** Fleet sizes `N = 2, 3, 4, 6`, seeds `[101, 202]`, `20 steps/episode` (`dt = 0.25 s`), Munich 3-gNB (`max_drones = 2/gNB`).

## 1. Multi-Policy Evaluation Summary (Truth-Isolated Evaluation Metrics)

| Fleet `N` | Policy | Track Prec | Track Recall | Pos RMSE (m) | Vel RMSE (m/s) | True Mean SNR (dB) | Oracle Bound (dB) | Max gNB Load | Conflicts Resolved | Mean Tick (ms) |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2 | `INDEP_REACTIVE` | 0.8334 | 1.0 | 0.407 | 0.558 | 27.338 | 28.651 | 2 | 0.0 | 42.256 |
| 2 | `INDEP_PREDICTIVE_ML` | 0.8334 | 1.0 | 0.407 | 0.558 | 27.955 | 28.651 | 2 | 0.0 | 59.968 |
| 2 | `COOP_NO_ML` | 0.8334 | 1.0 | 0.407 | 0.558 | 27.338 | 28.651 | 2 | 2.0 | 46.019 |
| 2 | `COOP_WITH_PHASE86_ML` | 0.8334 | 1.0 | 0.407 | 0.558 | 27.955 | 28.651 | 2 | 0.0 | 83.416 |
| 3 | `INDEP_REACTIVE` | 0.8375 | 1.0 | 0.460 | 0.553 | 27.884 | 28.649 | 3 | 0.0 | 80.484 |
| 3 | `INDEP_PREDICTIVE_ML` | 0.8375 | 1.0 | 0.460 | 0.553 | 28.311 | 28.649 | 3 | 0.0 | 149.730 |
| 3 | `COOP_NO_ML` | 0.8375 | 1.0 | 0.460 | 0.553 | 27.131 | 28.649 | 3 | 2.0 | 96.608 |
| 3 | `COOP_WITH_PHASE86_ML` | 0.8375 | 1.0 | 0.460 | 0.553 | 27.131 | 28.649 | 3 | 2.0 | 144.046 |
| 4 | `INDEP_REACTIVE` | 0.8767 | 1.0 | 0.537 | 0.749 | 27.305 | 28.233 | 4 | 0.0 | 132.903 |
| 4 | `INDEP_PREDICTIVE_ML` | 0.8767 | 1.0 | 0.537 | 0.749 | 28.168 | 28.233 | 4 | 0.0 | 170.442 |
| 4 | `COOP_NO_ML` | 0.8767 | 1.0 | 0.537 | 0.749 | 26.323 | 28.233 | 4 | 4.5 | 105.362 |
| 4 | `COOP_WITH_PHASE86_ML` | 0.8767 | 1.0 | 0.537 | 0.749 | 26.323 | 28.233 | 4 | 4.5 | 172.085 |
| 6 | `INDEP_REACTIVE` | 0.8982 | 1.0 | 0.739 | 0.803 | 28.155 | 27.688 | 6 | 0.0 | 130.697 |
| 6 | `INDEP_PREDICTIVE_ML` | 0.8982 | 1.0 | 0.739 | 0.803 | 28.315 | 27.688 | 6 | 0.0 | 184.730 |
| 6 | `COOP_NO_ML` | 0.8982 | 1.0 | 0.739 | 0.803 | 26.419 | 27.688 | 6 | 15.0 | 126.031 |
| 6 | `COOP_WITH_PHASE86_ML` | 0.8982 | 1.0 | 0.739 | 0.803 | 26.419 | 27.688 | 6 | 15.0 | 185.481 |

## 2. Scientific Interpretation (Zero Overclaiming)

- `INDEP_*` ignores per-gNB `max_drones=2` limits (`max_gnb_load = 3, 4, 6`), which lets all UAVs greedily pick the highest-SNR tower (`28.315 dB` at `N=6`, artificially above capacity-constrained Oracle `27.688 dB`).
- `COOP_*` enforces gNB load balancing (`conflicts_resolved = 2.0, 4.5, 15.0`). Note that on tick 1 tracks start `TENTATIVE` (`confidence <= 0.58 < 0.60`), so `SafetyGate` holds initial gNB assignments on tick 1 (`max_gnb_load = N` peak on tick 1) until confirmation on tick 2 enables capacity offloading.
- Zero entity-tick outages (`outage_entity_ticks = 0`) occurred on all benchmark trajectories. Adding Phase 8.6 predictions improved independent allocation mean SNR across all 4 fleet sizes (`+0.16 dB` to `+0.86 dB`).
- **UAV Dropout Resilience Episode (`N=3`, seed `404`, `UAV_01` dropout ticks `8..13`)**: `track_precision = 0.85`, `track_recall = 1.0`, `pos_rmse = 0.4509 m`, `stale_track_rate = 0.0392`, `degraded_uav_ticks = 3`, `mean_counterfactual_gain = +1.087 dB`, `0` outages.
