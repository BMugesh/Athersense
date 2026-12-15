"""Strict input and envelope validation for Stage 8.5.2 interactive motion commands."""

from __future__ import annotations

import math
from typing import Sequence, Tuple

from network_intelligence.phase8_5.session.trajectory_models import (
    EntityControlCommand,
    MotionCommandType,
    MotionLimits,
    Vec3,
)


class InvalidMotionCommandError(ValueError):
    """Raised when an interactive motion command violates safety bounds or geometry."""


def validate_vec3_finite(vec: Sequence[float], label: str) -> Vec3:
    if len(vec) != 3:
        raise InvalidMotionCommandError(f"{label} must have exactly 3 components.")
    vals = []
    for x in vec:
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            raise InvalidMotionCommandError(f"{label} contains non-numeric entry.")
        fx = float(x)
        if not math.isfinite(fx):
            raise InvalidMotionCommandError(f"{label} contains non-finite value: {x}")
        vals.append(fx)
    return (vals[0], vals[1], vals[2])


def validate_position_in_bounds(pos: Sequence[float], limits: MotionLimits, label: str = "position") -> Vec3:
    x, y, z = validate_vec3_finite(pos, label)
    if abs(x) > limits.coord_bound_m or abs(y) > limits.coord_bound_m:
        raise InvalidMotionCommandError(
            f"{label} XY ({x:.2f}, {y:.2f}) exceeds bound +/-{limits.coord_bound_m} m."
        )
    if z < limits.min_altitude_m or z > limits.max_altitude_m:
        raise InvalidMotionCommandError(
            f"{label} altitude z={z:.2f} m outside [{limits.min_altitude_m}, {limits.max_altitude_m}] m."
        )
    return (x, y, z)


def validate_command(cmd: EntityControlCommand, limits: MotionLimits) -> EntityControlCommand:
    """Validate command semantics and enforce speed, acceleration, and coordinate limits."""
    ct = cmd.command_type
    if ct == MotionCommandType.SET_WAYPOINT:
        if cmd.target_pos is None:
            raise InvalidMotionCommandError("SET_WAYPOINT requires target_pos.")
        tp = validate_position_in_bounds(cmd.target_pos, limits, "target_pos")
        spd = cmd.speed_mps
        if spd is not None:
            if not math.isfinite(float(spd)) or float(spd) < 0.0 or float(spd) > limits.max_speed_mps:
                raise InvalidMotionCommandError(
                    f"Waypoint speed {spd} m/s outside [0, {limits.max_speed_mps}]."
                )
        return EntityControlCommand(
            command_type=ct,
            entity_id=cmd.entity_id,
            target_pos=tp,
            speed_mps=float(spd) if spd is not None else None,
            smooth_turn=bool(cmd.smooth_turn),
            clear_existing_queue=bool(cmd.clear_existing_queue),
            command_seq_id=cmd.command_seq_id,
            issued_at_sim_time_s=cmd.issued_at_sim_time_s,
        )

    if ct == MotionCommandType.SET_VELOCITY:
        if cmd.velocity is None:
            raise InvalidMotionCommandError("SET_VELOCITY requires velocity.")
        vx, vy, vz = validate_vec3_finite(cmd.velocity, "velocity")
        spd = math.sqrt(vx * vx + vy * vy + vz * vz)
        if spd > limits.max_speed_mps + 1e-6:
            raise InvalidMotionCommandError(
                f"Requested speed {spd:.2f} m/s exceeds max_speed_mps={limits.max_speed_mps}."
            )
        return EntityControlCommand(
            command_type=ct,
            entity_id=cmd.entity_id,
            velocity=(vx, vy, vz),
            command_seq_id=cmd.command_seq_id,
            issued_at_sim_time_s=cmd.issued_at_sim_time_s,
        )

    if ct == MotionCommandType.SET_ACCELERATION:
        if cmd.acceleration is None:
            raise InvalidMotionCommandError("SET_ACCELERATION requires acceleration.")
        ax, ay, az = validate_vec3_finite(cmd.acceleration, "acceleration")
        amag = math.sqrt(ax * ax + ay * ay + az * az)
        if amag > limits.max_accel_mps2 + 1e-6:
            raise InvalidMotionCommandError(
                f"Requested accel {amag:.2f} m/s^2 exceeds max_accel_mps2={limits.max_accel_mps2}."
            )
        return EntityControlCommand(
            command_type=ct,
            entity_id=cmd.entity_id,
            acceleration=(ax, ay, az),
            command_seq_id=cmd.command_seq_id,
            issued_at_sim_time_s=cmd.issued_at_sim_time_s,
        )

    if ct == MotionCommandType.CHANGE_SPEED:
        if cmd.speed_mps is None or not math.isfinite(float(cmd.speed_mps)):
            raise InvalidMotionCommandError("CHANGE_SPEED requires finite speed_mps.")
        s = float(cmd.speed_mps)
        if s < 0.0 or s > limits.max_speed_mps:
            raise InvalidMotionCommandError(
                f"Requested speed {s:.2f} m/s outside [0, {limits.max_speed_mps}]."
            )
        return EntityControlCommand(
            command_type=ct,
            entity_id=cmd.entity_id,
            speed_mps=s,
            command_seq_id=cmd.command_seq_id,
            issued_at_sim_time_s=cmd.issued_at_sim_time_s,
        )

    if ct == MotionCommandType.SET_ALTITUDE:
        if cmd.altitude_m is None or not math.isfinite(float(cmd.altitude_m)):
            raise InvalidMotionCommandError("SET_ALTITUDE requires finite altitude_m.")
        alt = float(cmd.altitude_m)
        if alt < limits.min_altitude_m or alt > limits.max_altitude_m:
            raise InvalidMotionCommandError(
                f"Requested altitude {alt:.2f} m outside [{limits.min_altitude_m}, {limits.max_altitude_m}]."
            )
        return EntityControlCommand(
            command_type=ct,
            entity_id=cmd.entity_id,
            altitude_m=alt,
            command_seq_id=cmd.command_seq_id,
            issued_at_sim_time_s=cmd.issued_at_sim_time_s,
        )

    return cmd
