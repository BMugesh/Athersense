"""Configuration for asynchronous Stage 8.5.1 Sionna RT verification."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class VerificationConfig:
    """Configuration for ASYNC_SIONNA_VERIFY worker and scheduling."""

    max_concurrent_jobs: int = 1
    max_queue_size: int = 4
    job_timeout_s: float = 30.0
    max_result_age_s: float = 30.0
    reuse_cached_scene: bool = True
    deduplicate_by_sequence: bool = True
    periodic_trigger_ticks: int = 0  # 0 = explicit requests only by default

    def __post_init__(self) -> None:
        if self.max_concurrent_jobs != 1:
            raise ValueError(
                "Stage 8.5.1 invariant: max_concurrent_jobs must be 1 for GPU/Sionna isolation."
            )
        if self.max_queue_size < 1:
            raise ValueError("max_queue_size must be >= 1.")
        if self.job_timeout_s <= 0.0:
            raise ValueError("job_timeout_s must be positive.")
        if self.periodic_trigger_ticks < 0:
            raise ValueError("periodic_trigger_ticks must be >= 0.")
