"""Independent target trajectory generator supporting single and multi-drone motion patterns."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from sensing.config import SensingTargetSpec
from sensing.utils.coordinate_utils import (
    cartesian_to_spherical,
    compute_radial_velocity_and_doppler,
    velocity_to_heading_rad,
)

SUPPORTED_TRAJECTORY_TYPES = (
    "stationary",
    "cv_approach",
    "cv_recession",
    "lateral_crossing",
    "diagonal_movement",
    "vertical_movement",
    "hovering_drone",
    "multiple_crossing_drones",
    "los_to_nlos_transition",
    "nlos_to_los_transition",
)


@dataclass
class MotionSegment:
    """Single target motion segment between waypoints or hover/stationary interval."""

    target_pos: List[float]
    duration_s: float
    mode: str = "linear"  # linear | hover | accelerate | decelerate
    label: str = "cruise"


@dataclass
class TargetMotionSpec:
    """Independent trajectory specification for one sensing target."""

    target_spec: SensingTargetSpec
    start_pos: List[float]
    segments: List[MotionSegment]
    trajectory_type: str


@dataclass
class MultiTargetScenarioSpec:
    """Scenario specification containing 1..K simultaneous target trajectories."""

    scenario_id: str
    trajectory_id: str
    split: str  # train | val | test
    scenario_type: str
    targets: List[TargetMotionSpec]
    description: str = ""


def sample_target_motion(
    motion: TargetMotionSpec,
    dt_s: float,
    sensor_pos: Sequence[float],
    carrier_hz: float = 28.0e9,
) -> pd.DataFrame:
    """Sample a single target's kinematics and exact world-frame spherical truth."""
    if dt_s <= 0:
        raise ValueError("dt_s must be positive.")

    positions: List[np.ndarray] = []
    timestamps: List[float] = []
    phases: List[str] = []

    cur = np.asarray(motion.start_pos, dtype=np.float64)
    t_cur = 0.0
    positions.append(cur.copy())
    timestamps.append(0.0)
    phases.append(motion.segments[0].label if motion.segments else "init")

    for seg in motion.segments:
        n_steps = max(1, int(round(seg.duration_s / dt_s)))
        target = np.asarray(seg.target_pos, dtype=np.float64)
        if seg.mode == "hover":
            for _ in range(n_steps):
                t_cur += dt_s
                positions.append(cur.copy())
                timestamps.append(t_cur)
                phases.append(seg.label)
            continue

        u = np.linspace(1.0 / n_steps, 1.0, n_steps)
        if seg.mode == "accelerate":
            s_vals = u ** 2
        elif seg.mode == "decelerate":
            s_vals = 1.0 - (1.0 - u) ** 2
        else:
            s_vals = u

        for s in s_vals:
            t_cur += dt_s
            positions.append(cur + s * (target - cur))
            timestamps.append(t_cur)
            phases.append(seg.label)
        cur = target.copy()

    pos_arr = np.vstack(positions)
    t_arr = np.asarray(timestamps, dtype=np.float64)

    vel = np.zeros_like(pos_arr)
    if len(pos_arr) > 1:
        dt_vec = np.diff(t_arr)[:, None]
        vel[1:] = np.diff(pos_arr, axis=0) / dt_vec
        # Preserve constant-velocity initial step for linear/moving starts, 0 for hover/stationary
        first_mode = motion.segments[0].mode if motion.segments else "linear"
        vel[0] = np.zeros(3) if first_mode == "hover" else vel[1]

    accel = np.zeros_like(pos_arr)
    if len(pos_arr) > 1:
        accel[1:] = np.diff(vel, axis=0) / np.diff(t_arr)[:, None]

    rows = []
    last_heading = 0.0
    for i in range(len(pos_arr)):
        p = pos_arr[i]
        v = vel[i]
        a = accel[i]
        spd = float(np.linalg.norm(v))
        last_heading = velocity_to_heading_rad(v[0], v[1], fallback=last_heading)
        rng, th_deg, ph_deg = cartesian_to_spherical(sensor_pos, p)
        v_r, f_d = compute_radial_velocity_and_doppler(sensor_pos, p, v, carrier_hz=carrier_hz)
        rows.append(
            {
                "frame_id": int(i),
                "timestamp_s": round(float(t_arr[i]), 6),
                "target_id": motion.target_spec.target_id,
                "target_model": motion.target_spec.target_model,
                "trajectory_type": motion.trajectory_type,
                "flight_phase": phases[i],
                "pos_x_m": float(p[0]),
                "pos_y_m": float(p[1]),
                "pos_z_m": float(p[2]),
                "vel_x_mps": float(v[0]),
                "vel_y_mps": float(v[1]),
                "vel_z_mps": float(v[2]),
                "accel_x_mps2": float(a[0]),
                "accel_y_mps2": float(a[1]),
                "accel_z_mps2": float(a[2]),
                "speed_mps": spd,
                "heading_rad": last_heading,
                "gt_range_m": rng,
                "gt_radial_vel_mps": v_r,
                "gt_expected_doppler_hz": f_d,
                "gt_azimuth_phi_deg": ph_deg,
                "gt_zenith_theta_deg": th_deg,
                "gt_elevation_deg": 90.0 - th_deg,
            }
        )
    return pd.DataFrame(rows)


def build_phase8_1_scenario_suite() -> List[MultiTargetScenarioSpec]:
    """Construct the initial 6-scenario Phase 8.1 dataset covering single and multi-drone motion."""
    return [
        # 1. Single-drone constant-velocity approach (train)
        MultiTargetScenarioSpec(
            scenario_id="SCN_P8_APPROACH",
            trajectory_id="p8_traj_01_single_approach",
            split="train",
            scenario_type="cv_approach",
            description="Single uav-small-size approaching gNB_primary across open plaza.",
            targets=[
                TargetMotionSpec(
                    target_spec=SensingTargetSpec("uav_01", "uav-small-size"),
                    start_pos=[48.0, 102.0, 14.0],
                    segments=[MotionSegment([22.0, 58.0, 12.0], duration_s=5.0, mode="linear", label="approach")],
                    trajectory_type="cv_approach",
                )
            ],
        ),
        # 2. Single-drone constant-velocity recession (train)
        MultiTargetScenarioSpec(
            scenario_id="SCN_P8_RECESSION",
            trajectory_id="p8_traj_02_single_recession",
            split="train",
            scenario_type="cv_recession",
            description="Single uav-large-size receding radially northeast from gNB_primary.",
            targets=[
                TargetMotionSpec(
                    target_spec=SensingTargetSpec("uav_01", "uav-large-size"),
                    start_pos=[22.0, 56.0, 10.0],
                    segments=[MotionSegment([54.0, 108.0, 16.0], duration_s=5.0, mode="linear", label="recede")],
                    trajectory_type="cv_recession",
                )
            ],
        ),
        # 3. Lateral crossing (val)
        MultiTargetScenarioSpec(
            scenario_id="SCN_P8_LATERAL_CROSS",
            trajectory_id="p8_traj_03_lateral_crossing",
            split="val",
            scenario_type="lateral_crossing",
            description="Single uav-small-size flying laterally across open Munich plaza.",
            targets=[
                TargetMotionSpec(
                    target_spec=SensingTargetSpec("uav_01", "uav-small-size"),
                    start_pos=[12.0, 88.0, 12.0],
                    segments=[MotionSegment([66.0, 74.0, 12.0], duration_s=5.0, mode="linear", label="lateral_east")],
                    trajectory_type="lateral_crossing",
                )
            ],
        ),
        # 4. Hovering + vertical climb drone (train)
        MultiTargetScenarioSpec(
            scenario_id="SCN_P8_HOVER_CLIMB",
            trajectory_id="p8_traj_04_hovering_drone",
            split="train",
            scenario_type="hovering_drone",
            description="Constant-RCS drone hovering then climbing vertically in plaza.",
            targets=[
                TargetMotionSpec(
                    target_spec=SensingTargetSpec("uav_01", "constant-rcs", sigma_m2=0.2),
                    start_pos=[34.0, 78.0, 8.0],
                    segments=[
                        MotionSegment([34.0, 78.0, 8.0], duration_s=2.5, mode="hover", label="hover_stationary"),
                        MotionSegment([34.0, 78.0, 22.0], duration_s=2.5, mode="linear", label="vertical_climb"),
                    ],
                    trajectory_type="hovering_drone",
                )
            ],
        ),
        # 5. LoS-to-NLoS transition behind Neues Rathaus (test)
        MultiTargetScenarioSpec(
            scenario_id="SCN_P8_LOS_TO_NLOS",
            trajectory_id="p8_traj_05_los_to_nlos",
            split="test",
            scenario_type="los_to_nlos_transition",
            description="uav-large-size transitioning from open plaza LoS into shadow behind Neues Rathaus.",
            targets=[
                TargetMotionSpec(
                    target_spec=SensingTargetSpec("uav_01", "uav-large-size"),
                    start_pos=[24.0, 74.0, 5.5],
                    segments=[
                        MotionSegment([-26.0, 61.5, 2.5], duration_s=5.5, mode="linear", label="enter_shadow"),
                    ],
                    trajectory_type="los_to_nlos_transition",
                )
            ],
        ),
        # 6. Multiple-drone crossing (test)
        MultiTargetScenarioSpec(
            scenario_id="SCN_P8_MULTI_CROSSING",
            trajectory_id="p8_traj_06_multi_drone_crossing",
            split="test",
            scenario_type="multiple_crossing_drones",
            description="Two crossing UAVs (uav-small-size & uav-large-size) at distinct altitudes in open plaza.",
            targets=[
                TargetMotionSpec(
                    target_spec=SensingTargetSpec("uav_01", "uav-small-size"),
                    start_pos=[18.0, 68.0, 10.0],
                    segments=[MotionSegment([56.0, 104.0, 14.0], duration_s=5.0, mode="linear", label="cross_ne")],
                    trajectory_type="multiple_crossing_drones",
                ),
                TargetMotionSpec(
                    target_spec=SensingTargetSpec("uav_02", "uav-large-size"),
                    start_pos=[56.0, 72.0, 16.0],
                    segments=[MotionSegment([18.0, 102.0, 12.0], duration_s=5.0, mode="linear", label="cross_nw")],
                    trajectory_type="multiple_crossing_drones",
                ),
            ],
        ),
    ]
