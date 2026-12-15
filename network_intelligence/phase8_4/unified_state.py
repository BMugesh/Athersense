"""Unified Network State representation with explicit missingness & staleness semantics."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class TargetTrackState:
    """Sensing-derived track snapshot aligned to Munich ENU coordinates."""

    track_id: str
    status: str  # "CONFIRMED" | "LOST"
    position_m: List[float]
    velocity_mps: List[float]
    motion_model: str  # "CV" | "CA"
    accel_est_mps2: Optional[List[float]]
    position_uncertainty_m: float
    track_confidence: float
    primary_sensor_active: bool
    backup_sensor_active: bool
    sensor_contribution: str  # "BOTH" | "PRIMARY_ONLY" | "BACKUP_ONLY" | "COASTING"
    predicted_trajectory_m: Optional[Dict[int, List[float]]] = None  # horizon_ms -> [x, y, z]


@dataclass
class CommLinkState:
    """Wireless communication link metrics; missing observables stay explicit None."""

    primary_link_quality: Optional[float]
    primary_snr_db: Optional[float]
    backup_link_quality: Optional[float]
    backup_snr_db: Optional[float]
    los_available: Optional[bool]
    multipath_detected: Optional[bool]
    current_serving_gnb: Optional[str]
    current_serving_gnb_idx: Optional[int]
    current_beam_idx: Optional[int]
    delay_spread_ns: Optional[float]


@dataclass
class ChannelForecastState:
    """Phase 4 causal channel forecasts; None when warm-up history unavailable."""

    predicted_degradation_prob: Optional[float]
    predicted_outage_prob: Optional[float]
    predicted_los_to_nlos_prob: Optional[float]
    predicted_link_quality: Optional[float]
    predicted_snr_db: Optional[float]
    forecast_horizon_ms: Optional[int] = None


@dataclass
class ControllerSnapshot:
    """Deterministic communication controller state & constraint counters."""

    policy_mode: str
    steps_since_beam_switch: int
    steps_since_gnb_switch: int
    cooldown_remaining_steps: int
    in_recovery_mode: bool
    beam_switch_count: int
    gnb_switch_count: int


@dataclass
class ThreeStateAdvisorySummary:
    """Phase 8.3.1 three-state blockage warning state with handover separation."""

    advisory_state: Optional[str]  # "NORMAL" | "CAUTION" | "CRITICAL" | None
    predicted_blockage_prob: Optional[float]
    estimated_time_to_blockage_s: Optional[float]
    backup_los_prob: Optional[float]
    handover_recommended: Optional[bool]
    decision_confidence: Optional[float]
    reason: Optional[str] = None


@dataclass
class SensingResourceState:
    """Active sensing node configuration & simulated resource-overhead fraction."""

    active_rx_nodes: List[str] = field(default_factory=list)
    cfar_method: str = "os_cfar"
    cfar_pfa: float = 1e-6
    aoa_mode: str = "bartlett"  # "bartlett" | "music_2d"
    cadence_mode: str = "NOMINAL_4HZ"  # "NOMINAL_4HZ" | "PRIORITY_HIGH_CONF"
    sensing_overhead_fraction: float = 0.0  # documented simulated abstraction eta_s in [0, 0.20]


@dataclass
class UnifiedNetworkState:
    """Time-consistent, read-only joint snapshot shared across orchestration, agents & UI."""

    timestamp_s: float
    frame_id: int
    trajectory_id: str
    source_mode: str  # "REPLAY" | "LIVE_SIONNA" | "CLOSED_LOOP_SIM"
    comm_age_s: Optional[float]
    sensing_age_s: Optional[float]
    tracks: List[TargetTrackState] = field(default_factory=list)
    comm_state: Optional[CommLinkState] = None
    forecast_state: Optional[ChannelForecastState] = None
    controller_state: Optional[ControllerSnapshot] = None
    advisory_state: Optional[ThreeStateAdvisorySummary] = None
    sensing_state: SensingResourceState = field(default_factory=SensingResourceState)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
