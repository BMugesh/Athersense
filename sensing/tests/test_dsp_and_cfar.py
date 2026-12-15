"""Unit and calibration tests for Phase 8.2 OFDM DSP, noise, clutter suppression, and CFAR."""

from __future__ import annotations

import numpy as np

from sensing.config import C_LIGHT, load_sensing_config
from sensing.detection.cfar import CfarConfig, CfarDetector2D
from sensing.dsp.clutter_suppression import apply_clutter_suppression
from sensing.dsp.range_doppler_processor import RangeDopplerProcessor
from sensing.dsp.received_signal_model import NoiseAndClutterParams, ReceivedSignalModel
from sensing.dsp.waveform_generator import OfdmWaveformGenerator
from sensing.observation_models import SensingFrameObservation


def test_ofdm_waveform_and_noise_calibration():
    cfg = load_sensing_config()
    wf_gen = OfdmWaveformGenerator(cfg.waveform, tx_power_dbm=30.0, seed=42)
    meta = wf_gen.validate_parameters()
    assert meta["unambiguous_range_m"] > 600.0
    wf = wf_gen.generate()
    assert wf.tx_symbols.shape == (416, 256)
    assert np.allclose(np.abs(wf.tx_symbols) ** 2, 1.0, atol=1e-5)

    rsm = ReceivedSignalModel(cfg.waveform, seed=42)
    empty = SensingFrameObservation(
        0, 0.0, "gNB_primary", cfg.sensing_gnb.position, cfg.waveform.carrier_frequency_hz,
        16, 16, 0, [], np.zeros((16, 16, 0), np.complex64), np.zeros(0), np.zeros(0), np.zeros(0), np.zeros(0),
    )
    cube = rsm.synthesize(empty, wf, NoiseAndClutterParams(include_static_clutter=False))
    ratio = cube.emp_noise_power_per_re_w / cube.noise_power_per_re_w
    assert 0.98 <= ratio <= 1.02


def test_range_doppler_accuracy_pos_neg_zero_doppler():
    cfg = load_sensing_config()
    wf = OfdmWaveformGenerator(cfg.waveform, tx_power_dbm=30.0).generate()
    rdp = RangeDopplerProcessor(cfg.waveform, range_oversample=2, doppler_oversample=2, window="hann")
    f = wf.subcarrier_offsets_hz
    t = wf.pulse_times_s

    for r_true, fd_true in ((55.0, 900.0), (88.0, -1100.0), (42.0, 0.0)):
        tau = 2.0 * r_true / C_LIGHT
        z = np.exp(-1j * 2.0 * np.pi * f[:, None] * tau + 1j * 2.0 * np.pi * fd_true * t[None, :])[None, :, :].repeat(16, axis=0)
        rd = rdp.process(z)
        ir, id_ = np.unravel_index(np.argmax(rd.power_map), rd.power_map.shape)
        assert abs(rd.range_axis_m[ir] - r_true) < 0.75
        assert abs(rd.doppler_axis_hz[id_] - fd_true) < 30.0


def test_clutter_suppression_mti_vs_empty_scene_on_hover():
    cfg = load_sensing_config()
    wf = OfdmWaveformGenerator(cfg.waveform, tx_power_dbm=30.0).generate()
    f = wf.subcarrier_offsets_hz
    t = wf.pulse_times_s
    # Static clutter at 75m + hovering target at 45m (f_D = 0 Hz)
    clutter = 10.0 * np.exp(-1j * 2.0 * np.pi * f[:, None] * (2.0 * 75.0 / C_LIGHT))[:, :] * np.ones((1, len(t)))
    target = np.exp(-1j * 2.0 * np.pi * f[:, None] * (2.0 * 45.0 / C_LIGHT))[:, :] * np.ones((1, len(t)))
    z = (clutter + target)[None, :, :].repeat(16, axis=0).astype(np.complex64)
    clutter_ref = clutter[None, :, :].repeat(16, axis=0).astype(np.complex64)

    z_mti = apply_clutter_suppression(z, "mti_mean_sub")
    z_empty = apply_clutter_suppression(z, "empty_scene_subtraction", empty_scene_clutter=clutter_ref)
    assert np.max(np.abs(z_mti)) < 1e-4  # MTI cancels zero-Doppler hover
    assert np.isclose(np.mean(np.abs(z_empty)), 1.0, atol=1e-4)  # Empty-scene subtraction preserves hover


def test_cfar_empirical_pfa_bounded():
    cfg = load_sensing_config()
    wf = OfdmWaveformGenerator(cfg.waveform, tx_power_dbm=30.0, seed=7).generate()
    rsm = ReceivedSignalModel(cfg.waveform, seed=7)
    rdp = RangeDopplerProcessor(cfg.waveform, range_oversample=2, doppler_oversample=2)
    empty = SensingFrameObservation(
        0, 0.0, "gNB_primary", cfg.sensing_gnb.position, cfg.waveform.carrier_frequency_hz,
        16, 16, 0, [], np.zeros((16, 16, 0), np.complex64), np.zeros(0), np.zeros(0), np.zeros(0), np.zeros(0),
    )
    cube = rsm.synthesize(empty, wf, NoiseAndClutterParams(include_static_clutter=False))
    rd = rdp.process(cube.channel_est)
    det = CfarDetector2D(CfarConfig(method="os_cfar", pfa=1e-4, cluster_detections=False))
    d_list, _, _ = det.detect(rd, dof_per_cell=32)
    n_cells = int(np.sum((rd.range_axis_m >= 4.0) & (rd.range_axis_m <= 300.0))) * rd.power_map.shape[1]
    emp_pfa = len(d_list) / n_cells
    assert emp_pfa < 5e-4
