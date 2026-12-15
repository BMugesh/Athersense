"""Phase 9.3.2 Cooperative Sensing Acceleration & Real-Time Fusion Scaling."""

from network_intelligence.phase9_3_2.fast_geometry import (
    AcceleratedGeometryEngine,
)
from network_intelligence.phase9_3_2.isac_accel import (
    AcceleratedIsacSynthesizer,
)
from network_intelligence.phase9_3_2.telemetry_accel import (
    AcceleratedGnssImuPipeline,
    batch_validate_observations,
)
from network_intelligence.phase9_3_2.ci_accel import (
    fast_covariance_intersection_fuse,
)
from network_intelligence.phase9_3_2.fast_fusion import (
    AcceleratedCooperativeFusionEngine,
)
from network_intelligence.phase9_3_2.memory_manager import (
    BoundedSessionResourceManager,
)
from network_intelligence.phase9_3_2.phase9_3_2_pipeline import (
    Phase932RealTimePipeline,
)

__all__ = [
    "AcceleratedCooperativeFusionEngine",
    "AcceleratedGeometryEngine",
    "AcceleratedGnssImuPipeline",
    "AcceleratedIsacSynthesizer",
    "BoundedSessionResourceManager",
    "Phase932RealTimePipeline",
    "batch_validate_observations",
    "fast_covariance_intersection_fuse",
]
