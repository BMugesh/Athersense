# Phase 8.3 — Sensing-Assisted Communication Integration

## 1. Advisory Boundary & Safety Design
Following Phase 8.0/8.3 architectural rules, sensing intelligence operates strictly as an **advisory source** (`SensingAdvisory`) alongside Phase 4 channel predictors. Communication simulation, `PredictiveController` hysteresis/dwell/cooldown timers, and backend Phase 6 APIs continue operating unchanged when sensing is disabled or unconfident.

## 2. Uncertainty-Gated Blockage Advisory (`sensing/advisory/blockage_advisory.py`)
`BlockageAdvisoryGenerator` takes each `FusedTrackSnapshot`:
1. Rolls state mean and covariance forward to `horizon_s = 0.5 s` via `KalmanRolloutPredictor`.
2. Samples a 7-point 3D sigma cloud around the predicted position $\hat{\mathbf{p}}_{t+0.5}$ (using $\sigma_{\text{axis}} = \min(\sigma_{\text{pos}}/\sqrt{3}, 8\text{ m})$ and clamping $z \ge 0.5\text{ m}$).
3. Ray-casts against the Munich building mesh (`VisibilityChecker.check_visibility_batch`) from `gNB_primary` and `gNB_backup` to compute empirical geometric `potential_blockage_prob` and `backup_los_prob`.
4. **Uncertainty Gate**: Sets `recommended_caution = True` **only if**:
   - `track.status == "CONFIRMED"`,
   - `track.confidence >= 0.55`,
   - `position_uncertainty_m <= 12.0 m`, AND
   - `potential_blockage_prob >= 0.50`.
   Uncertain or tentative tracks explicitly suppress caution (`reason` explains the suppression), preventing spurious handovers.

## 3. Controller, Backend & Dashboard Integration
- **Controller Wrapper (`sensing/advisory/comm_integration.py`)**: `step_controller_with_sensing_advisory` raises `pred_los_to_nlos_prob` and `pred_degradation_prob` strictly when `sensing_advisory.recommended_caution` is `True`, passing the remaining hysteresis/margin checks unmodified inside `PredictiveController.step`.
- **Additive Backend Endpoints (`backend/api/routes.py`, `backend/services/runtime_service.py`)**:
  - `GET /api/sensing/status` returns dual-node coordinates, active sensing demo trace, raw monostatic/bistatic detections, fused tracks, and blockage advisory.
  - `POST /api/sensing/demo` switches between Phase 8.3 replay traces (`phase8_3_demo_traces.json`).
  - `GET /api/snapshot` and `/ws/telemetry` include `"sensing"` additively without altering existing schema fields.
- **Additive 2D Dashboard Overlays (`dashboard/src/components/DigitalTwinMap.jsx`)**: Displays sensing coverage rings, fused track squares + velocity vectors, predicted trajectory + red blockage badge, raw sensor detections, and dashed ground-truth rings (visually distinct from estimated tracks).
