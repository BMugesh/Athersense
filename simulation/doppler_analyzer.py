"""Doppler-shift extraction and geometry-vs-Doppler channel evolution validation."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import sionna.rt as rt

logger = logging.getLogger(__name__)


def extract_doppler_metrics(
    dopplers_hz: np.ndarray,
    powers: np.ndarray,
) -> Dict[str, float]:
    """Compute power-weighted mean Doppler, max |Doppler|, and RMS Doppler spread."""
    if len(dopplers_hz) == 0 or len(powers) == 0:
        return {
            "doppler_hz": float("nan"),
            "max_abs_doppler_hz": float("nan"),
            "doppler_spread_hz": float("nan"),
        }

    valid = np.isfinite(dopplers_hz) & np.isfinite(powers) & (powers > 0)
    if not np.any(valid):
        return {
            "doppler_hz": float("nan"),
            "max_abs_doppler_hz": float("nan"),
            "doppler_spread_hz": float("nan"),
        }

    d = np.asarray(dopplers_hz[valid], dtype=np.float64)
    p = np.asarray(powers[valid], dtype=np.float64)
    total_p = float(np.sum(p))
    weights = p / total_p

    mean_doppler = float(np.sum(weights * d))
    rms_spread = float(np.sqrt(np.sum(weights * (d - mean_doppler) ** 2)))
    max_abs = float(np.max(np.abs(d)))

    return {
        "doppler_hz": mean_doppler,
        "max_abs_doppler_hz": max_abs,
        "doppler_spread_hz": rms_spread,
    }


def evaluate_doppler_vs_geometry(
    scene_loader,
    tx_pos: List[float],
    frequency_hz: float = 28e9,
    sub_dt_s: float = 0.02,
    num_substeps: int = 5,
    output_path: Path | None = None,
) -> Dict[str, Any]:
    """Compare Doppler-only CIR evolution against full Sionna geometry recomputation.

    Evaluates two regimes:
      1. LoS open-plaza cruise (stationary visibility, short interval).
      2. Shadow-boundary crossing near Neues Rathaus (non-stationary visibility).
    """
    regimes = [
        {
            "name": "los_quasi_stationary",
            "start_pos": np.array([34.0, 85.0, 6.0], dtype=float),
            "velocity": np.array([6.0, 2.0, 0.0], dtype=float),
        },
        {
            "name": "shadow_boundary_transition",
            "start_pos": np.array([-6.0, 62.5, 2.5], dtype=float),
            "velocity": np.array([-10.0, -1.0, 0.0], dtype=float),
        },
    ]

    freqs = rt.subcarrier_frequencies(16, 100e6 / 16)
    solver = rt.PathSolver(deterministic=True)
    report_regimes: List[Dict[str, Any]] = []

    for regime in regimes:
        p0 = regime["start_pos"]
        vel = regime["velocity"]

        # 1. Anchor solve + Doppler-extrapolated CFR over `num_substeps`
        scene = scene_loader(frequency_hz=frequency_hz, merge_shapes=False)
        scene.tx_array = rt.PlanarArray(
            num_rows=1, num_cols=1, vertical_spacing=0.5, horizontal_spacing=0.5,
            pattern="iso", polarization="V",
        )
        scene.rx_array = rt.PlanarArray(
            num_rows=1, num_cols=1, vertical_spacing=0.5, horizontal_spacing=0.5,
            pattern="iso", polarization="V",
        )
        scene.add(rt.Transmitter(name="gNB", position=tx_pos))
        scene.add(rt.Receiver(name="Drone_anchor", position=p0.tolist(), velocity=vel.tolist()))

        anchor_paths = solver(
            scene=scene, max_depth=2, samples_per_src=10000, max_num_paths_per_src=100000,
            los=True, specular_reflection=True, diffuse_reflection=False, refraction=False,
            diffraction=True, edge_diffraction=False, synthetic_array=True, seed=42,
        )
        cfr_doppler = anchor_paths.cfr(
            frequencies=freqs, sampling_frequency=1.0 / sub_dt_s,
            num_time_steps=num_substeps, normalize_delays=False, out_type="numpy",
        )
        # shape: (1, 1, 1, 1, num_substeps, num_subcarriers)
        h_dopp = cfr_doppler[0, 0, 0, 0, :, :]

        # 2. Full geometry recomputation at each sub-step position
        scene_geom = scene_loader(frequency_hz=frequency_hz, merge_shapes=False)
        scene_geom.tx_array = scene.tx_array
        scene_geom.rx_array = scene.rx_array
        scene_geom.add(rt.Transmitter(name="gNB", position=tx_pos))
        for k in range(num_substeps):
            pk = p0 + (k * sub_dt_s) * vel
            scene_geom.add(rt.Receiver(name=f"UE_step_{k}", position=pk.tolist(), velocity=vel.tolist()))

        geom_paths = solver(
            scene=scene_geom, max_depth=2, samples_per_src=10000, max_num_paths_per_src=100000,
            los=True, specular_reflection=True, diffuse_reflection=False, refraction=False,
            diffraction=True, edge_diffraction=False, synthetic_array=True, seed=42,
        )
        cfr_geom = geom_paths.cfr(
            frequencies=freqs, sampling_frequency=1.0, num_time_steps=1,
            normalize_delays=False, out_type="numpy",
        )
        geom_valid = np.asarray(geom_paths.valid.numpy(), dtype=bool)

        step_records = []
        for k in range(num_substeps):
            hk_dopp = h_dopp[k, :]
            hk_geom = cfr_geom[k, 0, 0, 0, 0, :]
            p_dopp = float(np.mean(np.abs(hk_dopp) ** 2))
            p_geom = float(np.mean(np.abs(hk_geom) ** 2))
            rel_power_err_db = (
                float(10.0 * np.log10((p_dopp + 1e-30) / (p_geom + 1e-30)))
                if p_geom > 0
                else float("nan")
            )
            norm_d = float(np.linalg.norm(hk_dopp))
            norm_g = float(np.linalg.norm(hk_geom))
            cfr_cosine_sim = (
                float(np.abs(np.vdot(hk_dopp, hk_geom)) / (norm_d * norm_g))
                if (norm_d > 0 and norm_g > 0)
                else 0.0
            )
            step_records.append(
                {
                    "substep": k,
                    "dt_s": round(k * sub_dt_s, 4),
                    "displacement_m": float(np.linalg.norm(k * sub_dt_s * vel)),
                    "geom_path_count": int(np.sum(geom_valid[k, 0, :])),
                    "doppler_mean_gain": p_dopp,
                    "geometry_mean_gain": p_geom,
                    "gain_error_db": rel_power_err_db,
                    "cfr_cosine_similarity": cfr_cosine_sim,
                }
            )

        report_regimes.append(
            {
                "regime": regime["name"],
                "start_pos": p0.tolist(),
                "velocity_mps": vel.tolist(),
                "sub_dt_s": sub_dt_s,
                "steps": step_records,
            }
        )

    summary = {
        "methodology": (
            "Sionna RT computes continuous-time Doppler evolution via exp(j*2*pi*doppler*t) "
            "while keeping path delays, amplitudes, and visibility fixed from the anchor step. "
            "Consequently, Doppler-only extrapolation is valid only over short coherent intervals "
            "without blockage transitions, whereas dynamic trajectory simulation across urban streets "
            "requires periodic geometry-based path recomputation."
        ),
        "regimes": report_regimes,
    }
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
    return summary
