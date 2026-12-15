# Phase 5 Controller Evaluation Report

## Fair Evaluation Setup

All three policies were evaluated step-by-step on identical held-out test trajectories (`traj_07_test_west_transition`, `traj_08_test_east_descent`; 106 controlled steps at `dt = 0.25 s`) using identical initial serving state (`gNB_primary`, initial optimal LoS beam) and identical Sionna RT 16-beam CFR-derived beam SNRs (`datasets/dynamic_drone_channel_dataset.npz`).

- **No Intervention**: Keeps initial `(gNB_primary, initial_beam)` fixed.
- **Reactive Controller**: Evaluates candidate beams and backup gNB only after observed serving SNR falls below `10.0 dB` (or `< 2.0 dB` critical threshold), subject to `min_dwell_steps=2`, `cooldown_steps=3`, `hysteresis_db=2.0`.
- **Predictive Controller**: Uses strictly causal Phase 4 ML forecasts (`degradation`, `outage`, `los_to_nlos`, `future_snr_db`), applies primary-link forward risk adjustments without penalizing healthy backup links, requires target backup SNR $\ge 10.0\text{ dB}$ for non-critical preemptive handover, and enforces the same dwell/cooldown/hysteresis constraints.

## Held-Out Test Trajectory Comparison

| Metric | No Intervention | Reactive Baseline | Predictive Controller |
| :--- | :---: | :---: | :---: |
| **Outage Duration (s)** | `6.00` | `0.50` | **`0.50`** |
| **Outage Event Count** | `2` | `2` | **`2`** |
| **Outage Fraction** | `22.64%` | `1.89%` | **`1.89%`** |
| **Degradation Duration (s)** | `12.75` | `3.25` | **`2.75`** |
| **Mean Recovery Time (s)** | `3.00` | `0.25` | **`0.25`** |
| **Mean SNR (dB)** | `11.73` | `17.28` | **`17.95`** |
| **10th-Percentile SNR (dB)** | `-1.49` | `8.24` | **`9.44`** |
| **Min SNR (dB)** | `-2.98` | `-10.30` | `-10.30` |
| **Mean Throughput Proxy (Mbps)** | `297.91` | `425.63` | **`439.18`** |
| **Beam / Link Switches** | `0B / 0L` | `6B / 1L` | `9B / 2L` |
| **False Interventions** | `0` | `0` | `2` |
| **Mean Prediction Lead Time (s)** | `0.00` | `0.00` | **`0.25`** |
| **Controller Latency (ms)** | `0.000` | `0.022` | `0.231` |

## Key Findings

1. **Measurable Gain Over Both Baselines**: Predictive control achieves **`+6.22 dB`** mean SNR and **`-5.50 s`** outage reduction compared to No Intervention, and **`+0.67 dB`** mean SNR, **`+1.20 dB`** 10th-percentile SNR, **`-0.50 s`** degradation duration, **`+13.55 Mbps`** throughput proxy, and **`0.25 s`** average lead time compared to Reactive Control.
2. **Real-Time Determinism**: Controller execution latency averages `0.231 ms` per step with zero LLM involvement in the switching loop.
3. **Trade-off**: Preemptive beam steering and return-to-primary handover introduce `2` false interventions and `3` additional beam switches compared to Reactive Control.

Artifacts: `controller/evaluation/controller_evaluation_report.json`, `controller/evaluation/controller_step_traces.json`, and `controller/evaluation/controller_comparison.png`.
