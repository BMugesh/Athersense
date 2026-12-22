"""Reproducible indoor human movement & multi-person trajectory generator."""

from __future__ import annotations

import math
from typing import List, Tuple

import numpy as np

from indoor_wifi.contracts import HumanActor, RoomLayout


def _clamp_in_room(x: float, y: float, layout: RoomLayout, margin: float = 0.5) -> Tuple[float, float]:
    return (
        max(margin, min(layout.width_m - margin, x)),
        max(margin, min(layout.depth_m - margin, y)),
    )


def generate_human_trajectory_sequence(
    *,
    layout: RoomLayout,
    scenario_type: str,
    num_steps: int,
    dt_s: float = 0.25,
    seed: int = 100,
) -> List[List[HumanActor]]:
    """Generate discrete-time ground-truth actor lists for an indoor scenario.

    Supported `scenario_type`:
    - `EMPTY_ROOM`: 0 moving actors (baseline for false-positive rate).
    - `SINGLE_PERSON_CROSSING`: 1 person walking repeatedly across primary AP-client rays.
    - `MULTI_PERSON`: 2–3 people moving simultaneously along crossing corridors.
    - `STATIONARY_PERSON`: 1 stationary person standing inside a central link corridor.
    - `SUDDEN_BLOCKAGE`: 1 person entering fast from edge and stopping in front of receiver.
    """
    rng = np.random.default_rng(seed)
    seq: List[List[HumanActor]] = []

    if scenario_type == "EMPTY_ROOM":
        return [[] for _ in range(num_steps)]

    if scenario_type == "STATIONARY_PERSON":
        bx = layout.width_m * (0.42 + float(rng.uniform(-0.08, 0.08)))
        by = layout.depth_m * (0.50 + float(rng.uniform(-0.10, 0.10)))
        for _ in range(num_steps):
            seq.append([HumanActor("HUMAN_01", _clamp_in_room(bx, by, layout), (0.0, 0.0))])
        return seq

    def _waypoint_track(
        actor_id: str,
        wps: List[Tuple[float, float]],
        speed_mps: float,
    ) -> List[HumanActor]:
        pts: List[HumanActor] = []
        pos = list(wps[0])
        wp_idx = 1
        for _ in range(num_steps):
            tx, ty = wps[wp_idx % len(wps)]
            dx, dy = tx - pos[0], ty - pos[1]
            dist = math.hypot(dx, dy)
            step = speed_mps * dt_s
            if dist <= step or dist < 1e-6:
                vx = (tx - pos[0]) / dt_s
                vy = (ty - pos[1]) / dt_s
                pos = [tx, ty]
                wp_idx += 1
            else:
                vx = speed_mps * dx / dist
                vy = speed_mps * dy / dist
                pos[0] += vx * dt_s
                pos[1] += vy * dt_s
            cx, cy = _clamp_in_room(pos[0], pos[1], layout)
            pts.append(HumanActor(actor_id, (cx, cy), (vx, vy)))
        return pts

    w, d = layout.width_m, layout.depth_m
    jitter = lambda s: float(rng.uniform(-s, s))

    if scenario_type == "SINGLE_PERSON_CROSSING":
        speed = 1.2 + float(rng.uniform(0.0, 0.5))
        wps = [
            (w * 0.25 + jitter(0.5), d * 0.18 + jitter(0.3)),
            (w * 0.38 + jitter(0.5), d * 0.82 + jitter(0.3)),
            (w * 0.68 + jitter(0.5), d * 0.78 + jitter(0.3)),
            (w * 0.62 + jitter(0.5), d * 0.20 + jitter(0.3)),
        ]
        t1 = _waypoint_track("HUMAN_01", wps, speed)
        return [[a] for a in t1]

    if scenario_type == "SUDDEN_BLOCKAGE":
        start_x, start_y = w * 0.18, d * 0.15 + jitter(0.2)
        target_x = layout.client_positions[0][1][0] * 0.72 + layout.access_points[0].position_m[0] * 0.28
        target_y = layout.client_positions[0][1][1] * 0.72 + layout.access_points[0].position_m[1] * 0.28
        pos = [start_x, start_y]
        speed = 1.9
        wait_steps = max(2, int(num_steps * 0.2))
        for k in range(num_steps):
            if k < wait_steps:
                seq.append([HumanActor("HUMAN_01", _clamp_in_room(pos[0], pos[1], layout), (0.0, 0.0))])
            else:
                dx, dy = target_x - pos[0], target_y - pos[1]
                dist = math.hypot(dx, dy)
                if dist <= speed * dt_s:
                    pos = [target_x, target_y]
                    seq.append([HumanActor("HUMAN_01", _clamp_in_room(pos[0], pos[1], layout), (0.0, 0.0))])
                else:
                    vx, vy = speed * dx / dist, speed * dy / dist
                    pos[0] += vx * dt_s
                    pos[1] += vy * dt_s
                    seq.append([HumanActor("HUMAN_01", _clamp_in_room(pos[0], pos[1], layout), (vx, vy))])
        return seq

    if scenario_type == "MULTI_PERSON":
        t1 = _waypoint_track(
            "HUMAN_01",
            [
                (w * 0.22 + jitter(0.4), d * 0.22 + jitter(0.3)),
                (w * 0.72 + jitter(0.4), d * 0.76 + jitter(0.3)),
                (w * 0.28 + jitter(0.4), d * 0.78 + jitter(0.3)),
            ],
            speed_mps=1.25 + float(rng.uniform(0.0, 0.35)),
        )
        t2 = _waypoint_track(
            "HUMAN_02",
            [
                (w * 0.78 + jitter(0.4), d * 0.20 + jitter(0.3)),
                (w * 0.35 + jitter(0.4), d * 0.55 + jitter(0.3)),
                (w * 0.80 + jitter(0.4), d * 0.72 + jitter(0.3)),
            ],
            speed_mps=1.10 + float(rng.uniform(0.0, 0.4)),
        )
        t3 = _waypoint_track(
            "HUMAN_03",
            [
                (w * 0.50 + jitter(0.4), d * 0.14 + jitter(0.3)),
                (w * 0.52 + jitter(0.4), d * 0.86 + jitter(0.3)),
            ],
            speed_mps=0.95 + float(rng.uniform(0.0, 0.3)),
        )
        return [[t1[k], t2[k], t3[k]] for k in range(num_steps)]

    raise ValueError(f"Unknown indoor scenario_type: {scenario_type}")
