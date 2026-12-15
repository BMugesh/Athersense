"""Dynamic channel feature extraction and link-budget abstraction."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

from controller.beam_manager import BeamCodebook
from simulation.doppler_analyzer import extract_doppler_metrics
from simulation.simulation_config import LinkBudgetConfig

C_LIGHT = 299_792_458.0


def channel_gain_to_snr(
    channel_gain: float,
    link_budget: LinkBudgetConfig,
    tx_power_dbm: float | None = None,
) -> Tuple[float, float, float]:
    """Map simulated dimensionless channel power gain to RX power proxy, SNR proxy, and [0,1] link quality.

    Returns (rx_power_proxy_dbm, snr_proxy_db, link_quality_proxy).
    """
    if not np.isfinite(channel_gain) or channel_gain <= 0.0:
        return float("nan"), float("nan"), 0.0

    tx_p = link_budget.tx_power_dbm if tx_power_dbm is None else tx_power_dbm
    gain_db = 10.0 * np.log10(channel_gain)
    rx_power_dbm = (
        tx_p
        + gain_db
        + link_budget.rx_antenna_gain_dbi
        - link_budget.implementation_loss_db
    )
    snr_db = rx_power_dbm - link_budget.noise_floor_dbm
    # Smooth normalized quality proxy in [0, 1] over [-5 dB, +35 dB]
    lq = float(np.clip((snr_db + 5.0) / 40.0, 0.0, 1.0))
    return float(rx_power_dbm), float(snr_db), lq


def extract_link_features_for_receiver(
    rx_idx: int,
    tx_idx: int,
    tx_pos: np.ndarray,
    rx_pos: np.ndarray,
    los_valid_flag: bool,
    a_cir: np.ndarray,
    tau_cir: np.ndarray,
    valid_mask: np.ndarray,
    interactions: np.ndarray,
    dopplers: np.ndarray,
    cfr: np.ndarray,
    codebook: BeamCodebook,
    link_budget: LinkBudgetConfig,
    tx_power_dbm: float,
    prev_snr_db: float | None = None,
    prev_total_power: float | None = None,
) -> Tuple[Dict[str, Any], np.ndarray, np.ndarray]:
    """Extract all single-element channel features and per-beam metrics for one (rx, tx) pair.

    Returns:
        (feature_dict, beam_gains_linear, beam_snrs_db)
    """
    # a_cir shape: (num_rx, num_rx_ant, num_tx, num_tx_ant, num_paths, num_time_steps)
    # tau_cir shape: (num_rx, num_tx, num_paths)
    # valid_mask shape: (num_rx, num_tx, num_paths)
    # cfr shape: (num_rx, num_rx_ant, num_tx, num_tx_ant, num_time_steps, num_subcarriers)
    a_ant_paths = a_cir[rx_idx, 0, tx_idx, :, :, 0]  # (num_tx_ant, num_paths)
    a_iso = a_ant_paths[0, :]  # element 0 has isotropic single-element pattern
    taus = tau_cir[rx_idx, tx_idx, :]
    dopp_all = dopplers[rx_idx, tx_idx, :]
    vmask = np.asarray(valid_mask[rx_idx, tx_idx, :], dtype=bool)

    amps_raw = np.abs(a_iso)
    mask = vmask & np.isfinite(amps_raw) & np.isfinite(taus) & (amps_raw > 0.0)
    path_indices = np.where(mask)[0]

    dist_m = float(np.linalg.norm(rx_pos - tx_pos))
    geom_delay_ns = dist_m / C_LIGHT * 1e9

    num_beams = codebook.num_beams
    zero_beam_gains = np.zeros(num_beams, dtype=np.float64)
    nan_beam_snrs = np.full(num_beams, -30.0, dtype=np.float64)

    if len(path_indices) == 0:
        features = {
            "distance_to_gnb_m": dist_m,
            "los_available": bool(los_valid_flag),
            "multipath_detected": False,
            "path_count": 0,
            "specular_path_count": 0,
            "diffraction_path_count": 0,
            "first_arrival_delay_ns": float("nan"),
            "geometric_direct_delay_ns": geom_delay_ns,
            "excess_first_arrival_ns": float("nan"),
            "strongest_path_amplitude": float("nan"),
            "total_path_power_statistic": float("nan"),
            "incoherent_channel_gain_db": float("nan"),
            "wideband_cfr_mean_gain_db": float("nan"),
            "cfr_frequency_selectivity_db": float("nan"),
            "rms_delay_spread_ns": float("nan"),
            "mean_excess_delay_ns": float("nan"),
            "maximum_excess_delay_ns": float("nan"),
            "path_amplitude_mean": float("nan"),
            "path_amplitude_std": float("nan"),
            "path_delay_mean_ns": float("nan"),
            "path_delay_std_ns": float("nan"),
            "doppler_hz": float("nan"),
            "max_abs_doppler_hz": float("nan"),
            "doppler_spread_hz": float("nan"),
            "rx_power_proxy_dbm": float("nan"),
            "snr_proxy_db": float("nan"),
            "link_quality_proxy": 0.0,
            "channel_variation": float("nan"),
            "best_beam_idx": 0,
            "best_beam_snr_db": -30.0,
            "data_validity": "NO_DETECTED_PATH",
            "degradation_label": 1,
            "outage_label": 1,
        }
        return features, zero_beam_gains, nan_beam_snrs

    coeff_iso = a_iso[path_indices]
    taus_valid = taus[path_indices]
    dopp_valid = dopp_all[path_indices]
    amps = np.abs(coeff_iso)
    powers = amps ** 2
    total_power = float(np.sum(powers))

    if not np.isfinite(total_power) or total_power <= 0.0:
        features = {
            "distance_to_gnb_m": dist_m,
            "los_available": bool(los_valid_flag),
            "multipath_detected": False,
            "path_count": 0,
            "specular_path_count": 0,
            "diffraction_path_count": 0,
            "first_arrival_delay_ns": float("nan"),
            "geometric_direct_delay_ns": geom_delay_ns,
            "excess_first_arrival_ns": float("nan"),
            "strongest_path_amplitude": float("nan"),
            "total_path_power_statistic": float("nan"),
            "incoherent_channel_gain_db": float("nan"),
            "wideband_cfr_mean_gain_db": float("nan"),
            "cfr_frequency_selectivity_db": float("nan"),
            "rms_delay_spread_ns": float("nan"),
            "mean_excess_delay_ns": float("nan"),
            "maximum_excess_delay_ns": float("nan"),
            "path_amplitude_mean": float("nan"),
            "path_amplitude_std": float("nan"),
            "path_delay_mean_ns": float("nan"),
            "path_delay_std_ns": float("nan"),
            "doppler_hz": float("nan"),
            "max_abs_doppler_hz": float("nan"),
            "doppler_spread_hz": float("nan"),
            "rx_power_proxy_dbm": float("nan"),
            "snr_proxy_db": float("nan"),
            "link_quality_proxy": 0.0,
            "channel_variation": float("nan"),
            "best_beam_idx": 0,
            "best_beam_snr_db": -30.0,
            "data_validity": "INVALID_NUMERICAL",
            "degradation_label": 1,
            "outage_label": 1,
        }
        return features, zero_beam_gains, nan_beam_snrs

    weights = powers / total_power
    first_delay = float(np.min(taus_valid))
    rel_delays = taus_valid - first_delay
    mean_excess = float(np.sum(weights * rel_delays))
    rms_delay = float(np.sqrt(np.sum(weights * (rel_delays - mean_excess) ** 2)))
    max_excess = float(np.max(rel_delays))

    # Interaction classification (Sionna RT 2.2.1: 1=SPECULAR, 8=DIFFRACTION)
    diff_count = 0
    spec_count = 0
    for pidx in path_indices:
        if interactions.ndim == 4:
            seq = interactions[:, rx_idx, tx_idx, pidx]
        elif interactions.ndim == 5:
            seq = interactions[:, rx_idx, tx_idx, 0, pidx]
        else:
            seq = interactions[:, rx_idx, 0, tx_idx, 0, pidx]
        seq_ints = [int(x) for x in seq if int(x) != 0]
        if 8 in seq_ints:
            diff_count += 1
        elif 1 in seq_ints:
            spec_count += 1

    # Wideband CFR metrics on element 0
    h_iso_f = cfr[rx_idx, 0, tx_idx, 0, 0, :]  # (num_subcarriers,)
    cfr_pow_f = np.abs(h_iso_f) ** 2
    cfr_mean_gain = float(np.mean(cfr_pow_f))
    cfr_mean_db = float(10.0 * np.log10(max(cfr_mean_gain, 1e-30)))
    cfr_db_f = 10.0 * np.log10(np.maximum(cfr_pow_f, 1e-30))
    cfr_selectivity_db = float(np.std(cfr_db_f))

    incoh_gain_db = float(10.0 * np.log10(total_power))
    dopp_metrics = extract_doppler_metrics(dopp_valid, powers)

    # Link-budget proxy computed from wideband CFR average gain (physically coherent across subcarriers)
    rx_power_dbm, snr_db, lq = channel_gain_to_snr(
        cfr_mean_gain if cfr_mean_gain > 0 else total_power,
        link_budget,
        tx_power_dbm=tx_power_dbm,
    )

    # Beam codebook evaluation across all 16 beams using full antenna-resolved CFR
    h_ant_f = cfr[rx_idx, 0, tx_idx, :, 0, :]  # (num_tx_ant, num_subcarriers)
    if h_ant_f.shape[0] == codebook.num_antennas:
        beam_gains = codebook.evaluate_cfr(h_ant_f)
    else:
        beam_gains = np.full(num_beams, cfr_mean_gain, dtype=np.float64)

    beam_snrs = np.array(
        [
            channel_gain_to_snr(float(bg), link_budget, tx_power_dbm=tx_power_dbm)[1]
            if bg > 0
            else -30.0
            for bg in beam_gains
        ],
        dtype=np.float64,
    )
    best_beam_idx = int(np.argmax(beam_snrs))
    best_beam_snr_db = float(beam_snrs[best_beam_idx])

    # Consecutive sample variation
    if prev_snr_db is not None and np.isfinite(prev_snr_db) and np.isfinite(snr_db):
        channel_var = float(abs(snr_db - prev_snr_db))
        snr_drop = float(prev_snr_db - snr_db)
    else:
        channel_var = 0.0
        snr_drop = 0.0

    # Transparent operational labels (distinct from LoS/NLoS!)
    outage_label = int((not np.isfinite(snr_db)) or (snr_db < link_budget.snr_outage_threshold_db))
    degraded = (
        outage_label == 1
        or snr_db < link_budget.snr_degradation_threshold_db
        or (rms_delay * 1e9) > link_budget.delay_spread_degradation_ns
        or (snr_drop >= link_budget.snr_drop_degradation_db and not los_valid_flag)
    )

    features = {
        "distance_to_gnb_m": dist_m,
        "los_available": bool(los_valid_flag),
        "multipath_detected": True,
        "path_count": int(len(path_indices)),
        "specular_path_count": int(spec_count),
        "diffraction_path_count": int(diff_count),
        "first_arrival_delay_ns": float(first_delay * 1e9),
        "geometric_direct_delay_ns": geom_delay_ns,
        "excess_first_arrival_ns": float(first_delay * 1e9 - geom_delay_ns),
        "strongest_path_amplitude": float(np.max(amps)),
        "total_path_power_statistic": total_power,
        "incoherent_channel_gain_db": incoh_gain_db,
        "wideband_cfr_mean_gain_db": cfr_mean_db,
        "cfr_frequency_selectivity_db": cfr_selectivity_db,
        "rms_delay_spread_ns": float(rms_delay * 1e9),
        "mean_excess_delay_ns": float(mean_excess * 1e9),
        "maximum_excess_delay_ns": float(max_excess * 1e9),
        "path_amplitude_mean": float(np.mean(amps)),
        "path_amplitude_std": float(np.std(amps)),
        "path_delay_mean_ns": float(np.mean(taus_valid) * 1e9),
        "path_delay_std_ns": float(np.std(taus_valid) * 1e9),
        "doppler_hz": dopp_metrics["doppler_hz"],
        "max_abs_doppler_hz": dopp_metrics["max_abs_doppler_hz"],
        "doppler_spread_hz": dopp_metrics["doppler_spread_hz"],
        "rx_power_proxy_dbm": rx_power_dbm,
        "snr_proxy_db": snr_db,
        "link_quality_proxy": lq,
        "channel_variation": channel_var,
        "best_beam_idx": best_beam_idx,
        "best_beam_snr_db": best_beam_snr_db,
        "data_validity": "VALID",
        "degradation_label": int(degraded),
        "outage_label": outage_label,
    }
    return features, beam_gains, beam_snrs
