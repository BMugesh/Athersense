"""Causal trajectory predictors (CV, CA, KF rollout, PyTorch GRU) on fused track histories."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn


@dataclass
class TrajectoryForecast:
    track_id: str
    horizon_s: float
    predicted_pos_m: np.ndarray       # (3,)
    predicted_vel_mps: np.ndarray     # (3,)
    position_uncertainty_m: float
    method: str


def build_track_prediction_windows(
    track_df,
    history_steps: int = 4,
    horizon_steps: int = 1,
    dt_s: float = 0.25,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, List[Dict[str, object]]]:
    """Build strictly causal windows (N, H, 6) from fused track states [x, y, z, vx, vy, vz].

    Returns:
        (seq_windows, current_states, future_positions, meta_list)
        where `seq_windows` uses relative step deltas + velocities (translation-invariant).
    """
    seqs, cur_states, fut_pos, metas = [], [], [], []
    for tid, grp in track_df.groupby("track_id", sort=False):
        g = grp.sort_values("frame_id").reset_index(drop=True)
        n = len(g)
        if n < history_steps + horizon_steps:
            continue
        pos = g[["est_x_m", "est_y_m", "est_z_m"]].to_numpy(dtype=np.float64)
        vel = g[["est_vx_mps", "est_vy_mps", "est_vz_mps"]].to_numpy(dtype=np.float64)
        state = np.hstack([pos, vel])  # (n, 6)

        for t in range(history_steps - 1, n - horizon_steps):
            w = state[t - history_steps + 1 : t + 1]  # (H, 6)
            # Translation-invariant sequence features: [pos - pos_t, vel]
            rel_pos = w[:, :3] - w[-1:, :3]
            feat = np.hstack([rel_pos, w[:, 3:]])  # (H, 6)
            seqs.append(feat.astype(np.float32))
            cur_states.append(state[t])
            fut_pos.append(pos[t + horizon_steps])
            metas.append(
                {
                    "track_id": str(tid),
                    "frame_id": int(g.loc[t, "frame_id"]),
                    "timestamp_s": float(g.loc[t, "timestamp_s"]),
                    "target_frame_id": int(g.loc[t + horizon_steps, "frame_id"]),
                }
            )
    if not seqs:
        return np.zeros((0, history_steps, 6), np.float32), np.zeros((0, 6)), np.zeros((0, 3)), []
    return np.asarray(seqs, dtype=np.float32), np.asarray(cur_states, dtype=np.float64), np.asarray(fut_pos, dtype=np.float64), metas


class ConstantVelocityPredictor:
    """Baseline 1: p(t + H) = p(t) + H * v(t)."""

    @staticmethod
    def predict(seq_windows: np.ndarray, cur_states: np.ndarray, horizon_s: float) -> np.ndarray:
        return cur_states[:, :3] + horizon_s * cur_states[:, 3:6]


class ConstantAccelerationPredictor:
    """Baseline 2: estimates causal acceleration from last two velocity samples."""

    @staticmethod
    def predict(seq_windows: np.ndarray, cur_states: np.ndarray, horizon_s: float, dt_s: float = 0.25) -> np.ndarray:
        v_cur = seq_windows[:, -1, 3:6].astype(np.float64)
        v_prev = seq_windows[:, -2, 3:6].astype(np.float64) if seq_windows.shape[1] >= 2 else v_cur
        acc = np.clip((v_cur - v_prev) / max(dt_s, 1e-3), -8.0, 8.0)
        return cur_states[:, :3] + horizon_s * cur_states[:, 3:6] + 0.5 * (horizon_s ** 2) * acc


class KalmanRolloutPredictor:
    """Baseline 3: KF multi-step linear prediction with analytical uncertainty propagation."""

    def __init__(self, process_accel_std: float = 2.5) -> None:
        self.sigma_a = float(process_accel_std)

    def predict_with_uncertainty(
        self,
        x_cur: np.ndarray,
        P_cur: np.ndarray,
        horizon_s: float,
    ) -> Tuple[np.ndarray, np.ndarray, float]:
        dt = float(horizon_s)
        F = np.eye(6, dtype=np.float64)
        F[0, 3] = dt
        F[1, 4] = dt
        F[2, 5] = dt
        q = self.sigma_a ** 2
        Q = np.zeros((6, 6), dtype=np.float64)
        for i in range(3):
            Q[i, i] = 0.25 * (dt ** 4) * q
            Q[i, i + 3] = 0.5 * (dt ** 3) * q
            Q[i + 3, i] = 0.5 * (dt ** 3) * q
            Q[i + 3, i + 3] = (dt ** 2) * q

        x_h = F @ x_cur
        P_h = F @ P_cur @ F.T + Q
        pos_unc = float(np.sqrt(np.trace(P_h[:3, :3])))
        return x_h[:3], x_h[3:6], pos_unc


class _TinyTrajGRU(nn.Module):
    def __init__(self, input_dim: int = 6, hidden_dim: int = 32) -> None:
        super().__init__()
        self.gru = nn.GRU(input_dim, hidden_dim, batch_first=True)
        self.norm = nn.LayerNorm(hidden_dim)
        self.head = nn.Linear(hidden_dim, 3)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out, _ = self.gru(x)
        return self.head(self.norm(out[:, -1, :]))


class GruTrajectoryPredictor:
    """Compact PyTorch GRU predicting 3D displacement delta_p = p(t+H) - p(t) from track history."""

    def __init__(self, hidden_dim: int = 32, epochs: int = 60, lr: float = 3e-3, seed: int = 42) -> None:
        self.hidden_dim = hidden_dim
        self.epochs = epochs
        self.lr = lr
        self.seed = seed
        self.model = _TinyTrajGRU(input_dim=6, hidden_dim=hidden_dim)
        self.x_mean = np.zeros(6, dtype=np.float32)
        self.x_std = np.ones(6, dtype=np.float32)
        self.y_mean = np.zeros(3, dtype=np.float32)
        self.y_std = np.ones(3, dtype=np.float32)

    def fit(self, seq_windows: np.ndarray, cur_states: np.ndarray, future_pos: np.ndarray) -> "GruTrajectoryPredictor":
        torch.manual_seed(self.seed)
        np.random.seed(self.seed)

        delta_p = (future_pos - cur_states[:, :3]).astype(np.float32)
        self.x_mean = np.mean(seq_windows, axis=(0, 1))
        self.x_std = np.where(np.std(seq_windows, axis=(0, 1)) > 1e-4, np.std(seq_windows, axis=(0, 1)), 1.0)
        self.y_mean = np.mean(delta_p, axis=0)
        self.y_std = np.where(np.std(delta_p, axis=0) > 1e-4, np.std(delta_p, axis=0), 1.0)

        x_n = ((seq_windows - self.x_mean) / self.x_std).astype(np.float32)
        y_n = ((delta_p - self.y_mean) / self.y_std).astype(np.float32)

        xt = torch.tensor(x_n)
        yt = torch.tensor(y_n)
        opt = torch.optim.AdamW(self.model.parameters(), lr=self.lr, weight_decay=1e-4)
        loss_fn = nn.MSELoss()
        self.model.train()
        for _ in range(self.epochs):
            opt.zero_grad()
            pred = self.model(xt)
            loss = loss_fn(pred, yt)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(self.model.parameters(), 1.0)
            opt.step()
        return self

    def predict(self, seq_windows: np.ndarray, cur_states: np.ndarray) -> np.ndarray:
        self.model.eval()
        x_n = ((seq_windows - self.x_mean) / self.x_std).astype(np.float32)
        with torch.no_grad():
            dp_n = self.model(torch.tensor(x_n)).numpy()
        dp = dp_n * self.y_std + self.y_mean
        return cur_states[:, :3] + dp
