# Phase 8.6 — Predictive Propagation Intelligence & Autonomous Recovery Validation Report

## 1. Predictive Propagation Intelligence (`predictive_models.py`)
- **Dataset:** `1,033` complete rows across `29` unique trajectories (`train=561`, `dyn_test=320`, `val=135`, `heldout_test=17`), `0` duplicates, `0` train/eval trajectory overlap (`propagation_phase8_6_dataset.csv`).
- **Genuine RF vs Geometric Provenance:** Strictly separated (`missing_rf_label == False` enforced for all RF degradation, outage, SNR, and link-quality tasks).

| Task | Baseline (Persistence) | Best Model | Unseen Eval Metric | Beats Baseline |
|---|---|---|---|---|
| **Blockage 1.0 s** (`n=472`) | F1 `0.8702`, ROC-AUC `0.8840`, ECE `0.1081`, Lead `None` | `HistGradientBoosting` (`thr=0.25`) | Precision `0.9725`, Recall `0.9953`, F1 `0.9838`, ROC-AUC `0.9980`, PR-AUC `0.9974`, ECE `0.0152`, Lead `0.6369 s` (`0.0074 ms/sample`) | **YES** (Heldout F1 `1.000` vs `0.4444`) |
| **RF Degradation 1.0 s** (`n=446`) | F1 `0.7493`, ROC-AUC `0.7896`, ECE `0.1996` | `CalibratedRandomForest` (`thr=0.45`) | Precision `0.9192`, Recall `1.0000`, F1 `0.9579`, ROC-AUC `0.9923`, PR-AUC `0.9866`, ECE `0.0247` | **YES** |
| **RF Outage 1.0 s** (`n=446`) | F1 `0.7374`, ROC-AUC `0.8312`, ECE `0.1166` | `CalibratedRandomForest` (`thr=0.20`) | Precision `0.7870`, Recall `0.8586`, F1 `0.8213`, ROC-AUC `0.9616`, PR-AUC `0.9021`, ECE `0.0390` | **YES** |
| **Future SNR 1.0 s** (`n=446`) | MAE `4.5117 dB`, RMSE `8.1028 dB`, $R^2=0.4368$ | `GradientBoostingRegressor` | MAE `1.8378 dB`, RMSE `3.3415 dB`, $R^2=0.9042` (`0.0160 ms/sample`) | **YES** (`58.8%` RMSE cut) |
| **Link Quality** (`n=446`) | — | `Ridge_LinkQuality` | MAE `0.0458`, RMSE `0.0773`, $R^2=0.8767` | **YES** |
| **Beam Suitability** (`n=153`) | Top-1 `0.9020`, Top-3 `0.9477` | `CausalTrendRanker` | Top-1 `0.9216`, Top-3 `0.9542` | **YES** |

## 2. Safety-Constrained Autonomous Recovery & Counterfactual Verification
- Implemented [`DeterministicSafetyGate`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/safety_gate.py), [`CounterfactualVerifier`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/counterfactual_verifier.py), and [`AutonomousRecoveryController`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/recovery_controller.py).
- Supports `MAINTAIN`, `CHANGE_BEAM`, `HANDOVER_PREPARE`, `SWITCH_LINK`, `RECOVERY_MODE`, `COOLDOWN_HOLD`, `RE_EVALUATE`, and `RETURN_TO_PREFERRED` with atomic rollback on execution failure, recovery timeouts, and counterfactual attribution (`CONTROLLER_SUCCESS` vs `ENVIRONMENTAL_FAILURE` vs `CONTROLLER_FAILURE`).
- Integrated directly into [`DigitalTwinSession`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/session/digital_twin_session.py) and [`DeltaSerializer`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/adapters/delta_serializer.py).
- Verified via [`test_phase8_6_predictive_recovery.py`](file:///c:/Mugi/Projects/Athersense/tests/phase8_6/test_phase8_6_predictive_recovery.py) (`6 passed in 39.81s` with WS delta `< 10 KB` check).
