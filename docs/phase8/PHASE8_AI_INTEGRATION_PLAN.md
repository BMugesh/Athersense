# Phase 8.0 — AI & Communication Integration Plan (`PHASE8_AI_INTEGRATION_PLAN.md`)

## 1. Trajectory Prediction & Movement Intelligence (Sensing AI)

Once the EKF tracker outputs causal track state histories $\hat{\mathbf{x}}_{k-H+1:k} = [\hat{x}, \hat{y}, \hat{z}, \hat{v}_x, \hat{v}_y, \hat{v}_z]^T$:

### Baseline Hierarchy (Simple Baselines First)
1. **Constant-Velocity (CV) Rollout:** $\hat{\mathbf{p}}_{k+\Delta} = \hat{\mathbf{p}}_k + (\Delta \cdot \Delta t)\hat{\mathbf{v}}_k$.
2. **Constant-Acceleration (CA) / Kalman Predictor:** Adds smoothed finite-difference acceleration $\hat{\mathbf{a}}_k$.
3. **Compact PyTorch GRU Trajectory Predictor:** Reuses AetherSense's existing `CompactChannelGRU` / `PyTorchGRUWrapper` architecture (with Phase 7 standardized delta-position targets $\Delta\mathbf{p}_{k+\Delta} = \mathbf{p}_{k+\Delta} - \mathbf{p}_k$) on sliding windows of length $H = 4\text{--}8$ steps, predicting future 3D positions at $+250\text{ ms}, +500\text{ ms}, +1000\text{ ms}, +2000\text{ ms}$.
4. **Evaluation Rule:** GRU must be benchmarked directly against CV and CA baselines on **ADE (Average Displacement Error)** and **FDE (Final Displacement Error)** on unseen curved/turning test trajectories. On straight linear segments, CV is expected to match or beat ML; ML value is justified only on turns/decelerations.

### Movement Anomaly Detection
- Compare predicted position $\hat{\mathbf{p}}_{k+1|k}$ against incoming EKF innovation residual $\mathbf{y}_k - h(\hat{\mathbf{x}}_{k|k-1})$ using Normalized Innovation Squared (NIS). Sustained high NIS flags sudden maneuvers or unmodeled trajectory deviations.

---

## 2. Sensing-Assisted Communication Intelligence (True ISAC Synergy)

Keeping Phase 7's honest finding in mind (where aggressive comm-only predictive handovers increased outage and switch counts), sensing information offers **physically grounded geometric cues** that comm-only channel history lacks:

1. **Sensing-Assisted Proactive Beam Steering:**
   - For a tracked drone (or cooperative UE whose position is also sensed/fused), known $(\hat{\theta}, \hat{\phi})$ from the EKF tracker directly narrows the candidate beam search in `BeamCodebook` and predicts beam boundary crossings ahead of SNR collapse.
2. **Geometric Blockage Anticipation (Digital-Twin Ray Check):**
   - Combining predicted drone position $\hat{\mathbf{p}}_{t+\Delta}$ with AetherSense's existing Munich building map (`extract_building_obstacles` / Mitsuba ray-cast in `scene_utils.py`) enables **deterministic geometric LoS-blockage lookahead**! Unlike pure black-box probability thresholds that caused `14` false interventions in Phase 7, a geometric ray-intersection check on $\hat{\mathbf{p}}_{t+\Delta} \to \mathbf{p}_{\text{gNB}}$ provides high-precision physical confirmation before triggering preemptive `gNB_backup` handover.
3. **Interference / Collision-Aware Scheduling Advisory:**
   - Detecting non-cooperative drones entering the primary gNB's main beam sector allows `NetworkStrategyAgent` to flag potential co-channel/clutter anomalies or airspace proximity alerts.

---

## 3. Integration Interfaces (Code Module Boundaries)

| Interface | Contract | Fault Isolation |
| :--- | :--- | :--- |
| `sensing.types` (`SensingFrameOutput`, `TrackedTarget`) | Pure dataclasses: `timestamp_s`, `detections`, `tracks`, `range_doppler_map_summary` | Zero dependency on `controller/` or `models/` |
| `SensingTracker -> TrajectoryPredictor` | Causal window `(N_tracks, H, 6)` of `[x, y, z, vx, vy, vz]` | Predictor falls back to CV rollout if PyTorch checkpoint absent |
| `Sensing -> PredictiveController` | Optional `sensing_advisory` argument (`predicted_blockage_bool`, `suggested_beam_idx`) | `PredictiveController.step()` preserves exact current signature; ignores `sensing_advisory` if `None` |
| `Sensing -> LangGraph Agents` | Optional `sensing_snapshot` in `SupervisoryState` (`num_tracks`, `tracks`, `anomalies`) | Existing 5-agent workflow continues unchanged if `sensing_snapshot` is empty/missing |
| `Backend /api/sensing/*` & `/api/snapshot` | Optional `"sensing"` key in snapshot + dedicated `/api/sensing/tracks`, `/api/sensing/range-doppler` | Existing `/api/*` schemas remain 100% backward compatible |
