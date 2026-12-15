# Results and Discussion

1. **AI Generalization:** At `+250 ms`, channel state autocorrelation makes `persistence` a strong baseline (`F1 = 0.947` degradation, `0.825` outage). The genuine value of ML emerges at **longer horizons (`+500 ms` to `+1000 ms`)** where `PyTorch GRU` outperforms persistence by `+0.141 F1` on degradation, and on **LoS-to-NLoS transitions** where persistence scores `0.00` while GRU achieves `0.615–0.800 F1` (`0.965–0.994 ROC-AUC`).
2. **Predictive Control:** Across 16 diverse trajectories, predictive control raises mean SNR by `+5.45 dB` over no intervention and `+0.77 dB` over reactive control, at the cost of `14` false interventions and `1.00 s` higher cumulative outage than reactive control due to premature switching in high-mobility/boundary scenarios.
3. **Real-Time Feasibility:** End-to-end per-step latency (feature extraction + 5-model inference + control decision) is **`1.322 ms`**, easily fitting within the `250 ms` control interval.
