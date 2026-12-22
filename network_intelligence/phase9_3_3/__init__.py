"""Phase 9.3.3 Long-Running Digital Twin Stability & Operational Resilience."""

from network_intelligence.phase9_3_3.resource_stability import (
    ManagedSessionContext,
    ResourceBoundPolicy,
    ResourceInspectionSnapshot,
    enforce_session_bounds,
    inspect_session_resources,
    safe_close_session,
    trim_link_state_history,
)
from network_intelligence.phase9_3_3.fault_injection import (
    FaultCategory,
    FaultRecoveryRecord,
    FaultScenarioSpec,
    Phase933FaultInjector,
)
from network_intelligence.phase9_3_3.deterministic_replay import (
    CHECKPOINT_SCHEMA_VERSION,
    DeterministicReplayRunner,
    OperationalReplayRecorder,
    OperationalTickRecord,
    ReplayVerificationSummary,
    VersionedSessionCheckpoint,
)
from network_intelligence.phase9_3_3.health_monitor import (
    HealthState,
    RuntimeHealthMonitor,
    RuntimeHealthReport,
)
from network_intelligence.phase9_3_3.lifecycle_hardening import (
    ResilientMultiDroneSession,
)

__all__ = [
    "CHECKPOINT_SCHEMA_VERSION",
    "DeterministicReplayRunner",
    "FaultCategory",
    "FaultRecoveryRecord",
    "FaultScenarioSpec",
    "HealthState",
    "ManagedSessionContext",
    "OperationalReplayRecorder",
    "OperationalTickRecord",
    "Phase933FaultInjector",
    "ReplayVerificationSummary",
    "ResilientMultiDroneSession",
    "ResourceBoundPolicy",
    "ResourceInspectionSnapshot",
    "RuntimeHealthMonitor",
    "RuntimeHealthReport",
    "VersionedSessionCheckpoint",
    "enforce_session_bounds",
    "inspect_session_resources",
    "safe_close_session",
    "trim_link_state_history",
]
