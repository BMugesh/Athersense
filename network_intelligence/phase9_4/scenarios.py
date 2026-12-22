"""Phase 9.4 Comprehensive Environmental & Network Scenario Suite (D1-D8) + Dynamic 3D Obstacles.

Implements deterministic, seed-reproducible scenarios applied identically across all policies:
  D1_OPEN_ENVIRONMENT       - Open plaza LoS, low congestion
  D2_URBAN_OBSTRUCTION      - Munich 3D buildings & shadow edges
  D3_DYNAMIC_OBSTRUCTION    - Moving 3D obstacle box intersecting LoS corridors
  D4_DENSE_NETWORK          - Contested capacity bottlenecks across competing UAVs
  D5_SUDDEN_LINK_DEGRADATION- Rapid obstruction & propagation attenuation onset
  D6_GNB_OUTAGE             - Scheduled single and dual gNB outages + recovery
  D7_SENSOR_DEGRADATION     - ISAC + onboard GNSS/IMU partial dropout & clutter
  D8_COMBINED_ADVERSE       - Simultaneous urban + dynamic obstacle + dense cap + sensor/gNB faults
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry import (
    GeometricVisibilityKernel,
    ReflectionKernel,
)
from network_intelligence.phase8_5.geometry.mesh_geometry_adapter import MeshComponentStore
from network_intelligence.phase8_5.session.session_config import EntitySpec, WaypointNode
from network_intelligence.phase8_8.multi_drone_network import (
    NetworkGnbConfig,
    create_default_munich_multi_gnb_configs,
)

ALL_SCENARIOS_D1_D8: Tuple[str, ...] = (
    "D1_OPEN_ENVIRONMENT",
    "D2_URBAN_OBSTRUCTION",
    "D3_DYNAMIC_OBSTRUCTION",
    "D4_DENSE_NETWORK",
    "D5_SUDDEN_LINK_DEGRADATION",
    "D6_GNB_OUTAGE",
    "D7_SENSOR_DEGRADATION",
    "D8_COMBINED_ADVERSE",
)


@dataclass(frozen=True)
class DynamicBoxObstacle:
    """Axis-aligned 3D dynamic obstacle box active over a tick range."""

    obstacle_id: str
    center_start_m: Tuple[float, float, float]
    center_end_m: Tuple[float, float, float]
    half_extents_m: Tuple[float, float, float]
    start_tick: int
    end_tick: int

    def bounds_at_tick(self, tick: int) -> Optional[Tuple[np.ndarray, np.ndarray]]:
        if tick < self.start_tick or tick > self.end_tick:
            return None
        span = max(1, self.end_tick - self.start_tick)
        alpha = min(1.0, max(0.0, float(tick - self.start_tick) / float(span)))
        c0 = np.asarray(self.center_start_m, dtype=np.float64)
        c1 = np.asarray(self.center_end_m, dtype=np.float64)
        c = c0 + alpha * (c1 - c0)
        he = np.asarray(self.half_extents_m, dtype=np.float64)
        return c - he, c + he


def _box_to_triangles(bmin: np.ndarray, bmax: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Convert an AABB [bmin, bmax] to 12 watertight triangles (v0, e1, e2)."""
    x0, y0, z0 = float(bmin[0]), float(bmin[1]), float(bmin[2])
    x1, y1, z1 = float(bmax[0]), float(bmax[1]), float(bmax[2])
    verts = np.array(
        [
            [x0, y0, z0],  # 0
            [x1, y0, z0],  # 1
            [x1, y1, z0],  # 2
            [x0, y1, z0],  # 3
            [x0, y0, z1],  # 4
            [x1, y0, z1],  # 5
            [x1, y1, z1],  # 6
            [x0, y1, z1],  # 7
        ],
        dtype=np.float64,
    )
    tris = (
        (0, 1, 2), (0, 2, 3),  # bottom
        (4, 5, 6), (4, 6, 7),  # top
        (0, 1, 5), (0, 5, 4),  # south
        (2, 3, 7), (2, 7, 6),  # north
        (0, 3, 7), (0, 7, 4),  # west
        (1, 2, 6), (1, 6, 5),  # east
    )
    v0 = np.array([verts[a] for a, _, _ in tris], dtype=np.float64)
    v1 = np.array([verts[b] for _, b, _ in tris], dtype=np.float64)
    v2 = np.array([verts[c] for _, _, c in tris], dtype=np.float64)
    return v0, v1 - v0, v2 - v0


class DynamicObstacleVisibilityKernel(GeometricVisibilityKernel):
    """3D visibility kernel combining static Munich geometry + moving dynamic obstacles.

    Maintains MeshComponentStore compatibility so AcceleratedGeometryEngine and ReflectionKernel
    automatically invalidate stale caches via `geometry_version` and vectorize moving blockers.
    """

    def __init__(self, base_vis: GeometricVisibilityKernel) -> None:
        self._base_model = base_vis.model
        self._base_version = base_vis.geometry_version
        self._base_ms: Optional[MeshComponentStore] = getattr(base_vis.model, "mesh_store", None)
        self.model = copy.copy(self._base_model)
        self._dyn_version_suffix = "static"
        if self._base_ms is not None:
            # Shallow clone MeshComponentStore arrays for safe dynamic mutation without touching base_vis
            self._base_tri_count_orig = self._base_ms.num_triangles
            self._base_comp_count_orig = self._base_ms.num_components
        else:
            self._base_tri_count_orig = 0
            self._base_comp_count_orig = 0
        self.active_obstacles: Dict[str, Tuple[Tuple[float, float, float], Tuple[float, float, float]]] = {}

    @property
    def geometry_version(self) -> str:
        return f"{self._base_version}|{self._dyn_version_suffix}"

    def set_obstacles(self, tick: int, obstacles: Sequence[DynamicBoxObstacle]) -> None:
        active: List[Tuple[str, np.ndarray, np.ndarray]] = []
        sig_parts: List[str] = []
        self.active_obstacles = {}
        for ob in obstacles:
            b = ob.bounds_at_tick(tick)
            if b is not None:
                bmin, bmax = b
                active.append((ob.obstacle_id, bmin, bmax))
                bmin_t = (round(float(bmin[0]), 2), round(float(bmin[1]), 2), round(float(bmin[2]), 2))
                bmax_t = (round(float(bmax[0]), 2), round(float(bmax[1]), 2), round(float(bmax[2]), 2))
                self.active_obstacles[ob.obstacle_id] = (bmin_t, bmax_t)
                sig_parts.append(f"{ob.obstacle_id}:{bmin_t}:{bmax_t}")

        if not active:
            if self._dyn_version_suffix != "static":
                self._dyn_version_suffix = "static"
                self.model = copy.copy(self._base_model)
                self.model.mesh_store = self._base_ms
                self.model.geometry_version = self.geometry_version
            return

        self._dyn_version_suffix = "dyn:" + "|".join(sig_parts)
        if self._base_ms is None:
            return

        ms = self._base_ms
        n_obs = len(active)
        extra_cids = np.array([f"{oid}#c0" for oid, _, _ in active], dtype=ms.comp_ids.dtype)
        extra_bids = np.array([oid for oid, _, _ in active], dtype=ms.building_ids.dtype)
        extra_min = np.array([bmin for _, bmin, _ in active], dtype=np.float64)
        extra_max = np.array([bmax for _, _, bmax in active], dtype=np.float64)

        tri_starts = np.array([ms.num_triangles + 12 * i for i in range(n_obs)], dtype=np.int64)
        tri_counts = np.full(n_obs, 12, dtype=np.int64)

        v0_list, e1_list, e2_list = [], [], []
        for _, bmin, bmax in active:
            v0_b, e1_b, e2_b = _box_to_triangles(bmin, bmax)
            v0_list.append(v0_b)
            e1_list.append(e1_b)
            e2_list.append(e2_b)

        new_ms = MeshComponentStore(
            comp_ids=np.concatenate([ms.comp_ids, extra_cids]),
            building_ids=np.concatenate([ms.building_ids, extra_bids]),
            comp_min_xyz=np.vstack([ms.comp_min_xyz, extra_min]),
            comp_max_xyz=np.vstack([ms.comp_max_xyz, extra_max]),
            comp_tri_start=np.concatenate([ms.comp_tri_start, tri_starts]),
            comp_tri_count=np.concatenate([ms.comp_tri_count, tri_counts]),
            tri_v0=np.vstack([ms.tri_v0] + v0_list),
            tri_e1=np.vstack([ms.tri_e1] + e1_list),
            tri_e2=np.vstack([ms.tri_e2] + e2_list),
            geometry_version=self.geometry_version,
        )
        m_copy = copy.copy(self._base_model)
        m_copy.mesh_store = new_ms
        m_copy.geometry_version = self.geometry_version
        self.model = m_copy


@dataclass(frozen=True)
class Phase94ScenarioSpec:
    scenario_id: str
    fleet_size: int
    seed: int
    steps: int
    dt_s: float
    uav_specs: Tuple[EntitySpec, ...]
    gnb_configs: Tuple[Dict[str, Any], ...]
    dynamic_obstacles: Tuple[DynamicBoxObstacle, ...]
    # Map tick -> List[(gnb_idx, health_str, available_bool)]
    gnb_schedule: Dict[int, Tuple[Tuple[int, str, bool], ...]]
    # Map tick -> Set[uav_id] experiencing GNSS/IMU & nearby ISAC suppression
    sensor_dropout_schedule: Dict[int, Tuple[str, ...]]
    # Optional propagation attenuation (dB loss applied equally in sim link est & truth eval) on specific gnb_idx
    channel_shadow_db: Dict[int, Dict[int, float]]
    clutter_ghost_interval: int
    outage_threshold_db: float = 0.0
    degradation_threshold_db: float = 10.0


def _build_open_uav_specs(fleet_size: int, rng: np.random.Generator) -> List[EntitySpec]:
    specs: List[EntitySpec] = []
    for i in range(fleet_size):
        ox = float(rng.uniform(-2.0, 2.0))
        oy = float(rng.uniform(-2.0, 2.0))
        x0 = 4.0 + (i % 3) * 8.0 + ox
        y0 = 66.0 + (i // 3) * 5.0 + oy
        z0 = 17.0 + (i % 4) * 1.5
        specs.append(
            EntitySpec(
                f"UAV_{i+1:02d}",
                "uav",
                (x0, y0, z0),
                (WaypointNode((x0 + 6.0, y0 + 6.0, z0), duration_s=5.0, mode="linear", label="cruise"),),
            )
        )
    return specs


def _build_urban_uav_specs(fleet_size: int, rng: np.random.Generator) -> List[EntitySpec]:
    templates = [
        ((12.0, 74.0, 11.0), ((-28.0, 62.0, 11.0), (28.0, 84.0, 15.0)), (3.0, 3.0)),
        ((-28.0, 48.0, 21.0), ((38.0, 62.0, 21.0), (18.0, 96.0, 19.0)), (3.5, 2.5)),
        ((42.0, 90.0, 16.0), ((4.0, 52.0, 17.0), (-24.0, 86.0, 15.0)), (3.5, 2.5)),
        ((4.0, 82.0, 14.0), ((50.0, 70.0, 14.0), (8.0, 48.0, 14.0)), (3.0, 3.0)),
        ((-18.0, 92.0, 18.0), ((26.0, 58.0, 15.0), (-12.0, 72.0, 18.0)), (3.5, 2.5)),
        ((28.0, 52.0, 12.0), ((-10.0, 86.0, 14.0), (36.0, 84.0, 16.0)), (3.0, 3.0)),
        ((18.0, 66.0, 13.0), ((-16.0, 56.0, 13.0), (24.0, 78.0, 14.0)), (3.0, 3.0)),
        ((-10.0, 54.0, 16.0), ((34.0, 78.0, 16.0), (6.0, 88.0, 16.0)), (3.5, 2.5)),
        ((34.0, 74.0, 19.0), ((-8.0, 78.0, 17.0), (30.0, 60.0, 18.0)), (3.0, 3.0)),
        ((2.0, 62.0, 15.0), ((44.0, 82.0, 15.0), (14.0, 70.0, 15.0)), (3.5, 2.5)),
    ]
    out: List[EntitySpec] = []
    for i in range(fleet_size):
        start, (wp1, wp2), (d1, d2) = templates[i]
        jitter = rng.uniform(-1.5, 1.5, size=2)
        s_pos = (start[0] + float(jitter[0]), start[1] + float(jitter[1]), start[2])
        out.append(
            EntitySpec(
                f"UAV_{i+1:02d}",
                "uav",
                s_pos,
                (
                    WaypointNode((wp1[0] + float(jitter[0]), wp1[1] + float(jitter[1]), wp1[2]), duration_s=d1, mode="linear", label="seg1"),
                    WaypointNode((wp2[0] + float(jitter[0]), wp2[1] + float(jitter[1]), wp2[2]), duration_s=d2, mode="linear", label="seg2"),
                ),
            )
        )
    return out


def _build_gnbs_for_scenario(scenario_id: str, fleet_size: int) -> List[Dict[str, Any]]:
    base = [g.to_dict() for g in create_default_munich_multi_gnb_configs()]
    if fleet_size > 6 or scenario_id == "D4_DENSE_NETWORK":
        # Add 2 metropolitan sector towers so capacity contention stays challenging yet feasible for larger fleets
        if fleet_size > 6:
            base.append(NetworkGnbConfig("gNB_north", (14.0, 118.0, 30.0), (14.0, 74.0, 14.0), tx_power_dbm=30.0, max_drones=2).to_dict())
            base.append(NetworkGnbConfig("gNB_west", (-54.0, 74.0, 30.0), (10.0, 74.0, 14.0), tx_power_dbm=30.0, max_drones=2).to_dict())

    if scenario_id == "D1_OPEN_ENVIRONMENT":
        for g in base:
            g["max_drones"] = max(4, fleet_size)
    elif scenario_id == "D4_DENSE_NETWORK":
        # Tight bottleneck on primary/backup while keeping feasible aggregate capacity = N
        if fleet_size <= 4:
            # Make gNB_primary capacity 1 so overloaded greedy/reactive crowd primary
            base[0]["max_drones"] = 1
            base[1]["max_drones"] = 2
            base[2]["max_drones"] = max(1, fleet_size - 2)
        else:
            for idx, g in enumerate(base):
                g["max_drones"] = 1 if idx == 0 else max(2, (fleet_size + len(base) - 2) // (len(base) - 1))
    return base


def build_scenario_spec(
    scenario_id: str,
    *,
    fleet_size: int,
    seed: int,
    steps: int = 20,
    dt_s: float = 0.25,
) -> Phase94ScenarioSpec:
    if scenario_id not in ALL_SCENARIOS_D1_D8:
        raise ValueError(f"Unknown Phase 9.4 scenario '{scenario_id}'. Expected one of {ALL_SCENARIOS_D1_D8}")

    rng = np.random.default_rng(int(seed) * 131 + 17)
    gnbs = _build_gnbs_for_scenario(scenario_id, fleet_size)
    dyn_obs: List[DynamicBoxObstacle] = []
    gnb_sched: Dict[int, Tuple[Tuple[int, str, bool], ...]] = {}
    sensor_sched: Dict[int, Tuple[str, ...]] = {}
    shadow_db: Dict[int, Dict[int, float]] = {}
    clutter_interval = 5

    if scenario_id == "D1_OPEN_ENVIRONMENT":
        specs = _build_open_uav_specs(fleet_size, rng)
        clutter_interval = 0
    elif scenario_id == "D2_URBAN_OBSTRUCTION":
        specs = _build_urban_uav_specs(fleet_size, rng)
    elif scenario_id == "D3_DYNAMIC_OBSTRUCTION":
        # Plaza UAVs communicating with gNB_primary while a tall dynamic obstacle sweeps across gNB_primary LoS corridor
        specs = _build_open_uav_specs(fleet_size, rng)
        dyn_obs.append(
            DynamicBoxObstacle(
                obstacle_id="DYN_SHUTTER_01",
                center_start_m=(24.0, 56.0, 14.0),
                center_end_m=(12.0, 69.5, 14.0),
                half_extents_m=(4.0, 2.5, 16.0),
                start_tick=5,
                end_tick=15,
            )
        )
    elif scenario_id == "D4_DENSE_NETWORK":
        specs = _build_urban_uav_specs(fleet_size, rng)
    elif scenario_id == "D5_SUDDEN_LINK_DEGRADATION":
        # Approaching 3D blocker closing toward gNB_primary corridor from tick 2 -> sudden NLOS impact by tick 8
        specs = _build_open_uav_specs(fleet_size, rng)
        dyn_obs.append(
            DynamicBoxObstacle(
                obstacle_id="DYN_SUDDEN_BLOCKER",
                center_start_m=(28.0, 50.0, 14.0),
                center_end_m=(8.5, 72.5, 14.0),
                half_extents_m=(5.5, 5.5, 18.0),
                start_tick=2,
                end_tick=14,
            )
        )
    elif scenario_id == "D6_GNB_OUTAGE":
        specs = _build_urban_uav_specs(fleet_size, rng)
        out_t1 = max(5, steps // 3)
        out_t2 = min(steps - 4, out_t1 + 5)
        gnb_sched[out_t1] = ((0, "OUTAGE", False),)
        if out_t1 + 2 < out_t2 and len(gnbs) >= 3:
            gnb_sched[out_t1 + 2] = ((2, "OUTAGE", False),)
        gnb_sched[out_t2] = tuple((gi, "ONLINE", True) for gi in range(len(gnbs)))
    elif scenario_id == "D7_SENSOR_DEGRADATION":
        specs = _build_urban_uav_specs(fleet_size, rng)
        drop_uavs = tuple(s.entity_id for i, s in enumerate(specs) if i % 2 == 0)
        for t in range(6, min(steps, 13)):
            sensor_sched[t] = drop_uavs
        clutter_interval = 3
    else:  # D8_COMBINED_ADVERSE
        specs = _build_urban_uav_specs(fleet_size, rng)
        dyn_obs.append(
            DynamicBoxObstacle(
                obstacle_id="DYN_ADV_SHIELD",
                center_start_m=(16.0, 58.0, 14.0),
                center_end_m=(9.0, 73.0, 14.0),
                half_extents_m=(5.0, 5.0, 16.0),
                start_tick=5,
                end_tick=14,
            )
        )
        drop_uavs = tuple(s.entity_id for i, s in enumerate(specs) if i % 2 == 0)
        for t in range(7, min(steps, 12)):
            sensor_sched[t] = drop_uavs
        out_start = min(steps - 5, 11)
        out_end = min(steps - 1, out_start + 4)
        gnb_sched[out_start] = ((0, "OUTAGE", False),)
        gnb_sched[out_end] = ((0, "ONLINE", True),)
        # Constrain primary capacity moderately across adverse scenario
        gnbs[0]["max_drones"] = 1 if fleet_size <= 4 else 2
        clutter_interval = 4

    return Phase94ScenarioSpec(
        scenario_id=scenario_id,
        fleet_size=fleet_size,
        seed=int(seed),
        steps=int(steps),
        dt_s=float(dt_s),
        uav_specs=tuple(specs),
        gnb_configs=tuple(gnbs),
        dynamic_obstacles=tuple(dyn_obs),
        gnb_schedule=gnb_sched,
        sensor_dropout_schedule=sensor_sched,
        channel_shadow_db=shadow_db,
        clutter_ghost_interval=clutter_interval,
    )
