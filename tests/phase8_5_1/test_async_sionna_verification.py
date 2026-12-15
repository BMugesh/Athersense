"""Stage 8.5.1 tests: Asynchronous single-worker ASYNC_SIONNA_VERIFY isolation."""

from __future__ import annotations

import threading
import time

from network_intelligence.phase8_5.session import (
    DigitalTwinSession,
    SessionConfig,
    SessionLifecycleState,
    SessionMode,
)
from network_intelligence.phase8_5.verification import (
    ImmutableVerificationInput,
    SionnaVerificationService,
    VerificationConfig,
    VerificationJobState,
)


def test_single_concurrency_and_safe_queueing():
    active_lock = threading.Lock()
    active_count = 0
    max_seen = 0

    def slow_mock_runner(snap: ImmutableVerificationInput):
        nonlocal active_count, max_seen
        with active_lock:
            active_count += 1
            max_seen = max(max_seen, active_count)
        time.sleep(0.08)
        with active_lock:
            active_count -= 1
        return {
            "backend_kind": "mocked_test_runner",
            "primary_los": True,
            "backup_los": True,
            "primary_snr_db": 26.5,
            "backup_snr_db": 18.0,
            "visibility_agreement": True,
        }

    svc = SionnaVerificationService(VerificationConfig(max_queue_size=4), runner=slow_mock_runner)
    try:
        j1 = svc.submit_verification(
            ImmutableVerificationInput.from_raw(
                session_id="s1", source_sequence_id=1, simulation_time_s=0.25, drone_position=(10.0, 20.0, 22.0)
            )
        )
        j2 = svc.submit_verification(
            ImmutableVerificationInput.from_raw(
                session_id="s1", source_sequence_id=2, simulation_time_s=0.50, drone_position=(12.0, 20.0, 22.0)
            )
        )
        # Duplicate sequence request must safely return existing job without re-queueing
        j2_dup = svc.submit_verification(
            ImmutableVerificationInput.from_raw(
                session_id="s1", source_sequence_id=2, simulation_time_s=0.50, drone_position=(12.0, 20.0, 22.0)
            )
        )
        assert j2_dup.job_id == j2.job_id

        r1 = svc.wait_for_job(j1.job_id, timeout_s=3.0)
        r2 = svc.wait_for_job(j2.job_id, timeout_s=3.0)
        assert r1 is not None and r1.status == VerificationJobState.COMPLETED
        assert r2 is not None and r2.status == VerificationJobState.COMPLETED
        assert max_seen == 1
        st = svc.get_session_verification_state("s1", 0.50)
        assert st["max_observed_concurrent"] == 1
        assert st["latest_result"]["source_sequence_id"] == 2
    finally:
        svc.shutdown(wait=True)


def test_session_ticks_non_blocking_and_failure_isolated():
    def failing_runner(snap: ImmutableVerificationInput):
        time.sleep(0.05)
        raise RuntimeError("Simulated GPU OOM during verification")

    svc = SionnaVerificationService(VerificationConfig(), runner=failing_runner)
    sess = DigitalTwinSession(
        SessionConfig(session_id="iso_test", mode=SessionMode.INTERACTIVE_GEOMETRIC_TWIN),
        verification_service=svc,
    )
    try:
        sess.initialize()
        sess.step(0.25)
        t0 = time.perf_counter()
        job = sess.request_verification(reason="unit_test")
        # Session tick continues immediately without waiting for worker
        snap2 = sess.step(0.25)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert job is not None
        assert snap2.sequence_id == 2
        assert elapsed_ms < 50.0  # non-blocking

        res = svc.wait_for_job(job.job_id, timeout_s=2.0)
        assert res is not None
        assert res.status == VerificationJobState.FAILED
        assert "Simulated GPU OOM" in (res.error_message or "")

        # Failed verification job must NOT fail main session!
        assert sess.lifecycle_state == SessionLifecycleState.RUNNING
        snap3 = sess.step(0.25)
        assert snap3.sequence_id == 3
    finally:
        svc.shutdown(wait=True)


def test_stale_verification_result_and_timeout_cleanup():
    def delayed_ok_runner(snap: ImmutableVerificationInput):
        time.sleep(0.12 if snap.source_sequence_id == 1 else 0.01)
        return {
            "backend_kind": "mocked_test_runner",
            "primary_los": False if snap.source_sequence_id == 1 else True,
            "backup_los": True,
            "primary_snr_db": 5.0 if snap.source_sequence_id == 1 else 25.0,
            "backup_snr_db": 18.0,
        }

    svc = SionnaVerificationService(
        VerificationConfig(max_result_age_s=0.5, job_timeout_s=1.0),
        runner=delayed_ok_runner,
    )
    try:
        j_old = svc.submit_verification(
            ImmutableVerificationInput.from_raw(
                session_id="s_stale", source_sequence_id=1, simulation_time_s=0.25, drone_position=(0.0, 0.0, 20.0)
            )
        )
        # Advance session time well past max_result_age_s before j_old finishes
        svc.register_session_state("s_stale", latest_sequence_id=10, latest_sim_time_s=2.50)
        res_old = svc.wait_for_job(j_old.job_id, timeout_s=2.0)
        assert res_old is not None
        assert res_old.stale_discarded is True

        state = svc.get_session_verification_state("s_stale", current_sim_time_s=2.50)
        # Latest accepted must remain None because stale result was not accepted
        assert state["latest_result"] is None
    finally:
        svc.shutdown(wait=True)

    # Timeout guard check
    def hung_runner(snap: ImmutableVerificationInput):
        time.sleep(0.4)
        return {"backend_kind": "hung", "primary_los": True, "backup_los": None, "primary_snr_db": 20.0, "backup_snr_db": None}

    svc_to = SionnaVerificationService(VerificationConfig(job_timeout_s=0.05), runner=hung_runner)
    try:
        j_to = svc_to.submit_verification(
            ImmutableVerificationInput.from_raw(
                session_id="s_to", source_sequence_id=1, simulation_time_s=0.25, drone_position=(0.0, 0.0, 20.0)
            )
        )
        res_to = svc_to.wait_for_job(j_to.job_id, timeout_s=2.0)
        assert res_to is not None
        assert res_to.status == VerificationJobState.FAILED
        assert "timed out" in (res_to.error_message or "").lower()
    finally:
        svc_to.shutdown(wait=False)
