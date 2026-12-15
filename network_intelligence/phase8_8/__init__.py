"""Phase 8.8 Multi-Node, Multi-Drone Network Intelligence & Coordinated Resource Allocation."""

from network_intelligence.phase8_8.multi_drone_network import (
    MultiDroneNetworkSession,
    NetworkGnbConfig,
    create_default_munich_multi_gnb_configs,
    create_default_multi_drone_specs,
)
from network_intelligence.phase8_8.multi_node_isac import (
    CovarianceAwareMultiNodeFusion,
    MultiNodeSensorObservation,
    SensorNodeHealth,
)
from network_intelligence.phase8_8.resource_coordinator import (
    CoordinatedResourceAllocator,
    DroneLinkAssignment,
    DronePriority,
)

__all__ = [
    "CoordinatedResourceAllocator",
    "CovarianceAwareMultiNodeFusion",
    "DroneLinkAssignment",
    "DronePriority",
    "MultiDroneNetworkSession",
    "MultiNodeSensorObservation",
    "NetworkGnbConfig",
    "SensorNodeHealth",
    "create_default_multi_drone_specs",
    "create_default_munich_multi_gnb_configs",
]
