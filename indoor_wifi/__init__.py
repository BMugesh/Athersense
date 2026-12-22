"""AetherSense Indoor Wi-Fi CSI Intelligence Module (Independent from UAV Simulation).

All sensing, propagation, human movement, and control outputs produced by this package
are physics-based software simulations (`measurement_provenance = "SIMULATED_INDOOR_WIFI_CSI"`,
`real_hardware = False`). No physical Wi-Fi NIC, SDR, or hardware CSI driver is connected.
"""

from indoor_wifi.contracts import (
    AccessPointConfig,
    ControlDecision,
    CounterfactualOutcome,
    CsiFrame,
    DetectedDisturbance,
    HumanActor,
    IndoorObstacle,
    IndoorTrack,
    MaterialSpec,
    PathCandidate,
    RiskForecast,
    RoomLayout,
    SIMULATION_PROVENANCE,
)

__all__ = [
    "AccessPointConfig",
    "ControlDecision",
    "CounterfactualOutcome",
    "CsiFrame",
    "DetectedDisturbance",
    "HumanActor",
    "IndoorObstacle",
    "IndoorTrack",
    "MaterialSpec",
    "PathCandidate",
    "RiskForecast",
    "RoomLayout",
    "SIMULATION_PROVENANCE",
]
