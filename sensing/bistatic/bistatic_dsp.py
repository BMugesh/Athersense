"""Bistatic OFDM DSP, CFAR, RX-side AoA, and ray-ellipsoid localization pipeline."""

from __future__ import annotations

from typing import List, Optional

import numpy as np

from sensing.bistatic.bistatic_config import BistaticConfig
from sensing.bistatic.bistatic_geometry import invert_bistatic_ray_ellipsoid
from sensing.bistatic.bistatic_observation_models import BistaticDetectionRecord
from sensing.detection.cfar import CfarConfig, CfarDetector2D
from sensing.dsp.clutter_suppression import apply_clutter_suppression
from sensing.dsp.range_doppler_processor import RangeDopplerProcessor
from sensing.dsp.received_signal_model import NoiseAndClutterParams, ReceivedSignalModel
from sensing.dsp.waveform_generator import OfdmWaveformGenerator
from sensing.localization.aoa_estimator import (
    ArrayAoaEstimator,
    build_sionna_4x4_world_positions_wavelengths,
)
from sensing.observation_models import SensingFrameObservation


class BistaticDspPipeline:
    """Processes bistatic gNB_backup observations into BistaticDetectionRecords (zero GT access)."""

    def __init__(
        self,
        config: BistaticConfig,
        pfa: float = 1e-5,
        aoa_method: str = "bartlett",
        clutter_method: str = "mti_mean_sub",
    ) -> None:
        self.config = config
        self.aoa_method = aoa_method
        self.clutter_method = clutter_method

        self.wf_gen = OfdmWaveformGenerator(
            config.waveform, tx_power_dbm=config.tx_gnb.tx_power_dbm, seed=config.seed
        )
        self.rsm = ReceivedSignalModel(config.waveform, seed=config.seed + 1000)
        self.rdp = RangeDopplerProcessor(config.waveform, range_oversample=2, doppler_oversample=2, window="hann")
        # Note: RangeDopplerProcessor's range_axis_m is c*tau/2; bistatic path sum L_bi = c*tau = 2*range_m.
        # So max bistatic sum = 450 m corresponds to monostatic range axis <= 225 m.
        self.cfar = CfarDetector2D(
            CfarConfig(method="os_cfar", pfa=pfa, min_range_m=55.0, max_range_m=240.0, cluster_detections=True)
        )

        pos_lam_bi = build_sionna_4x4_world_positions_wavelengths(
            sensor_pos=config.bistatic_rx_gnb.position,
            look_at_pos=config.bistatic_rx_gnb.look_at,
        )
        # gNB_backup at [-45, 105, 28] looks SE toward [0, 60, 10] (azimuth around -45 deg)
        self.aoa_est = ArrayAoaEstimator(
            ant_positions_wavelengths=pos_lam_bi,
            phi_grid_deg=np.linspace(-140.0, 40.0, 91),
            theta_grid_deg=np.linspace(65.0, 145.0, 41),
        )

    def process_frame(
        self,
        bi_obs: SensingFrameObservation,
        noise_clutter: Optional[NoiseAndClutterParams] = None,
    ) -> List[BistaticDetectionRecord]:
        """Convert raw bistatic observation into BistaticDetectionRecords."""
        nc = noise_clutter or NoiseAndClutterParams(
            tx_mode="boresight_beam",
            sic_attenuation_db=0.0,  # backup RX is 99.6 m away; direct TX->RX leak is a stationary clutter path
        )
        fid = bi_obs.frame_id
        wf = self.wf_gen.generate(fid)
        cube = self.rsm.synthesize(bi_obs, wf, nc, frame_seed_offset=fid + 5000)
        z_sup = apply_clutter_suppression(cube.channel_est, method=self.clutter_method)
        rd_map = self.rdp.process(
            z_sup, noise_var_re_channel=cube.noise_power_per_re_w / max(cube.tx_power_per_re_w, 1e-18)
        )
        cfar_dets, _, _ = self.cfar.detect(rd_map, dof_per_cell=32)

        records: List[BistaticDetectionRecord] = []
        tx_p = self.config.tx_gnb.position
        rx_p = self.config.bistatic_rx_gnb.position

        for idx, d in enumerate(cfar_dets):
            # Convert monostatic RD conventions back to true bistatic path-length sum & range rate:
            l_bi_est = 2.0 * float(d.range_m)          # c * tau_bi
            v_bi_est = 2.0 * float(d.radial_velocity_mps)  # -lambda * f_d_bi

            if self.aoa_method == "music_2d":
                aoa = self.aoa_est.estimate_music_2d(d.spatial_snapshot)
            else:
                aoa = self.aoa_est.estimate_bartlett(d.spatial_snapshot)

            xyz = invert_bistatic_ray_ellipsoid(tx_p, rx_p, l_bi_est, aoa.theta_deg, aoa.phi_deg)
            flags: List[str] = []
            if xyz is None:
                flags.append("INVALID_BISTATIC_ELLIPSOID")
            if d.snr_db < 8.0:
                flags.append("LOW_SNR")

            conf = float(np.clip((d.snr_db - 4.0) / 20.0, 0.05, 0.99))
            records.append(
                BistaticDetectionRecord(
                    detection_id=f"bidet_f{fid:04d}_{idx:02d}",
                    frame_id=int(fid),
                    timestamp_s=float(bi_obs.timestamp_s),
                    rx_node_id=self.config.bistatic_rx_gnb.gnb_id,
                    est_bistatic_path_length_m=l_bi_est,
                    est_bistatic_doppler_hz=float(d.doppler_hz),
                    est_bistatic_range_rate_mps=v_bi_est,
                    est_zenith_theta_deg=float(aoa.theta_deg),
                    est_azimuth_phi_deg=float(aoa.phi_deg),
                    est_elevation_deg=float(aoa.elevation_deg),
                    est_x_m=float(xyz[0]) if xyz is not None else None,
                    est_y_m=float(xyz[1]) if xyz is not None else None,
                    est_z_m=float(xyz[2]) if xyz is not None else None,
                    snr_db=float(d.snr_db),
                    confidence=conf,
                    aoa_method=aoa.method,
                    quality_flags=flags,
                )
            )
        return records
