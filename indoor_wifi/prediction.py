"""Causal indoor Wi-Fi channel & obstruction forecasting at 250 ms, 500 ms, and 1000 ms.

Evaluates three models strictly without future-data leakage across:
- `unseen_trajectories` (held-out seeds on training layouts)
- `unseen_layouts` (completely held-out room layouts: `CONFERENCE_ROOM`, `CORRIDOR_LAB`)

Model families:
1. Persistence baseline
2. Random Forest (calibrated classifier + regressor)
3. PyTorch GRU (compact temporal sequence classifier + regressor)
"""

from __future__ import annotations

import math
import zlib
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import brier_score_loss, f1_score, precision_score, recall_score, roc_auc_score
import torch
import torch.nn as nn

from indoor_wifi.contracts import HumanActor, IndoorTrack, RoomLayout
from indoor_wifi.environments import get_room_layout, list_heldout_layout_ids, list_train_layout_ids
from indoor_wifi.physics_csi import (
    _point_to_segment_distance_and_t,
    best_beam_for_path,
    compute_room_paths,
    evaluate_link_snr_db,
    simulate_csi_frame,
)
from indoor_wifi.sensing_tracking import (
    CsiMovementDetector,
    MultiObjectEkfTracker,
    synthesize_indoor_sensor_detections,
)
from indoor_wifi.trajectories import generate_human_trajectory_sequence

HORIZONS_STEPS: Dict[str, int] = {"250ms": 1, "500ms": 2, "1000ms": 4}
SEQ_LEN = 4
FEATURE_NAMES: Tuple[str, ...] = (
    "cur_snr_db",
    "cur_rssi_dbm",
    "cur_delay_spread_ns",
    "amp_var_score",
    "phase_var_score",
    "rssi_delta_db",
    "disturbance_flag",
    "min_track_dist_to_ray_m",
    "min_track_closing_speed_mps",
    "predicted_ray_dist_m",
    "num_confirmed_tracks",
    "snr_delta_1",
)


def _compute_ece(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = max(1, len(y_true))
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        mask = (y_prob >= lo) & (y_prob < hi if i < n_bins - 1 else y_prob <= hi)
        if np.any(mask):
            ece += (np.sum(mask) / n) * abs(float(np.mean(y_true[mask])) - float(np.mean(y_prob[mask])))
    return float(ece)


def _binary_metrics(y_true: np.ndarray, y_prob: np.ndarray, thr: float = 0.5) -> Dict[str, float]:
    y_pred = (y_prob >= thr).astype(np.int64)
    auc = (
        float(roc_auc_score(y_true, y_prob))
        if len(np.unique(y_true)) >= 2
        else 0.5
    )
    return {
        "n": int(len(y_true)),
        "pos_rate": round(float(np.mean(y_true)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(auc, 4),
        "brier": round(float(brier_score_loss(y_true, np.clip(y_prob, 0.0, 1.0))), 4),
        "ece": round(_compute_ece(y_true, np.clip(y_prob, 0.0, 1.0)), 4),
    }


def _reg_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    err = y_pred - y_true
    ss_res = float(np.sum(err ** 2))
    ss_tot = float(np.sum((y_true - float(np.mean(y_true))) ** 2))
    r2 = float(1.0 - ss_res / ss_tot) if ss_tot > 1e-9 else 0.0
    return {
        "n": int(len(y_true)),
        "mae_db": round(float(np.mean(np.abs(err))), 4),
        "rmse_db": round(float(np.sqrt(np.mean(err ** 2))), 4),
        "r2": round(r2, 4),
    }


class _CompactIndoorGRU(nn.Module):
    def __init__(self, input_dim: int, hidden_dim: int = 24) -> None:
        super().__init__()
        self.gru = nn.GRU(input_dim, hidden_dim, batch_first=True)
        self.norm = nn.LayerNorm(hidden_dim)
        self.head = nn.Linear(hidden_dim, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out, _ = self.gru(x)
        return self.head(self.norm(out[:, -1, :])).squeeze(-1)


def _train_predict_gru(
    X_tr_seq: np.ndarray,
    y_tr: np.ndarray,
    X_eval_list: Sequence[np.ndarray],
    *,
    task: str,
    seed: int = 42,
    epochs: int = 35,
) -> List[np.ndarray]:
    torch.manual_seed(seed)
    np.random.seed(seed)
    mean = X_tr_seq.mean(axis=(0, 1), keepdims=True)
    std = np.where(X_tr_seq.std(axis=(0, 1), keepdims=True) > 1e-5, X_tr_seq.std(axis=(0, 1), keepdims=True), 1.0)
    Xn_tr = ((X_tr_seq - mean) / std).astype(np.float32)

    if task == "clf" and len(np.unique(y_tr)) < 2:
        const = float(y_tr[0])
        return [np.full((len(x),), const, dtype=np.float64) for x in X_eval_list]

    y_mean = float(np.mean(y_tr)) if task == "reg" else 0.0
    y_std = float(max(np.std(y_tr), 1e-5)) if task == "reg" else 1.0
    yn_tr = ((y_tr - y_mean) / y_std).astype(np.float32) if task == "reg" else y_tr.astype(np.float32)

    model = _CompactIndoorGRU(input_dim=X_tr_seq.shape[-1], hidden_dim=24)
    if task == "clf":
        pos = max(1.0, float(np.sum(y_tr == 1)))
        neg = max(1.0, float(np.sum(y_tr == 0)))
        crit: nn.Module = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([min(max(neg / pos, 1.0), 6.0)]))
    else:
        crit = nn.MSELoss()

    opt = torch.optim.AdamW(model.parameters(), lr=3e-3, weight_decay=1e-4)
    Xt = torch.tensor(Xn_tr)
    Yt = torch.tensor(yn_tr)
    model.train()
    n = len(Xt)
    bs = min(64, max(8, n))
    for _ in range(epochs):
        perm = torch.randperm(n)
        for s in range(0, n, bs):
            idx = perm[s : s + bs]
            opt.zero_grad()
            loss = crit(model(Xt[idx]), Yt[idx])
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()

    model.eval()
    preds: List[np.ndarray] = []
    with torch.no_grad():
        for X_ev in X_eval_list:
            Xn_ev = torch.tensor(((X_ev - mean) / std).astype(np.float32))
            raw = model(Xn_ev).numpy()
            if task == "clf":
                p = 1.0 / (1.0 + np.exp(-np.clip(raw, -20.0, 20.0)))
                preds.append(p.astype(np.float64))
            else:
                preds.append((raw * y_std + y_mean).astype(np.float64))
    return preds


def _extract_track_ray_features(
    tracks: Sequence[IndoorTrack],
    ap_pos: Tuple[float, float],
    client_pos: Tuple[float, float],
    horizon_s: float = 0.5,
) -> Tuple[float, float, float, float]:
    confirmed = [t for t in tracks if t.lifecycle_state in ("CONFIRMED", "COASTING")]
    if not confirmed:
        return (10.0, 0.0, 10.0, 0.0)
    min_d = 10.0
    max_close = 0.0
    min_fut_d = 10.0
    for tr in confirmed:
        d_now, _ = _point_to_segment_distance_and_t(tr.position_m, ap_pos, client_pos)
        fut_pos = (
            tr.position_m[0] + tr.velocity_mps[0] * horizon_s,
            tr.position_m[1] + tr.velocity_mps[1] * horizon_s,
        )
        d_fut, _ = _point_to_segment_distance_and_t(fut_pos, ap_pos, client_pos)
        closing = (d_now - d_fut) / max(horizon_s, 1e-3)
        min_d = min(min_d, d_now)
        min_fut_d = min(min_fut_d, d_fut)
        max_close = max(max_close, closing)
    return (min_d, max_close, min_fut_d, float(len(confirmed)))


def build_indoor_forecasting_dataset(
    *,
    layout_ids: Sequence[str],
    seeds: Sequence[int],
    scenario_types: Sequence[str] = ("SINGLE_PERSON_CROSSING", "MULTI_PERSON", "SUDDEN_BLOCKAGE", "EMPTY_ROOM"),
    steps: int = 36,
    dt_s: float = 0.25,
    noise_std_db: float = 0.8,
    packet_drop_prob: float = 0.04,
    delay_prob: float = 0.0,
    interference_dbm: float | None = None,
) -> List[Dict[str, Any]]:
    """Build strictly causal per-tick feature windows with future targets separated by index.

    NOTE (Phase 14 fix): `snr_delta_1` uses the previous tick's *observed* noisy SNR
    (`prev_obs_snr`), never ground-truth `gt_snr`. Deterministic seeding uses `zlib.crc32`
    instead of Python's process-salted `hash()`.
    """
    records: List[Dict[str, Any]] = []
    for lid in layout_ids:
        layout = get_room_layout(lid)
        ap = layout.access_points[0]
        client_id, client_pos = layout.client_positions[0]
        base_paths = compute_room_paths(layout, ap.position_m, client_pos, actors=())
        beam_idx = best_beam_for_path(base_paths[0], ap.num_beams)

        for sc in scenario_types:
            for sd in seeds:
                det_tag = zlib.crc32(f"{lid}:{sc}".encode("utf-8")) % 10000
                rng = np.random.default_rng(int(sd) * 97 + det_tag)
                actor_seq = generate_human_trajectory_sequence(
                    layout=layout, scenario_type=sc, num_steps=steps, dt_s=dt_s, seed=int(sd)
                )
                detector = CsiMovementDetector()
                tracker = MultiObjectEkfTracker()
                feat_hist: List[List[float]] = []
                obs_snr_hist: List[float] = []
                obs_flag_hist: List[int] = []
                gt_snr_hist: List[float] = []
                gt_obs_hist: List[int] = []
                last_valid_snr = 20.0
                last_valid_rssi = -72.0
                last_valid_ds = 10.0

                for t_idx in range(steps):
                    t_s = t_idx * dt_s
                    actors = actor_seq[t_idx]
                    frame = simulate_csi_frame(
                        frame_id=f"{lid}_{sc}_{sd}_{t_idx}",
                        timestamp_s=t_s,
                        layout=layout,
                        ap=ap,
                        client_id=client_id,
                        client_pos=client_pos,
                        beam_idx=beam_idx,
                        actors=actors,
                        rng=rng,
                        noise_std_db=noise_std_db,
                        packet_drop_prob=packet_drop_prob,
                        delay_prob=delay_prob,
                        interference_dbm=interference_dbm,
                    )
                    det = detector.process_frame(frame)
                    s_dets = synthesize_indoor_sensor_detections(
                        timestamp_s=t_s, actors=actors, layout=layout, rng=rng, dropout_prob=0.05, clutter_prob=0.06
                    )
                    tracks = tracker.step(t_s, s_dets)

                    if not frame.is_missing and math.isfinite(frame.snr_db):
                        last_valid_snr = frame.snr_db
                        last_valid_rssi = frame.rssi_dbm
                        last_valid_ds = frame.rms_delay_spread_ns

                    # Ground-truth obstruction label computed strictly for future targets (never features!)
                    gt_paths = compute_room_paths(layout, ap.position_m, client_pos, actors=actors)
                    gt_snr, _, _ = evaluate_link_snr_db(
                        ap, gt_paths, beam_idx, interference_dbm=interference_dbm
                    )
                    gt_obstructed = int(gt_paths[0].human_loss_db >= 4.0)

                    min_d, max_cl, min_fd, n_conf = _extract_track_ray_features(
                        tracks, ap.position_m, client_pos, horizon_s=0.5
                    )
                    snr_delta_1 = last_valid_snr - obs_snr_hist[-1] if obs_snr_hist else 0.0
                    feat = [
                        last_valid_snr,
                        last_valid_rssi,
                        last_valid_ds,
                        det.amplitude_var_score,
                        det.phase_var_score,
                        det.rssi_delta_db,
                        1.0 if det.disturbance_detected else 0.0,
                        min_d,
                        max_cl,
                        min_fd,
                        n_conf,
                        snr_delta_1,
                    ]
                    feat_hist.append(feat)
                    obs_snr_hist.append(last_valid_snr)
                    obs_flag_hist.append(1 if det.disturbance_detected else 0)
                    gt_snr_hist.append(gt_snr)
                    gt_obs_hist.append(gt_obstructed)

                max_h = max(HORIZONS_STEPS.values())
                for t_idx in range(SEQ_LEN - 1, steps - max_h):
                    seq_win = np.asarray(feat_hist[t_idx - SEQ_LEN + 1 : t_idx + 1], dtype=np.float64)
                    rec: Dict[str, Any] = {
                        "layout_id": lid,
                        "scenario": sc,
                        "seed": int(sd),
                        "tick": t_idx,
                        "seq_window": seq_win,
                        "tab_features": seq_win[-1],
                        "cur_snr_db": gt_snr_hist[t_idx],
                        "cur_obs_snr_db": obs_snr_hist[t_idx],
                        "cur_obstructed": gt_obs_hist[t_idx],
                    }
                    for h_name, h_steps in HORIZONS_STEPS.items():
                        rec[f"y_obs_{h_name}"] = gt_obs_hist[t_idx + h_steps]
                        rec[f"y_snr_{h_name}"] = gt_snr_hist[t_idx + h_steps]
                    records.append(rec)
    return records


def run_indoor_forecasting_benchmark(
    *,
    train_seeds: Sequence[int] = (11, 12, 13, 14),
    unseen_traj_seeds: Sequence[int] = (21, 22, 23),
    unseen_layout_seeds: Sequence[int] = (31, 32, 33),
    random_seed: int = 42,
) -> Dict[str, Any]:
    """Train & evaluate Persistence, Random Forest, and PyTorch GRU at 250/500/1000 ms."""
    train_layouts = list_train_layout_ids()
    heldout_layouts = list_heldout_layout_ids()

    train_recs = build_indoor_forecasting_dataset(layout_ids=train_layouts, seeds=train_seeds)
    unseen_traj_recs = build_indoor_forecasting_dataset(layout_ids=train_layouts, seeds=unseen_traj_seeds)
    unseen_layout_recs = build_indoor_forecasting_dataset(layout_ids=heldout_layouts, seeds=unseen_layout_seeds)

    def _pack(recs: Sequence[Dict[str, Any]]) -> Tuple[np.ndarray, np.ndarray]:
        return (
            np.asarray([r["tab_features"] for r in recs], dtype=np.float64),
            np.asarray([r["seq_window"] for r in recs], dtype=np.float64),
        )

    X_tr_tab, X_tr_seq = _pack(train_recs)
    X_ut_tab, X_ut_seq = _pack(unseen_traj_recs)
    X_ul_tab, X_ul_seq = _pack(unseen_layout_recs)

    report: Dict[str, Any] = {
        "train_layouts": train_layouts,
        "heldout_layouts": heldout_layouts,
        "split_sizes": {
            "train": len(train_recs),
            "unseen_trajectories": len(unseen_traj_recs),
            "unseen_layouts": len(unseen_layout_recs),
        },
        "horizons": {},
    }

    for h_name in ("250ms", "500ms", "1000ms"):
        y_tr_o = np.asarray([r[f"y_obs_{h_name}"] for r in train_recs], dtype=np.int64)
        y_ut_o = np.asarray([r[f"y_obs_{h_name}"] for r in unseen_traj_recs], dtype=np.int64)
        y_ul_o = np.asarray([r[f"y_obs_{h_name}"] for r in unseen_layout_recs], dtype=np.int64)

        y_tr_s = np.asarray([r[f"y_snr_{h_name}"] for r in train_recs], dtype=np.float64)
        y_ut_s = np.asarray([r[f"y_snr_{h_name}"] for r in unseen_traj_recs], dtype=np.float64)
        y_ul_s = np.asarray([r[f"y_snr_{h_name}"] for r in unseen_layout_recs], dtype=np.float64)

        # Persistence baseline
        p_ut_o = np.asarray([r["cur_obstructed"] for r in unseen_traj_recs], dtype=np.float64)
        p_ul_o = np.asarray([r["cur_obstructed"] for r in unseen_layout_recs], dtype=np.float64)
        p_ut_s = np.asarray([r["cur_snr_db"] for r in unseen_traj_recs], dtype=np.float64)
        p_ul_s = np.asarray([r["cur_snr_db"] for r in unseen_layout_recs], dtype=np.float64)

        # Random Forest
        rf_clf = RandomForestClassifier(
            n_estimators=120, max_depth=8, min_samples_leaf=3, class_weight="balanced", random_state=random_seed
        )
        rf_clf.fit(X_tr_tab, y_tr_o)
        rf_ut_o = rf_clf.predict_proba(X_ut_tab)[:, 1] if len(rf_clf.classes_) == 2 else np.zeros(len(X_ut_tab))
        rf_ul_o = rf_clf.predict_proba(X_ul_tab)[:, 1] if len(rf_clf.classes_) == 2 else np.zeros(len(X_ul_tab))

        rf_reg = RandomForestRegressor(n_estimators=120, max_depth=10, min_samples_leaf=3, random_state=random_seed)
        rf_reg.fit(X_tr_tab, y_tr_s)
        rf_ut_s = rf_reg.predict(X_ut_tab)
        rf_ul_s = rf_reg.predict(X_ul_tab)

        # PyTorch GRU
        gru_ut_o, gru_ul_o = _train_predict_gru(X_tr_seq, y_tr_o, [X_ut_seq, X_ul_seq], task="clf", seed=random_seed)
        gru_ut_s, gru_ul_s = _train_predict_gru(X_tr_seq, y_tr_s, [X_ut_seq, X_ul_seq], task="reg", seed=random_seed)

        report["horizons"][h_name] = {
            "unseen_trajectories": {
                "obstruction_classification": {
                    "persistence": _binary_metrics(y_ut_o, p_ut_o),
                    "random_forest": _binary_metrics(y_ut_o, rf_ut_o),
                    "pytorch_gru": _binary_metrics(y_ut_o, gru_ut_o),
                },
                "snr_regression": {
                    "persistence": _reg_metrics(y_ut_s, p_ut_s),
                    "random_forest": _reg_metrics(y_ut_s, rf_ut_s),
                    "pytorch_gru": _reg_metrics(y_ut_s, gru_ut_s),
                },
            },
            "unseen_layouts": {
                "obstruction_classification": {
                    "persistence": _binary_metrics(y_ul_o, p_ul_o),
                    "random_forest": _binary_metrics(y_ul_o, rf_ul_o),
                    "pytorch_gru": _binary_metrics(y_ul_o, gru_ul_o),
                },
                "snr_regression": {
                    "persistence": _reg_metrics(y_ul_s, p_ul_s),
                    "random_forest": _reg_metrics(y_ul_s, rf_ul_s),
                    "pytorch_gru": _reg_metrics(y_ul_s, gru_ul_s),
                },
            },
        }
    return report
