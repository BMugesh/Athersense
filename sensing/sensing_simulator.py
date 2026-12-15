"""Monostatic ISAC Sensing Simulator built on Sionna RT 2.2.1 RCSSolver."""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import sionna.rt as rt
from sionna.rt.rcs import RCSSolver

from sensing.config import SensingConfig, SensingTargetSpec
from sensing.observation_models import SensingFrameObservation, SensingPathRecord
from sensing.target_manager import TargetManager
from simulation.scene_utils import load_munich_scene

logger = logging.getLogger(__name__)


class MonostaticSensingSimulator:
    """Simulates monostatic 28 GHz drone radar returns at `gNB_primary` in Munich.

    Initializes the Munich scene and static background clutter (`PathSolver`) once,
    then updates sensing targets in-place across consecutive frames without scene reload.
    """

    def __init__(self, config: SensingConfig) -> None:
        self.config = config
        self.target_manager = TargetManager()
        self._scene: Optional[rt.Scene] = None
        self._rcs_solver: Optional[RCSSolver] = None
        self._scene_loads_count: int = 0
        self._cold_init_s: float = 0.0
        self._clutter_delays_s: Optional[np.ndarray] = None
        self._clutter_coeffs: Optional[np.ndarray] = None
        self._clutter_count: int = 0

    @property
    def scene_loads_count(self) -> int:
        return self._scene_loads_count

    @property
    def cold_init_s(self) -> float:
        return self._cold_init_s

    @property
    def is_initialized(self) -> bool:
        return self._scene is not None

    def initialize_scene(
        self,
        target_specs: List[SensingTargetSpec],
        initial_positions: Dict[str, Sequence[float]],
        initial_velocities: Dict[str, Sequence[float]],
    ) -> float:
        """Load Munich scene, configure monostatic gNB TX/RX, cache clutter, and register targets."""
        t0 = time.perf_counter()
        base = self.config.base_config
        gnb = self.config.sensing_gnb

        scene = load_munich_scene(
            frequency_hz=self.config.waveform.carrier_frequency_hz,
            merge_shapes=base.merge_shapes,
        )
        scene.tx_array = rt.PlanarArray(
            num_rows=gnb.array_rows,
            num_cols=gnb.array_cols,
            vertical_spacing=0.5,
            horizontal_spacing=0.5,
            pattern=gnb.pattern,
            polarization=gnb.polarization,
        )
        scene.rx_array = rt.PlanarArray(
            num_rows=gnb.array_rows,
            num_cols=gnb.array_cols,
            vertical_spacing=0.5,
            horizontal_spacing=0.5,
            pattern=gnb.pattern,
            polarization=gnb.polarization,
        )

        tx = rt.Transmitter(name=f"{gnb.gnb_id}_tx", position=gnb.position)
        rx = rt.Receiver(name=f"{gnb.gnb_id}_mono_rx", position=gnb.position)
        scene.add(tx)
        scene.add(rx)
        tx.look_at(gnb.look_at)
        rx.look_at(gnb.look_at)

        self.target_manager.clear()
        self.target_manager.register_targets(
            specs=target_specs,
            initial_positions=initial_positions,
            initial_velocities=initial_velocities,
            scene=scene,
        )

        # Compute static background clutter once (buildings + ground, before moving targets)
        if self.config.solver.include_static_clutter:
            ps = rt.PathSolver(deterministic=True)
            p_bg = ps(
                scene=scene,
                max_depth=self.config.solver.clutter_max_depth,
                samples_per_src=self.config.solver.clutter_samples_per_src,
                max_num_paths_per_src=100000,
                los=True,
                specular_reflection=True,
                diffuse_reflection=False,
                refraction=False,
                diffraction=False,
                synthetic_array=self.config.solver.synthetic_array,
                seed=self.config.solver.seed,
            )
            a_bg, tau_bg = p_bg.cir(normalize_delays=False, out_type="numpy")
            v_bg = np.asarray(p_bg.valid.numpy(), dtype=bool)[0, 0, :]
            idx_bg = np.where(v_bg)[0]
            self._clutter_count = int(len(idx_bg))
            if self._clutter_count > 0:
                self._clutter_coeffs = np.asarray(a_bg[0, :, 0, :, idx_bg, 0], dtype=np.complex64)
                # np.asarray with advanced indexing puts idx_bg first -> transpose to (rx, tx, P)
                if self._clutter_coeffs.ndim == 3 and self._clutter_coeffs.shape[0] == self._clutter_count:
                    self._clutter_coeffs = np.transpose(self._clutter_coeffs, (1, 2, 0))
                self._clutter_delays_s = np.asarray(tau_bg[0, 0, idx_bg], dtype=np.float64)
            else:
                n_ant = gnb.array_rows * gnb.array_cols
                self._clutter_coeffs = np.zeros((n_ant, n_ant, 0), dtype=np.complex64)
                self._clutter_delays_s = np.zeros((0,), dtype=np.float64)

        self._scene = scene
        self._rcs_solver = RCSSolver()
        self._scene_loads_count += 1
        self._cold_init_s = time.perf_counter() - t0
        logger.info(
            "Initialized MonostaticSensingSimulator in %.2fs (%d targets, %d static clutter paths)",
            self._cold_init_s, len(self.target_manager), self._clutter_count,
        )
        return self._cold_init_s

    def reset_targets(
        self,
        target_specs: List[SensingTargetSpec],
        initial_positions: Dict[str, Sequence[float]],
        initial_velocities: Dict[str, Sequence[float]],
    ) -> None:
        """Replace sensing targets in the existing scene without reloading Munich geometry."""
        if self._scene is None:
            self.initialize_scene(target_specs, initial_positions, initial_velocities)
            return

        old_ids = list(self._scene.sensing_targets.keys())
        if old_ids:
            self._scene.remove(old_ids)
        for tid in old_ids:
            mat_name = f"{tid}-material"
            if mat_name in self._scene.radio_materials:
                mat = self._scene.radio_materials[mat_name]
                if not mat.is_used:
                    self._scene.remove(mat_name)
        self.target_manager.clear()
        self.target_manager.register_targets(
            specs=target_specs,
            initial_positions=initial_positions,
            initial_velocities=initial_velocities,
            scene=self._scene,
        )

    def step(
        self,
        frame_id: int,
        timestamp_s: float,
        positions: Dict[str, Sequence[float]],
        velocities: Dict[str, Sequence[float]],
    ) -> SensingFrameObservation:
        """Update target states in-place, run RCSSolver, and extract physical observations."""
        if self._scene is None or self._rcs_solver is None:
            raise RuntimeError("Simulator must be initialized via initialize_scene() before step().")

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
        valid_mask = np.asarray(paths.valid.numpy(), dtype=bool)[0, 0, :]
        dopplers = np.asarray(paths.doppler.numpy(), dtype=np.float64)[0, 0, :]
        theta_r_deg = np.rad2deg(np.asarray(paths.theta_r.numpy(), dtype=np.float64)[0, 0, :])
        phi_r_deg = np.rad2deg(np.asarray(paths.phi_r.numpy(), dtype=np.float64)[0, 0, :])
        theta_t_deg = np.rad2deg(np.asarray(paths.theta_t.numpy(), dtype=np.float64)[0, 0, :])
        phi_t_deg = np.rad2deg(np.asarray(paths.phi_t.numpy(), dtype=np.float64)[0, 0, :])
        interactions = np.asarray(paths.interactions.numpy())
        objects = np.asarray(paths.objects.numpy())

        valid_indices = np.where(valid_mask)[0]
        n_rx_ant = int(a_cir.shape[1])
        n_tx_ant = int(a_cir.shape[3])

        records: List[SensingPathRecord] = []
        valid_coeffs = np.zeros((n_rx_ant, n_tx_ant, len(valid_indices)), dtype=np.complex64)
        valid_delays = np.zeros((len(valid_indices),), dtype=np.float64)
        valid_dopplers = np.zeros((len(valid_indices),), dtype=np.float64)
        valid_theta_r = np.zeros((len(valid_indices),), dtype=np.float64)
        valid_phi_r = np.zeros((len(valid_indices),), dtype=np.float64)

        for out_k, p_idx in enumerate(valid_indices):
            coeffs_p = np.asarray(a_cir[0, :, 0, :, p_idx, 0], dtype=np.complex64)
            valid_coeffs[:, :, out_k] = coeffs_p
            valid_delays[out_k] = float(tau_cir[0, 0, p_idx])
            valid_dopplers[out_k] = float(dopplers[p_idx])
            valid_theta_r[out_k] = float(theta_r_deg[p_idx])
            valid_phi_r[out_k] = float(phi_r_deg[p_idx])

            chain = [int(interactions[d, 0, 0, p_idx]) for d in range(interactions.shape[0]) if int(interactions[d, 0, 0, p_idx]) != 0]
            prov_id: Optional[str] = None
            sensing_bounces = [
                int(objects[d, 0, 0, p_idx])
                for d in range(interactions.shape[0])
                if int(interactions[d, 0, 0, p_idx]) == 16
            ]
            if len(sensing_bounces) == 1:
                prov_id = self.target_manager.get_target_id_by_scene_index(sensing_bounces[0])

            records.append(
                SensingPathRecord(
                    path_index=int(p_idx),
                    delay_s=float(tau_cir[0, 0, p_idx]),
                    doppler_hz=float(dopplers[p_idx]),
                    theta_r_deg=float(theta_r_deg[p_idx]),
                    phi_r_deg=float(phi_r_deg[p_idx]),
                    theta_t_deg=float(theta_t_deg[p_idx]),
                    phi_t_deg=float(phi_t_deg[p_idx]),
                    interaction_chain=chain,
                    iso_complex_coeff=complex(coeffs_p[0, 0]),
                    total_ant_power=float(np.sum(np.abs(coeffs_p) ** 2)),
                    provenance_target_id=prov_id,
                )
            )

        elapsed = time.perf_counter() - t0
        return SensingFrameObservation(
            frame_id=int(frame_id),
            timestamp_s=float(timestamp_s),
            sensing_node_id=self.config.sensing_gnb.gnb_id,
            sensing_node_pos=list(self.config.sensing_gnb.position),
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
            clutter_path_count=self._clutter_count,
            clutter_delays_s=self._clutter_delays_s,
            clutter_cir_ant_coeffs=self._clutter_coeffs,
            target_models_metadata={
                tid: self.target_manager.get_target(tid).spec.target_model
                for tid in self.target_manager.target_ids
            },
            solver_elapsed_s=round(elapsed, 4),
        )
