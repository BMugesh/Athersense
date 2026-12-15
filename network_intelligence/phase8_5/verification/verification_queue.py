"""Bounded thread-safe queue and deduplication index for verification jobs."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import threading
from typing import Deque, Dict, Optional, Tuple

from network_intelligence.phase8_5.verification.verification_job import (
    ImmutableVerificationInput,
    VerificationJob,
    VerificationJobState,
)


@dataclass(frozen=True)
class QueuedJobItem:
    job: VerificationJob
    snapshot_input: ImmutableVerificationInput


class VerificationQueue:
    """Bounded FIFO queue enforcing deduplication and explicit job cancellation."""

    def __init__(self, max_size: int = 4) -> None:
        self._max_size = max(1, int(max_size))
        self._lock = threading.Lock()
        self._queue: Deque[QueuedJobItem] = deque()
        self._by_dedup_key: Dict[str, str] = {}

    @staticmethod
    def build_dedup_key(session_id: str, source_sequence_id: int) -> str:
        return f"{session_id}::{int(source_sequence_id)}"

    def enqueue(
        self,
        job: VerificationJob,
        snapshot_input: ImmutableVerificationInput,
        deduplicate: bool = True,
    ) -> Tuple[bool, Optional[str], Optional[QueuedJobItem]]:
        """Attempt to enqueue a verification job.

        Returns `(accepted, existing_or_dropped_job_id, evicted_item)`.
        If the queue is full, drops the oldest QUEUED item cleanly so recent
        session states stay verifiable without blocking.
        """
        with self._lock:
            key = job.dedup_key or self.build_dedup_key(
                job.session_id, job.source_sequence_id
            )
            if deduplicate and key in self._by_dedup_key:
                return False, self._by_dedup_key[key], None

            evicted: Optional[QueuedJobItem] = None
            if len(self._queue) >= self._max_size:
                evicted = self._queue.popleft()
                evicted_key = evicted.job.dedup_key or self.build_dedup_key(
                    evicted.job.session_id, evicted.job.source_sequence_id
                )
                self._by_dedup_key.pop(evicted_key, None)

            item = QueuedJobItem(job=job, snapshot_input=snapshot_input)
            self._queue.append(item)
            self._by_dedup_key[key] = job.job_id
            return True, None, evicted

    def pop_next(self) -> Optional[QueuedJobItem]:
        with self._lock:
            if not self._queue:
                return None
            item = self._queue.popleft()
            key = item.job.dedup_key or self.build_dedup_key(
                item.job.session_id, item.job.source_sequence_id
            )
            self._by_dedup_key.pop(key, None)
            return item

    def cancel_queued(self, job_id: str) -> Optional[VerificationJob]:
        with self._lock:
            kept: Deque[QueuedJobItem] = deque()
            cancelled_job: Optional[VerificationJob] = None
            while self._queue:
                item = self._queue.popleft()
                if item.job.job_id == job_id:
                    key = item.job.dedup_key or self.build_dedup_key(
                        item.job.session_id, item.job.source_sequence_id
                    )
                    self._by_dedup_key.pop(key, None)
                    cancelled_job = VerificationJob(
                        job_id=item.job.job_id,
                        session_id=item.job.session_id,
                        source_sequence_id=item.job.source_sequence_id,
                        simulation_time_s=item.job.simulation_time_s,
                        state=VerificationJobState.CANCELLED,
                        created_wall_time_s=item.job.created_wall_time_s,
                        started_wall_time_s=item.job.started_wall_time_s,
                        finished_wall_time_s=item.job.finished_wall_time_s,
                        dedup_key=item.job.dedup_key,
                        error_message="Cancelled before execution.",
                    )
                else:
                    kept.append(item)
            self._queue = kept
            return cancelled_job

    def cancel_session_jobs(self, session_id: str) -> list[VerificationJob]:
        with self._lock:
            kept: Deque[QueuedJobItem] = deque()
            cancelled: list[VerificationJob] = []
            while self._queue:
                item = self._queue.popleft()
                if item.job.session_id == session_id:
                    key = item.job.dedup_key or self.build_dedup_key(
                        item.job.session_id, item.job.source_sequence_id
                    )
                    self._by_dedup_key.pop(key, None)
                    cancelled.append(
                        VerificationJob(
                            job_id=item.job.job_id,
                            session_id=item.job.session_id,
                            source_sequence_id=item.job.source_sequence_id,
                            simulation_time_s=item.job.simulation_time_s,
                            state=VerificationJobState.CANCELLED,
                            created_wall_time_s=item.job.created_wall_time_s,
                            started_wall_time_s=item.job.started_wall_time_s,
                            finished_wall_time_s=item.job.finished_wall_time_s,
                            dedup_key=item.job.dedup_key,
                            error_message="Cancelled due to session reset/stop.",
                        )
                    )
                else:
                    kept.append(item)
            self._queue = kept
            return cancelled

    def release_key(self, dedup_key: str) -> None:
        with self._lock:
            self._by_dedup_key.pop(dedup_key, None)

    def size(self) -> int:
        with self._lock:
            return len(self._queue)
