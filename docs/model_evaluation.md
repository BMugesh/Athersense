# Phase 4 Model Evaluation Report

All models were trained and evaluated using strictly causal sliding-window features (`history_steps = 4`, corresponding to `1.0 s` lookback at `dt = 0.25 s`) and trajectory-grouped splits (`train`: 5 trajectories / 245 causal windows at $h=1$, `val`: 1 trajectory / 43 windows, `test`: 2 held-out trajectories / 104 windows at $h=1$). Preprocessing (`CausalPreprocessor`: median imputation + standardization) was fit exclusively on the training split.

## Held-Out Test Performance at Primary Horizon (+250 ms, $h = 1$)

| Task | Selected Best Model | Primary Test Metric | Persistence Baseline | Latency (ms/sample) |
| :--- | :--- | :--- | :--- | :--- |
| **A. Degradation** | `random_forest` | F1=`0.9615`, ROC-AUC=`0.9952`, PR-AUC=`0.9956`, FPR=`0.0385` | F1=`0.9615`, ROC-AUC=`0.9615`, PR-AUC=`0.9438` | `0.931` |
| **B. Link Quality** | `ridge_regression` | MAE=`0.0418`, RMSE=`0.0680`, $R^2$=`0.9106` | RMSE=`0.0715` | `0.002` |
| **C. Outage Risk** | `random_forest` | F1=`0.7353`, Recall=`0.8929`, ROC-AUC=`0.9507`, PR-AUC=`0.9112` | F1=`0.8214`, ROC-AUC=`0.8778`, PR-AUC=`0.7228` | `0.845` |
| **D. LoS-to-NLoS** | `logistic_regression` | ROC-AUC=`0.9755`, PR-AUC=`0.6429`, FPR=`0.0392` | F1=`0.0000` | `0.008` |
| **E1. Future SNR (dB)** | `ridge_regression` | MAE=`2.1965`, RMSE=`3.4294`, $R^2$=`0.9106` | RMSE=`3.3230` | `0.002` |
| **E2. Future Delay Spread (ns)** | `pytorch_gru` | MAE=`40.4664`, RMSE=`55.7109`, $R^2$=`-0.4738` | RMSE=`31.8576` | `0.024` |

### Multi-Horizon & Sequence Benchmark Notes

- On **Task A (Degradation, +250 ms)**, `pytorch_gru` achieved test F1=`0.9714`, ROC-AUC=`0.9970`, PR-AUC=`0.9972`, and `mean_lead_time_s = 0.125 s` (`max_lead_time_s = 0.25 s`, `0.016 ms` inference latency), outperforming `persistence` (`0.0 s` lead time). (`random_forest` was selected automatically via validation tie-breaker.)
- At longer horizons (**+500 ms** and **+1000 ms**), ML models clearly beat Persistence on continuous forecasting and LoS-transition detection:
  - **+500 ms**: `future_snr_db` `ridge_regression` RMSE=`4.144 dB` vs. Persistence `5.077 dB`; `los_to_nlos` `logistic_regression` F1=`0.7273`, ROC-AUC=`0.9847` vs. Persistence `0.0000`.
  - **+1000 ms**: `degradation` `random_forest` F1=`0.8868` vs. Persistence `0.8462`; `future_snr_db` `pytorch_gru` RMSE=`4.432 dB` vs. Persistence `8.025 dB`; `los_to_nlos` `logistic_regression` F1=`0.9412`, ROC-AUC=`1.0000`.
- **Task E2 (`future_delay_spread_ns`) Limitation**: Negative $R^2$ (`-0.4738`) on held-out test trajectories reflects abrupt, discontinuous jumps in RMS delay spread when building corners block/unblock diffraction and reflection clusters.

## Feature Ablation Study (Task A Degradation, Random Forest on Held-Out Test)

| Feature Subset | Features | F1 Score | ROC-AUC | PR-AUC |
| :--- | :---: | :---: | :---: | :---: |
| `full_causal_features` | 48 | `0.9615` | `0.9952` | `0.9956` |
| `channel_only_no_kinematics` | 35 | `0.9615` | `0.9867` | `0.9910` |
| `kinematics_only_no_channel` | 13 | `0.9600` | `0.9967` | `0.9970` |
| `instantaneous_only_no_history` | 33 | `0.9615` | `0.9952` | `0.9958` |

Artifacts: `models/saved/model_metadata.json`, `models/saved/evaluation_report.json`, and `models/evaluation/prediction_comparison.png`.
