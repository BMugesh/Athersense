"""Reproducible indoor human movement & multi-person trajectory generator."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

import numpy as np

from indoor_wifi.contracts import HumanActor, IndoorObstacle, RoomLayout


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

    if scenario_type == "DOOR_OBSTRUCTION":
        # One person walking through the doorway corridor; paired with dynamic door/partition obstacle schedule.
        wps = [
            (w * 0.20 + jitter(0.3), d * 0.28 + jitter(0.25)),
            (w * 0.48 + jitter(0.2), d * 0.72 + jitter(0.25)),
            (w * 0.78 + jitter(0.3), d * 0.32 + jitter(0.25)),
            (w * 0.45 + jitter(0.2), d * 0.24 + jitter(0.2)),
        ]
        t1 = _waypoint_track("HUMAN_01", wps, speed_mps=1.15 + float(rng.uniform(0.0, 0.25)))
        return [[a] for a in t1]

    if scenario_type == "AP_DEGRADATION":
        # Single crossing subject paired with scheduled primary AP transmit-power drop / outage.
        wps = [
            (w * 0.26 + jitter(0.4), d * 0.20 + jitter(0.3)),
            (w * 0.58 + jitter(0.4), d * 0.80 + jitter(0.3)),
            (w * 0.74 + jitter(0.4), d * 0.24 + jitter(0.3)),
        ]
        t1 = _waypoint_track("HUMAN_01", wps, speed_mps=1.20 + float(rng.uniform(0.0, 0.3)))
        return [[a] for a in t1]

    if scenario_type == "DENSE_OCCUPANCY":
        # Five simultaneous moving subjects across intersecting indoor paths.
        tracks = [
            _waypoint_track(
                "HUMAN_01",
                [(w * 0.18, d * 0.22), (w * 0.82, d * 0.78), (w * 0.22, d * 0.76)],
                speed_mps=1.35 + float(rng.uniform(0.0, 0.25)),
            ),
            _waypoint_track(
                "HUMAN_02",
                [(w * 0.80, d * 0.18), (w * 0.25, d * 0.62), (w * 0.76, d * 0.78)],
                speed_mps=1.15 + float(rng.uniform(0.0, 0.25)),
            ),
            _waypoint_track(
                "HUMAN_03",
                [(w * 0.50, d * 0.12), (w * 0.52, d * 0.88)],
                speed_mps=1.05 + float(rng.uniform(0.0, 0.20)),
            ),
            _waypoint_track(
                "HUMAN_04",
                [(w * 0.16, d * 0.50), (w * 0.84, d * 0.48), (w * 0.32, d * 0.25)],
                speed_mps=1.40 + float(rng.uniform(0.0, 0.25)),
            ),
            _waypoint_track(
                "HUMAN_05",
                [(w * 0.68, d * 0.84), (w * 0.30, d * 0.18), (w * 0.74, d * 0.38)],
                speed_mps=0.95 + float(rng.uniform(0.0, 0.30)),
            ),
        ]
        return [[tr[k] for tr in tracks] for k in range(num_steps)]

    raise ValueError(f"Unknown indoor scenario_type: {scenario_type}")


def generate_dynamic_obstacles_sequence(
    *,
    layout: RoomLayout,
    scenario_type: str,
    num_steps: int,
) -> List[List[IndoorObstacle]]:
    """Return per-tick dynamic wall/door obstacles for scenarios that include moving partitions."""
    if scenario_type != "DOOR_OBSTRUCTION":
        return [[] for _ in range(num_steps)]
    w, d = layout.width_m, layout.depth_m
    out: List[List[IndoorObstacle]] = []
    # Sliding steel/concrete security door closes smoothly across the primary room corridor mid-episode.
    start_k = max(2, int(num_steps * 0.25))
    end_k = max(start_k + 4, int(num_steps * 0.75))
    for k in range(num_steps):
        if start_k <= k <= end_k:
            # Interpolate door closure (0 -> 1 -> 0)
            mid = 0.5 * (start_k + end_k)
            half = max(1.0, 0.5 * (end_k - start_k))
            phase = 1.0 - abs(k - mid) / half
            closure = min(1.0, max(0.25, phase * 1.35))
            door_x = w * 0.36
            door_len = d * 0.58 * closure
            y0 = d * 0.18
            out.append(
                [
                    IndoorObstacle(
                        obstacle_id="DYN_DOOR_01",
                        x_min=door_x - 0.15,
                        y_min=y0,
                        x_max=door_x + 0.15,
                        y_max=min(d - 0.2, y0 + door_len),
                        material="metal_rack",
                        height_m=2.4,
                        is_dynamic=True,
                    )
                ]
            )
        else:
            out.append([])
    return out


def generate_ap_schedule(
    *,
    layout: RoomLayout,
    scenario_type: str,
    num_steps: int,
) -> Tuple[List[Dict[str, float]], List[Dict[str, bool]]]:
    """Return per-tick `(tx_power_offsets_db, availability_overrides)` for AP degradation scenarios."""
    if scenario_type != "AP_DEGRADATION" or not layout.access_points:
        return [{} for _ in range(num_steps)], [{} for _ in range(num_steps)]
    primary_id = layout.access_points[0].ap_id
    offsets: List[Dict[str, float]] = []
    avails: List[Dict[str, bool]] = []
    deg_start = max(2, int(num_steps * 0.25))
    out_start = max(deg_start + 3, int(num_steps * 0.45))
    out_end = max(out_start + 3, int(num_steps * 0.68))
    deg_end = max(out_end + 2, int(num_steps * 0.85))
    for k in range(num_steps):
        if out_start <= k <= out_end:
            offsets.append({primary_id: -35.0})
            avails.append({primary_id: False})
        elif deg_start <= k <= deg_end:
            offsets.append({primary_id: -18.0})
            avails.append({primary_id: True})
        else:
            offsets.append({})
            avails.append({})
    return offsets, avails
