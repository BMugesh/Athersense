"""Pydantic response and request schemas for the AetherSense FastAPI backend."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    dataset_loaded: bool
    models_loaded: bool
    controller_report_loaded: bool


class SimulationStartRequest(BaseModel):
    mode: str = Field(
        default="replay",
        description="One of: replay, new_simulation, prediction_only, predictive_control, reactive_control",
    )
    trajectory_id: Optional[str] = None
    playback_interval_s: float = Field(default=0.5, ge=0.05, le=5.0)
    auto_advance: bool = True
    custom_waypoints: Optional[List[List[float]]] = None
    dt_s: float = Field(default=0.25, ge=0.1, le=2.0)


class SimulationSeekRequest(BaseModel):
    step_index: int = Field(..., ge=0)


class SimulationStatusResponse(BaseModel):
    running: bool
    mode: str
    is_live_simulation: bool
    data_source_label: str
    active_trajectory_id: str
    scenario_id: str
    current_step_index: int
    total_steps: int
    timestamp_s: float
    playback_interval_s: float
    job_status: str
    job_error: Optional[str] = None


class DroneStateResponse(BaseModel):
    trajectory_id: str
    scenario_id: str
    timestamp_s: float
    position: List[float]
    velocity: List[float]
    speed_mps: float
    heading_rad: float
    distance_to_primary_gnb_m: float
    distance_to_backup_gnb_m: Optional[float] = None
    flight_phase: str


class ChannelMeasurementResponse(BaseModel):
    timestamp_s: float
    los_available: bool
    multipath_detected: bool
    path_count: int
    diffraction_path_count: int
    first_arrival_delay_ns: Optional[float] = None
    strongest_path_amplitude: Optional[float] = None
    total_path_power_statistic: Optional[float] = None
    rms_delay_spread_ns: Optional[float] = None
    mean_excess_delay_ns: Optional[float] = None
    doppler_hz: Optional[float] = None
    doppler_spread_hz: Optional[float] = None
    snr_proxy_db: Optional[float] = None
    link_quality_proxy: float
    channel_variation: Optional[float] = None
    data_validity: str
    degradation_label: int
    outage_label: int
    backup_los_available: Optional[bool] = None
    backup_snr_proxy_db: Optional[float] = None


class PredictionResponse(BaseModel):
    timestamp_s: float
    horizon_ms: int
    model_name: str
    model_version: str
    degradation_prob: float
    outage_prob: float
    los_to_nlos_prob: float
    predicted_link_quality: float
    predicted_snr_db: Optional[float] = None
    confidence: float
    top_contributing_features: List[Dict[str, Any]] = Field(default_factory=list)


class ControllerStatusResponse(BaseModel):
    policy_mode: str
    serving_gnb_id: str
    serving_gnb_idx: int
    serving_beam_idx: int
    serving_beam_label: str
    measured_snr_db: float
    beam_switch_count: int
    gnb_switch_count: int
    in_recovery_mode: bool
    last_action: str
    last_reason: str
    reactive_counterpart_action: str
    reactive_counterpart_snr_db: float
    available_beams: List[Dict[str, Any]] = Field(default_factory=list)


class NetworkEventItem(BaseModel):
    timestamp_s: float
    severity: str
    event_type: str
    message: str


class AgentReportResponse(BaseModel):
    timestamp_s: float
    channel_report: Dict[str, Any]
    prediction_report: Dict[str, Any]
    strategy_report: Dict[str, Any]
    recovery_report: Dict[str, Any]
    supervisory_summary: Dict[str, Any]
    sensing_report: Dict[str, Any] = Field(default_factory=dict)
    specialist_reports: List[Dict[str, Any]] = Field(default_factory=list)
    coordination_report: Dict[str, Any] = Field(default_factory=dict)
    supervisory_decision: Dict[str, Any] = Field(default_factory=dict)
