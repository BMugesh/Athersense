# Control Evaluation

## Paired Benchmark Across All 16 Phase 7 Trajectories (568 Controlled Steps)

| Metric | No Intervention | Reactive | Predictive |
| :--- | :---: | :---: | :---: |
| **Mean SNR (dB)** | 15.13 | 19.81 | **20.58** (+0.77 dB vs Reactive) |
| **10th-Percentile SNR (dB)** | -1.13 | **11.63** | 11.03 |
| **Mean Throughput Proxy (Mbps)** | 382.41 | 474.07 | **477.44** |
| **Outage Duration (s / %)** | 17.00 s (11.97%) | **1.25 s (0.88%)** | 2.25 s (1.59%) |
| **Degradation Duration (s)** | 46.00 s | **8.75 s** | 10.50 s |
| **Beam / gNB Switches** | 0B / 0L | 21B / 5L | 41B / 24L |
| **False Interventions** | 0 | 0 | 14 |
| **Decision-Only / End-to-End Latency** | 0.000 / 1.298 ms | 0.015 / 1.313 ms | 0.024 / 1.322 ms |

## Honest Scientific Assessment
Unlike the 2-trajectory Phase 5 test set (where outage duration tied at 0.50 s and predictive reduced degradation by 0.50 s), the expanded 16-trajectory benchmark reveals a **mixed trade-off**: predictive control improves **mean SNR (+0.77 dB)** and **mean throughput (+3.37 Mbps)** overall, winning on 6/16 trajectories vs. 5/16 for reactive, but incurs **higher outage duration (2.25 s vs 1.25 s)** and **more handovers (24L vs 5L)** due to aggressive `los_loss_warning` handover cost reduction (`1.5 dB`). Under a `3 dB` handover penalty stress test, predictive still maintains higher mean SNR (`20.46 vs 19.78 dB`).

![Predictive vs Reactive SNR](figures/14_predictive_vs_reactive_snr.png)
![Outage Duration Comparison](figures/15_outage_duration_comparison.png)
![Control Threshold Sensitivity](figures/16_control_threshold_sensitivity.png)
![End-to-End Latency Breakdown](figures/18_end_to_end_latency_breakdown.png)
