"""Phase 8.3.1 hardened CFAR detection, sidelobe suppression & SNR-adaptive covariance."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import numpy as np
from scipy.stats import chi2

from sensing.bistatic.bistatic_config import BistaticConfig
from sensing.bistatic.bistatic_geometry import invert_bistatic_ray_ellipsoid
from sensing.bistatic.bistatic_observation_models import BistaticDetectionRecord
from sensing.detection.cfar import CfarConfig, CfarDetector2D
from sensing.detection.detection_models import CfarDetection2D, DetectionRecord
from sensing.dsp.clutter_suppression import apply_clutter_suppression
from sensing.dsp.range_doppler_processor import RangeDopplerMap, RangeDopplerProcessor
from sensing.dsp.received_signal_model import NoiseAndClutterParams, ReceivedSignalModel
from sensing.dsp.waveform_generator import OfdmWaveformGenerator
from sensing.localization.aoa_estimator import ArrayAoaEstimator, build_sionna_4x4_world_positions_wavelengths
from sensing.observation_models import SensingFrameObservation


@dataclass
class HardenedCfarConfig:
    """Calibrated CFAR configuration preventing noise floor dips & Hann sidelobe ghosts."""

    method: str = "os_cfar"                # "os_cfar" | "ca_cfar"
    pfa: float = 1e-6                      # tightened from 1e-5 baseline (cuts noise FP ~10x)
    min_range_m: float = 4.0
    max_range_m: float = 300.0
    floor_clamp_ratio: float = 0.78        # protect local OS estimate against downward finite-sample dips
    sidelobe_suppression_db: float = 8.0   # suppress adjacent RD sidelobes within +/-3 bins of strong peak
    sidelobe_range_bins: int = 3
    sidelobe_doppler_bins: int = 3
    min_snr_db: float = 4.5                # physical floor discarding sub-threshold noise peaks
    min_aoa_peak_ratio: float = 1.15       # reject totally flat isotropic spatial spectra


@dataclass
class AnnotatedDetection:
    """Detection paired with explicit sensor identity, measurement type, and adaptive covariance."""

    rx_node_id: str
    meas_type: str  # "monostatic" | "bistatic"
    record: DetectionRecord | BistaticDetectionRecord
    meas_std_range_m: float
    meas_std_angle_deg: float
    meas_std_vr_mps: float
    aoa_peak_ratio: float


def compute_adaptive_meas_stds(
    snr_db: float,
    aoa_peak_ratio: float,
    range_res_m: float = 1.5,
    vel_res_mps: float = 0.35,
    is_bistatic: bool = False,
) -> Tuple[float, float, float]:
    """Compute physically justified SNR- and peak-sharpness-dependent measurement stds."""
    snr_lin = max(10.0 ** (snr_db / 10.0), 1.0)
    base_r = 1.8 if is_bistatic else 1.0
    std_r = float(np.clip(max(base_r * 0.5, range_res_m / np.sqrt(2.0 * snr_lin) * (1.5 if is_bistatic else 1.0)), 0.5, 4.0))
    sharp_pen = 1.35 if aoa_peak_ratio < 2.5 else 1.0
    std_ang = float(np.clip((14.0 / np.sqrt(snr_lin)) * sharp_pen, 2.0, 12.0))
    std_vr = float(np.clip(max(0.35, vel_res_mps / np.sqrt(2.0 * snr_lin) * 2.0), 0.35, 2.5))
    return std_r, std_ang, std_vr


class HardenedCfarDetector:
    """Applies finite-sample floor clamping + Hann sidelobe NMS on top of CfarDetector2D."""

    def __init__(self, cfg: HardenedCfarConfig | None = None) -> None:
        self.cfg = cfg or HardenedCfarConfig()
        self.base_cfar = CfarDetector2D(
            CfarConfig(
                method=self.cfg.method,
                pfa=self.cfg.pfa,
                min_range_m=self.cfg.min_range_m,
                max_range_m=self.cfg.max_range_m,
                cluster_detections=True,
            )
        )

    def detect(
        self,
        rd_map: RangeDopplerMap,
        dof_per_cell: int = 32,
    ) -> Tuple[List[CfarDetection2D], np.ndarray, np.ndarray]:
        raw_dets, noise_est, thresh_map = self.base_cfar.detect(rd_map, dof_per_cell=dof_per_cell)
        if not raw_dets:
            return [], noise_est, thresh_map

        # Enforce analytical thermal noise floor minimum so finite-sample OS dips don't trip
        floor_min = self.cfg.floor_clamp_ratio * float(rd_map.noise_floor_power)
        if self.cfg.method == "os_cfar":
            alpha_min = float(chi2.ppf(1.0 - self.cfg.pfa, df=dof_per_cell) / max(chi2.ppf(0.75, df=dof_per_cell), 1e-6))
        else:
            alpha_min = float(chi2.ppf(1.0 - self.cfg.pfa, df=dof_per_cell) / float(dof_per_cell))
        min_power_thresh = alpha_min * floor_min

        # Re-filter against floor-protected threshold and minimum SNR
        cand: List[CfarDetection2D] = []
        for d in raw_dets:
            eff_noise = max(d.noise_estimate, floor_min)
            eff_snr = float(10.0 * np.log10(max(d.peak_power, 1e-30) / max(eff_noise, 1e-30)))
            if d.peak_power < min_power_thresh or eff_snr < self.cfg.min_snr_db:
                continue
            d.noise_estimate = eff_noise
            d.snr_db = eff_snr
            cand.append(d)

        # Sort strongest-first and suppress adjacent Hann range/Doppler sidelobe shoulders
        cand.sort(key=lambda x: x.snr_db, reverse=True)
        n_d = len(rd_map.doppler_axis_hz)
        kept: List[CfarDetection2D] = []
        for d in cand:
            is_sidelobe = False
            for k in kept:
                dr = abs(d.range_bin - k.range_bin)
                dd_raw = abs(d.doppler_bin - k.doppler_bin)
                dd = min(dd_raw, n_d - dd_raw) if n_d > 0 else dd_raw
                if dr <= self.cfg.sidelobe_range_bins and dd <= self.cfg.sidelobe_doppler_bins:
                    if (k.snr_db - d.snr_db) >= self.cfg.sidelobe_suppression_db:
                        is_sidelobe = True
                        break
            if not is_sidelobe:
                kept.append(d)
        return kept, noise_est, thresh_map


class HardenedDualNodeDsp:
    """Runs hardened monostatic + bistatic DSP returning sensor-tagged AnnotatedDetections."""

    def __init__(
        self,
        bi_cfg: BistaticConfig,
        mono_cfar_cfg: Optional[HardenedCfarConfig] = None,
        bi_cfar_cfg: Optional[HardenedCfarConfig] = None,
        aoa_method: str = "bartlett",
        clutter_method: str = "mti_mean_sub",
    ) -> None:
        self.cfg = bi_cfg
        self.aoa_method = aoa_method
        self.clutter_method = clutter_method

        self.wf_gen = OfdmWaveformGenerator(
            bi_cfg.waveform, tx_power_dbm=bi_cfg.tx_gnb.tx_power_dbm, seed=bi_cfg.seed
        )
        self.rsm_m = ReceivedSignalModel(bi_cfg.waveform, seed=bi_cfg.seed)
        self.rsm_b = ReceivedSignalModel(bi_cfg.waveform, seed=bi_cfg.seed + 1000)
        self.rdp = RangeDopplerProcessor(bi_cfg.waveform, range_oversample=2, doppler_oversample=2, window="hann")

        self.det_m = HardenedCfarDetector(
            mono_cfar_cfg or HardenedCfarConfig(method="os_cfar", pfa=1e-6, min_range_m=4.0, max_range_m=240.0)
        )
        self.det_b = HardenedCfarDetector(
            bi_cfar_cfg or HardenedCfarConfig(method="os_cfar", pfa=1e-6, min_range_m=55.0, max_range_m=240.0)
        )

        pos_m = build_sionna_4x4_world_positions_wavelengths(
            bi_cfg.mono_rx_gnb.position, bi_cfg.mono_rx_gnb.look_at
        )
        self.aoa_m = ArrayAoaEstimator(ant_positions_wavelengths=pos_m)

        pos_b = build_sionna_4x4_world_positions_wavelengths(
            bi_cfg.bistatic_rx_gnb.position, bi_cfg.bistatic_rx_gnb.look_at
        )
        self.aoa_b = ArrayAoaEstimator(
            ant_positions_wavelengths=pos_b,
            phi_grid_deg=np.linspace(-140.0, 40.0, 91),
            theta_grid_deg=np.linspace(65.0, 145.0, 41),
        )

    def process_monostatic(
        self,
        obs: SensingFrameObservation,
        noise_clutter: Optional[NoiseAndClutterParams] = None,
    ) -> List[AnnotatedDetection]:
        nc = noise_clutter or NoiseAndClutterParams(tx_mode="boresight_beam", sic_attenuation_db=90.0)
        fid = obs.frame_id
        wf = self.wf_gen.generate(fid)
        cube = self.rsm_m.synthesize(obs, wf, nc, frame_seed_offset=fid)
        nvar = cube.noise_power_per_re_w / max(cube.tx_power_per_re_w, 1e-18)
        rd = self.rdp.process(apply_clutter_suppression(cube.channel_est, self.clutter_method), noise_var_re_channel=nvar)
        c_dets, _, _ = self.det_m.detect(rd, dof_per_cell=32)

        out: List[AnnotatedDetection] = []
        rx_pos = np.asarray(self.cfg.mono_rx_gnb.position, dtype=np.float64)
        for idx, d in enumerate(c_dets):
            aoa = self.aoa_m.estimate_music_2d(d.spatial_snapshot) if self.aoa_method == "music_2d" else self.aoa_m.estimate_bartlett(d.spatial_snapshot)
            th, ph = np.deg2rad(aoa.theta_deg), np.deg2rad(aoa.phi_deg)
            xyz = rx_pos + d.range_m * np.array([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)])
            flags: List[str] = []
            if d.snr_db < 8.0:
                flags.append("LOW_SNR")
            if abs(d.doppler_hz) < 100.0:
                flags.append("NEAR_ZERO_DOPPLER")
            if aoa.spectrum_peak_ratio < 2.0:
                flags.append("BROAD_ANGULAR_PEAK")
            conf = float(np.clip((d.snr_db - 4.0) / 20.0, 0.05, 0.99))
            rec = DetectionRecord(
                detection_id=f"hmono_f{fid:04d}_{idx:02d}",
                frame_id=fid, timestamp_s=obs.timestamp_s,
                est_range_m=float(d.range_m), est_doppler_hz=float(d.doppler_hz),
                est_radial_velocity_mps=float(d.radial_velocity_mps),
                est_zenith_theta_deg=float(aoa.theta_deg), est_azimuth_phi_deg=float(aoa.phi_deg),
                est_elevation_deg=float(aoa.elevation_deg),
                est_x_m=float(xyz[0]), est_y_m=float(xyz[1]), est_z_m=float(xyz[2]),
                snr_db=float(d.snr_db), confidence=conf, aoa_method=aoa.method, quality_flags=flags,
            )
            sr, sang, svr = compute_adaptive_meas_stds(d.snr_db, aoa.spectrum_peak_ratio, is_bistatic=False)
            out.append(AnnotatedDetection("gNB_primary", "monostatic", rec, sr, sang, svr, float(aoa.spectrum_peak_ratio)))
        return out

    def process_bistatic(
        self,
        obs: SensingFrameObservation,
        noise_clutter: Optional[NoiseAndClutterParams] = None,
    ) -> List[AnnotatedDetection]:
        nc = noise_clutter or NoiseAndClutterParams(tx_mode="boresight_beam", sic_attenuation_db=0.0)
        fid = obs.frame_id
        wf = self.wf_gen.generate(fid)
        cube = self.rsm_b.synthesize(obs, wf, nc, frame_seed_offset=fid + 5000)
        nvar = cube.noise_power_per_re_w / max(cube.tx_power_per_re_w, 1e-18)
        rd = self.rdp.process(apply_clutter_suppression(cube.channel_est, self.clutter_method), noise_var_re_channel=nvar)
        c_dets, _, _ = self.det_b.detect(rd, dof_per_cell=32)

        out: List[AnnotatedDetection] = []
        tx_p = self.cfg.tx_gnb.position
        rx_p = self.cfg.bistatic_rx_gnb.position
        for idx, d in enumerate(c_dets):
            # Explicit bistatic transformation: NEVER c*tau/2 for Euclidean range!
            l_bi = 2.0 * float(d.range_m)
            v_bi = 2.0 * float(d.radial_velocity_mps)
            aoa = self.aoa_b.estimate_music_2d(d.spatial_snapshot) if self.aoa_method == "music_2d" else self.aoa_b.estimate_bartlett(d.spatial_snapshot)
            xyz = invert_bistatic_ray_ellipsoid(tx_p, rx_p, l_bi, aoa.theta_deg, aoa.phi_deg)
            flags: List[str] = []
            if xyz is None:
                flags.append("INVALID_BISTATIC_ELLIPSOID")
            if d.snr_db < 8.0:
                flags.append("LOW_SNR")
            if aoa.spectrum_peak_ratio < 2.0:
                flags.append("BROAD_ANGULAR_PEAK")
            conf = float(np.clip((d.snr_db - 4.0) / 20.0, 0.05, 0.99))
            rec = BistaticDetectionRecord(
                detection_id=f"hbi_f{fid:04d}_{idx:02d}",
                frame_id=fid, timestamp_s=obs.timestamp_s, rx_node_id="gNB_backup",
                est_bistatic_path_length_m=l_bi, est_bistatic_doppler_hz=float(d.doppler_hz),
                est_bistatic_range_rate_mps=v_bi,
                est_zenith_theta_deg=float(aoa.theta_deg), est_azimuth_phi_deg=float(aoa.phi_deg),
                est_elevation_deg=float(aoa.elevation_deg),
                est_x_m=float(xyz[0]) if xyz is not None else None,
                est_y_m=float(xyz[1]) if xyz is not None else None,
                est_z_m=float(xyz[2]) if xyz is not None else None,
                snr_db=float(d.snr_db), confidence=conf, aoa_method=aoa.method, quality_flags=flags,
            )
            sr, sang, svr = compute_adaptive_meas_stds(d.snr_db, aoa.spectrum_peak_ratio, is_bistatic=True)
            out.append(AnnotatedDetection("gNB_backup", "bistatic", rec, sr, sang, svr, float(aoa.spectrum_peak_ratio)))
        return out
