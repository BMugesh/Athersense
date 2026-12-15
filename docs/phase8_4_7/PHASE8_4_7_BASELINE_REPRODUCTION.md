# Phase 8.4.7 — Baseline Reproduction Report

**Date:** 2026-12-14  
**Artifact:** [baseline_reproduction.json](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_4_7/baseline_reproduction.json)  
**Original Reference:** [phase8_4_benchmark_report.json](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_4/phase8_4_benchmark_report.json) (untouched)

---

## 1. Exact Reproduction Verification

Before applying any Phase 8.4.7 fixes, `run_paired_policies_on_scenario` was executed deterministically on cached Sionna RT observations (`cached_sionna_obs.pkl`) and cached communication traces (`cached_comm_scenarios.pkl`). Every reported RF, warning, and orchestration metric matched the original Phase 8.4 report identically:

| Scenario | Metric | Reported (Phase 8.4) | Reproduced (Phase 8.4.7) | Match |
|---|---|---:|---:|---|
| **A: `p8_3_demo1_obstructed_drone`** | Mean SNR (dB) | 23.8341 | 23.8341 | Exact |
| | P10 SNR (dB) | 18.2576 | 18.2576 | Exact |
| | Outage (s) | 0.0 | 0.0 | Exact |
| | Effective Throughput (Mbps) | 522.50 | 522.50 | Exact |
| | Successful Outcome Rate | 1.0 | 1.0 | Exact |
| | Mean Warning Lead Time (s) | 0.550 | 0.550 | Exact |
| | False-Warning Rate | 0.0 | 0.0 | Exact |
| **B: `p8_3_demo3_blockage_advisory`** | Mean SNR (dB) | 19.8278 | 19.8278 | Exact |
| | P10 SNR (dB) | 11.4166 | 11.4166 | Exact |
| | Outage (s) | 0.25 | 0.25 | Exact |
| | Effective Throughput (Mbps) | 439.24 | 439.24 | Exact |
| | Successful Outcome Rate | 0.5 | 0.5 | Exact |
| | Mean Warning Lead Time (s) | 0.607 | 0.607 | Exact |
| | False-Warning Rate | 0.0 | 0.0 | Exact |
| **C: `p8_3_1_heldout_backup_viable_blockage`** | Mean SNR (dB) | 26.5488 | 26.5488 | Exact |
| | P10 SNR (dB) | 24.8340 | 24.8340 | Exact |
| | Outage (s) | 0.0 | 0.0 | Exact |
| | Effective Throughput (Mbps) | 562.67 | 562.67 | Exact |
| | Successful Outcome Rate | 0.0 | 0.0 | Exact |
| | Mean Warning Lead Time (s) | 0.625 | 0.625 | Exact |
| | False-Warning Rate | 0.455 | 0.455 | Exact |
| | Final Adaptive Margin (dB) | 0.75 | 0.75 | Exact |

*Note: Only sub-millisecond wall-clock decision/execution timing fields (`mean_decision_latency_ms`, `mean_execution_latency_ms`) varied slightly across runs as expected.*
