"""Shared geometric analytical link estimator and causal Phase 8.6 feature builder.

Provides:
1. First-principles geometric + 1st-order reflection analytical link & 16-beam SNR
   estimation for `INTERACTIVE_GEOMETRIC_TWIN` when per-tick Sionna RT is not run.
   Every output carries explicit `source="geometric_estimate"`, `verified=False`.
2. A single shared causal feature builder used by BOTH `PAIRED_CACHE_LIVE` and
   `INTERACTIVE_GEOMETRIC_TWIN` so genuine 3D mesh distances (`nearest_building_dist_m`,
   `nearest_facade_dist_m`), acceleration, visibility transitions, and Doppler/backup
   history reach `CausalPropagationPredictor` without hardcoded placeholders.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from controller.beam_manager import BeamCodebook
from network_intelligence.phase8_5.geometry import (
    GeometricVisibilityKernel,
    ReflectionKernel,
    VisibilityResult,
    VisibilityStatus,
)
from network_intelligence.phase8_5.propagation.propagation_features import (
    extract_causal_propagation_features,
)
from simulation.channel_feature_extractor import C_LIGHT, channel_gain_to_snr
from simulation.simulation_config import LinkBudgetConfig


def _safe_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def compute_fspl_db(dist_m: float, freq_hz: float = 28e9) -> float:
    d = max(1.0, float(dist_m))
    lam = C_LIGHT / float(freq_hz)
    return float(20.0 * math.log10(4.0 * math.pi * d / lam))


def compute_kinematic_doppler_hz(
    pos_m: Sequence[float],
    vel_mps: Sequence[float],
    gnb_pos_m: Sequence[float],
    freq_hz: float = 28e9,
) -> float:
    """Line-of-sight radial Doppler shift in Hz: -(v · u_gnb_to_uav) * fc / c."""
    p = np.asarray(pos_m[:3], dtype=np.float64)
    v = np.asarray(vel_mps[:3], dtype=np.float64)
    g = np.asarray(gnb_pos_m[:3], dtype=np.float64)
    rel = p - g
    d = float(np.linalg.norm(rel))
    if d < 1e-6:
        return 0.0
    u_los = rel / d
    radial_vel = float(np.dot(v, u_los))
    return float(-radial_vel * (float(freq_hz) / C_LIGHT))


def _gnb_local_basis(gnb_pos: Sequence[float], look_at: Sequence[float]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    g = np.asarray(gnb_pos[:3], dtype=np.float64)
    la = np.asarray(look_at[:3], dtype=np.float64)
    fwd = la - g
    n_fwd = float(np.linalg.norm(fwd))
    e_fwd = fwd / n_fwd if n_fwd > 1e-6 else np.array([1.0, 0.0, 0.0], dtype=np.float64)

    world_up = np.array([0.0, 0.0, 1.0], dtype=np.float64)
    left = np.cross(world_up, e_fwd)
    n_left = float(np.linalg.norm(left))
    if n_left < 1e-6:
        left = np.cross(np.array([0.0, 1.0, 0.0], dtype=np.float64), e_fwd)
        n_left = float(np.linalg.norm(left))
    e_left = left / max(n_left, 1e-6)
    e_up = np.cross(e_fwd, e_left)
    return e_fwd, e_left, e_up


@dataclass(frozen=True)
class GeometricLinkEstimate:
    """Explicitly labeled analytical/geometric channel estimate (NOT Sionna RT)."""

    gnb_id: str
    geom_los: bool
    vis_status: str
    path_distance_m: float
    fspl_db: float
    estimated_iso_snr_db: float
    estimated_best_beam_idx: int
    estimated_best_beam_snr_db: float
    estimated_link_quality: float
    estimated_doppler_hz: float
    estimated_delay_spread_ns: float
    beam_snrs_db: np.ndarray
    reflection_count: int
    obstruction_building_id: Optional[str]
    obstruction_distance_m: Optional[float]
    source: str = "geometric_estimate"
    verified: bool = False


def estimate_geometric_link_for_gnb(
    *,
    gnb_id: str,
    gnb_pos: Sequence[float],
    gnb_look_at: Sequence[float],
    tx_power_dbm: float,
    target_id: str,
    target_pos: Sequence[float],
    target_vel: Sequence[float],
    vis_res: VisibilityResult,
    reflection_candidates: Sequence[Any],
    codebook: BeamCodebook,
    link_budget: LinkBudgetConfig,
    freq_hz: float = 28e9,
    nlos_diffraction_loss_db: float = 21.0,
    reflection_loss_db: float = 12.0,
) -> GeometricLinkEstimate:
    """Estimate isotropic SNR, 16-beam SNRs, Doppler, and delay spread from 3D geometry."""
    p = np.asarray(target_pos[:3], dtype=np.float64)
    g = np.asarray(gnb_pos[:3], dtype=np.float64)
    dist_m = float(vis_res.path_distance_m or max(1.0, float(np.linalg.norm(p - g))))
    fspl_db = compute_fspl_db(dist_m, freq_hz=freq_hz)
    geom_los = vis_res.status == VisibilityStatus.LOS

    e_fwd, e_left, e_up = _gnb_local_basis(g, gnb_look_at)
    rel_u = (p - g) / max(float(np.linalg.norm(p - g)), 1e-6)
    u_local_los = np.array(
        [float(np.dot(rel_u, e_fwd)), float(np.dot(rel_u, e_left)), float(np.dot(rel_u, e_up))],
        dtype=np.float64,
    )
    sector_gain = max(0.15, float(u_local_los[0])) if u_local_los[0] > 0.0 else 0.15

    # Build incoherent path taps (tx_ant, n_paths) consistent with Sionna channel_gain_to_snr
    path_vectors: List[np.ndarray] = []
    path_powers: List[float] = []
    path_delays_ns: List[float] = []

    direct_loss_db = fspl_db if geom_los else (fspl_db + nlos_diffraction_loss_db)
    p_direct = (10.0 ** (-direct_loss_db / 10.0)) * (sector_gain ** 2)
    phases_dir = 2.0 * np.pi * (codebook.positions_wavelengths @ u_local_los)
    a_dir = math.sqrt(max(p_direct, 1e-18)) * np.exp(1j * phases_dir)
    path_vectors.append(a_dir)
    path_powers.append(p_direct)
    path_delays_ns.append(dist_m / C_LIGHT * 1e9)

    valid_refls = [c for c in reflection_candidates if getattr(c, "valid", False) and getattr(c, "tx_id", None) == gnb_id]
    for cand in valid_refls:
        r_len = max(1.0, float(cand.path_length_m))
        r_pt = np.asarray(cand.reflection_point_m, dtype=np.float64)
        u_ref_w = r_pt - g
        nr = float(np.linalg.norm(u_ref_w))
        if nr < 1e-6:
            continue
        u_ref_w /= nr
        u_ref_l = np.array(
            [float(np.dot(u_ref_w, e_fwd)), float(np.dot(u_ref_w, e_left)), float(np.dot(u_ref_w, e_up))],
            dtype=np.float64,
        )
        r_sector = max(0.15, float(u_ref_l[0])) if u_ref_l[0] > 0.0 else 0.15
        r_loss_db = compute_fspl_db(r_len, freq_hz=freq_hz) + reflection_loss_db
        p_refl = (10.0 ** (-r_loss_db / 10.0)) * (r_sector ** 2)
        phases_r = 2.0 * np.pi * (codebook.positions_wavelengths @ u_ref_l)
        path_vectors.append(math.sqrt(max(p_refl, 1e-18)) * np.exp(1j * phases_r))
        path_powers.append(p_refl)
        path_delays_ns.append(r_len / C_LIGHT * 1e9)

    total_iso_gain = float(sum(path_powers))
    _, iso_snr_db, lq = channel_gain_to_snr(total_iso_gain, link_budget, tx_power_dbm=tx_power_dbm)
    if not math.isfinite(iso_snr_db):
        iso_snr_db = -30.0

    cir_mat = np.column_stack(path_vectors)
    beam_gains = codebook.evaluate_cir_incoherent(cir_mat)
    beam_snrs = np.empty(codebook.num_beams, dtype=np.float64)
    for b_idx, bg in enumerate(beam_gains):
        _, b_snr, _ = channel_gain_to_snr(float(bg), link_budget, tx_power_dbm=tx_power_dbm)
        beam_snrs[b_idx] = b_snr if math.isfinite(b_snr) else -30.0

    best_beam_idx = int(np.argmax(beam_snrs))
    best_beam_snr = float(beam_snrs[best_beam_idx])

    if len(path_delays_ns) >= 2 and total_iso_gain > 0.0:
        w = np.asarray(path_powers, dtype=np.float64) / total_iso_gain
        d_arr = np.asarray(path_delays_ns, dtype=np.float64)
        mean_d = float(np.sum(w * d_arr))
        ds_ns = float(math.sqrt(max(0.0, float(np.sum(w * (d_arr - mean_d) ** 2)))))
    else:
        ds_ns = 0.0

    dopp_hz = compute_kinematic_doppler_hz(target_pos, target_vel, g, freq_hz=freq_hz)

    return GeometricLinkEstimate(
        gnb_id=gnb_id,
        geom_los=geom_los,
        vis_status=vis_res.status.value,
        path_distance_m=round(dist_m, 4),
        fspl_db=round(fspl_db, 3),
        estimated_iso_snr_db=round(float(iso_snr_db), 3),
        estimated_best_beam_idx=best_beam_idx,
        estimated_best_beam_snr_db=round(best_beam_snr, 3),
        estimated_link_quality=round(float(lq), 4),
        estimated_doppler_hz=round(dopp_hz, 3),
        estimated_delay_spread_ns=round(ds_ns, 3),
        beam_snrs_db=beam_snrs,
        reflection_count=len(valid_refls),
        obstruction_building_id=vis_res.obstructing_building_id,
        obstruction_distance_m=vis_res.distance_to_obstruction_m,
    )


def build_phase8_6_causal_feature_row(
    *,
    entity_id: str,
    position_m: Sequence[float],
    velocity_mps: Sequence[float],
    prev_velocity_mps: Optional[Sequence[float]],
    dt_s: float,
    primary_gnb_id: str,
    primary_gnb_pos: Sequence[float],
    vis_kernel: GeometricVisibilityKernel,
    refl_kernel: ReflectionKernel,
    past_visibility_history: Sequence[bool],
    past_snr_history: Sequence[float],
    prev_obs: Optional[Dict[str, Any]],
    current_vis_result: Optional[VisibilityResult] = None,
    freq_hz: float = 28e9,
    telemetry_available: bool = True,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Build complete strictly causal Phase 8.6 feature row from real geometry & temporal history.

    Zero hardcoded `15.0 m` distances or fake defaults. Unavailable temporal/RF features
    remain explicit `None`.
    """
    p = np.asarray(position_m[:3], dtype=np.float64)
    v = np.asarray(velocity_mps[:3], dtype=np.float64)

    if prev_velocity_mps is not None and dt_s > 1e-6:
        vp = np.asarray(prev_velocity_mps[:3], dtype=np.float64)
        accel_vec = tuple(float(np.clip((v[k] - vp[k]) / float(dt_s), -15.0, 15.0)) for k in range(3))
        accel_available = True
    else:
        accel_vec = (0.0, 0.0, 0.0)
        accel_available = False

    prev_safe = (prev_obs or {}) if telemetry_available else {}
    prev_snr = _safe_float(prev_safe.get("snr_db"))
    prev_los_raw = prev_safe.get("los_available")
    prev_los = bool(prev_los_raw) if prev_los_raw is not None else None
    prev_ds = _safe_float(prev_safe.get("delay_spread_ns"))
    prev_dop = _safe_float(prev_safe.get("doppler_hz"))
    prev_bk_snr = _safe_float(prev_safe.get("backup_snr_db"))
    prev_bk_los_raw = prev_safe.get("backup_los_available")
    prev_bk_los = bool(prev_bk_los_raw) if prev_bk_los_raw is not None else None

    base_feats = extract_causal_propagation_features(
        position_m=p,
        velocity_mps=v,
        acceleration_mps2=accel_vec,
        gnb_position_m=primary_gnb_pos,
        vis_kernel=vis_kernel,
        refl_kernel=refl_kernel,
        entity_id=entity_id,
        gnb_id=primary_gnb_id,
        past_visibility_history=past_visibility_history,
        past_verified_snr_db=prev_snr,
        past_verified_los=prev_los,
        dt_s=dt_s,
    )

    # Strictly causal forward ray probes along current velocity (never future ground truth)
    vis_now = current_vis_result or vis_kernel.check_visibility(primary_gnb_id, primary_gnb_pos, entity_id, p)
    p05 = (float(p[0] + v[0] * 0.5), float(p[1] + v[1] * 0.5), float(p[2] + v[2] * 0.5))
    p10 = (float(p[0] + v[0] * 1.0), float(p[1] + v[1] * 1.0), float(p[2] + v[2] * 1.0))
    r05 = vis_kernel.check_visibility(primary_gnb_id, primary_gnb_pos, f"{entity_id}_proj_05", p05)
    r10 = vis_kernel.check_visibility(primary_gnb_id, primary_gnb_pos, f"{entity_id}_proj_10", p10)

    d_gnb_m = max(1.0, float(base_feats["distance_to_gnb_m"]))
    obs_d = vis_now.distance_to_obstruction_m or r10.distance_to_obstruction_m
    obs_ratio = float(obs_d) / d_gnb_m if obs_d is not None else 1.0

    win_s = list(past_snr_history[-4:]) if telemetry_available else []
    win_v = list(past_visibility_history[-4:])
    prev_slope = None
    if len(win_s) >= 2 and dt_s > 1e-6:
        prev_slope = round(float(np.clip((win_s[-1] - win_s[-2]) / float(dt_s), -40.0, 40.0)), 4)

    feat_row: Dict[str, Any] = {
        **base_feats,
        "proj_geom_nlos_0_5s": 1.0 if r05.status == VisibilityStatus.NLOS else 0.0,
        "proj_geom_nlos_1_0s": 1.0 if r10.status == VisibilityStatus.NLOS else 0.0,
        "proj_obstruction_ratio": round(obs_ratio, 4),
        "fspl_db_geom": round(compute_fspl_db(d_gnb_m, freq_hz=freq_hz), 3),
        "prev_verified_los": float(prev_los) if prev_los is not None else None,
        "prev_snr_slope_db_s": prev_slope,
        "prev_delay_spread_ns": round(prev_ds, 3) if prev_ds is not None else None,
        "prev_doppler_hz": round(prev_dop, 3) if prev_dop is not None else None,
        "prev_backup_snr_db": round(prev_bk_snr, 3) if prev_bk_snr is not None else None,
        "prev_backup_los": float(prev_bk_los) if prev_bk_los is not None else None,
        "snr_margin_primary_minus_backup_db": (
            round(prev_snr - prev_bk_snr, 4)
            if (prev_snr is not None and prev_bk_snr is not None)
            else None
        ),
        "snr_mean_4": round(float(np.mean(win_s)), 4) if win_s else None,
        "snr_min_4": round(float(np.min(win_s)), 4) if win_s else None,
        "snr_std_4": round(float(np.std(win_s)), 4) if len(win_s) >= 2 else (0.0 if win_s else None),
        "geom_los_frac_4": round(float(np.mean([1.0 if x else 0.0 for x in win_v])), 4) if win_v else None,
    }

    meta = {
        "nearest_building_source": "munich_3d_mesh_aabb" if feat_row.get("nearest_building_dist_m") is not None else "unavailable",
        "nearest_facade_source": "munich_3d_mesh_facades" if feat_row.get("nearest_facade_dist_m") is not None else "unavailable",
        "accel_source": "state_history_finite_diff" if accel_available else "initial_zero_no_prior_tick",
        "rf_history_source": str(prev_safe.get("source", "unavailable")) if (telemetry_available and prev_snr is not None) else "unavailable",
        "telemetry_available": bool(telemetry_available),
        "prev_obs_timestamp_s": prev_safe.get("timestamp_s") if telemetry_available else None,
    }
    return feat_row, meta
