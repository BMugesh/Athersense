"""Deterministic continuous motion integrator for interactive UAV/UE trajectories."""

from __future__ import annotations

import math
from typing import Tuple

import numpy as np

from network_intelligence.phase8_5.session.trajectory_models import (
    EntityMotionState,
    MotionLimits,
    MotionMode,
)


MAX_INTEGRATION_SUBSTEP_S = 0.05


def _wrap_angle_rad(a: float) -> float:
    return float((a + math.pi) % (2.0 * math.pi) - math.pi)


def _integrate_single_substep(
    state: EntityMotionState,
    dt_s: float,
    limits: MotionLimits,
) -> EntityMotionState:
    """Single-step integration over small `dt_s` (<= MAX_INTEGRATION_SUBSTEP_S for curved motion)."""
    if state.paused or state.stopped or state.motion_mode == MotionMode.STATIC or dt_s <= 0.0:
        return state

    p = np.asarray(state.position, dtype=np.float64)
    v = np.asarray(state.velocity, dtype=np.float64)
    a = np.asarray(state.acceleration, dtype=np.float64)
    hdg = float(state.heading_rad)
    target_wp = state.target_waypoint
    queue = state.waypoint_queue
    mode = state.motion_mode
    roll_rad = 0.0

    if mode in (MotionMode.LINEAR, MotionMode.CONSTANT_VELOCITY):
        a = np.zeros(3, dtype=np.float64)
        p_next = p + v * dt_s
        v_next = v.copy()
    elif mode == MotionMode.CONSTANT_ACCELERATION:
        p_next = p + v * dt_s + 0.5 * a * (dt_s ** 2)
        v_next = v + a * dt_s
        spd_next = float(np.linalg.norm(v_next))
        if spd_next > limits.max_speed_mps:
            v_next = v_next * (limits.max_speed_mps / spd_next)
    elif mode in (MotionMode.WAYPOINT, MotionMode.SMOOTH_TURN, MotionMode.CONTROLLED):
        if target_wp is None:
            # Coast cleanly at current velocity if no target waypoint remains
            p_next = p + v * dt_s
            v_next = v.copy()
            a = np.zeros(3, dtype=np.float64)
        else:
            wp_arr = np.asarray(target_wp, dtype=np.float64)
            diff = wp_arr - p
            dist = float(np.linalg.norm(diff))
            desired_spd = min(max(0.0, float(state.target_speed_mps)), limits.max_speed_mps)

            # Snap cleanly onto waypoint within single step reach
            arrival_thresh = max(0.25, desired_spd * dt_s)
            if dist <= arrival_thresh:
                p_next = wp_arr.copy()
                v_next = np.zeros(3, dtype=np.float64)
                a = np.zeros(3, dtype=np.float64)
                if queue:
                    target_wp = queue[0]
                    queue = queue[1:]
                else:
                    target_wp = None
            else:
                dir_goal = diff / dist
                # Smooth turning limits horizontal yaw rate
                if mode == MotionMode.SMOOTH_TURN and (abs(dir_goal[0]) > 1e-5 or abs(dir_goal[1]) > 1e-5):
                    goal_yaw = math.atan2(dir_goal[1], dir_goal[0])
                    cur_xy_spd = math.hypot(v[0], v[1])
                    cur_yaw = math.atan2(v[1], v[0]) if cur_xy_spd > 0.2 else hdg
                    yaw_err = _wrap_angle_rad(goal_yaw - cur_yaw)
                    max_dyaw = limits.max_turn_rate_rad_s * dt_s
                    dyaw = max(-max_dyaw, min(max_dyaw, yaw_err))
                    new_yaw = _wrap_angle_rad(cur_yaw + dyaw)
                    xy_ratio = math.hypot(dir_goal[0], dir_goal[1])
                    steered_dir = np.array(
                        [xy_ratio * math.cos(new_yaw), xy_ratio * math.sin(new_yaw), dir_goal[2]],
                        dtype=np.float64,
                    )
                    nrm = float(np.linalg.norm(steered_dir))
                    if nrm > 1e-9:
                        steered_dir /= nrm
                    # Lateral banking roll estimate from centripetal turn rate
                    roll_rad = float(np.clip(dyaw / max(dt_s, 1e-6) * 0.22, -0.45, 0.45))
                else:
                    steered_dir = dir_goal

                # Smoothly brake on final meter before arrival
                brake_spd = math.sqrt(2.0 * limits.max_accel_mps2 * dist)
                eff_spd = min(desired_spd, brake_spd)
                v_des = steered_dir * eff_spd
                dv = v_des - v
                dv_norm = float(np.linalg.norm(dv))
                max_dv = limits.max_accel_mps2 * dt_s
                if dv_norm > max_dv and dv_norm > 1e-9:
                    dv = dv * (max_dv / dv_norm)
                v_next = v + dv
                a = dv / dt_s
                p_next = p + 0.5 * (v + v_next) * dt_s
    else:
        p_next = p.copy()
        v_next = v.copy()

    # Clamp altitude cleanly to operational envelope without invalidating XY trajectory
    if p_next[2] < limits.min_altitude_m:
        p_next[2] = limits.min_altitude_m
        v_next[2] = max(0.0, v_next[2])
        a[2] = max(0.0, a[2])
    elif p_next[2] > limits.max_altitude_m:
        p_next[2] = limits.max_altitude_m
        v_next[2] = min(0.0, v_next[2])
        a[2] = min(0.0, a[2])

    spd_final = float(np.linalg.norm(v_next))
    horiz_spd = float(math.hypot(v_next[0], v_next[1]))
    yaw_final = float(math.atan2(v_next[1], v_next[0])) if horiz_spd > 0.05 else hdg
    pitch_final = float(math.atan2(v_next[2], max(horiz_spd, 1e-6))) if spd_final > 0.05 else 0.0

    return EntityMotionState(
        entity_id=state.entity_id,
        entity_type=state.entity_type,
        trajectory_id=state.trajectory_id,
        position=(float(p_next[0]), float(p_next[1]), float(p_next[2])),
        velocity=(float(v_next[0]), float(v_next[1]), float(v_next[2])),
        acceleration=(float(a[0]), float(a[1]), float(a[2])),
        heading_rad=yaw_final,
        orientation_rpy_rad=(roll_rad, pitch_final, yaw_final),
        speed_mps=spd_final,
        target_speed_mps=state.target_speed_mps,
        motion_mode=mode,
        target_waypoint=target_wp,
        waypoint_queue=queue,
        paused=state.paused,
        stopped=state.stopped,
    )


def integrate_entity_motion(
    state: EntityMotionState,
    dt_s: float,
    limits: MotionLimits,
) -> EntityMotionState:
    """Deterministically integrate entity kinematics forward by `dt_s`.

    Uses exact analytical integration for CONSTANT_VELOCITY / CONSTANT_ACCELERATION,
    and deterministic fixed-resolution sub-stepping (substep <= 0.05 s) for curved
    SMOOTH_TURN / WAYPOINT / CONTROLLED trajectories so varying `dt_s` yields
    consistent paths.
    """
    if state.paused or state.stopped or state.motion_mode == MotionMode.STATIC or dt_s <= 0.0:
        return state

    if state.motion_mode in (MotionMode.LINEAR, MotionMode.CONSTANT_VELOCITY, MotionMode.CONSTANT_ACCELERATION):
        return _integrate_single_substep(state, dt_s, limits)

    n_sub = max(1, int(math.ceil(float(dt_s) / MAX_INTEGRATION_SUBSTEP_S - 1e-9)))
    sub_dt = float(dt_s) / float(n_sub)
    cur = state
    for _ in range(n_sub):
        cur = _integrate_single_substep(cur, sub_dt, limits)
    return cur
