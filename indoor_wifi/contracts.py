"""Typed input/output contracts for the independent AetherSense indoor Wi-Fi CSI module."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

SIMULATION_PROVENANCE = "SIMULATED_INDOOR_WIFI_CSI"


@dataclass(frozen=True)
class MaterialSpec:
    """Empirical RF attenuation parameters at 5 GHz (approx. literature values)."""

    name: str
    penetration_loss_db: float
    reflection_coeff: float  # Amplitude reflection magnitude in [0, 1]
    description: str = ""


@dataclass(frozen=True)
class IndoorObstacle:
    """Axis-aligned 2D rectangular obstacle inside an indoor floor plan."""

    obstacle_id: str
    x_min: float
    y_min: float
    x_max: float
    y_max: float
    material: str
    height_m: float = 2.0
    is_dynamic: bool = False

    def center(self) -> Tuple[float, float]:
        return ((self.x_min + self.x_max) * 0.5, (self.y_min + self.y_max) * 0.5)


@dataclass(frozen=True)
class AccessPointConfig:
    """Indoor Wi-Fi AP with discrete directional beam/antenna configurations."""

    ap_id: str
    position_m: Tuple[float, float]
    tx_power_dbm: float = 20.0
    carrier_freq_hz: float = 5.2e9
    num_beams: int = 8
    max_devices: int = 4
    available: bool = True
    noise_floor_dbm: float = -92.0


@dataclass(frozen=True)
class RoomLayout:
    """2D indoor environment geometry with materials, stationary obstacles, and APs."""

    layout_id: str
    width_m: float
    depth_m: float
    height_m: float
    wall_material: str
    obstacles: Tuple[IndoorObstacle, ...]
    access_points: Tuple[AccessPointConfig, ...]
    client_positions: Tuple[Tuple[str, Tuple[float, float]], ...]
    is_heldout_layout: bool = False


@dataclass(frozen=True)
class HumanActor:
    """Ground-truth state of a moving human inside the room (isolated from sensing)."""

    actor_id: str
    position_m: Tuple[float, float]
    velocity_mps: Tuple[float, float]
    body_radius_m: float = 0.25
    body_attenuation_db: float = 12.0


@dataclass(frozen=True)
class PathGeometry:
    """Single physically plausible propagation ray (direct or specular wall reflection)."""

    path_type: str  # "DIRECT" or "REFLECT_N", "REFLECT_S", "REFLECT_E", "REFLECT_W"
    length_m: float
    delay_s: float
    departure_angle_rad: float
    reflection_coeff: float
    reflection_point_m: Optional[Tuple[float, float]]
    segments: Tuple[Tuple[Tuple[float, float], Tuple[float, float]], ...]
    obstacle_loss_db: float
    human_loss_db: float
    los_clear: bool


@dataclass(frozen=True)
class CsiFrame:
    """Simulated multi-subcarrier OFDM CSI + RSSI measurement at timestamp `t`."""

    frame_id: str
    timestamp_s: float
    rx_timestamp_s: float  # May lag `timestamp_s` under simulated measurement delay
    ap_id: str
    client_id: str
    beam_idx: int
    subcarrier_freqs_hz: Tuple[float, ...]
    amplitudes: Tuple[float, ...]
    phases_rad: Tuple[float, ...]
    rssi_dbm: float
    snr_db: float
    rms_delay_spread_ns: float
    path_count: int
    is_missing: bool = False
    is_delayed: bool = False
    provenance: str = SIMULATION_PROVENANCE
    real_hardware: bool = False


@dataclass(frozen=True)
class DetectedDisturbance:
    """Strictly causal wireless movement/disturbance detector output."""

    timestamp_s: float
    ap_id: str
    client_id: str
    disturbance_detected: bool
    amplitude_var_score: float
    phase_var_score: float
    rssi_delta_db: float
    combined_score: float
    confidence: float


@dataclass(frozen=True)
class SensorDetection:
    """Noisy 2D ranging/positioning observation (from simulated ISAC/dedicated sensor)."""

    timestamp_s: float
    sensor_id: str
    position_m: Tuple[float, float]
    std_m: float
    is_clutter: bool = False


@dataclass(frozen=True)
class IndoorTrack:
    """EKF-tracked indoor moving object state with explicit uncertainty and lifecycle."""

    track_id: str
    timestamp_s: float
    position_m: Tuple[float, float]
    velocity_mps: Tuple[float, float]
    position_std_m: float
    lifecycle_state: str  # "TENTATIVE", "CONFIRMED", "COASTING", "EXPIRED"
    missed_updates: int
    age_steps: int


@dataclass(frozen=True)
class RiskForecast:
    """Communication-risk forecast for one (client, AP, horizon) link."""

    timestamp_s: float
    horizon_s: float
    client_id: str
    ap_id: str
    obstructed_prob: float
    predicted_snr_db: float
    expected_snr_drop_db: float
    outage_prob: float
    persistent_blockage: bool
    uncertainty_db: float
    confidence: float
    valid: bool
    model_name: str
    invalid_reason: str = ""


@dataclass(frozen=True)
class PathCandidate:
    """Physically evaluated alternative `(ap_id, beam_idx, path_type)` configuration."""

    ap_id: str
    beam_idx: int
    path_type: str
    expected_snr_db: float
    current_snr_db: float
    predicted_snr_db: float
    obstructed_prob: float
    outage_prob: float
    switching_cost_db: float
    load_penalty_db: float
    uncertainty_penalty_db: float
    utility_score: float
    physically_valid: bool


@dataclass(frozen=True)
class ControlDecision:
    """Auditable deterministic control decision (AI predicts, rules authorize)."""

    decision_id: str
    timestamp_s: float
    client_id: str
    proposed_ap_id: str
    proposed_beam_idx: int
    selected_ap_id: str
    selected_beam_idx: int
    selected_path_type: str
    action_type: str  # "MAINTAIN", "CHANGE_BEAM", "SWITCH_AP", "FALLBACK_HOLD"
    safety_approved: bool
    executed: bool
    execution_failed: bool
    rolled_back: bool
    switching_latency_ms: float
    rationale: Tuple[str, ...]
    rejections: Tuple[str, ...]
    llm_in_critical_loop: bool = False
    provenance: str = SIMULATION_PROVENANCE


@dataclass(frozen=True)
class CounterfactualOutcome:
    """Post-action evaluation comparing realized link SNR vs. estimated no-switch stay."""

    decision_id: str
    timestamp_s: float
    client_id: str
    action_type: str
    pre_switch_snr_db: float
    actual_post_snr_db: float
    expected_no_switch_snr_db: float
    snr_gain_vs_stay_db: float
    outage_avoided: bool
    unnecessary_switch: bool
    outcome_label: str  # "IMPROVED", "NO_BENEFIT", "UNNECESSARY_SWITCH", "EXEC_FAILURE_RECOVERED"
    evidence: Dict[str, float] = field(default_factory=dict)
