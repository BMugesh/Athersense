"""Physics-based simulated indoor 5 GHz OFDM CSI & multipath propagation engine.

Models:
- Direct LoS path + specular single-bounce wall reflections via image-source method.
- Strict physical constraint: rays never bend arbitrarily around obstacles.
- Material penetration loss from `MATERIALS_5GHZ` when a segment intersects obstacles.
- Fresnel-zone human-body attenuation when a moving actor intersects or grazes a ray.
- 30-subcarrier complex OFDM CFR H(f_k, t) with Doppler phase shift, carrier phase jitter,
  thermal noise, RSSI, SNR, RMS delay spread, and optional missing/delayed packets.

All outputs carry `provenance = "SIMULATED_INDOOR_WIFI_CSI"` and `real_hardware = False`.
"""

from __future__ import annotations

import math
from typing import List, Optional, Sequence, Tuple

import numpy as np

from indoor_wifi.contracts import (
    AccessPointConfig,
    CsiFrame,
    HumanActor,
    IndoorObstacle,
    PathGeometry,
    RoomLayout,
    SIMULATION_PROVENANCE,
)
from indoor_wifi.environments import MATERIALS_5GHZ

SPEED_OF_LIGHT = 299_792_458.0


def _segment_intersects_aabb(
    p0: Tuple[float, float],
    p1: Tuple[float, float],
    ob: IndoorObstacle,
) -> bool:
    """Slab method segment-vs-AABB intersection in 2D."""
    x0, y0 = p0
    dx = p1[0] - x0
    dy = p1[1] - y0
    t_min, t_max = 0.0, 1.0

    for origin, delta, lo, hi in (
        (x0, dx, ob.x_min, ob.x_max),
        (y0, dy, ob.y_min, ob.y_max),
    ):
        if abs(delta) < 1e-12:
            if origin < lo or origin > hi:
                return False
        else:
            inv = 1.0 / delta
            t1 = (lo - origin) * inv
            t2 = (hi - origin) * inv
            if t1 > t2:
                t1, t2 = t2, t1
            t_min = max(t_min, t1)
            t_max = min(t_max, t2)
            if t_min > t_max:
                return False
    return True


def _point_to_segment_distance_and_t(
    pt: Tuple[float, float],
    p0: Tuple[float, float],
    p1: Tuple[float, float],
) -> Tuple[float, float]:
    """Return perpendicular distance from `pt` to segment `[p0, p1]` and parameter `t in [0, 1]`."""
    vx, vy = p1[0] - p0[0], p1[1] - p0[1]
    wx, wy = pt[0] - p0[0], pt[1] - p0[1]
    vv = vx * vx + vy * vy
    if vv < 1e-12:
        return math.hypot(wx, wy), 0.0
    t = max(0.0, min(1.0, (wx * vx + wy * vy) / vv))
    cx = p0[0] + t * vx
    cy = p0[1] + t * vy
    return math.hypot(pt[0] - cx, pt[1] - cy), t


def _fresnel_human_loss_db(
    actors: Sequence[HumanActor],
    segments: Sequence[Tuple[Tuple[float, float], Tuple[float, float]]],
    wavelength_m: float,
) -> float:
    """Compute smooth Fresnel-zone shadowing attenuation from human bodies near ray segments."""
    total_loss = 0.0
    for actor in actors:
        actor_max = 0.0
        for p0, p1 in segments:
            seg_len = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            if seg_len < 1e-6:
                continue
            dist, t = _point_to_segment_distance_and_t(actor.position_m, p0, p1)
            d1 = max(0.05, t * seg_len)
            d2 = max(0.05, (1.0 - t) * seg_len)
            r1 = math.sqrt(wavelength_m * d1 * d2 / max(d1 + d2, 1e-6))
            eff_radius = actor.body_radius_m + 0.6 * r1
            if dist <= actor.body_radius_m:
                loss = actor.body_attenuation_db
            elif dist < eff_radius + 0.35:
                # Smooth cosine rolloff outside torso into first Fresnel fringe
                frac = (dist - actor.body_radius_m) / max(eff_radius + 0.35 - actor.body_radius_m, 1e-6)
                loss = actor.body_attenuation_db * 0.5 * (1.0 + math.cos(math.pi * min(1.0, max(0.0, frac))))
            else:
                loss = 0.0
            actor_max = max(actor_max, loss)
        total_loss += actor_max
    return min(total_loss, 32.0)


def _beam_gain_db(departure_angle_rad: float, beam_idx: int, num_beams: int) -> float:
    """Directional phased-array beam gain proxy across `num_beams` uniform sectors."""
    steer_angle = -math.pi + (2.0 * math.pi * beam_idx) / max(1, num_beams)
    diff = math.atan2(
        math.sin(departure_angle_rad - steer_angle),
        math.cos(departure_angle_rad - steer_angle),
    )
    # Main lobe +6.5 dBi, back/side lobe floor -8 dBi
    main = math.exp(-0.5 * (diff / (math.pi / max(num_beams, 2))) ** 2)
    return -8.0 + 14.5 * main


def compute_room_paths(
    layout: RoomLayout,
    ap_pos: Tuple[float, float],
    client_pos: Tuple[float, float],
    actors: Sequence[HumanActor],
    extra_obstacles: Sequence[IndoorObstacle] = (),
    carrier_freq_hz: float = 5.2e9,
    include_reflections: bool = True,
) -> List[PathGeometry]:
    """Enumerate direct and image-source single-bounce wall reflection paths."""
    wavelength = SPEED_OF_LIGHT / carrier_freq_hz
    wall_mat = MATERIALS_5GHZ[layout.wall_material]
    all_obs = list(layout.obstacles) + list(extra_obstacles)

    raw_paths: List[Tuple[str, float, Tuple[Tuple[float, float], Tuple[float, float]], Optional[Tuple[float, float]]]] = [
        ("DIRECT", 1.0, ((ap_pos, client_pos),), None)
    ]

    if include_reflections:
        tx, ty = ap_pos
        rx, ry = client_pos
        w, d = layout.width_m, layout.depth_m
        mirrors = (
            ("REFLECT_W", (-tx, ty), "x", 0.0),
            ("REFLECT_E", (2.0 * w - tx, ty), "x", w),
            ("REFLECT_S", (tx, -ty), "y", 0.0),
            ("REFLECT_N", (tx, 2.0 * d - ty), "y", d),
        )
        for label, (mx, my), axis, plane_val in mirrors:
            if axis == "x":
                denom = rx - mx
                if abs(denom) < 1e-9:
                    continue
                t = (plane_val - mx) / denom
                if not (0.01 < t < 0.99):
                    continue
                ry_hit = my + t * (ry - my)
                if not (0.0 <= ry_hit <= d):
                    continue
                refl_pt = (plane_val, ry_hit)
            else:
                denom = ry - my
                if abs(denom) < 1e-9:
                    continue
                t = (plane_val - my) / denom
                if not (0.01 < t < 0.99):
                    continue
                rx_hit = mx + t * (rx - mx)
                if not (0.0 <= rx_hit <= w):
                    continue
                refl_pt = (rx_hit, plane_val)
            raw_paths.append((label, wall_mat.reflection_coeff, ((ap_pos, refl_pt), (refl_pt, client_pos)), refl_pt))

    results: List[PathGeometry] = []
    for ptype, r_coeff, segments, refl_pt in raw_paths:
        length = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in segments)
        length = max(length, 0.25)
        delay = length / SPEED_OF_LIGHT
        p0, p1 = segments[0]
        dep_ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])

        obs_loss = 0.0
        for ob in all_obs:
            mat = MATERIALS_5GHZ[ob.material]
            if any(_segment_intersects_aabb(a, b, ob) for a, b in segments):
                obs_loss += mat.penetration_loss_db

        hum_loss = _fresnel_human_loss_db(actors, segments, wavelength)
        los_clear = (obs_loss < 1.0 and hum_loss < 3.0)
        results.append(
            PathGeometry(
                path_type=ptype,
                length_m=length,
                delay_s=delay,
                departure_angle_rad=dep_ang,
                reflection_coeff=r_coeff,
                reflection_point_m=refl_pt,
                segments=segments,
                obstacle_loss_db=obs_loss,
                human_loss_db=hum_loss,
                los_clear=los_clear,
            )
        )
    return results


def best_beam_for_path(path: PathGeometry, num_beams: int) -> int:
    """Return beam index maximizing directional gain along `path.departure_angle_rad`."""
    return max(range(max(1, num_beams)), key=lambda b: _beam_gain_db(path.departure_angle_rad, b, num_beams))


def effective_noise_floor_dbm(noise_floor_dbm: float, interference_dbm: Optional[float] = None) -> float:
    """Combine thermal noise floor and co-channel interference power linearly (mW)."""
    n_mw = 10.0 ** (noise_floor_dbm / 10.0)
    if interference_dbm is None or not math.isfinite(interference_dbm):
        return float(noise_floor_dbm)
    i_mw = 10.0 ** (interference_dbm / 10.0)
    return float(10.0 * math.log10(max(n_mw + i_mw, 1e-30)))


def evaluate_link_snr_db(
    ap: AccessPointConfig,
    paths: Sequence[PathGeometry],
    beam_idx: int,
    *,
    include_reflections: bool = True,
    interference_dbm: Optional[float] = None,
    tx_power_offset_db: float = 0.0,
) -> Tuple[float, float, float]:
    """Return `(snr_or_sinr_db, rssi_dbm, rms_delay_spread_ns)` for `(ap, beam_idx)` noiselessly."""
    wavelength = SPEED_OF_LIGHT / ap.carrier_freq_hz
    total_rx_mw = 0.0
    delays: List[float] = []
    powers: List[float] = []

    for p in paths:
        if not include_reflections and p.path_type != "DIRECT":
            continue
        fspl_db = 20.0 * math.log10(4.0 * math.pi * max(p.length_m, 0.25) / wavelength)
        refl_loss_db = -20.0 * math.log10(max(p.reflection_coeff, 1e-3)) if p.path_type != "DIRECT" else 0.0
        b_gain_db = _beam_gain_db(p.departure_angle_rad, beam_idx, ap.num_beams)
        rx_dbm = (
            ap.tx_power_dbm
            + tx_power_offset_db
            + b_gain_db
            - fspl_db
            - refl_loss_db
            - p.obstacle_loss_db
            - p.human_loss_db
        )
        p_mw = 10.0 ** (rx_dbm / 10.0)
        total_rx_mw += p_mw
        delays.append(p.delay_s)
        powers.append(p_mw)

    rssi_dbm = 10.0 * math.log10(max(total_rx_mw, 1e-16))
    eff_noise = effective_noise_floor_dbm(ap.noise_floor_dbm, interference_dbm)
    snr_db = rssi_dbm - eff_noise
    p_sum = max(sum(powers), 1e-30)
    mean_tau = sum(pi * ti for pi, ti in zip(powers, delays)) / p_sum
    var_tau = sum(pi * (ti - mean_tau) ** 2 for pi, ti in zip(powers, delays)) / p_sum
    ds_ns = math.sqrt(max(var_tau, 0.0)) * 1e9
    return snr_db, rssi_dbm, ds_ns


def simulate_csi_frame(
    *,
    frame_id: str,
    timestamp_s: float,
    layout: RoomLayout,
    ap: AccessPointConfig,
    client_id: str,
    client_pos: Tuple[float, float],
    beam_idx: int,
    actors: Sequence[HumanActor],
    rng: np.random.Generator,
    extra_obstacles: Sequence[IndoorObstacle] = (),
    num_subcarriers: int = 30,
    bandwidth_hz: float = 20e6,
    noise_std_db: float = 0.8,
    phase_jitter_rad: float = 0.04,
    packet_drop_prob: float = 0.0,
    delay_prob: float = 0.0,
    max_delay_s: float = 0.15,
    include_reflections: bool = True,
    interference_dbm: Optional[float] = None,
    tx_power_offset_db: float = 0.0,
) -> CsiFrame:
    """Synthesize one noisy 30-subcarrier OFDM CSI frame with timestamps & impairments."""
    freqs = tuple(
        float(ap.carrier_freq_hz + (k - (num_subcarriers - 1) * 0.5) * (bandwidth_hz / max(num_subcarriers - 1, 1)))
        for k in range(num_subcarriers)
    )
    if packet_drop_prob > 0.0 and rng.random() < packet_drop_prob:
        return CsiFrame(
            frame_id=frame_id,
            timestamp_s=timestamp_s,
            rx_timestamp_s=timestamp_s,
            ap_id=ap.ap_id,
            client_id=client_id,
            beam_idx=beam_idx,
            subcarrier_freqs_hz=freqs,
            amplitudes=tuple(float("nan") for _ in freqs),
            phases_rad=tuple(float("nan") for _ in freqs),
            rssi_dbm=float("nan"),
            snr_db=float("nan"),
            rms_delay_spread_ns=float("nan"),
            path_count=0,
            is_missing=True,
            is_delayed=False,
        )

    delayed = delay_prob > 0.0 and rng.random() < delay_prob
    rx_ts = timestamp_s + (float(rng.uniform(0.02, max_delay_s)) if delayed else 0.0)

    paths = compute_room_paths(
        layout=layout,
        ap_pos=ap.position_m,
        client_pos=client_pos,
        actors=actors,
        extra_obstacles=extra_obstacles,
        carrier_freq_hz=ap.carrier_freq_hz,
        include_reflections=include_reflections,
    )
    active_paths = [p for p in paths if include_reflections or p.path_type == "DIRECT"]
    base_snr_db, base_rssi_dbm, ds_ns = evaluate_link_snr_db(
        ap,
        active_paths,
        beam_idx,
        include_reflections=include_reflections,
        interference_dbm=interference_dbm,
        tx_power_offset_db=tx_power_offset_db,
    )

    # Compute coherent complex CFR H(f_k, t)
    wavelength = SPEED_OF_LIGHT / ap.carrier_freq_hz
    eff_noise_dbm = effective_noise_floor_dbm(ap.noise_floor_dbm, interference_dbm)
    f_arr = np.asarray(freqs, dtype=np.float64)
    cfr = np.zeros(num_subcarriers, dtype=np.complex128)
    for p in active_paths:
        fspl_db = 20.0 * math.log10(4.0 * math.pi * max(p.length_m, 0.25) / wavelength)
        refl_loss_db = -20.0 * math.log10(max(p.reflection_coeff, 1e-3)) if p.path_type != "DIRECT" else 0.0
        b_gain_db = _beam_gain_db(p.departure_angle_rad, beam_idx, ap.num_beams)
        rx_dbm = (
            ap.tx_power_dbm
            + tx_power_offset_db
            + b_gain_db
            - fspl_db
            - refl_loss_db
            - p.obstacle_loss_db
            - p.human_loss_db
        )
        amp = 10.0 ** ((rx_dbm - eff_noise_dbm) / 20.0)

        # Physically motivated Doppler phase perturbation across ALL segments of each path
        # (direct segment or both incident + reflected bounce segments).
        doppler_rad = 0.0
        for actor in actors:
            min_seg_d = min(
                _point_to_segment_distance_and_t(actor.position_m, seg_a, seg_b)[0]
                for seg_a, seg_b in p.segments
            )
            if min_seg_d < 1.5:
                speed = math.hypot(actor.velocity_mps[0], actor.velocity_mps[1])
                doppler_rad += (
                    (2.0 * math.pi * speed / wavelength)
                    * (1.5 - min_seg_d)
                    * 0.25
                    * math.sin(timestamp_s * 6.0 + min_seg_d)
                )

        cfr += amp * np.exp(-1j * (2.0 * math.pi * f_arr * p.delay_s + doppler_rad))

    # Add thermal complex noise + mild carrier phase offset
    noise_sigma = 10.0 ** ((noise_std_db - 18.0) / 20.0) * max(float(np.mean(np.abs(cfr))) * 0.12, 0.05)
    cfr += rng.normal(0.0, noise_sigma, size=num_subcarriers) + 1j * rng.normal(0.0, noise_sigma, size=num_subcarriers)
    cfo_phase = float(rng.normal(0.0, phase_jitter_rad))
    cfr *= np.exp(1j * cfo_phase)

    amps = np.abs(cfr)
    phases = np.unwrap(np.angle(cfr))
    snr_meas = float(base_snr_db + rng.normal(0.0, noise_std_db))
    rssi_meas = float(base_rssi_dbm + rng.normal(0.0, noise_std_db))

    return CsiFrame(
        frame_id=frame_id,
        timestamp_s=timestamp_s,
        rx_timestamp_s=rx_ts,
        ap_id=ap.ap_id,
        client_id=client_id,
        beam_idx=beam_idx,
        subcarrier_freqs_hz=freqs,
        amplitudes=tuple(float(v) for v in amps),
        phases_rad=tuple(float(v) for v in phases),
        rssi_dbm=round(rssi_meas, 3),
        snr_db=round(snr_meas, 3),
        rms_delay_spread_ns=round(ds_ns, 3),
        path_count=len(active_paths),
        is_missing=False,
        is_delayed=delayed,
        provenance=SIMULATION_PROVENANCE,
        real_hardware=False,
    )
