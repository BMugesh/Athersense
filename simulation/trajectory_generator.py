"""Drone trajectory engine for dynamic 6G urban channel simulation."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class WaypointSegment:
    """Single trajectory segment between waypoints or a hover interval."""

    target_pos: List[float]
    duration_s: float
    mode: str = "linear"  # "linear", "hover", "accelerate", "decelerate", "curved"
    turn_offset: Optional[List[float]] = None  # optional lateral quadratic Bezier control offset
    label: str = "cruise"


@dataclass
class TrajectorySpec:
    scenario_id: str
    trajectory_id: str
    split: str  # "train", "val", "test"
    start_pos: List[float]
    segments: List[WaypointSegment]
    description: str = ""


def _smoothstep_progress(u: np.ndarray, mode: str) -> Tuple[np.ndarray, np.ndarray]:
    """Return normalized distance s(u) in [0,1] and ds/du for speed profiles."""
    if mode == "accelerate":
        s = u ** 2
        ds_du = 2.0 * u
    elif mode == "decelerate":
        s = 1.0 - (1.0 - u) ** 2
        ds_du = 2.0 * (1.0 - u)
    else:
        s = u
        ds_du = np.ones_like(u)
    return s, ds_du


def sample_trajectory(spec: TrajectorySpec, dt_s: float) -> pd.DataFrame:
    """Sample a TrajectorySpec at uniform intervals `dt_s` into a kinematics DataFrame."""
    if dt_s <= 0:
        raise ValueError("dt_s must be positive.")

    positions: List[np.ndarray] = []
    timestamps: List[float] = []
    phases: List[str] = []

    current_pos = np.asarray(spec.start_pos, dtype=float)
    current_t = 0.0

    # Include t = 0 sample
    positions.append(current_pos.copy())
    timestamps.append(0.0)
    phases.append(spec.segments[0].label if spec.segments else "init")

    for seg in spec.segments:
        n_steps = max(1, int(round(seg.duration_s / dt_s)))
        target = np.asarray(seg.target_pos, dtype=float)

        if seg.mode == "hover":
            for _ in range(n_steps):
                current_t += dt_s
                positions.append(current_pos.copy())
                timestamps.append(current_t)
                phases.append(seg.label)
            continue

        u_vals = np.linspace(1.0 / n_steps, 1.0, n_steps)
        s_vals, _ = _smoothstep_progress(u_vals, seg.mode)

        if seg.mode == "curved" and seg.turn_offset is not None:
            ctrl = 0.5 * (current_pos + target) + np.asarray(seg.turn_offset, dtype=float)
            for s in s_vals:
                pos = ((1.0 - s) ** 2) * current_pos + 2.0 * (1.0 - s) * s * ctrl + (s ** 2) * target
                current_t += dt_s
                positions.append(pos)
                timestamps.append(current_t)
                phases.append(seg.label)
        else:
            for s in s_vals:
                pos = current_pos + s * (target - current_pos)
                current_t += dt_s
                positions.append(pos)
                timestamps.append(current_t)
                phases.append(seg.label)

        current_pos = target.copy()

    pos_arr = np.vstack(positions)
    t_arr = np.asarray(timestamps, dtype=float)

    # Compute velocities via finite differences preserving exact timestamp spacing
    vel = np.zeros_like(pos_arr)
    if len(pos_arr) > 1:
        vel[1:] = np.diff(pos_arr, axis=0) / np.diff(t_arr)[:, None]
        vel[0] = vel[1]

    speed = np.linalg.norm(vel, axis=1)
    # Heading in XY plane (rad); preserve previous heading during hover
    heading = np.zeros(len(pos_arr), dtype=float)
    last_heading = 0.0
    for i in range(len(pos_arr)):
        horiz_speed = np.hypot(vel[i, 0], vel[i, 1])
        if horiz_speed > 1e-4:
            last_heading = float(np.arctan2(vel[i, 1], vel[i, 0]))
        heading[i] = last_heading

    accel = np.zeros(len(pos_arr), dtype=float)
    if len(pos_arr) > 1:
        accel[1:] = np.diff(speed) / np.diff(t_arr)

    df = pd.DataFrame(
        {
            "scenario_id": spec.scenario_id,
            "trajectory_id": spec.trajectory_id,
            "split": spec.split,
            "sample_id": np.arange(len(pos_arr), dtype=int),
            "timestamp_s": np.round(t_arr, 6),
            "drone_x": pos_arr[:, 0],
            "drone_y": pos_arr[:, 1],
            "drone_z": pos_arr[:, 2],
            "velocity_x": vel[:, 0],
            "velocity_y": vel[:, 1],
            "velocity_z": vel[:, 2],
            "speed_mps": speed,
            "heading_rad": heading,
            "accel_mps2": accel,
            "flight_phase": phases,
        }
    )
    return df


def build_default_trajectory_suite() -> List[TrajectorySpec]:
    """Return a diverse suite of urban drone trajectories in the Munich scene.

    Covers: straight LoS cruise, variable velocity, hover, 90-deg turns, LoS->NLoS
    transitions behind Neues Rathaus and east urban blocks, NLoS->LoS recovery,
    altitude climbing over rooftops, and strictly held-out test trajectories.
    """
    return [
        TrajectorySpec(
            scenario_id="SCN_WEST_LOS_TO_NLOS",
            trajectory_id="traj_01_west_shadow_entry",
            split="train",
            description="Drone flies west from open plaza into shadow behind Neues Rathaus with deceleration.",
            start_pos=[44.0, 78.0, 6.0],
            segments=[
                WaypointSegment([18.0, 68.0, 4.5], duration_s=4.0, mode="linear", label="los_approach"),
                WaypointSegment([-11.5, 62.0, 2.5], duration_s=4.0, mode="decelerate", label="shadow_transition"),
                WaypointSegment([-33.0, 61.0, 2.0], duration_s=3.5, mode="linear", label="nlos_corridor"),
                WaypointSegment([-33.0, 61.0, 2.0], duration_s=1.5, mode="hover", label="hover_nlos"),
            ],
        ),
        TrajectorySpec(
            scenario_id="SCN_NLOS_RECOVERY_CLIMB",
            trajectory_id="traj_02_nlos_to_los_recovery",
            split="train",
            description="Drone exits deep NLoS shadow, climbs and accelerates back into LoS plaza.",
            start_pos=[-34.0, 61.0, 2.0],
            segments=[
                WaypointSegment([-11.5, 62.5, 3.0], duration_s=3.5, mode="accelerate", label="nlos_exit"),
                WaypointSegment([12.0, 74.0, 8.0], duration_s=4.0, mode="linear", label="los_recovery"),
                WaypointSegment([44.0, 95.0, 14.0], duration_s=4.5, mode="linear", label="los_climb"),
            ],
        ),
        TrajectorySpec(
            scenario_id="SCN_EAST_TURN_SHADOW",
            trajectory_id="traj_03_east_canyon_turn",
            split="train",
            description="Curved turn from north-east plaza southwards into east urban shadow canyon.",
            start_pos=[38.0, 82.0, 10.0],
            segments=[
                WaypointSegment([86.0, 62.0, 7.0], duration_s=4.5, mode="curved", turn_offset=[10.0, 10.0, 0.0], label="los_turn"),
                WaypointSegment([86.0, 62.0, 7.0], duration_s=1.5, mode="hover", label="hover_corner"),
                WaypointSegment([88.5, 35.0, 4.0], duration_s=3.5, mode="linear", label="canyon_entry"),
                WaypointSegment([88.5, 8.0, 2.0], duration_s=4.0, mode="decelerate", label="deep_nlos_east"),
            ],
        ),
        TrajectorySpec(
            scenario_id="SCN_PLAZA_PATROL_LOS",
            trajectory_id="traj_04_plaza_los_patrol",
            split="train",
            description="Clean LoS multi-waypoint patrol across central open plaza with altitude shifts.",
            start_pos=[24.0, 75.0, 5.0],
            segments=[
                WaypointSegment([62.0, 78.0, 12.0], duration_s=4.0, mode="accelerate", label="los_eastbound"),
                WaypointSegment([62.0, 112.0, 18.0], duration_s=4.0, mode="linear", label="los_northbound"),
                WaypointSegment([26.0, 112.0, 8.0], duration_s=4.0, mode="decelerate", label="los_westbound"),
            ],
        ),
        TrajectorySpec(
            scenario_id="SCN_BOUNDARY_OSCILLATION",
            trajectory_id="traj_05_shadow_oscillation",
            split="train",
            description="Repeated crossings across the Neues Rathaus LoS/NLoS shadow boundary.",
            start_pos=[12.0, 74.0, 3.5],
            segments=[
                WaypointSegment([-22.0, 62.0, 2.5], duration_s=4.0, mode="linear", label="enter_shadow_1"),
                WaypointSegment([-16.0, 86.0, 4.5], duration_s=3.5, mode="curved", turn_offset=[-8.0, 4.0, 0.0], label="recover_los_1"),
                WaypointSegment([10.0, 84.0, 4.5], duration_s=3.0, mode="linear", label="los_segment"),
                WaypointSegment([-18.0, 61.0, 2.0], duration_s=4.0, mode="linear", label="enter_shadow_2"),
            ],
        ),
        TrajectorySpec(
            scenario_id="SCN_ROOFTOP_VERTICAL_RECOVERY",
            trajectory_id="traj_06_vertical_climb_val",
            split="val",
            description="Validation trajectory: east corridor NLoS followed by vertical climb to LoS.",
            start_pos=[88.5, 14.0, 2.0],
            segments=[
                WaypointSegment([88.5, 14.0, 2.0], duration_s=1.5, mode="hover", label="nlos_hover"),
                WaypointSegment([88.5, 18.0, 26.0], duration_s=5.0, mode="accelerate", label="vertical_climb"),
                WaypointSegment([60.0, 60.0, 22.0], duration_s=5.0, mode="linear", label="rooftop_cruise"),
            ],
        ),
        TrajectorySpec(
            scenario_id="SCN_TEST_WEST_CORRIDOR",
            trajectory_id="traj_07_test_west_transition",
            split="test",
            description="Held-out test trajectory: plaza LoS into west shadow corridor and back north.",
            start_pos=[48.0, 88.0, 8.0],
            segments=[
                WaypointSegment([14.0, 72.0, 5.0], duration_s=4.0, mode="linear", label="test_los_cruise"),
                WaypointSegment([-14.0, 62.0, 3.0], duration_s=4.0, mode="linear", label="test_shadow_entry"),
                WaypointSegment([-31.5, 61.0, 2.0], duration_s=3.0, mode="decelerate", label="test_nlos_hold"),
                WaypointSegment([-12.0, 84.0, 7.0], duration_s=4.0, mode="accelerate", label="test_recovery"),
            ],
        ),
        TrajectorySpec(
            scenario_id="SCN_TEST_EAST_DESCENT",
            trajectory_id="traj_08_test_east_descent",
            split="test",
            description="Held-out test trajectory: descent into east street canyon and exit.",
            start_pos=[56.0, 82.0, 11.0],
            segments=[
                WaypointSegment([88.0, 52.0, 7.0], duration_s=4.0, mode="linear", label="test_east_approach"),
                WaypointSegment([88.5, 18.0, 2.5], duration_s=4.5, mode="decelerate", label="test_east_nlos"),
                WaypointSegment([88.5, 48.0, 6.0], duration_s=4.0, mode="accelerate", label="test_east_recovery"),
            ],
        ),
    ]
