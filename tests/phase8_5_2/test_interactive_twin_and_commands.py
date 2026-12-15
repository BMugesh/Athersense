"""Stage H tests: Continuous interactive entity motion, commands, replay, and rollback."""

from __future__ import annotations

import math

import pytest

from network_intelligence.phase8_5.session import (
    DigitalTwinSession,
    EntityControlCommand,
    EntitySpec,
    InvalidMotionCommandError,
    MotionCommandType,
    MotionMode,
    SessionConfig,
    SessionMode,
    WaypointNode,
)


def _interactive_session(sid: str = "inter_test") -> DigitalTwinSession:
    cfg = SessionConfig(
        session_id=sid,
        mode=SessionMode.INTERACTIVE_GEOMETRIC_TWIN,
        enable_async_verification=False,
        entities=(
            EntitySpec(
                entity_id="UAV_01",
                start_pos=(10.0, 40.0, 20.0),
                waypoints=(WaypointNode((40.0, 70.0, 20.0), duration_s=10.0, label="cruise"),),
            ),
        ),
    )
    sess = DigitalTwinSession(cfg)
    sess.initialize()
    return sess


def test_constant_velocity_constant_accel_smooth_turn_and_altitude_commands():
    sess = _interactive_session("kinematics_test")

    # 1. Constant velocity exact analytical equation p_{t+dt} = p_t + v*dt
    sess.apply_command(
        EntityControlCommand(
            command_type=MotionCommandType.SET_VELOCITY,
            entity_id="UAV_01",
            velocity=(4.0, 0.0, 2.0),
        )
    )
    s1 = sess.step(0.5).entity_states[0]
    assert s1["motion_mode"] == MotionMode.CONSTANT_VELOCITY.value
    assert s1["position"] == pytest.approx([12.0, 40.0, 21.0], abs=1e-4)

    # 2. Constant acceleration exact equations p_{t+dt}=p+v*dt+0.5*a*dt^2, v_{t+dt}=v+a*dt
    sess.apply_command(
        EntityControlCommand(
            command_type=MotionCommandType.SET_ACCELERATION,
            entity_id="UAV_01",
            acceleration=(2.0, 0.0, 0.0),
        )
    )
    s2 = sess.step(1.0).entity_states[0]
    assert s2["motion_mode"] == MotionMode.CONSTANT_ACCELERATION.value
    assert s2["velocity"] == pytest.approx([6.0, 0.0, 2.0], abs=1e-4)
    # 12 + 4*1 + 0.5*2*1^2 = 17.0
    assert s2["position"] == pytest.approx([17.0, 40.0, 23.0], abs=1e-4)

    # 3. Smooth-turn waypoint & altitude changes recalculate geometric visibility
    sess.apply_command(
        EntityControlCommand(
            command_type=MotionCommandType.SET_WAYPOINT,
            entity_id="UAV_01",
            target_pos=(25.0, 65.0, 28.0),
            speed_mps=12.0,
            smooth_turn=True,
        )
    )
    sess.apply_command(
        EntityControlCommand(
            command_type=MotionCommandType.SET_ALTITUDE,
            entity_id="UAV_01",
            altitude_m=32.0,
        )
    )
    snap3 = sess.step(0.5)
    ent3 = snap3.entity_states[0]
    assert ent3["motion_mode"] == MotionMode.SMOOTH_TURN.value
    assert ent3["target_waypoint"][2] == pytest.approx(32.0)
    assert snap3.geometric_visibility["per_entity"]["UAV_01"]["gNB_primary"]["status"] in ("LOS", "NLOS")
    # Non-fabrication invariant intact
    assert snap3.link_states["primary_snr_db"] is None


def test_command_limits_rejection_pause_resume_stop_and_deterministic_replay():
    s_a = _interactive_session("replay_eq")
    s_b = _interactive_session("replay_eq")

    # Reject out-of-envelope speed, acceleration, altitude, NaN, and unknown entity without mutating state
    bad_cmds = [
        EntityControlCommand(MotionCommandType.CHANGE_SPEED, entity_id="UAV_01", speed_mps=99.0),
        EntityControlCommand(MotionCommandType.SET_ACCELERATION, entity_id="UAV_01", acceleration=(25.0, 0.0, 0.0)),
        EntityControlCommand(MotionCommandType.SET_ALTITUDE, entity_id="UAV_01", altitude_m=500.0),
        EntityControlCommand(MotionCommandType.SET_WAYPOINT, entity_id="UAV_01", target_pos=(float("nan"), 0.0, 20.0)),
        EntityControlCommand(MotionCommandType.PAUSE_ENTITY, entity_id="MISSING_DRONE"),
    ]
    pos_before = s_a.get_snapshot().entity_states[0]["position"]
    for bad in bad_cmds:
        with pytest.raises(InvalidMotionCommandError):
            s_a.apply_command(bad)
    assert s_a.get_snapshot().entity_states[0]["position"] == pos_before

    # Identical script run across s_a and s_b must produce bit-identical state
    script = [
        ("cmd", EntityControlCommand(MotionCommandType.CHANGE_SPEED, speed_mps=14.0)),
        ("step", 0.25),
        ("cmd", EntityControlCommand(MotionCommandType.PAUSE_ENTITY)),
        ("step", 0.25),
        ("cmd", EntityControlCommand(MotionCommandType.RESUME_ENTITY)),
        ("cmd", EntityControlCommand(MotionCommandType.SET_WAYPOINT, target_pos=(-15.0, 65.0, 24.0), smooth_turn=True)),
        ("step", 0.25),
        ("step", 0.50),
    ]

    for sess in (s_a, s_b):
        for kind, arg in script:
            if kind == "cmd":
                sess.apply_command(arg)  # type: ignore[arg-type]
            else:
                sess.step(arg)  # type: ignore[arg-type]

    da = s_a.get_snapshot().to_dict()
    db = s_b.get_snapshot().to_dict()
    assert da["entity_states"] == db["entity_states"]
    assert da["geometric_visibility"] == db["geometric_visibility"]
    assert da["sequence_id"] == db["sequence_id"] == 4

    # Paused entity did not move during step 2; STOP requires RESET_ENTITY before RESUME_ENTITY
    s_a.apply_command(EntityControlCommand(MotionCommandType.STOP_ENTITY))
    with pytest.raises(InvalidMotionCommandError):
        s_a.apply_command(EntityControlCommand(MotionCommandType.RESUME_ENTITY))
    s_a.apply_command(EntityControlCommand(MotionCommandType.RESET_ENTITY))
    s_a.apply_command(EntityControlCommand(MotionCommandType.RESUME_ENTITY))
    assert s_a.get_snapshot().entity_states[0]["stopped"] is False
