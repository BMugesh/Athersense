# Phase 8.4.7 — Before vs. After Paired Benchmark Report

**Date:** 2026-12-14  
**Measured Data:** [before_after_comparison.json](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_4_7/before_after_comparison.json), [after_traces.json](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_4_7/after_traces.json)  
**Original Phase 8.4 Report:** Unmodified (`simulation/outputs/phase8_4/phase8_4_benchmark_report.json`).

---

## 1. Per-Trajectory Paired Comparison (`closed_loop_orchestration`, Identical Seeds & Caches)

| Scenario | Metric | Before (Phase 8.4) | After (Phase 8.4.7) | Delta |
|---|---|---:|---:|---:|
| **A: `p8_3_demo1_obstructed_drone`** | Mean SNR (dB) | 23.8341 | 23.8341 | 0.0000 |
| | P10 SNR (dB) | 18.2576 | 18.2576 | 0.0000 |
| | Outage (s) | 0.0 | 0.0 | 0.0 |
| | Effective Throughput (Mbps) | 522.50 | 522.50 | 0.00 |
| | Execution Success Rate | 1.0 | 1.0 | 0.0 |
| | Outcome Rate (All / Non-Neutral) | 1.0 / — | 1.0 / 1.0 | 0.0 |
| | Legacy False-Warning Rate | 0.0 | 0.0 | 0.0 |
| | Event Episode Recall / FP Frames | — | 1.0 / 0 | — |
| **B: `p8_3_demo3_blockage_advisory`** | Mean SNR (dB) | 19.8278 | 19.8278 | 0.0000 |
| | P10 SNR (dB) | 11.4166 | 11.4166 | 0.0000 |
| | Outage (s) | 0.25 | 0.25 | 0.0 |
| | Effective Throughput (Mbps) | 439.24 | 439.24 | 0.00 |
| | Execution Success Rate | 1.0 | 1.0 | 0.0 |
| | Outcome Rate (All / Non-Neutral) | 0.5 / — | 0.5 / **1.0** | `NEUTRAL` env sep. |
| | Legacy False-Warning Rate | 0.0 | 0.0 | 0.0 |
| | Event Episode Recall / FP Frames | — | 1.0 / 0 | — |
| **C: `p8_3_1_heldout_backup_viable_blockage`** | Mean SNR (dB) | 26.5488 | **27.2004** | **+0.6516 dB** |
| | P10 SNR (dB) | 24.8340 | 24.8340 | 0.0000 |
| | Outage (s) | 0.0 | 0.0 | 0.0 |
| | Raw / Effective Tp (Mbps) | 600.00 / 562.67 | 600.00 / **573.33** | **+10.66 Mbps** |
| | Execution Success Rate | 1.0 | 1.0 | 0.0 |
| | Outcome Rate (All / Non-Neutral) | **0.0** | **1.0 / 1.0** | **+1.0** |
| | Legacy False-Warning Rate | **0.455** (`5/11`) | **0.0** (`0/6`) | **-0.455** |
| | Final Adaptive Margin (dB) | 0.75 | **0.0** | **-0.75 dB** |
| | Event Episode Recall / FP Frames | — | 1.0 / **0** | — |
| | Decision / Exec Latency (ms) | 0.1202 / 0.1280 | 0.1377 / 0.1557 | +0.0175 / +0.0277 |

---

## 2. Aggregate Summary & Sample-Size Caveat

- Across all 3 evaluated trajectories (`N = 3` episodes, `61` active frames):
  - **Mean SNR:** `23.4036 dB -> 23.6208 dB` (`+0.217 dB` aggregate, zero degradation on Demos 1 & 3).
  - **Mean Effective Throughput:** `508.14 Mbps -> 511.69 Mbps` (`+3.55 Mbps`).
  - **Event-level blockage episode recall:** `3 / 3` (`1.0`), `0` late episodes, `0` false-positive warning frames after fixes.
  - **Execution success rate:** `1.0` across all 3 scenarios; **non-neutral outcome success rate:** `1.0` across all 3 scenarios.
- **Statistical Integrity Note:** Three trajectories (`N = 3`) are insufficient for statistical generalization claims across general Munich flight corridors; results strictly characterize these paired trajectories and confirm the identified failure mechanisms and controlled fixes.
- **Remaining Benchmark Metric Note:** In `benchmark_runner.py:261`, `unnecessary_interventions` (`1` on Demo 1 and Held-Out) evaluates `raw_deg[t:t+3]` (`0.50 s` lookahead), whereas proactive handovers triggered at `0.75 s`–`1.25 s` warning lead time (`f=09` before `f=12` in Held-Out) fall outside that `0.50 s` window.
