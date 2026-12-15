"""Dual-node Monostatic + Bistatic ISAC simulator using Sionna RT 2.2.1 RCSSolver."""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import sionna.rt as rt
from sionna.rt.rcs import RCSSolver

from sensing.bistatic.bistatic_config import BistaticConfig
from sensing.bistatic.bistatic_observation_models import DualNodeFrameObservation
from sensing.config import SensingTargetSpec
from sensing.ground_truth.visibility_checker import VisibilityChecker
from sensing.observation_models import SensingFrameObservation, SensingPathRecord
from sensing.target_manager import TargetManager
from simulation.scene_utils import load_munich_scene

logger = logging.getLogger(__name__)


class DualNodeIsacSimulator:
    """Simulates gNB_primary (TX + monostatic RX) and gNB_backup (bistatic RX) in one RCSSolver pass."""

    def __init__(self, config: BistaticConfig) -> None:
        self.config = config
        self.target_manager = TargetManager()
        self._scene: Optional[rt.Scene] = None
        self._rcs_solver: Optional[RCSSolver] = None
        self._vis_checker: Optional[VisibilityChecker] = None
        self._scene_loads_count: int = 0
        self._cold_init_s: float = 0.0
        # Per-receiver cached clutter: {rx_idx: (count, delays_s, coeffs)}
        self._clutter_cache: Dict[int, tuple] = {}

    @property
    def scene_loads_count(self) -> int:
        return self._scene_loads_count

    @property
    def is_initialized(self) -> bool:
        return self._scene is not None

    def initialize_scene(
        self,
        target_specs: List[SensingTargetSpec],
        initial_positions: Dict[str, Sequence[float]],
        initial_velocities: Dict[str, Sequence[float]],
    ) -> float:
        t0 = time.perf_counter()
        base = self.config.base_config
        tx_g = self.config.tx_gnb
        m_rx_g = self.config.mono_rx_gnb
        b_rx_g = self.config.bistatic_rx_gnb

        scene = load_munich_scene(
            frequency_hz=self.config.waveform.carrier_frequency_hz,
            merge_shapes=base.merge_shapes,
        )
        scene.tx_array = rt.PlanarArray(
            num_rows=tx_g.array_rows, num_cols=tx_g.array_cols,
            vertical_spacing=0.5, horizontal_spacing=0.5,
            pattern=tx_g.pattern, polarization=tx_g.polarization,
        )
        scene.rx_array = rt.PlanarArray(
            num_rows=m_rx_g.array_rows, num_cols=m_rx_g.array_cols,
            vertical_spacing=0.5, horizontal_spacing=0.5,
            pattern=m_rx_g.pattern, polarization=m_rx_g.polarization,
        )

        tx = rt.Transmitter(name=f"{tx_g.gnb_id}_tx", position=tx_g.position)
        rx_mono = rt.Receiver(name=f"{m_rx_g.gnb_id}_mono_rx", position=m_rx_g.position)
        rx_bi = rt.Receiver(name=f"{b_rx_g.gnb_id}_bi_rx", position=b_rx_g.position)
        scene.add(tx)
        scene.add(rx_mono)
        scene.add(rx_bi)
        tx.look_at(tx_g.look_at)
        rx_mono.look_at(m_rx_g.look_at)
        rx_bi.look_at(b_rx_g.look_at)

        self.target_manager.clear()
        self.target_manager.register_targets(
            specs=target_specs,
            initial_positions=initial_positions,
            initial_velocities=initial_velocities,
            scene=scene,
        )

        # Cache static clutter for both receivers once before stepping
        if self.config.solver.include_static_clutter:
            ps = rt.PathSolver(deterministic=True)
            p_bg = ps(
                scene=scene,
                max_depth=self.config.solver.clutter_max_depth,
                samples_per_src=self.config.solver.clutter_samples_per_src,
                max_num_paths_per_src=100000,
                los=True, specular_reflection=True,
                diffuse_reflection=False, refraction=False, diffraction=False,
                synthetic_array=self.config.solver.synthetic_array,
                seed=self.config.solver.seed,
            )
            a_bg, tau_bg = p_bg.cir(normalize_delays=False, out_type="numpy")
            v_bg = np.asarray(p_bg.valid.numpy(), dtype=bool)
            n_ant = m_rx_g.array_rows * m_rx_g.array_cols
            for rx_idx in (0, 1):
                idx_bg = np.where(v_bg[rx_idx, 0, :])[0]
                cnt = int(len(idx_bg))
                if cnt > 0:
                    c_arr = np.asarray(a_bg[rx_idx, :, 0, :, idx_bg, 0], dtype=np.complex64)
                    if c_arr.ndim == 3 and c_arr.shape[0] == cnt:
                        c_arr = np.transpose(c_arr, (1, 2, 0))
                    d_arr = np.asarray(tau_bg[rx_idx, 0, idx_bg], dtype=np.float64)
                else:
                    c_arr = np.zeros((n_ant, n_ant, 0), dtype=np.complex64)
                    d_arr = np.zeros((0,), dtype=np.float64)
                self._clutter_cache[rx_idx] = (cnt, d_arr, c_arr)
        else:
            n_ant = m_rx_g.array_rows * m_rx_g.array_cols
            for rx_idx in (0, 1):
                self._clutter_cache[rx_idx] = (0, np.zeros(0), np.zeros((n_ant, n_ant, 0), dtype=np.complex64))

        self._scene = scene
        self._rcs_solver = RCSSolver()
        self._vis_checker = VisibilityChecker(scene=load_munich_scene(self.config.waveform.carrier_frequency_hz, False))
        self._scene_loads_count += 1
        self._cold_init_s = time.perf_counter() - t0
        logger.info("DualNodeIsacSimulator initialized in %.2fs", self._cold_init_s)
        return self._cold_init_s

    def reset_targets(
        self,
        target_specs: List[SensingTargetSpec],
        initial_positions: Dict[str, Sequence[float]],
        initial_velocities: Dict[str, Sequence[float]],
    ) -> None:
        if self._scene is None:
            self.initialize_scene(target_specs, initial_positions, initial_velocities)
            return
        old_ids = list(self._scene.sensing_targets.keys())
        if old_ids:
            self._scene.remove(old_ids)
        for tid in old_ids:
            mat_name = f"{tid}-material"
            if mat_name in self._scene.radio_materials and not self._scene.radio_materials[mat_name].is_used:
                self._scene.remove(mat_name)
        self.target_manager.clear()
        self.target_manager.register_targets(
            specs=target_specs,
            initial_positions=initial_positions,
            initial_velocities=initial_velocities,
            scene=self._scene,
        )

    def check_dual_leg_visibility(self, target_positions: np.ndarray) -> List[Dict[str, Any]]:
        """Independently check TX->target, target->mono_RX, and target->bistatic_RX geometric LoS."""
        if self._vis_checker is None:
            self._vis_checker = VisibilityChecker(frequency_hz=self.config.waveform.carrier_frequency_hz)
        tx_vis = self._vis_checker.check_visibility_batch(self.config.tx_gnb.position, target_positions)
        bi_vis = self._vis_checker.check_visibility_batch(self.config.bistatic_rx_gnb.position, target_positions)
        out = []
        for t_v, b_v in zip(tx_vis, bi_vis):
            tx_ok = bool(t_v["gt_los_visible"])
            rx_ok = bool(b_v["gt_los_visible"])
            out.append(
                {
                    "gt_tx_los_visible": tx_ok,
                    "gt_mono_los_visible": tx_ok,
                    "gt_backup_rx_los_visible": rx_ok,
                    "gt_bistatic_direct_visible": tx_ok and rx_ok,
                }
            )
        return out

    def _extract_rx_observation(
        self,
        rx_idx: int,
        node_id: str,
        node_pos: Sequence[float],
        frame_id: int,
        timestamp_s: float,
        a_cir: np.ndarray,
        tau_cir: np.ndarray,
        valid_mask: np.ndarray,
        dopplers: np.ndarray,
        theta_r_deg: np.ndarray,
        phi_r_deg: np.ndarray,
        theta_t_deg: np.ndarray,
        phi_t_deg: np.ndarray,
        interactions: np.ndarray,
        objects: np.ndarray,
        elapsed_s: float,
    ) -> SensingFrameObservation:
        valid_indices = np.where(valid_mask[rx_idx, 0, :])[0]
        n_rx_ant = int(a_cir.shape[1])
        n_tx_ant = int(a_cir.shape[3])

        records: List[SensingPathRecord] = []
        valid_coeffs = np.zeros((n_rx_ant, n_tx_ant, len(valid_indices)), dtype=np.complex64)
        valid_delays = np.zeros((len(valid_indices),), dtype=np.float64)
        valid_dopplers = np.zeros((len(valid_indices),), dtype=np.float64)
        valid_theta_r = np.zeros((len(valid_indices),), dtype=np.float64)
        valid_phi_r = np.zeros((len(valid_indices),), dtype=np.float64)

        for out_k, p_idx in enumerate(valid_indices):
            coeffs_p = np.asarray(a_cir[rx_idx, :, 0, :, p_idx, 0], dtype=np.complex64)
            valid_coeffs[:, :, out_k] = coeffs_p
            valid_delays[out_k] = float(tau_cir[rx_idx, 0, p_idx])
            valid_dopplers[out_k] = float(dopplers[rx_idx, 0, p_idx])
            valid_theta_r[out_k] = float(theta_r_deg[rx_idx, 0, p_idx])
            valid_phi_r[out_k] = float(phi_r_deg[rx_idx, 0, p_idx])

            chain = [
                int(interactions[d, rx_idx, 0, p_idx])
                for d in range(interactions.shape[0])
                if int(interactions[d, rx_idx, 0, p_idx]) != 0
            ]
            sensing_bounces = [
                int(objects[d, rx_idx, 0, p_idx])
                for d in range(interactions.shape[0])
                if int(interactions[d, rx_idx, 0, p_idx]) == 16
            ]
            prov_id = (
                self.target_manager.get_target_id_by_scene_index(sensing_bounces[0])
                if len(sensing_bounces) == 1
                else None
            )
            records.append(
                SensingPathRecord(
                    path_index=int(p_idx),
                    delay_s=float(tau_cir[rx_idx, 0, p_idx]),
                    doppler_hz=float(dopplers[rx_idx, 0, p_idx]),
                    theta_r_deg=float(theta_r_deg[rx_idx, 0, p_idx]),
                    phi_r_deg=float(phi_r_deg[rx_idx, 0, p_idx]),
                    theta_t_deg=float(theta_t_deg[rx_idx, 0, p_idx]),
                    phi_t_deg=float(phi_t_deg[rx_idx, 0, p_idx]),
                    interaction_chain=chain,
                    iso_complex_coeff=complex(coeffs_p[0, 0]),
                    total_ant_power=float(np.sum(np.abs(coeffs_p) ** 2)),
                    provenance_target_id=prov_id,
                )
            )

        c_cnt, c_del, c_coeff = self._clutter_cache[rx_idx]
        return SensingFrameObservation(
            frame_id=int(frame_id),
            timestamp_s=float(timestamp_s),
            sensing_node_id=node_id,
            sensing_node_pos=list(node_pos),
            carrier_frequency_hz=float(self.config.waveform.carrier_frequency_hz),
            num_tx_ant=n_tx_ant,
            num_rx_ant=n_rx_ant,
            num_valid_paths=len(records),
            paths=records,
            cir_ant_coeffs=valid_coeffs,
            path_delays_s=valid_delays,
            path_dopplers_hz=valid_dopplers,
            path_theta_r_deg=valid_theta_r,
            path_phi_r_deg=valid_phi_r,
            clutter_path_count=c_cnt,
            clutter_delays_s=c_del,
            clutter_cir_ant_coeffs=c_coeff,
            target_models_metadata={
                tid: self.target_manager.get_target(tid).spec.target_model
                for tid in self.target_manager.target_ids
            },
            solver_elapsed_s=round(elapsed_s, 4),
        )

    def step(
        self,
        frame_id: int,
        timestamp_s: float,
        positions: Dict[str, Sequence[float]],
        velocities: Dict[str, Sequence[float]],
    ) -> DualNodeFrameObservation:
        if self._scene is None or self._rcs_solver is None:
            raise RuntimeError("Call initialize_scene() before step().")

        t0 = time.perf_counter()
        self.target_manager.update_all(positions, velocities)
        slv = self.config.solver
        paths = self._rcs_solver(
            scene=self._scene,
            max_depth=slv.max_depth,
            samples_per_sp=slv.samples_per_sp,
            buffer_size_per_sp=slv.buffer_size_per_sp,
            synthetic_array=slv.synthetic_array,
            los=slv.los,
            specular_reflection=slv.specular_reflection,
            refraction=slv.refraction,
            seed=slv.seed + int(frame_id),
        )

        a_cir, tau_cir = paths.cir(normalize_delays=False, out_type="numpy")
        valid_mask = np.asarray(paths.valid.numpy(), dtype=bool)
        dopplers = np.asarray(paths.doppler.numpy(), dtype=np.float64)
        theta_r_deg = np.rad2deg(np.asarray(paths.theta_r.numpy(), dtype=np.float64))
        phi_r_deg = np.rad2deg(np.asarray(paths.phi_r.numpy(), dtype=np.float64))
        theta_t_deg = np.rad2deg(np.asarray(paths.theta_t.numpy(), dtype=np.float64))
        phi_t_deg = np.rad2deg(np.asarray(paths.phi_t.numpy(), dtype=np.float64))
        interactions = np.asarray(paths.interactions.numpy())
        objects = np.asarray(paths.objects.numpy())
        elapsed = time.perf_counter() - t0

        mono_obs = self._extract_rx_observation(
            0, self.config.mono_rx_gnb.gnb_id, self.config.mono_rx_gnb.position,
            frame_id, timestamp_s, a_cir, tau_cir, valid_mask, dopplers,
            theta_r_deg, phi_r_deg, theta_t_deg, phi_t_deg, interactions, objects, elapsed,
        )
        bi_obs = self._extract_rx_observation(
            1, self.config.bistatic_rx_gnb.gnb_id, self.config.bistatic_rx_gnb.position,
            frame_id, timestamp_s, a_cir, tau_cir, valid_mask, dopplers,
            theta_r_deg, phi_r_deg, theta_t_deg, phi_t_deg, interactions, objects, elapsed,
        )
        return DualNodeFrameObservation(
            frame_id=int(frame_id),
            timestamp_s=float(timestamp_s),
            monostatic_obs=mono_obs,
            bistatic_obs=bi_obs,
            tx_pos=list(self.config.tx_gnb.position),
            mono_rx_pos=list(self.config.mono_rx_gnb.position),
            bistatic_rx_pos=list(self.config.bistatic_rx_gnb.position),
            solver_elapsed_s=round(elapsed, 4),
        )
