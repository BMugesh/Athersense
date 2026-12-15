"""Multi-sensor timestamp alignment, cross-sensor pairing, and GNN track association (zero GT IDs)."""

from __future__ import annotations

from typing import List, Sequence, Tuple

import numpy as np
from scipy.optimize import linear_sum_assignment

from sensing.bistatic.bistatic_geometry import bistatic_h_and_jacobian
from sensing.bistatic.bistatic_observation_models import BistaticDetectionRecord
from sensing.detection.detection_models import DetectionRecord
from sensing.tracking.ekf_tracker import wrap_angle_rad


def associate_mono_to_bistatic_detections(
    mono_dets: List[DetectionRecord],
    bi_dets: List[BistaticDetectionRecord],
    tx_pos: Sequence[float],
    rx_bi_pos: Sequence[float],
    max_cart_dist_m: float = 18.0,
    max_bistatic_sum_diff_m: float = 12.0,
    max_time_diff_s: float = 0.05,
) -> Tuple[List[Tuple[int, int]], List[int], List[int]]:
    """Pair monostatic and bistatic detections corresponding to the same physical target."""
    if not mono_dets or not bi_dets:
        return [], list(range(len(mono_dets))), list(range(len(bi_dets)))

    p_tx = np.asarray(tx_pos, dtype=np.float64)
    p_rx = np.asarray(rx_bi_pos, dtype=np.float64)
    large = 1e6
    cost = np.full((len(mono_dets), len(bi_dets)), large, dtype=np.float64)

    for i, md in enumerate(mono_dets):
        pm = np.array([md.est_x_m, md.est_y_m, md.est_z_m], dtype=np.float64)
        l_bi_from_m = float(np.linalg.norm(pm - p_tx) + np.linalg.norm(pm - p_rx))
        for j, bd in enumerate(bi_dets):
            if abs(md.timestamp_s - bd.timestamp_s) > max_time_diff_s:
                continue
            l_diff = abs(l_bi_from_m - bd.est_bistatic_path_length_m)
            if l_diff > max_bistatic_sum_diff_m:
                continue
            if bd.est_x_m is not None and bd.est_y_m is not None and bd.est_z_m is not None:
                pb = np.array([bd.est_x_m, bd.est_y_m, bd.est_z_m], dtype=np.float64)
                c_dist = float(np.linalg.norm(pm - pb))
                if c_dist <= max_cart_dist_m:
                    cost[i, j] = c_dist + 0.5 * l_diff
            else:
                cost[i, j] = l_diff

    r_ind, c_ind = linear_sum_assignment(cost)
    pairs, mm, mb = [], set(), set()
    for r, c in zip(r_ind, c_ind):
        if cost[r, c] < large * 0.5:
            pairs.append((int(r), int(c)))
            mm.add(int(r))
            mb.add(int(c))
    return pairs, [i for i in range(len(mono_dets)) if i not in mm], [j for j in range(len(bi_dets)) if j not in mb]


def associate_bistatic_to_tracks(
    tracks_pred: List[Tuple[str, np.ndarray, np.ndarray]],
    bi_dets: List[BistaticDetectionRecord],
    tx_pos: Sequence[float],
    rx_bi_pos: Sequence[float],
    R_bi_cov: np.ndarray,
    mahalanobis_gate_sq: float = 35.0,
    max_angle_gate_deg: float = 15.0,
) -> Tuple[List[Tuple[str, int, str]], List[str], List[int]]:
    """Associate bistatic detections to predicted 6-state tracks via full bistatic or AoA-only gating.

    Returns:
        (matches [(track_id, det_idx, update_mode)], unmatched_track_ids, unmatched_det_indices)
        where update_mode is 'full_bistatic' or 'aoa_only' (when NLoS excess path length skews L_bi).
    """
    n_t, n_d = len(tracks_pred), len(bi_dets)
    if n_t == 0 or n_d == 0:
        return [], [t[0] for t in tracks_pred], list(range(n_d))

    large = 1e6
    cost = np.full((n_t, n_d), large, dtype=np.float64)
    modes = {}

    for i, (tid, x_p, P_p) in enumerate(tracks_pred):
        z_pred, H = bistatic_h_and_jacobian(x_p, tx_pos, rx_bi_pos)
        S = H @ P_p @ H.T + R_bi_cov
        S_ang = S[1:3, 1:3]

        for j, det in enumerate(bi_dets):
            z = np.array(
                [
                    det.est_bistatic_path_length_m,
                    np.deg2rad(det.est_zenith_theta_deg),
                    np.deg2rad(det.est_azimuth_phi_deg),
                    det.est_bistatic_range_rate_mps,
                ],
                dtype=np.float64,
            )
            y = z - z_pred
            y[1] = wrap_angle_rad(y[1])
            y[2] = wrap_angle_rad(y[2])
            ang_err_deg = float(np.rad2deg(np.hypot(y[1], y[2])))
            if ang_err_deg > max_angle_gate_deg:
                continue

            try:
                d2_full = float(y.T @ np.linalg.solve(S, y))
            except np.linalg.LinAlgError:
                d2_full = 1e9

            if d2_full <= mahalanobis_gate_sq and (det.est_z_m is None or det.est_z_m >= -5.0):
                cost[i, j] = d2_full
                modes[(i, j)] = "full_bistatic"
            else:
                # Check if bearing-only (AoA) matches tightly despite NLoS wall-bounce excess path length
                y_ang = y[1:3]
                try:
                    d2_ang = float(y_ang.T @ np.linalg.solve(S_ang, y_ang))
                except np.linalg.LinAlgError:
                    d2_ang = 1e9
                if d2_ang <= 16.0 and det.snr_db >= 5.0:
                    cost[i, j] = 20.0 + d2_ang
                    modes[(i, j)] = "aoa_only"

    r_ind, c_ind = linear_sum_assignment(cost)
    matched, mt, md = [], set(), set()
    for r, c in zip(r_ind, c_ind):
        if cost[r, c] < large * 0.5:
            matched.append((tracks_pred[r][0], int(c), modes[(int(r), int(c))]))
            mt.add(int(r))
            md.add(int(c))
    return matched, [tracks_pred[i][0] for i in range(n_t) if i not in mt], [j for j in range(n_d) if j not in md]
