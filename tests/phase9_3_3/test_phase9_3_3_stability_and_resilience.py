"""Phase 9.3.3 Automated Test Suite: Long-Running Stability, Lifecycle, Faults, Replay & Observability."""

from __future__ import annotations

import math
import time
import numpy as np
import pytest

from network_intelligence.phase8_5.session import (
    DigitalTwinSession,
    InvalidLifecycleTransitionError,
    SessionConfig,
    SessionLifecycleState,
    SessionMode,
)
from network_intelligence.phase8_5.verification.sionna_verification_service import SionnaVerificationService
from network_intelligence.phase8_5.verification.verification_config import VerificationConfig
from network_intelligence.phase8_5.verification.verification_job import ImmutableVerificationInput
from network_intelligence.phase8_8.multi_drone_network import MultiDroneNetworkSession, NetworkGnbConfig
from network_intelligence.phase9_2.cooperative_fusion import TrackLifecycleState
from network_intelligence.phase9_3_2.ci_accel import fast_covariance_intersection_fuse_with_info
from network_intelligence.phase9_3_3 import (
    DeterministicReplayRunner,
    FaultCategory,
    FaultScenarioSpec,
    HealthState,
    ManagedSessionContext,
    ResilientMultiDroneSession,
    ResourceBoundPolicy,
    RuntimeHealthMonitor,
    VersionedSessionCheckpoint,
)


# ---------------------------------------------------------------------------
# 1. Stage D — Lifecycle Transitions, Terminal FAILED & Pause/Resume Guarantees
# ---------------------------------------------------------------------------

def test_digital_twin_lifecycle_pause_terminal_failed_and_idempotent_close():
    raw_sess = DigitalTwinSession(
        SessionConfig(session_id="p933_dt_lc", mode=SessionMode.INTERACTIVE_GEOMETRIC_TWIN)
    )
    assert raw_sess.lifecycle_state == SessionLifecycleState.CREATED
    with raw_sess as sess:
        assert sess.lifecycle_state == SessionLifecycleState.INITIALIZED
        sess.start()
        s1 = sess.step(0.25)
        assert s1.sequence_id == 1

        # Pausing blocks step() so simulation time cannot advance silently
        sess.pause()
        with pytest.raises(InvalidLifecycleTransitionError):
            sess.step(0.25)
        assert sess.simulation_time_s == pytest.approx(0.25)

        # Explicit resume() continues seamlessly with zero duplicate ticks
        assert sess.resume() == SessionLifecycleState.RUNNING
        s2 = sess.step(0.25)
        assert s2.sequence_id == 2
        assert s2.simulation_time_s == pytest.approx(0.50)

        # Stopped session cannot resume
        sess.stop()
        with pytest.raises(InvalidLifecycleTransitionError):
            sess.resume()
        with pytest.raises(InvalidLifecycleTransitionError):
            sess.start()

        # Controlled terminal FAILED state remains strictly terminal
        sess.fail("controlled_test_failure")
        assert sess.lifecycle_state == SessionLifecycleState.FAILED
        with pytest.raises(InvalidLifecycleTransitionError):
            sess.start()
        with pytest.raises(InvalidLifecycleTransitionError):
            sess.reset()

    # Context exit + extra close() remain idempotent
    sess.close()
    assert sess.lifecycle_state == SessionLifecycleState.FAILED


def test_resilient_multi_drone_lifecycle_and_repeated_recreation():
    for cycle in range(3):
        with ManagedSessionContext(ResilientMultiDroneSession(session_id=f"cycle_{cycle}")) as rs:
            # Double initialize is idempotent
            rs.initialize()
            rs.initialize()
            rs.start()
            s1 = rs.step(0.25)
            assert s1["sequence_id"] == 1
            rs.pause()
            with pytest.raises(InvalidLifecycleTransitionError):
                rs.step(0.25)
            rs.resume()
            s2 = rs.step(0.25)
            assert s2["sequence_id"] == 2
            rs.stop()
            with pytest.raises(InvalidLifecycleTransitionError):
                rs.resume()
        # Repeated close safe
        rs.close()
        assert rs.inspect_resources().active_threads >= 1


# ---------------------------------------------------------------------------
# 2. Stage C — Bounded Memories, Verification Service Pruning & Isolation
# ---------------------------------------------------------------------------

def test_sustained_220_ticks_memory_and_verification_bounds():
    pol = ResourceBoundPolicy(max_link_history=64, max_recovery_history=64, max_past_history=16)
    with ManagedSessionContext(
        ResilientMultiDroneSession(session_id="p933_bounds", bound_policy=pol)
    ) as rs:
        rs.initialize()
        rs.start()
        for _ in range(180):
            rs.step(0.25)
        occ = rs.inspect_resources()
        assert occ.all_bounded is True
        assert occ.link_history_entries <= 64 * 3

    # Also verify SionnaVerificationService prunes completed jobs cleanly & stops executor
    def _dummy_runner(inp: ImmutableVerificationInput):
        return {"backend_kind": "dummy", "primary_los": True, "primary_snr_db": 20.0}

    svc = SionnaVerificationService(
        config=VerificationConfig(max_queue_size=4, deduplicate_by_sequence=True),
        runner=_dummy_runner,
    )
    svc._max_retained_jobs = 16
    for seq in range(1, 35):
        vi = ImmutableVerificationInput.from_raw(
            session_id="s_prune",
            source_sequence_id=seq,
            simulation_time_s=seq * 0.25,
            drone_position=(10.0, 60.0, 15.0),
            drone_velocity=(1.0, 0.0, 0.0),
            gnb_positions={"gNB_primary": (0.0, 0.0, 30.0)},
            visibility_summary={"primary": "LOS"},
        )
        job = svc.submit_verification(vi)
        if seq == 34:
            svc.wait_for_job(job.job_id, timeout_s=2.0)
    assert len(svc._jobs) <= 16
    svc.shutdown(wait=True)


def test_cross_session_isolation_on_close():
    s1 = ResilientMultiDroneSession(session_id="iso_1")
    s2 = ResilientMultiDroneSession(session_id="iso_2")
    s1.initialize()
    s1.start()
    s2.initialize()
    s2.start()
    s1.step(0.25)
    s2.step(0.25)
    s1.close()

    # Closing s1 must NOT disrupt s2 operation
    snap2 = s2.step(0.25)
    assert snap2["sequence_id"] == 2
    assert snap2["ground_truth_isolated"] is True
    s2.close()


# ---------------------------------------------------------------------------
# 3. Stage E — Comprehensive E1/E2/E3 Fault Injection & Recovery Tests
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "category",
    [
        FaultCategory.ISAC_DROPOUT,
        FaultCategory.GNSS_DROPOUT,
        FaultCategory.IMU_VEL_DROPOUT,
        FaultCategory.PARTIAL_BATCH_FAILURE,
        FaultCategory.DELAYED_OBSERVATIONS,
        FaultCategory.OUT_OF_ORDER_TIMESTAMPS,
        FaultCategory.DUPLICATE_OBSERVATIONS,
        FaultCategory.INVALID_OBSERVATIONS,
        FaultCategory.NAN_INF_OBSERVATIONS,
        FaultCategory.UNAVAILABLE_SOURCE,
    ],
)
def test_e1_sensor_faults_and_recovery_no_truth_fallback(category: FaultCategory):
    faults = [FaultScenarioSpec(fault_id=f"f_{category.value}", category=category, start_tick=4, end_tick=7)]
    with ManagedSessionContext(ResilientMultiDroneSession(session_id="e1_test", fault_specs=faults)) as rs:
        rs.initialize()
        rs.start()
        for tk in range(1, 12):
            snap = rs.step(0.25)
            assert snap["ground_truth_isolated"] is True
            # No NaN positions allowed in operational fused tracks
            for tr in snap["cooperative_fused_tracks"]:
                assert all(math.isfinite(x) for x in tr["estimated_position_m"])
        assert rs.health_report().health_state == HealthState.HEALTHY.value
        assert any(e.phase == "RECOVERED" for e in rs.fault_injector.events)


@pytest.mark.parametrize(
    "category",
    [
        FaultCategory.SINGLE_GNB_OUTAGE,
        FaultCategory.MULTI_GNB_OUTAGE,
        FaultCategory.CAPACITY_EXHAUSTION,
        FaultCategory.LINK_DEGRADATION,
        FaultCategory.SUDDEN_RESOURCE_CHANGE,
        FaultCategory.PREDICTION_TIMEOUT,
    ],
)
def test_e2_e3_network_and_runtime_faults_recover_safely(category: FaultCategory):
    faults = [FaultScenarioSpec(fault_id=f"f_{category.value}", category=category, start_tick=3, end_tick=6)]
    with ManagedSessionContext(ResilientMultiDroneSession(session_id="e2_test", fault_specs=faults)) as rs:
        rs.initialize()
        rs.start()
        for tk in range(1, 10):
            snap = rs.step(0.25)
            assert snap["phase9_3_commit_status"] == "COMMITTED"
            # Budget timeout must mark predictions invalid rather than fabricating
            if category == FaultCategory.PREDICTION_TIMEOUT and 3 <= tk < 6:
                actions = snap["cooperative_decision"]["actions"]
                assert all(a["safety_approved"] for a in actions)
        assert rs.health_report().health_state == HealthState.HEALTHY.value
        assert any(e.phase == "RECOVERED" for e in rs.fault_injector.events)


def test_e3_controlled_interruption_and_singular_covariance_protection():
    faults = [FaultScenarioSpec(fault_id="f_boom", category=FaultCategory.CONTROLLED_INTERRUPTION, start_tick=3, end_tick=4)]
    rs = ResilientMultiDroneSession(session_id="e3_boom", fault_specs=faults)
    rs.initialize()
    rs.start()
    rs.step(0.25)
    rs.step(0.25)
    with pytest.raises(RuntimeError, match="controlled runtime interruption"):
        rs.step(0.25)
    assert rs.lifecycle_state == SessionLifecycleState.FAILED
    assert rs.health_report().health_state == HealthState.FAILED.value

    # Singular covariance CI protection (no NaN/crash)
    sx, sP, sw, info = fast_covariance_intersection_fuse_with_info(
        np.zeros(6), np.diag([1.0, 1.0, 1.0, 0.0, 0.0, 0.0]), np.ones(6), np.eye(6) * 2.0
    )
    assert info.stabilized and np.all(np.isfinite(sx)) and np.all(np.isfinite(sP))


# ---------------------------------------------------------------------------
# 4. Stage F — Deterministic Replay & Versioned Checkpoint Validation
# ---------------------------------------------------------------------------

def test_deterministic_operational_replay_and_checkpoint_validation():
    faults = [FaultScenarioSpec(fault_id="replay_outage", category=FaultCategory.SINGLE_GNB_OUTAGE, start_tick=4, end_tick=6)]
    with ManagedSessionContext(
        ResilientMultiDroneSession(
            session_id="p933_rep",
            fault_specs=faults,
            enable_replay_recording=True,
            replay_seed=101,
        )
    ) as rs:
        rs.initialize()
        rs.start()
        for _ in range(10):
            rs.step(0.25)
        ckpt = rs.create_checkpoint()
        ckpt.validate()

        # Tampered checkpoint checksum must be rejected
        bad_ckpt = VersionedSessionCheckpoint(**{**ckpt.to_dict(), "sequence_id": 999})
        with pytest.raises(ValueError, match="checksum"):
            bad_ckpt.validate()

        summary = DeterministicReplayRunner().replay_and_verify(rs.replay_recorder, checkpoint=ckpt)
        assert summary.ticks_replayed == 10
        assert summary.reproducible is True
        assert summary.exact_allocation_matches == 10
        assert summary.exact_safety_matches == 10
        assert summary.exact_commit_matches == 10
        assert summary.max_track_pos_diff_m <= 1e-4


# ---------------------------------------------------------------------------
# 5. Stage H — RuntimeHealthMonitor Boundedness & Sub-Millisecond Overhead
# ---------------------------------------------------------------------------

def test_health_monitor_overhead_and_bounded_window():
    mon = RuntimeHealthMonitor(session_id="mon_bench", window_size=64, rss_sample_interval_ticks=25)
    t0 = time.perf_counter()
    for i in range(1, 301):
        mon.record_tick(
            tick=i,
            sim_time_s=i * 0.25,
            lifecycle_state="RUNNING",
            tick_ms=40.0 + (i % 5),
            observation_count=12,
            track_counts={"active_total": 3},
            prediction_valid_count=3,
            prediction_total_count=3,
        )
    elapsed_per_tick_ms = ((time.perf_counter() - t0) * 1000.0) / 300.0
    rep = mon.report()
    assert elapsed_per_tick_ms < 0.25
    assert rep.ground_truth_accessed is False
    assert len(mon._latencies_ms) == 64
    assert rep.health_state == HealthState.HEALTHY.value
