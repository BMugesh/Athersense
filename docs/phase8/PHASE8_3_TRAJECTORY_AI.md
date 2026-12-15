# Phase 8.3 — Causal Trajectory Prediction Intelligence

## 1. Strictly Causal Formulation
`sensing/prediction/trajectory_predictor.py` forecasts future 3D drone positions from confirmed/coasting `FusedTrackSnapshot` histories produced by `MultiSensorFusionTracker`. Future ground-truth coordinates or track states are never included in feature tensors.

- **Window Construction (`build_track_prediction_windows`)**: Given causal history window length $H = 4$ frames ($\Delta t = 0.25\text{ s}$) ending at step $t$, input features $\mathbf{X}_t \in \mathbb{R}^{H \times 6}$ contain translation-invariant local displacements and velocities:
  $$\mathbf{X}_t[k] = \big[\hat{\mathbf{p}}_{t-H+1+k} - \hat{\mathbf{p}}_t,\; \hat{\mathbf{v}}_{t-H+1+k}\big], \qquad k \in \{0, \dots, H-1\}.$$
- **Prediction Horizons**: $250\text{ ms}$ ($1$ step), $500\text{ ms}$ ($2$ steps), and $1000\text{ ms}$ ($4$ steps).
- **Split Hygiene**: Windows are grouped strictly by complete scenario trajectory (`split == "train"` vs `split == "test"`), with normalization statistics (`x_mean`, `x_std`, `y_mean`, `y_std`) fitted exclusively on training trajectories.

## 2. Benchmarked Predictors
1. **Constant Velocity Baseline (`ConstantVelocityPredictor`)**: $\hat{\mathbf{p}}_{t+\Delta} = \hat{\mathbf{p}}_t + \Delta\,\hat{\mathbf{v}}_t$.
2. **Constant Acceleration Baseline (`ConstantAccelerationPredictor`)**: Estimates causal clipped acceleration $\hat{\mathbf{a}}_t = \operatorname{clip}((\hat{\mathbf{v}}_t - \hat{\mathbf{v}}_{t-1})/\Delta t, -8, 8)$ and rolls out $\hat{\mathbf{p}}_t + \Delta\,\hat{\mathbf{v}}_t + \frac{1}{2}\Delta^2\hat{\mathbf{a}}_t$.
3. **Kalman Rollout Baseline (`KalmanRolloutPredictor`)**: Analytical white-noise-acceleration covariance propagation:
   $$\mathbf{P}_{t+\Delta} = \mathbf{F}(\Delta)\,\mathbf{P}_t\,\mathbf{F}(\Delta)^T + \mathbf{Q}(\Delta, \sigma_a), \qquad \sigma_{\text{pos}} = \sqrt{\operatorname{tr}(\mathbf{P}_{t+\Delta, 0:3})}$$
   providing calibrated uncertainty bounds for downstream blockage gating.
4. **Compact PyTorch GRU (`GruTrajectoryPredictor`)**: Single-layer GRU (`hidden_dim = 32`) + `LayerNorm` + linear residual displacement head predicting $\Delta\hat{\mathbf{p}} = \mathbf{p}_{t+\Delta} - \hat{\mathbf{p}}_t$ (~4k parameters, CPU-trained). Per Phase 8.3 acceptance rules, GRU is retained only when it demonstrates clear improvement over linear/KF baselines; otherwise analytical KF rollout remains preferred for safety-critical uncertainty propagation.
