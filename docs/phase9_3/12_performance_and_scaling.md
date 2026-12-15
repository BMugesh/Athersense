# Phase 9.3 — Performance & Scalability Report

Measured from [phase9_3_benchmark.py](file:///c:/Mugi/Projects/Athersense/simulation/phase9_3_benchmark.py) and [phase9_3_benchmark_results.json](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase9_3/phase9_3_benchmark_results.json).

## 1. Fleet Scaling Sweep (`FLEET_WIDE_OPTIMIZATION_PREDICTIVE`, `seed=303`)

| Fleet Size `N` | Mean SNR (dB) | Min SNR (dB) | Jain Fairness | Capacity Violations | Mean Opt Solver (ms) | Mean Tick Total (ms) | p95 Tick Total (ms) | Within 250 ms 4 Hz Target? |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 2 | 27.614 | 24.786 | 0.9984 | 0 | 14.171 | 124.438 | 138.658 | Yes |
| 3 | 27.633 | 24.786 | 0.9988 | 0 | 18.319 | 176.789 | 200.487 | Yes |
| 4 | 27.512 | 24.786 | 0.9988 | 0 | 25.427 | 231.166 | 264.929 | Mean Yes (p95 Slightly Over) |
| 6 | 28.011 | 24.786 | 0.9974 | 0 | 40.077 | 333.186 | 372.056 | No (ML Bottleneck) |
| 8 | 28.753 | 8.519 | 0.9947 | 0 | 86.776 | 500.571 | 542.822 | No (ML Bottleneck) |
| 10 | 28.468 | 8.519 | 0.9930 | 0 | 100.573 | 608.462 | 675.519 | No (ML Bottleneck) |

## 2. Computational Bottleneck Analysis (Stage M Transparency)

- **Combinatorial Solver Scaling:** The slot-expanded Hungarian (`scipy.optimize.linear_sum_assignment`) + bounded swap refinement itself stays fast (`14.17 ms` at `N=2` to `100.57 ms` at `N=10`).
- **Incremental Memory Footprint (`tracemalloc` over `N=10`):** **`0.928 MB`**.
- **Measured Bottleneck Beyond `N=4`:** Executing `ml_top_k_gnbs = 2` scikit-learn `CausalPropagationPredictor.predict_step()` inferences + 3D mesh feature extractions per UAV scales as $2N$ sequential model calls per tick, causing `FLEET_WIDE_OPTIMIZATION_PREDICTIVE` mean tick time to exceed the `250 ms` 4 Hz budget from `N >= 6` (`333.19 ms` at `N=6`, `608.46 ms` at `N=10`), whereas `FLEET_WIDE_OPTIMIZATION_REACTIVE` remains at **`76.962 ms`** mean across `N = 2..6`. Asynchronous batching or `ml_top_k_gnbs = 1` is recommended for fleets `N >= 6` requiring strict 4 Hz loop rates.
