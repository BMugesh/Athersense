"""Stage 8.5.1 tests: DigitalTwinSession lifecycle, deterministic stepping, snapshots, and immutability."""

from __future__ import annotations

import hashlib
from pathlib import Path
from types import MappingProxyType

import pytest

from network_intelligence.phase8_5.session import (
    DigitalTwinSession,
    InvalidLifecycleTransitionError,
    InvalidTimestepError,
    SessionConfig,
    SessionLifecycleState,
    SessionMode,
)
from simulation.simulation_config import PROJECT_ROOT


def test_session_lifecycle_transitions_and_guards():
    sess = DigitalTwinSession(
        SessionConfig(
            session_id="test_lifecycle",
            mode=SessionMode.INTERACTIVE_GEOMETRIC_TWIN,
        )
    )
    assert sess.lifecycle_state == SessionLifecycleState.CREATED

    # Cannot step before initialization
    with pytest.raises(InvalidLifecycleTransitionError):
        sess.step(0.25)

    # Cannot pause before initialization
    with pytest.raises(InvalidLifecycleTransitionError):
        sess.pause()

    snap0 = sess.initialize()
    assert sess.lifecycle_state == SessionLifecycleState.INITIALIZED
    assert snap0.sequence_id == 0
    assert snap0.simulation_time_s == 0.0

    # Stepping transitions cleanly INITIALIZED -> RUNNING
    snap1 = sess.step(0.25)
    assert sess.lifecycle_state == SessionLifecycleState.RUNNING
    assert snap1.sequence_id == 1
    assert snap1.simulation_time_s == pytest.approx(0.25)

    sess.pause()
    assert sess.lifecycle_state == SessionLifecycleState.PAUSED
    sess.start()
    assert sess.lifecycle_state == SessionLifecycleState.RUNNING

    # Stopping locks session until explicit reset()
    sess.stop()
    assert sess.lifecycle_state == SessionLifecycleState.STOPPED
    with pytest.raises(InvalidLifecycleTransitionError):
        sess.start()
    with pytest.raises(InvalidLifecycleTransitionError):
        sess.step(0.25)

    # Reset cleanly restores sequence 0 and INITIALIZED state
    snap_reset = sess.reset()
    assert sess.lifecycle_state == SessionLifecycleState.INITIALIZED
    assert snap_reset.sequence_id == 0
    assert snap_reset.simulation_time_s == 0.0


def test_deterministic_stepping_and_timestep_validation():
    cfg = SessionConfig(
        session_id="det_twin",
        mode=SessionMode.INTERACTIVE_GEOMETRIC_TWIN,
        min_dt_s=0.05,
        max_dt_s=1.0,
    )
    s1 = DigitalTwinSession(cfg)
    s2 = DigitalTwinSession(cfg)
    s1.initialize()
    s2.initialize()

    for dt in (0.25, 0.25, 0.50):
        a = s1.step(dt).to_dict()
        b = s2.step(dt).to_dict()
        assert a["sequence_id"] == b["sequence_id"]
        assert a["simulation_time_s"] == b["simulation_time_s"]
        assert a["entity_states"] == b["entity_states"]
        assert a["geometric_visibility"] == b["geometric_visibility"]

    assert s1.sequence_id == 3
    assert s1.simulation_time_s == pytest.approx(1.0)

    # Invalid timesteps must raise cleanly without advancing clock
    for bad_dt in (0.0, -0.25, float("nan"), float("inf"), 5.0):
        with pytest.raises(InvalidTimestepError):
            s1.step(bad_dt)
    assert s1.sequence_id == 3
    assert s1.simulation_time_s == pytest.approx(1.0)


def test_transactional_tick_failure_preserves_state():
    sess = DigitalTwinSession(
        SessionConfig(session_id="tx_guard", mode=SessionMode.INTERACTIVE_GEOMETRIC_TWIN)
    )
    sess.initialize()
    good_snap = sess.step(0.25)

    def _boom(seq: int, t: float) -> None:
        raise RuntimeError(f"Simulated mid-tick fault at seq={seq}, t={t}")

    with pytest.raises(RuntimeError, match="Simulated mid-tick fault"):
        sess.step(0.25, pre_commit_hook=_boom)

    # Clock and published snapshot must be completely untouched
    assert sess.sequence_id == 1
    assert sess.simulation_time_s == pytest.approx(0.25)
    assert sess.get_snapshot().sequence_id == good_snap.sequence_id
    assert sess.get_snapshot().entity_states == good_snap.entity_states


def test_snapshot_immutability_and_missing_value_preservation():
    sess = DigitalTwinSession(
        SessionConfig(session_id="immut_twin", mode=SessionMode.INTERACTIVE_GEOMETRIC_TWIN)
    )
    sess.initialize()
    snap = sess.step(0.25)

    # Internal MappingProxyType prevents direct mutation
    assert isinstance(snap.link_states, MappingProxyType)
    with pytest.raises(TypeError):
        snap.link_states["primary_snr_db"] = 999.0  # type: ignore[index]

    # Interactive geometric mode must preserve unmeasured RF/radar fields as None (never 0)
    assert snap.link_states["comm_available"] is False
    assert snap.link_states["primary_snr_db"] is None
    assert snap.link_states["backup_snr_db"] is None
    assert snap.sensing_state["radar_available"] is False
    assert snap.fused_tracks == ()
    assert snap.link_states["geometric_estimate"]["source"] == "geometric_estimate"
    assert snap.link_states["geometric_estimate"]["verified"] is False

    # API dictionary serialization returns copies that do not mutate snapshot
    d = snap.to_dict()
    d["link_states"]["primary_snr_db"] = 123.0
    assert snap.link_states["primary_snr_db"] is None


def test_paired_cache_live_does_not_mutate_historical_sources():
    obs_p = PROJECT_ROOT / "simulation" / "outputs" / "phase8_3_1" / "cached_sionna_obs.pkl"
    comm_p = PROJECT_ROOT / "simulation" / "outputs" / "phase8_4" / "cached_comm_scenarios.pkl"
    h_obs_before = hashlib.sha256(obs_p.read_bytes()).hexdigest()
    h_comm_before = hashlib.sha256(comm_p.read_bytes()).hexdigest()

    sess = DigitalTwinSession(
        SessionConfig(
            session_id="paired_live_test",
            mode=SessionMode.PAIRED_CACHE_LIVE,
            scenario_id="p8_3_1_heldout_backup_viable_blockage",
        )
    )
    sess.initialize()
    snaps = [sess.step(0.25) for _ in range(10)]
    assert [s.sequence_id for s in snaps] == list(range(1, 11))
    assert snaps[-1].source_record_mapping["source_kind"] == "paired_immutable_cache"
    assert snaps[-1].link_states["comm_available"] is True

    h_obs_after = hashlib.sha256(obs_p.read_bytes()).hexdigest()
    h_comm_after = hashlib.sha256(comm_p.read_bytes()).hexdigest()
    assert h_obs_before == h_obs_after
    assert h_comm_before == h_comm_after
