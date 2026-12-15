# Phase 8.4 — Unified Network State Schema

## 1. Design Principles & Non-Coupling Boundary
To connect wireless communication control and ISAC sensing without tightly coupling their internals, Phase 8.4 introduces a read-only, immutable snapshot dataclass (`UnifiedNetworkState`) assembled by an independent adapter (`StateEstimator` in `network_intelligence/phase8_4/`).
- **Strict Explicit Missingness**: Unavailable fields remain `None` (`Optional[...]`), **never** converted silently to `0.0` or `"UNKNOWN"` defaults that mislead downstream gating.
- **Coordinate, Unit & Time Standards**:
  - **World Frame:** Munich Cartesian right-handed ENU (`X` East, `Y` North, `Z` Up, meters); `frontend` adapts `(X, Z, Y)` at render edge only.
  - **Time:** Monotonic simulation/wall timestamp `timestamp_s` (seconds) + bounded staleness (`sensing_age_s`, `comm_age_s`). Observations older than `max_staleness_s = 0.50 s` drop confidence or mark fields stale.
  - **Uncertainty Semantics:** 1-sigma meters (`position_uncertainty_m`), 3D position trace std $\sqrt{\operatorname{tr}(\mathbf{P}_{0:3})}$, SNR in dB, probabilities in `[0.0, 1.0]`.

---

## 2. Proposed Schema Definition

```mermaid
classDiagram
    class UnifiedNetworkState {
        +float timestamp_s
        +int step_index
        +str source_mode
        +float? comm_age_s
        +float? sensing_age_s
        +List~TargetTrackState~ tracks
        +CommLinkState? comm_state
        +ChannelForecastState? forecast_state
        +ControllerSnapshot? controller_state
        +ThreeStateAdvisory? advisory_state
        +SensingResourceState sensing_state
    }
    UnifiedNetworkState "1" *-- "0..*" TargetTrackState
    UnifiedNetworkState "1" *-- "0..1" CommLinkState
    UnifiedNetworkState "1" *-- "0..1" ThreeStateAdvisory
```

| Field Group | Exact Fields (with Types & Units) | Producer Module |
|---|---|---|
| **Identity & Time** | `timestamp_s: float`, `frame_id: int`, `trajectory_id: str`, `source_mode: str` (`"REPLAY" | "LIVE_SIONNA" | "CLOSED_LOOP_SIM"`), `comm_age_s: Optional[float]`, `sensing_age_s: Optional[float]` | `StateEstimator` |
| **Target Tracks** (`tracks: List[TargetTrackState]`) | `track_id: str`, `status: str` (`CONFIRMED | LOST`), `position_m: List[float]` (`[x,y,z]`), `velocity_mps: List[float]` (`[vx,vy,vz]`), `motion_model: str` (`CV | CA`), `accel_est_mps2: Optional[List[float]]`, `position_uncertainty_m: float`, `track_confidence: float`, `primary_sensor_active: bool`, `backup_sensor_active: bool`, `sensor_contribution: str` (`BOTH | PRIMARY_ONLY | BACKUP_ONLY | COASTING`), `predicted_trajectory_m: Optional[Dict[int, List[float]]]` (`250/500/1000 ms`) | `HardenedMultiSensorTracker` / `KalmanRolloutPredictor` |
| **Advisory & Blockage** | `advisory_state: Optional[str]` (`NORMAL | CAUTION | CRITICAL`), `predicted_blockage_prob: Optional[float]`, `estimated_time_to_blockage_s: Optional[float]`, `backup_los_prob: Optional[float]`, `handover_recommended: Optional[bool]`, `decision_confidence: Optional[float]` | `HardenedBlockageAdvisoryGenerator` |
| **Comm Link Telemetry** | `primary_link_quality: Optional[float]`, `primary_snr_db: Optional[float]`, `backup_link_quality: Optional[float]`, `backup_snr_db: Optional[float]`, `los_available: Optional[bool]`, `multipath_detected: Optional[bool]`, `current_serving_gnb: Optional[str]`, `current_beam_idx: Optional[int]`, `delay_spread_ns: Optional[float]` | `DynamicChannelSimulator` / `AetherSenseRuntimeService` |
| **Channel Forecast** | `predicted_degradation_prob: Optional[float]`, `predicted_outage_prob: Optional[float]`, `predicted_los_to_nlos_prob: Optional[float]`, `predicted_link_quality: Optional[float]`, `predicted_snr_db: Optional[float]`, `forecast_horizon_ms: Optional[int]` | Phase 4 ML (`RF`/`Ridge`/`LogReg`) |
| **Controller State** | `policy_mode: str`, `steps_since_beam_switch: int`, `steps_since_gnb_switch: int`, `cooldown_remaining_steps: int`, `in_recovery_mode: bool`, `beam_switch_count: int`, `gnb_switch_count: int` | `LinkManager` |
| **Sensing Config** | `active_rx_nodes: List[str]`, `cfar_method: str`, `cfar_pfa: float`, `radar_cadence_hz: float` | `SensingOrchestrator` |

---

## 3. Missingness & Staleness Handling Rules
1. If Phase 8.3.1 radar returns zero tracks (`tracks == []`), sensing-derived blockage fields remain `None`; comm-only deterministic control operates cleanly on `comm_state` + `forecast_state` alone.
2. If `backup_snr_db is None` (backup channel not computed or unavailable), handover evaluation treats backup gain as **unverified** and prohibits speculative blind failovers.
3. If `sensing_age_s > 0.50 s`, `StateEstimator` marks track confidence degraded (`* exp(-age)`), blocking `CRITICAL` transitions automatically.
