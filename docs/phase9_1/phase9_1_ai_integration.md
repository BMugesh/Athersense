# Phase 9.1 Phase 8.6 AI Prediction Integration Report

**Date:** 2026-12-15  
**Primary Module:** [predictive_models.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_6/predictive_models.py)

---

## 1. Preserved Model Checkpoint & Accelerated Exact Inference

- **Checkpoint Used (Unmodified):** `simulation/outputs/phase8_6/phase8_6_predictors.joblib` (`model_identity = "phase8_6_causal_propagation_bundle_v1"`, horizon `4` steps = `1.0 s`).
  - `blockage_1s`: `HistGradientBoostingClassifier` (`threshold = 0.25`)
  - `rf_degradation_1s`: `CalibratedClassifierCV` (`RandomForestClassifier`, `threshold = 0.45`)
  - `rf_outage_1s`: `CalibratedClassifierCV` (`RandomForestClassifier`, `threshold = 0.20`)
  - `future_snr_1s`: `GradientBoostingRegressor` (clipped safely to `[-35.0, 45.0] dB`)
  - `link_quality_1s`: `Ridge` (clipped safely to `[0.0, 1.0]`)
- **Zero-Weight-Change Latency Optimization:** Single-sample prediction via `pd.DataFrame` + `CalibratedClassifierCV.predict_proba` previously incurred `~82 ms/tick` (breaking the `< 50 ms` non-blocking tick test). Pre-extracting imputer/scaler arrays and invoking Cython `DecisionTreeRegressor.tree_.predict` directly reduced mean ensemble inference to **`11.112 ms`** (`interactive`) / **`11.637 ms`** (`paired`) with verified maximum numerical difference **`<= 1.11e-16`** across 30 real dataset rows.

---

## 2. Validity, OOD, Missing-Value & Timestamp Guarantees

Every `CausalPropagationPredictor.predict_step()` response now includes:
- `valid` (`bool`) & `invalid_reason` (`None`, `"insufficient_input_features"`, or `"out_of_distribution_or_non_finite_features"`).
- `prediction_timestamp_s`, `source_observation_timestamp_s`, `horizon_s = 1.0`, `horizon_steps = 4`, `model_identity`.
- `feature_availability`: counts of present vs expected `blockage` (`15`) and `rf` (`28`) features, `missing_core_features`, `missing_rf_features`, and `ood_flags`.

### Observed Safeguard Verification (`phase9_1_evidence.json`)
| Input Case | `valid` | `confidence` | `provenance` | `blockage_prob` / `predicted_snr_db` |
| :--- | :--- | :--- | :--- | :--- |
| **Empty dict `{}`** | `False` | `0.0` | `invalid_insufficient_features` | `None` / `None` (`0/15` blk features) |
| **OOD (`alt=-50, spd=900, dist=-10`)** | `False` | `0.0` | `invalid_out_of_distribution` | `None` / `None` (`3` OOD flags logged) |
| **During `TELEMETRY_DROPOUT` (`rf_present=17/28`)** | `True` (geom-only) | Attenuated (`~0.87` vs `0.99`) | `phase8_6_causal_ml` (`missing_rf_features=true`) | Computed from valid geometry without false RF fabrication |
| **Full Interactive (`rf_present=28/28`)** | `True` | `0.96–0.99` | `phase8_6_causal_ml` | Pre-warns `blockage_prob=0.7552` at `seq=10` (`t=2.50s`) before `Neues_Rathaus` NLoS (`seq=12`, `t=3.00s`) |
