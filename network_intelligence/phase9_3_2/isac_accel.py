"""Phase 9.3.2 Accelerated Multi-Node ISAC Observation Synthesizer (Stage B).

Batches visibility raycasts and vectorizes FSPL/SNR/noise mathematics across all
(sensor_node, truth_entity) pairs while strictly preserving observation noise
models, variances, units, timestamps, and clutter-ghost semantics.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from network_intelligence.phase8_5.geometry import (
    GeometricVisibilityKernel,
    ReflectionKernel,
    VisibilityResult,
    VisibilityStatus,
)
from network_intelligence.phase8_8.multi_node_isac import (
    MultiNodeSensorObservation,
    SensorNodeHealth,
)
from network_intelligence.phase9_3_2.fast_geometry import AcceleratedGeometryEngine
from simulation.channel_feature_extractor import C_LIGHT


class AcceleratedIsacSynthesizer:
    """Fast vectorized ISAC detection generator with exact model & schema equivalence."""

    def __init__(
        self,
        vis_kernel: Optional[GeometricVisibilityKernel] = None,
        refl_kernel: Optional[ReflectionKernel] = None,
        geom_engine: Optional[AcceleratedGeometryEngine] = None,
        freq_hz: float = 28e9,
    ) -> None:
        self.vis = vis_kernel or GeometricVisibilityKernel()
        self.refl = refl_kernel or ReflectionKernel(self.vis)
        self.geom = geom_engine or AcceleratedGeometryEngine(vis_kernel=self.vis, refl_kernel=self.refl)
        self.freq_hz = float(freq_hz)
        self._lam = C_LIGHT / self.freq_hz
        self._fspl_const = 20.0 * math.log10(4.0 * math.pi / self._lam)

    def generate_sensor_observations(
        self,
        *,
        timestamp_s: float,
        truth_entities: Sequence[Dict[str, Any]],
        sensor_nodes: Sequence[Dict[str, Any]],
        rng_seed: int = 42,
        include_clutter_ghost: bool = False,
        use_batch_geometry: bool = True,
    ) -> List[MultiNodeSensorObservation]:
        """Generate noisy multi-node ISAC observations cleanly (never copied to operational truth)."""
        active_nodes: List[Tuple[Dict[str, Any], str, Tuple[float, float, float], SensorNodeHealth]] = []
        for node in sensor_nodes:
            health = SensorNodeHealth(node.get("health", "ONLINE"))
            if health == SensorNodeHealth.OUTAGE or not node.get("sensing_capable", True):
                continue
            s_pos = (float(node["position"][0]), float(node["position"][1]), float(node["position"][2]))
            active_nodes.append((node, str(node["gnb_id"]), s_pos, health))

        if not active_nodes or not truth_entities:
            return []

        ent_parsed = [
            (
                str(ent["entity_id"]),
                (float(ent["position"][0]), float(ent["position"][1]), float(ent["position"][2])),
                tuple(float(v) for v in ent.get("velocity", (0.0, 0.0, 0.0))[:3]),
            )
            for ent in truth_entities
        ]

        # Batch visibility raycasts across ALL (active_node, entity) pairs in ONE call
        queries: List[Tuple[str, Sequence[float], str, Sequence[float]]] = []
        for _, sid, s_pos, _ in active_nodes:
            for eid, e_pos, _ in ent_parsed:
                queries.append((sid, s_pos, eid, e_pos))

        if use_batch_geometry:
            vis_results = self.geom.check_visibility_batch(queries)
        else:
            vis_results = [self.vis.check_visibility(q[0], q[1], q[2], q[3]) for q in queries]

        rng = np.random.default_rng(int(rng_seed + round(timestamp_s * 100.0)))

        # Compute exact visibility & SNR gate first so RNG draws align 1:1 with scalar ISAC
        pending: List[Tuple[str, Tuple[float, float, float], SensorNodeHealth, str, Tuple[float, float, float], Tuple[float, float, float], bool, float]] = []
        q_idx = 0
        for _, sid, s_pos, health in active_nodes:
            for eid, e_pos, e_vel in ent_parsed:
                vr = vis_results[q_idx]
                q_idx += 1
                dist_m = float(vr.path_distance_m or math.dist(s_pos, e_pos))
                is_los = vr.status == VisibilityStatus.LOS
                base_snr = 28.0 - 20.0 * math.log10(max(10.0, dist_m) / 25.0)
                if not is_los:
                    base_snr -= 16.0
                if health == SensorNodeHealth.DEGRADED:
                    base_snr -= 6.0
                if base_snr < 3.0:
                    continue
                pending.append((sid, s_pos, health, eid, e_pos, e_vel, is_los, base_snr))

        if not pending:
            return []

        unit_all = rng.normal(0.0, 1.0, size=(len(pending), 2, 3))
        obs_out: List[MultiNodeSensorObservation] = []
        ts_round = round(float(timestamp_s), 4)
        ts_tag = int(round(timestamp_s * 100))

        for idx, (sid, s_pos, health, eid, e_pos, e_vel, is_los, base_snr) in enumerate(pending):
            up = unit_all[idx, 0]
            uv = unit_all[idx, 1]
            std_xy = (0.75 if is_los else 3.2) * (1.6 if health == SensorNodeHealth.DEGRADED else 1.0)
            std_z = 0.9 if is_los else 3.5
            v_sig = 0.35 if is_los else 1.1

            obs_out.append(
                MultiNodeSensorObservation(
                    sensor_id=sid,
                    timestamp_s=ts_round,
                    observation_id=f"{sid}_{eid}_{ts_tag}",
                    measured_pos_m=(
                        round(e_pos[0] + float(up[0]) * std_xy, 4),
                        round(e_pos[1] + float(up[1]) * std_xy, 4),
                        round(max(1.0, e_pos[2] + float(up[2]) * std_z), 4),
                    ),
                    measured_vel_mps=(
                        round(e_vel[0] + float(uv[0]) * v_sig, 4),
                        round(e_vel[1] + float(uv[1]) * v_sig, 4),
                        round(e_vel[2] + float(uv[2]) * v_sig, 4),
                    ),
                    pos_cov_diag_m2=(round(std_xy ** 2, 4), round(std_xy ** 2, 4), round(std_z ** 2, 4)),
                    snr_db=round(base_snr, 2),
                    los_to_sensor=is_los,
                    sensor_health=health,
                    associated_target_hint=None,
                )
            )

            if include_clutter_ghost and is_los and sid == "gNB_primary":
                cands = self.geom.generate_reflections_fast(sid, s_pos, eid, e_pos, max_candidates=1)
                if cands:
                    rp = cands[0].reflection_point_m
                    obs_out.append(
                        MultiNodeSensorObservation(
                            sensor_id=sid,
                            timestamp_s=ts_round,
                            observation_id=f"{sid}_GHOST_{eid}_{ts_tag}",
                            measured_pos_m=(round(rp[0] - 2.0, 4), round(rp[1] - 2.0, 4), round(rp[2], 4)),
                            measured_vel_mps=(0.0, 0.0, 0.0),
                            pos_cov_diag_m2=(16.0, 16.0, 12.0),
                            snr_db=6.5,
                            los_to_sensor=False,
                            sensor_health=health,
                            associated_target_hint=None,
                        )
                    )
        return obs_out
