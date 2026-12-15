"""Verification output and status record models (isolated from ground truth)."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Dict, Mapping, Optional

from network_intelligence.phase8_5.verification.verification_job import VerificationJobState


@dataclass(frozen=True)
class VerificationResult:
    """Asynchronous Sionna RT verification outcome stored separately from truth."""

    job_id: str
    session_id: str
    source_sequence_id: int
    simulation_time_s: float
    status: VerificationJobState
    backend_kind: str  # e.g. "sionna_rt_gpu" or "mocked_test_runner"
    primary_los: Optional[bool]
    backup_los: Optional[bool]
    primary_snr_db: Optional[float]
    backup_snr_db: Optional[float]
    primary_delay_spread_ns: Optional[float] = None
    backup_delay_spread_ns: Optional[float] = None
    visibility_agreement: Optional[bool] = None
    stale_discarded: bool = False
    stale_reason: Optional[str] = None
    queue_delay_ms: Optional[float] = None
    execution_duration_ms: Optional[float] = None
    gpu_memory_peak_mb: Optional[float] = None
    completed_wall_time_s: Optional[float] = None
    error_message: Optional[str] = None
    metadata: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def age_s(self, current_sim_time_s: float) -> float:
        return max(0.0, float(current_sim_time_s) - float(self.simulation_time_s))

    def to_dict(self, current_sim_time_s: Optional[float] = None) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "session_id": self.session_id,
            "source_sequence_id": self.source_sequence_id,
            "simulation_time_s": round(self.simulation_time_s, 4),
            "age_sim_s": (
                round(self.age_s(current_sim_time_s), 4)
                if current_sim_time_s is not None
                else None
            ),
            "status": self.status.value,
            "backend_kind": self.backend_kind,
            "primary_los": self.primary_los,
            "backup_los": self.backup_los,
            "primary_snr_db": (
                round(self.primary_snr_db, 4)
                if self.primary_snr_db is not None
                else None
            ),
            "backup_snr_db": (
                round(self.backup_snr_db, 4)
                if self.backup_snr_db is not None
                else None
            ),
            "primary_delay_spread_ns": (
                round(self.primary_delay_spread_ns, 3)
                if self.primary_delay_spread_ns is not None
                else None
            ),
            "backup_delay_spread_ns": (
                round(self.backup_delay_spread_ns, 3)
                if self.backup_delay_spread_ns is not None
                else None
            ),
            "visibility_agreement": self.visibility_agreement,
            "stale_discarded": self.stale_discarded,
            "stale_reason": self.stale_reason,
            "queue_delay_ms": (
                round(self.queue_delay_ms, 3)
                if self.queue_delay_ms is not None
                else None
            ),
            "execution_duration_ms": (
                round(self.execution_duration_ms, 3)
                if self.execution_duration_ms is not None
                else None
            ),
            "gpu_memory_peak_mb": (
                round(self.gpu_memory_peak_mb, 2)
                if self.gpu_memory_peak_mb is not None
                else None
            ),
            "error_message": self.error_message,
        }
