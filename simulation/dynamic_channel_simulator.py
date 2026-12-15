"""GPU-efficient batched Sionna RT dynamic drone channel simulator."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import sionna.rt as rt

from controller.beam_manager import BeamCodebook
from simulation.channel_feature_extractor import extract_link_features_for_receiver
from simulation.scene_utils import (
    check_point_inside_mesh,
    extract_building_obstacles,
    load_munich_scene,
    validate_trajectory_geometry,
)
from simulation.simulation_config import AetherSenseConfig
from simulation.trajectory_generator import TrajectorySpec, sample_trajectory

logger = logging.getLogger(__name__)


class DynamicChannelSimulator:
    """Simulates time-varying 6G urban drone propagation across trajectories in Munich."""

    def __init__(self, config: AetherSenseConfig, batch_size: int = 48) -> None:
        self.config = config
        self.batch_size = batch_size
        self.codebook = self._build_codebook()

    def _build_codebook(self) -> BeamCodebook:
        primary = self.config.primary_gnb
        cb_cfg = self.config.codebook
        return BeamCodebook(
            num_rows=primary.array_rows,
            num_cols=primary.array_cols,
            num_azimuth_beams=cb_cfg.num_azimuth_beams,
            num_elevation_beams=cb_cfg.num_elevation_beams,
            azimuth_span_deg=cb_cfg.azimuth_span_deg,
            zenith_angles_deg=tuple(cb_cfg.elevation_angles_deg),
        )

    def _configure_base_scene(self) -> rt.Scene:
        scene = load_munich_scene(
            frequency_hz=self.config.frequency_hz,
            merge_shapes=self.config.merge_shapes,
        )
        primary = self.config.primary_gnb
        scene.tx_array = rt.PlanarArray(
            num_rows=primary.array_rows,
            num_cols=primary.array_cols,
            vertical_spacing=0.5,
            horizontal_spacing=0.5,
            pattern=primary.pattern,
            polarization=primary.polarization,
        )
        scene.rx_array = rt.PlanarArray(
            num_rows=self.config.rx_array.num_rows,
            num_cols=self.config.rx_array.num_cols,
            vertical_spacing=0.5,
            horizontal_spacing=0.5,
            pattern=self.config.rx_array.pattern,
            polarization=self.config.rx_array.polarization,
        )
        for gnb in self.config.gnbs:
            tx = rt.Transmitter(name=gnb.gnb_id, position=gnb.position)
            scene.add(tx)
            tx.look_at(gnb.look_at)
        return scene

    def validate_gnb_placements(self) -> Dict[str, Any]:
        scene = self._configure_base_scene()
        obstacles = extract_building_obstacles(scene)
        results = {}
        for gnb in self.config.gnbs:
            blocked, reason = check_point_inside_mesh(
                scene, np.asarray(gnb.position, dtype=float), obstacles=obstacles, clearance_m=0.5
            )
            results[gnb.gnb_id] = {
                "position": gnb.position,
                "blocked": blocked,
                "reason": reason,
            }
        return results

    def simulate_trajectory(
        self,
        spec: TrajectorySpec,
        dt_s: float,
        cache_dir: Optional[Path] = None,
    ) -> Tuple[pd.DataFrame, Dict[str, np.ndarray], Dict[str, Any]]:
        """Simulate one full drone trajectory and return (DataFrame, array_dict, validation_info)."""
        if cache_dir is not None:
            cache_dir.mkdir(parents=True, exist_ok=True)
            csv_cache = cache_dir / f"{spec.trajectory_id}_dt{dt_s:.3f}.csv"
            npz_cache = cache_dir / f"{spec.trajectory_id}_dt{dt_s:.3f}.npz"
            if csv_cache.exists() and npz_cache.exists():
                logger.info("Loading cached trajectory simulation: %s", spec.trajectory_id)
                df_cached = pd.read_csv(csv_cache)
                npz_data = dict(np.load(npz_cache, allow_pickle=False))
                return df_cached, npz_data, {"trajectory_id": spec.trajectory_id, "cached": True, "geometry_valid": True, "issues": []}

        t_start = time.perf_counter()
        kin_df = sample_trajectory(spec, dt_s=dt_s)
        positions = kin_df[["drone_x", "drone_y", "drone_z"]].to_numpy(dtype=float)
        velocities = kin_df[["velocity_x", "velocity_y", "velocity_z"]].to_numpy(dtype=float)

        # Validate geometry clearance once per trajectory
        base_scene = self._configure_base_scene()
        geom_ok, geom_issues = validate_trajectory_geometry(
            base_scene, positions, clearance_m=self.config.simulation.min_clearance_m
        )
        if not geom_ok:
            logger.warning(
                "Trajectory %s has %d geometry clearance warnings: %s",
                spec.trajectory_id, len(geom_issues), geom_issues[:3],
            )

        # Align codebook positions with Sionna's exact array element coordinates
        lam_m = 299_792_458.0 / float(self.config.frequency_hz)
        pos_lam = np.array(base_scene.tx_array.positions(base_scene.wavelength)) / lam_m
        self.codebook = BeamCodebook(
            num_rows=self.config.primary_gnb.array_rows,
            num_cols=self.config.primary_gnb.array_cols,
            num_azimuth_beams=self.config.codebook.num_azimuth_beams,
            num_elevation_beams=self.config.codebook.num_elevation_beams,
            azimuth_span_deg=self.config.codebook.azimuth_span_deg,
            zenith_angles_deg=tuple(self.config.codebook.elevation_angles_deg),
            antenna_positions_wavelengths=pos_lam,
        )

        n_samples = len(kin_df)
        n_gnbs = len(self.config.gnbs)
        n_beams = self.codebook.num_beams
        n_sub = self.config.num_subcarriers
        df_sub = self.config.bandwidth_hz / float(n_sub)
        freqs = rt.subcarrier_frequencies(n_sub, df_sub)

        solver = rt.PathSolver(deterministic=True)
        slv = self.config.solver

        rows: List[Dict[str, Any]] = []
        beam_gains_all = np.zeros((n_samples, n_gnbs, n_beams), dtype=np.float64)
        beam_snrs_all = np.full((n_samples, n_gnbs, n_beams), -30.0, dtype=np.float64)

        prev_snr: Dict[int, Optional[float]] = {g_idx: None for g_idx in range(n_gnbs)}
        prev_pow: Dict[int, Optional[float]] = {g_idx: None for g_idx in range(n_gnbs)}

        primary_idx = 0
        for g_idx, g in enumerate(self.config.gnbs):
            if g.is_primary:
                primary_idx = g_idx
                break

        for start in range(0, n_samples, self.batch_size):
            end = min(start + self.batch_size, n_samples)
            scene = self._configure_base_scene()
            for idx in range(start, end):
                scene.add(
                    rt.Receiver(
                        name=f"UE_{idx:04d}",
                        position=positions[idx].tolist(),
                        velocity=velocities[idx].tolist(),
                    )
                )

            # Pass 1: Dedicated Direct LoS check (max_depth=0, diffraction=False)
            los_paths = solver(
                scene=scene,
                max_depth=0,
                samples_per_src=slv.samples_per_src,
                max_num_paths_per_src=slv.max_num_paths_per_src,
                los=True,
                specular_reflection=False,
                diffuse_reflection=False,
                refraction=False,
                diffraction=False,
                edge_diffraction=False,
                synthetic_array=slv.synthetic_array,
                seed=slv.seed,
            )
            los_valid = np.asarray(los_paths.valid.numpy(), dtype=bool)

            # Pass 2: Full multipath + specular + diffraction simulation
            full_paths = solver(
                scene=scene,
                max_depth=slv.max_depth,
                samples_per_src=slv.samples_per_src,
                max_num_paths_per_src=slv.max_num_paths_per_src,
                los=slv.los,
                specular_reflection=slv.specular_reflection,
                diffuse_reflection=slv.diffuse_reflection,
                refraction=slv.refraction,
                diffraction=slv.diffraction,
                edge_diffraction=slv.edge_diffraction,
                diffraction_lit_region=slv.diffraction_lit_region,
                synthetic_array=slv.synthetic_array,
                seed=slv.seed,
            )

            a_cir, tau_cir = full_paths.cir(normalize_delays=False, out_type="numpy")
            cfr = full_paths.cfr(frequencies=freqs, normalize_delays=False, out_type="numpy")
            valid_mask = np.asarray(full_paths.valid.numpy(), dtype=bool)
            interactions = np.asarray(full_paths.interactions.numpy())
            dopplers = np.asarray(full_paths.doppler.numpy())

            for local_i, global_i in enumerate(range(start, end)):
                kin_row = kin_df.iloc[global_i].to_dict()
                rx_pos = positions[global_i]

                per_gnb_feats: List[Dict[str, Any]] = []
                for g_idx, gnb in enumerate(self.config.gnbs):
                    los_flag = bool(np.any(los_valid[local_i, g_idx, :]))
                    feats, bgains, bsnrs = extract_link_features_for_receiver(
                        rx_idx=local_i,
                        tx_idx=g_idx,
                        tx_pos=np.asarray(gnb.position, dtype=float),
                        rx_pos=rx_pos,
                        los_valid_flag=los_flag,
                        a_cir=a_cir,
                        tau_cir=tau_cir,
                        valid_mask=valid_mask,
                        interactions=interactions,
                        dopplers=dopplers,
                        cfr=cfr,
                        codebook=self.codebook,
                        link_budget=self.config.link_budget,
                        tx_power_dbm=gnb.tx_power_dbm,
                        prev_snr_db=prev_snr[g_idx],
                        prev_total_power=prev_pow[g_idx],
                    )
                    beam_gains_all[global_i, g_idx, :] = bgains
                    beam_snrs_all[global_i, g_idx, :] = bsnrs
                    prev_snr[g_idx] = feats["snr_proxy_db"] if np.isfinite(feats["snr_proxy_db"]) else prev_snr[g_idx]
                    prev_pow[g_idx] = (
                        feats["total_path_power_statistic"]
                        if np.isfinite(feats["total_path_power_statistic"])
                        else prev_pow[g_idx]
                    )
                    per_gnb_feats.append(feats)

                primary_feats = per_gnb_feats[primary_idx]
                row_out = {**kin_row, **primary_feats}

                # Attach backup gNB telemetry cleanly (for Phase 5/6 multi-gNB control & Digital Twin)
                backup_indices = [idx for idx in range(n_gnbs) if idx != primary_idx]
                if backup_indices:
                    b_feats = per_gnb_feats[backup_indices[0]]
                    row_out["backup_gnb_id"] = self.config.gnbs[backup_indices[0]].gnb_id
                    row_out["backup_distance_m"] = b_feats["distance_to_gnb_m"]
                    row_out["backup_los_available"] = b_feats["los_available"]
                    row_out["backup_multipath_detected"] = b_feats["multipath_detected"]
                    row_out["backup_path_count"] = b_feats["path_count"]
                    row_out["backup_snr_proxy_db"] = b_feats["snr_proxy_db"]
                    row_out["backup_best_beam_idx"] = b_feats["best_beam_idx"]
                    row_out["backup_best_beam_snr_db"] = b_feats["best_beam_snr_db"]
                rows.append(row_out)

        df_out = pd.DataFrame(rows)
        arrays_out = {
            "beam_gains": beam_gains_all,
            "beam_snrs_db": beam_snrs_all,
            "timestamps_s": df_out["timestamp_s"].to_numpy(dtype=np.float64),
            "positions": positions,
            "velocities": velocities,
            "los_available": df_out["los_available"].to_numpy(dtype=bool),
            "degradation_label": df_out["degradation_label"].to_numpy(dtype=np.int64),
            "outage_label": df_out["outage_label"].to_numpy(dtype=np.int64),
        }
        elapsed = time.perf_counter() - t_start
        logger.info(
            "Simulated %s (%d samples, geom_ok=%s) in %.2fs",
            spec.trajectory_id, n_samples, geom_ok, elapsed,
        )

        if cache_dir is not None:
            df_out.to_csv(cache_dir / f"{spec.trajectory_id}_dt{dt_s:.3f}.csv", index=False)
            np.savez_compressed(cache_dir / f"{spec.trajectory_id}_dt{dt_s:.3f}.npz", **arrays_out)

        return df_out, arrays_out, {
            "trajectory_id": spec.trajectory_id,
            "cached": False,
            "elapsed_s": round(elapsed, 3),
            "geometry_valid": geom_ok,
            "issues": geom_issues,
        }
