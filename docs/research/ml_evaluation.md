# Machine Learning Evaluation

## 1. Multi-Horizon Results on Phase 7 Expanded Test Split (6 Unseen Trajectories)

| Horizon | Task | Persistence F1 | Best ML Model | Best ML F1 | Best ML ROC-AUC |
| :--- | :--- | :---: | :--- | :---: | :---: |
| +250 ms | `degradation` | 0.9467 | `pytorch_gru` | **0.9708** | **0.9986** |
| +500 ms | `degradation` | 0.8916 | `random_forest` | **0.9581** | 0.9913 |
| +1000 ms | `degradation` | 0.7750 | `pytorch_gru` | **0.9157** | **0.9840** |
| +250 ms | `los_to_nlos` | 0.0000 | `pytorch_gru` | **0.6154** | **0.9943** |
| +500 ms | `los_to_nlos` | 0.0000 | `pytorch_gru` | **0.7200** | 0.9905 |
| +1000 ms | `los_to_nlos` | 0.0000 | `pytorch_gru` | **0.8000** | 0.9649 |
| +250 ms | `outage` | **0.8250** | `logistic_regression` | 0.7711 | **0.9584** (RF: 0.9609) |

- **Regression (+250 ms):** Standardizing GRU targets fixed `future_delay_spread_ns` from Phase 4 `R² = -0.4738` to `R² = 0.4968` (RF achieves `R² = 0.5797`, `MAE = 14.63 ns`). On `future_snr_db`, `HistGradientBoosting` achieves `R² = 0.9348`, `RMSE = 2.55 dB` vs. persistence `R² = 0.8918`, `RMSE = 3.29 dB`.
- **Cross-Protocol Generalization:** Across `scenario_held_out_los_nlos_transition`, `scenario_held_out_backup_recovery`, `speed_held_out_ge15mps`, and `altitude_held_out_ge12m`, `pytorch_gru` maintains `F1 = 0.9268–0.9589` (`ROC-AUC = 0.9917–0.9996`).
- **Robustness:** Under 3.0 dB SNR noise and 20% missing channel telemetry, `RandomForest` maintains `F1 = 0.9467` and `HistGradientBoosting` maintains `F1 = 0.9222–0.9529`.

![Model Comparison](figures/09_model_comparison.png)
![Confusion Matrices](figures/10_confusion_matrices.png)
![Feature Ablation](figures/12_feature_ablation.png)
![Robustness Comparison](figures/13_robustness_comparison.png)
