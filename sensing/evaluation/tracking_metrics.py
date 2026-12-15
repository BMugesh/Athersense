"""CLEAR MOT (MOTA, IDF1, IDSW, FRAG, Continuity) and 3D tracked velocity metrics."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

from sensing.tracking.track_manager import TrackFrameSnapshot


def compute_tracking_metrics(
    per_frame_tracks: Dict[int, List[TrackFrameSnapshot]],
    gt_df: pd.DataFrame,
    gate_radius_m: float = 12.0,
) -> Dict[str, Any]:
    """Evaluate multi-target tracking (MOTA, IDF1, IDSW, FRAG, Continuity, 3D Pos & Vel RMSE)."""
    frame_ids = sorted(gt_df["frame_id"].unique())
    total_gt = int(len(gt_df))
    tp = fp = fn = idsw = frag = 0

    prev_gt_to_trk: Dict[str, str] = {}
    gt_was_tracked: Dict[str, bool] = {}
    pair_counts: Dict[Tuple[str, str], int] = {}
    gt_counts: Dict[str, int] = gt_df["target_id"].value_counts().to_dict()
    trk_counts: Dict[str, int] = {}

    pos_errs: List[float] = []
    vel_errs: List[float] = []

    for fid in frame_ids:
        fdf = gt_df[gt_df["frame_id"] == fid].reset_index(drop=True)
        snaps = per_frame_tracks.get(int(fid), [])
        for s in snaps:
            trk_counts[s.track_id] = trk_counts.get(s.track_id, 0) + 1

        if not snaps or fdf.empty:
            fn += len(fdf)
            fp += len(snaps)
            for _, gr in fdf.iterrows():
                gt_was_tracked[str(gr["target_id"])] = False
            continue

        t_pts = np.array([[s.est_x_m, s.est_y_m, s.est_z_m] for s in snaps], dtype=np.float64)
        g_pts = fdf[["pos_x_m", "pos_y_m", "pos_z_m"]].to_numpy(dtype=np.float64)
        dists = np.linalg.norm(t_pts[:, None, :] - g_pts[None, :, :], axis=-1)

        large = 1e6
        cost = np.where(dists <= gate_radius_m, dists, large)
        # Prefer preserving previous frame's track assignment on near-ties
        for ti, s in enumerate(snaps):
            for gi, gr in fdf.iterrows():
                if prev_gt_to_trk.get(str(gr["target_id"])) == s.track_id and cost[ti, gi] < large * 0.5:
                    cost[ti, gi] -= 0.5

        r_ind, c_ind = linear_sum_assignment(cost)
        matched_t, matched_g = set(), set()

        for r, c in zip(r_ind, c_ind):
            if cost[r, c] >= large * 0.5:
                continue
            s = snaps[int(r)]
            gr = fdf.iloc[int(c)]
            g_id = str(gr["target_id"])
            t_id = s.track_id

            matched_t.add(int(r))
            matched_g.add(int(c))
            tp += 1

            pair_counts[(g_id, t_id)] = pair_counts.get((g_id, t_id), 0) + 1
            if g_id in prev_gt_to_trk and prev_gt_to_trk[g_id] != t_id:
                idsw += 1
            if g_id in gt_was_tracked and not gt_was_tracked[g_id]:
                frag += 1
            prev_gt_to_trk[g_id] = t_id
            gt_was_tracked[g_id] = True

            pos_errs.append(float(dists[int(r), int(c)]))
            v_est = np.array([s.est_vx_mps, s.est_vy_mps, s.est_vz_mps], dtype=np.float64)
            v_gt = np.array([gr["vel_x_mps"], gr["vel_y_mps"], gr["vel_z_mps"]], dtype=np.float64)
            vel_errs.append(float(np.linalg.norm(v_est - v_gt)))

        fp += len(snaps) - len(matched_t)
        fn += len(fdf) - len(matched_g)
        for gi in range(len(fdf)):
            if gi not in matched_g:
                gt_was_tracked[str(fdf.iloc[gi]["target_id"])] = False

    mota = 1.0 - float(fn + fp + idsw) / max(total_gt, 1)

    # Global IDF1 via optimal GT-to-Track ID bipartite matching
    all_gids = sorted(gt_counts.keys())
    all_tids = sorted(trk_counts.keys())
    idtp = 0
    if all_gids and all_tids:
        mat = np.zeros((len(all_gids), len(all_tids)), dtype=np.float64)
        for i, gid in enumerate(all_gids):
            for j, tid in enumerate(all_tids):
                mat[i, j] = pair_counts.get((gid, tid), 0)
        ri, ci = linear_sum_assignment(-mat)
        idtp = int(sum(mat[r, c] for r, c in zip(ri, ci)))

    tot_pred = sum(trk_counts.values())
    idf1 = float(2.0 * idtp / max(total_gt + tot_pred, 1))
    continuity = float(tp / max(total_gt, 1))

    return {
        "total_gt_instances": total_gt,
        "tp_tracks": int(tp),
        "fp_tracks": int(fp),
        "fn_tracks": int(fn),
        "mota": round(mota, 4),
        "idf1": round(idf1, 4),
        "id_switches": int(idsw),
        "track_fragmentations": int(frag),
        "track_continuity": round(continuity, 4),
        "tracked_pos_3d_rmse_m": round(float(np.sqrt(np.mean(np.square(pos_errs)))), 4) if pos_errs else None,
        "tracked_vel_3d_rmse_mps": round(float(np.sqrt(np.mean(np.square(vel_errs)))), 4) if vel_errs else None,
        "unique_confirmed_track_ids": all_tids,
    }
