# Legacy Phase 4 & Sensing Model Lifecycle Status

Frozen model files in `models/saved/` are **preserved unchanged** to maintain SHA-256 baseline integrity (`simulation/outputs/phase10_1/baseline_manifest.json`). Operational status is enforced via `LEGACY_MODEL_STATUS` and `allow_retired` in [`models/model_registry.py`](file:///c:/Mugi/Projects/Athersense/models/model_registry.py).

| Task / Model | Artifact | Status | Empirical Reason | Replacement |
|---|---|---|---|---|
| `future_delay_spread_ns` (PyTorch GRU) | `future_delay_spread_ns_pytorch_gru.pt` | **RETIRED** | Negative $R^2$ (`-0.474` Phase 3, `-0.69` Phase 7); worse than mean baseline | Deferred (not used in closed-loop control) |
| `los_to_nlos` (Logistic Regression) | `los_to_nlos_logistic_regression.joblib` | **DEPRECATED_SUPERSEDED** | Precision `0.200` (Phase 3) / `0.108` (Phase 7), `15.6%` FPR | Phase 8.6 `blockage_1s` (`F1 = 0.9838`, `ECE = 0.0170`) |
| `future_snr_db` (Ridge) | `future_snr_db_ridge_regression.joblib` | **LEGACY_CLIPPED_ONLY** | Unclipped linear extrapolation on OOD inputs; clip `[-35, 45]` dB if replayed | Phase 8.6 `future_snr_1s` + `DomainSnrCalibrator` |
| `link_quality` (Ridge) | `link_quality_ridge_regression.joblib` | **LEGACY_CLIPPED_ONLY** | Unclipped linear extrapolation on OOD inputs; clip `[0, 1]` if replayed | Phase 8.6 `link_quality_1s` |
| `degradation` (Random Forest) | `degradation_random_forest.joblib` | **LEGACY_BASELINE** | `0.25 s` horizon, `0.0` pre-event recall; historical replay only | Phase 8.6 `rf_degradation_1s` |
| `outage` (Random Forest) | `outage_random_forest.joblib` | **LEGACY_BASELINE** | `0.25 s` horizon; historical replay only | Phase 8.6 `rf_outage_1s` |
| `GruTrajectoryPredictor` (`sensing/prediction/trajectory_predictor.py`) | *No persisted weights* | **UNDEPLOYED_EXPERIMENTAL** | Compact training class only; no serialized production checkpoint | `KalmanRolloutPredictor` (EKF kinematic rollout) |
