"""Phase 9.2: Multi-Drone Sensor Fusion & Cooperative Network Intelligence.

Strictly separates operational sensor-derived state from simulator evaluation truth.
"""

from network_intelligence.phase9_2.observation_schema import (
    ObservationProvenance,
    ObservationValidationResult,
    SensorObservationType,
    UavSensorObservation,
    validate_observation,
)
from network_intelligence.phase9_2.sensor_to_track import (
    SensorToTrackPipeline,
    TrackObservationBatch,
)
from network_intelligence.phase9_2.cooperative_fusion import (
    CooperativeTrackFusionEngine,
    FusedEnvironmentalTrack,
    TrackLifecycleState,
)
from network_intelligence.phase9_2.cooperative_coordinator import (
    CooperativeAllocationDecision,
    CooperativeNetworkCoordinator,
    UavAllocationAction,
)
from network_intelligence.phase9_2.evaluation_harness import (
    MultiDroneEvaluationReport,
    OracleReferenceAllocator,
    evaluate_fusion_and_network_against_truth,
)

__all__ = [
    "CooperativeAllocationDecision",
    "CooperativeNetworkCoordinator",
    "CooperativeTrackFusionEngine",
    "FusedEnvironmentalTrack",
    "MultiDroneEvaluationReport",
    "ObservationProvenance",
    "ObservationValidationResult",
    "OracleReferenceAllocator",
    "SensorObservationType",
    "SensorToTrackPipeline",
    "TrackLifecycleState",
    "TrackObservationBatch",
    "UavAllocationAction",
    "UavSensorObservation",
    "evaluate_fusion_and_network_against_truth",
    "validate_observation",
]
