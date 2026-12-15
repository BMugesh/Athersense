# Prediction Methodology

For each trajectory, `build_causal_dataset()` constructs sliding windows $[t - H + 1, \dots, t]$ ($H = 4$, `1.0 s` history) to predict targets at $t + \Delta$ ($\Delta \in \{1, 2, 4\}$ steps $\leftrightarrow \{250, 500, 1000\}\text{ ms}$).

- **Zero Temporal Leakage:** All tabular features (48) and sequence channels (29) depend strictly on samples $\le t$ within the same trajectory. `CausalPreprocessor` (median imputation + standard scaling) is fit exclusively on training trajectories.
- **Models Evaluated:** `PersistenceBaseline`, `LogisticRegression` / `Ridge`, `RandomForest`, `HistGradientBoosting`, and `PyTorchGRUWrapper` (with standardized regression targets in Phase 7).
- **Tasks:** Binary classification (`degradation`, `outage`, `los_to_nlos`) and regression (`link_quality`, `future_snr_db`, `future_delay_spread_ns`).
