"""Independent frame-level detection evaluation (Hungarian matching, Pd, Pfa, Precision/Recall/F1)."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

from sensing.detection.detection_models import DetectionRecord


def match_detections_to_gt_frame(
    detections: List[DetectionRecord],
    gt_frame_df: pd.DataFrame,
    gate_radius_m: float = 10.0,
) -> Tuple[List[Tuple[int, int, float]], List[int], List[int]]:
    """Match frame detections to GT rows using Hungarian 3D distance assignment (no ID leakage)."""
    n_det = len(detections)
    n_gt = len(gt_frame_df)
    if n_det == 0 or n_gt == 0:
        return [], list(range(n_det)), list(range(n_gt))

    det_pts = np.array([[d.est_x_m, d.est_y_m, d.est_z_m] for d in detections], dtype=np.float64)
    gt_pts = gt_frame_df[["pos_x_m", "pos_y_m", "pos_z_m"]].to_numpy(dtype=np.float64)

    dists = np.linalg.norm(det_pts[:, None, :] - gt_pts[None, :, :], axis=-1)
    large = 1e6
    cost = np.where(dists <= gate_radius_m, dists, large)
    r_ind, c_ind = linear_sum_assignment(cost)

    matched = []
    md, mg = set(), set()
    for r, c in zip(r_ind, c_ind):
        if cost[r, c] < large * 0.5:
            matched.append((int(r), int(c), float(dists[r, c])))
            md.add(int(r))
            mg.add(int(c))
    return matched, [i for i in range(n_det) if i not in md], [j for j in range(n_gt) if j not in mg]


def compute_detection_metrics(
    per_frame_detections: Dict[int, List[DetectionRecord]],
    gt_df: pd.DataFrame,
    gate_radius_m: float = 10.0,
) -> Dict[str, Any]:
    """Compute Pd (overall, LoS, NLoS), Precision, Recall, F1, and FAR."""
    tp = fp = fn = 0
    tp_los = fn_los = 0
    tp_nlos = fn_nlos = 0
    matched_records: List[Dict[str, Any]] = []

    frame_ids = sorted(gt_df["frame_id"].unique())
    for fid in frame_ids:
        fdf = gt_df[gt_df["frame_id"] == fid].reset_index(drop=True)
        dets = per_frame_detections.get(int(fid), [])
        matches, un_det, un_gt = match_detections_to_gt_frame(dets, fdf, gate_radius_m=gate_radius_m)

        tp += len(matches)
        fp += len(un_det)
        fn += len(un_gt)

        for d_i, g_i, dist_m in matches:
            g_row = fdf.iloc[g_i]
            d_obj = dets[d_i]
            if bool(g_row["gt_los_visible"]):
                tp_los += 1
            else:
                tp_nlos += 1
            matched_records.append(
                {
                    "frame_id": int(fid),
                    "target_id": str(g_row["target_id"]),
                    "gt_los_visible": bool(g_row["gt_los_visible"]),
                    "match_dist_m": dist_m,
                    "det": d_obj,
                    "gt": g_row.to_dict(),
                }
            )

        for g_i in un_gt:
            if bool(fdf.iloc[g_i]["gt_los_visible"]):
                fn_los += 1
            else:
                fn_nlos += 1

    pd_all = float(tp / (tp + fn)) if (tp + fn) > 0 else 0.0
    pd_los = float(tp_los / (tp_los + fn_los)) if (tp_los + fn_los) > 0 else None
    pd_nlos = float(tp_nlos / (tp_nlos + fn_nlos)) if (tp_nlos + fn_nlos) > 0 else None
    prec = float(tp / (tp + fp)) if (tp + fp) > 0 else 0.0
    rec = pd_all
    f1 = float(2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    far = float(fp / max(len(frame_ids), 1))

    return {
        "tp": int(tp),
        "fp": int(fp),
        "fn": int(fn),
        "pd_overall": round(pd_all, 4),
        "pd_los": round(pd_los, 4) if pd_los is not None else None,
        "pd_nlos": round(pd_nlos, 4) if pd_nlos is not None else None,
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1_score": round(f1, 4),
        "false_alarms_per_frame": round(far, 4),
        "matched_pairs": matched_records,
    }
