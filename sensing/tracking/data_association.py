"""Hungarian Global Nearest Neighbor (GNN) data association with Mahalanobis gating."""

from __future__ import annotations

from typing import Dict, List, Tuple

import numpy as np
from scipy.optimize import linear_sum_assignment

from sensing.detection.detection_models import DetectionRecord


def associate_detections_gnn(
    tracks_pred: List[Tuple[str, np.ndarray, np.ndarray]],
    detections: List[DetectionRecord],
    ekf,
    mahalanobis_gate_sq: float = 30.0,
    max_cartesian_gate_m: float = 20.0,
) -> Tuple[List[Tuple[str, int]], List[str], List[int]]:
    """Match predicted tracks to frame detections using Hungarian assignment.

    Returns:
        (matched_pairs [(track_id, det_idx)], unmatched_track_ids, unmatched_det_indices)
    """
    n_trk = len(tracks_pred)
    n_det = len(detections)
    if n_trk == 0 or n_det == 0:
        return [], [t[0] for t in tracks_pred], list(range(n_det))

    large_cost = 1e6
    cost = np.full((n_trk, n_det), large_cost, dtype=np.float64)

    for i, (_, x_p, P_p) in enumerate(tracks_pred):
        for j, det in enumerate(detections):
            cart_dist = float(np.linalg.norm(x_p[:3] - np.array([det.est_x_m, det.est_y_m, det.est_z_m])))
            if cart_dist > max_cartesian_gate_m:
                continue
            _, _, d2 = ekf.innovation(x_p, P_p, det)
            if d2 <= mahalanobis_gate_sq:
                cost[i, j] = d2

    row_ind, col_ind = linear_sum_assignment(cost)
    matched: List[Tuple[str, int]] = []
    matched_t = set()
    matched_d = set()
    for r, c in zip(row_ind, col_ind):
        if cost[r, c] < large_cost * 0.5:
            matched.append((tracks_pred[r][0], int(c)))
            matched_t.add(r)
            matched_d.add(int(c))

    unmatched_tracks = [tracks_pred[i][0] for i in range(n_trk) if i not in matched_t]
    unmatched_dets = [j for j in range(n_det) if j not in matched_d]
    return matched, unmatched_tracks, unmatched_dets
