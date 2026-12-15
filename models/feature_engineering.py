"""Causal feature engineering for dynamic 6G channel forecasting (zero temporal leakage)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd


RAW_SEQUENCE_COLUMNS: List[str] = [
    "drone_x",
    "drone_y",
    "drone_z",
    "velocity_x",
    "velocity_y",
    "velocity_z",
    "speed_mps",
    "accel_mps2",
    "distance_to_gnb_m",
    "radial_velocity_mps",
    "los_available_f",
    "multipath_detected_f",
    "path_count",
    "specular_path_count",
    "diffraction_path_count",
    "diffraction_ratio",
    "snr_proxy_db",
    "incoherent_channel_gain_db",
    "wideband_cfr_mean_gain_db",
    "cfr_frequency_selectivity_db",
    "strongest_path_amp_db",
    "rms_delay_spread_ns",
    "mean_excess_delay_ns",
    "excess_first_arrival_ns",
    "doppler_hz",
    "max_abs_doppler_hz",
    "doppler_spread_hz",
    "channel_variation",
    "link_quality_proxy",
]


def _safe_float_series(series: pd.Series, default: float = np.nan) -> np.ndarray:
    arr = pd.to_numeric(series, errors="coerce").to_numpy(dtype=np.float64)
    return arr


def _compute_trajectory_derived_columns(
    traj_df: pd.DataFrame,
    tx_pos: Sequence[float] = (8.5, 21.0, 27.0),
) -> pd.DataFrame:
    """Compute strictly per-step instantaneous physical derivatives without looking ahead."""
    df = traj_df.sort_values("sample_id").reset_index(drop=True).copy()

    tx = np.asarray(tx_pos, dtype=np.float64)
    pos = df[["drone_x", "drone_y", "drone_z"]].to_numpy(dtype=np.float64)
    vel = df[["velocity_x", "velocity_y", "velocity_z"]].to_numpy(dtype=np.float64)
    rel = pos - tx[None, :]
    dist = np.linalg.norm(rel, axis=1)
    safe_dist = np.where(dist > 1e-6, dist, 1.0)
    radial_vel = np.sum(rel * vel, axis=1) / safe_dist

    df["radial_velocity_mps"] = radial_vel
    df["heading_sin"] = np.sin(_safe_float_series(df["heading_rad"]))
    df["heading_cos"] = np.cos(_safe_float_series(df["heading_rad"]))
    df["los_available_f"] = df["los_available"].astype(np.float64)
    df["multipath_detected_f"] = df["multipath_detected"].astype(np.float64)

    pc = np.maximum(_safe_float_series(df["path_count"]), 0.0)
    dc = np.maximum(_safe_float_series(df.get("diffraction_path_count", pd.Series(np.zeros(len(df))))), 0.0)
    df["diffraction_path_count"] = dc
    if "specular_path_count" not in df.columns:
        df["specular_path_count"] = np.maximum(pc - dc, 0.0)
    df["diffraction_ratio"] = np.where(pc > 0, dc / np.maximum(pc, 1.0), 0.0)

    amp = _safe_float_series(df["strongest_path_amplitude"])
    df["strongest_path_amp_db"] = np.where(
        np.isfinite(amp) & (amp > 0), 20.0 * np.log10(np.maximum(amp, 1e-15)), np.nan
    )

    if "excess_first_arrival_ns" not in df.columns:
        geom_delay_ns = dist / 299_792_458.0 * 1e9
        df["excess_first_arrival_ns"] = _safe_float_series(df["first_arrival_delay_ns"]) - geom_delay_ns

    if "accel_mps2" not in df.columns:
        dt = np.diff(_safe_float_series(df["timestamp_s"]))
        spd = _safe_float_series(df["speed_mps"])
        acc = np.zeros(len(df), dtype=np.float64)
        if len(df) > 1:
            acc[1:] = np.diff(spd) / np.where(dt > 1e-6, dt, 1.0)
        df["accel_mps2"] = acc

    return df


@dataclass
class CausalDatasetBundle:
    """Container for strictly causal tabular features, sequence tensors, and multi-horizon targets."""

    X_tabular: np.ndarray
    X_seq: np.ndarray
    feature_names: List[str]
    seq_feature_names: List[str]
    targets: Dict[str, np.ndarray]
    meta_df: pd.DataFrame


def build_causal_dataset(
    df: pd.DataFrame,
    history_steps: int = 4,
    horizon_steps: int = 1,
    tx_pos: Sequence[float] = (8.5, 21.0, 27.0),
    projection_horizon_steps: Optional[int] = None,
) -> CausalDatasetBundle:
    """Construct leakage-free tabular & sequence samples predicting `t + horizon_steps` from `[t - history_steps + 1 .. t]`.

    At sample time `t`:
      - Inputs depend EXCLUSIVELY on rows `<= t` within the same trajectory.
      - Targets come EXCLUSIVELY from `t + horizon_steps` (and for LoS-loss, `(t, t + horizon_steps]`).
    """
    if history_steps < 1:
        raise ValueError("history_steps must be >= 1")
    if horizon_steps < 1:
        raise ValueError("horizon_steps must be >= 1")

    tab_rows: List[Dict[str, float]] = []
    seq_list: List[np.ndarray] = []
    meta_rows: List[Dict[str, object]] = []

    target_deg: List[int] = []
    target_out: List[int] = []
    target_lq: List[float] = []
    target_los_loss: List[int] = []
    target_snr: List[float] = []
    target_ds: List[float] = []

    for traj_id, group in df.groupby("trajectory_id", sort=False):
        tdf = _compute_trajectory_derived_columns(group, tx_pos=tx_pos)
        n = len(tdf)
        if n < history_steps + horizon_steps:
            continue

        # Extract numeric sequence block (n, F_seq)
        seq_block = np.column_stack([_safe_float_series(tdf[col]) for col in RAW_SEQUENCE_COLUMNS])

        snr_arr = _safe_float_series(tdf["snr_proxy_db"])
        lq_arr = _safe_float_series(tdf["link_quality_proxy"])
        ds_arr = _safe_float_series(tdf["rms_delay_spread_ns"])
        pc_arr = _safe_float_series(tdf["path_count"])
        los_arr = tdf["los_available"].to_numpy(dtype=bool)
        deg_arr = tdf["degradation_label"].to_numpy(dtype=int)
        out_arr = tdf["outage_label"].to_numpy(dtype=int)
        cvar_arr = _safe_float_series(tdf["channel_variation"])
        dopp_sp_arr = _safe_float_series(tdf["doppler_spread_hz"])
        ts_arr = _safe_float_series(tdf["timestamp_s"])
        dt_est = float(np.median(np.diff(ts_arr))) if len(ts_arr) > 1 else 0.25
        proj_h = horizon_steps if projection_horizon_steps is None else projection_horizon_steps
        horizon_s = proj_h * dt_est

        tx = np.asarray(tx_pos, dtype=np.float64)

        for t in range(history_steps - 1, n - horizon_steps):
            w_start = t - history_steps + 1
            w_slice = slice(w_start, t + 1)
            f_idx = t + horizon_steps

            # Causal window summaries (strictly <= t)
            w_snr = snr_arr[w_slice]
            w_lq = lq_arr[w_slice]
            w_ds = ds_arr[w_slice]
            w_pc = pc_arr[w_slice]
            w_los = los_arr[w_slice]
            w_cvar = cvar_arr[w_slice]
            w_dopp_sp = dopp_sp_arr[w_slice]

            finite_snr = w_snr[np.isfinite(w_snr)]
            finite_lq = w_lq[np.isfinite(w_lq)]
            finite_ds = w_ds[np.isfinite(w_ds)]
            finite_cvar = w_cvar[np.isfinite(w_cvar)]
            finite_dsp = w_dopp_sp[np.isfinite(w_dopp_sp)]

            # Projected straight-line distance at t + horizon_s using current pos & vel at t
            pos_t = np.array([tdf.loc[t, "drone_x"], tdf.loc[t, "drone_y"], tdf.loc[t, "drone_z"]], dtype=float)
            vel_t = np.array([tdf.loc[t, "velocity_x"], tdf.loc[t, "velocity_y"], tdf.loc[t, "velocity_z"]], dtype=float)
            proj_dist = float(np.linalg.norm((pos_t + vel_t * horizon_s) - tx))

            # Consecutive LoS/NLoS streak ending at t
            streak = 0
            cur_los_state = bool(los_arr[t])
            for k in range(t, -1, -1):
                if bool(los_arr[k]) == cur_los_state:
                    streak += 1
                else:
                    break
            signed_los_streak = float(streak if cur_los_state else -streak)

            snr_t = float(snr_arr[t]) if np.isfinite(snr_arr[t]) else np.nan
            snr_prev = float(snr_arr[t - 1]) if t >= 1 and np.isfinite(snr_arr[t - 1]) else np.nan
            snr_delta_1 = snr_t - snr_prev if (np.isfinite(snr_t) and np.isfinite(snr_prev)) else np.nan
            snr_slope_w = (
                float((finite_snr[-1] - finite_snr[0]) / max(len(finite_snr) - 1, 1))
                if len(finite_snr) >= 2
                else 0.0
            )

            lq_t = float(lq_arr[t]) if np.isfinite(lq_arr[t]) else np.nan
            lq_prev = float(lq_arr[t - 1]) if t >= 1 and np.isfinite(lq_arr[t - 1]) else np.nan
            lq_delta_1 = lq_t - lq_prev if (np.isfinite(lq_t) and np.isfinite(lq_prev)) else np.nan

            ds_t = float(ds_arr[t]) if np.isfinite(ds_arr[t]) else np.nan
            ds_prev = float(ds_arr[t - 1]) if t >= 1 and np.isfinite(ds_arr[t - 1]) else np.nan
            ds_delta_1 = ds_t - ds_prev if (np.isfinite(ds_t) and np.isfinite(ds_prev)) else np.nan

            row_feat: Dict[str, float] = {
                # Current kinematics & channel state at t
                "drone_x": float(tdf.loc[t, "drone_x"]),
                "drone_y": float(tdf.loc[t, "drone_y"]),
                "drone_z": float(tdf.loc[t, "drone_z"]),
                "velocity_x": float(tdf.loc[t, "velocity_x"]),
                "velocity_y": float(tdf.loc[t, "velocity_y"]),
                "velocity_z": float(tdf.loc[t, "velocity_z"]),
                "speed_mps": float(tdf.loc[t, "speed_mps"]),
                "accel_mps2": float(tdf.loc[t, "accel_mps2"]),
                "heading_sin": float(tdf.loc[t, "heading_sin"]),
                "heading_cos": float(tdf.loc[t, "heading_cos"]),
                "distance_to_gnb_m": float(tdf.loc[t, "distance_to_gnb_m"]),
                "radial_velocity_mps": float(tdf.loc[t, "radial_velocity_mps"]),
                "projected_distance_h_m": proj_dist,
                "los_available_t": float(los_arr[t]),
                "multipath_detected_t": float(tdf.loc[t, "multipath_detected_f"]),
                "path_count_t": float(pc_arr[t]),
                "diffraction_path_count_t": float(tdf.loc[t, "diffraction_path_count"]),
                "diffraction_ratio_t": float(tdf.loc[t, "diffraction_ratio"]),
                "snr_proxy_db_t": snr_t,
                "incoherent_channel_gain_db_t": float(tdf.loc[t, "incoherent_channel_gain_db"]),
                "wideband_cfr_mean_gain_db_t": float(tdf.loc[t, "wideband_cfr_mean_gain_db"]),
                "cfr_frequency_selectivity_db_t": float(tdf.loc[t, "cfr_frequency_selectivity_db"]),
                "strongest_path_amp_db_t": float(tdf.loc[t, "strongest_path_amp_db"]),
                "rms_delay_spread_ns_t": ds_t,
                "mean_excess_delay_ns_t": float(tdf.loc[t, "mean_excess_delay_ns"]),
                "excess_first_arrival_ns_t": float(tdf.loc[t, "excess_first_arrival_ns"]),
                "doppler_hz_t": float(tdf.loc[t, "doppler_hz"]),
                "max_abs_doppler_hz_t": float(tdf.loc[t, "max_abs_doppler_hz"]),
                "doppler_spread_hz_t": float(tdf.loc[t, "doppler_spread_hz"]),
                "channel_variation_t": float(tdf.loc[t, "channel_variation"]),
                "link_quality_proxy_t": lq_t,
                "degradation_label_t": float(deg_arr[t]),
                "outage_label_t": float(out_arr[t]),
                # Causal rolling trends over [t - history_steps + 1 .. t]
                "snr_mean_w": float(np.mean(finite_snr)) if len(finite_snr) else np.nan,
                "snr_std_w": float(np.std(finite_snr)) if len(finite_snr) else 0.0,
                "snr_min_w": float(np.min(finite_snr)) if len(finite_snr) else np.nan,
                "snr_delta_1": snr_delta_1,
                "snr_slope_w": snr_slope_w,
                "lq_mean_w": float(np.mean(finite_lq)) if len(finite_lq) else np.nan,
                "lq_delta_1": lq_delta_1,
                "path_count_mean_w": float(np.mean(w_pc)),
                "path_count_delta_1": float(pc_arr[t] - pc_arr[t - 1]) if t >= 1 else 0.0,
                "rms_delay_spread_mean_w": float(np.mean(finite_ds)) if len(finite_ds) else np.nan,
                "rms_delay_spread_delta_1": ds_delta_1,
                "los_fraction_w": float(np.mean(w_los)),
                "signed_los_streak": signed_los_streak,
                "channel_variation_mean_w": float(np.mean(finite_cvar)) if len(finite_cvar) else 0.0,
                "doppler_spread_mean_w": float(np.mean(finite_dsp)) if len(finite_dsp) else 0.0,
            }

            tab_rows.append(row_feat)
            seq_list.append(seq_block[w_slice])
            meta_rows.append(
                {
                    "scenario_id": str(tdf.loc[t, "scenario_id"]),
                    "trajectory_id": str(traj_id),
                    "split": str(tdf.loc[t, "split"]),
                    "sample_id": int(tdf.loc[t, "sample_id"]),
                    "timestamp_s": float(tdf.loc[t, "timestamp_s"]),
                    "target_sample_id": int(tdf.loc[f_idx, "sample_id"]),
                    "target_timestamp_s": float(tdf.loc[f_idx, "timestamp_s"]),
                }
            )

            target_deg.append(int(deg_arr[f_idx]))
            target_out.append(int(out_arr[f_idx]))
            target_lq.append(float(lq_arr[f_idx]) if np.isfinite(lq_arr[f_idx]) else 0.0)
            # LoS->NLoS transition: currently LoS at t, loses LoS by t + horizon_steps
            los_lost = int(bool(los_arr[t]) and not bool(np.all(los_arr[t + 1 : f_idx + 1])))
            target_los_loss.append(los_lost)
            target_snr.append(float(snr_arr[f_idx]) if np.isfinite(snr_arr[f_idx]) else -20.0)
            target_ds.append(float(ds_arr[f_idx]) if np.isfinite(ds_arr[f_idx]) else 0.0)

    if not tab_rows:
        raise ValueError("No valid causal windows produced for the requested history/horizon sizes.")

    feat_df = pd.DataFrame(tab_rows)
    feature_names = list(feat_df.columns)
    X_tabular = feat_df.to_numpy(dtype=np.float32)
    X_seq = np.asarray(seq_list, dtype=np.float32)

    return CausalDatasetBundle(
        X_tabular=X_tabular,
        X_seq=X_seq,
        feature_names=feature_names,
        seq_feature_names=list(RAW_SEQUENCE_COLUMNS),
        targets={
            "degradation": np.asarray(target_deg, dtype=np.int64),
            "outage": np.asarray(target_out, dtype=np.int64),
            "link_quality": np.asarray(target_lq, dtype=np.float32),
            "los_to_nlos": np.asarray(target_los_loss, dtype=np.int64),
            "future_snr_db": np.asarray(target_snr, dtype=np.float32),
            "future_delay_spread_ns": np.asarray(target_ds, dtype=np.float32),
        },
        meta_df=pd.DataFrame(meta_rows),
    )


@dataclass
class CausalPreprocessor:
    """Train-only fitted median imputer + standard scaler for tabular and 3D sequence arrays."""

    tab_medians: np.ndarray = field(default_factory=lambda: np.array([]))
    tab_means: np.ndarray = field(default_factory=lambda: np.array([]))
    tab_stds: np.ndarray = field(default_factory=lambda: np.array([]))
    seq_medians: np.ndarray = field(default_factory=lambda: np.array([]))
    seq_means: np.ndarray = field(default_factory=lambda: np.array([]))
    seq_stds: np.ndarray = field(default_factory=lambda: np.array([]))

    def fit(self, X_tab: np.ndarray, X_seq: np.ndarray) -> "CausalPreprocessor":
        tab = np.asarray(X_tab, dtype=np.float64)
        self.tab_medians = np.nanmedian(tab, axis=0)
        self.tab_medians = np.where(np.isfinite(self.tab_medians), self.tab_medians, 0.0)
        tab_imp = np.where(np.isfinite(tab), tab, self.tab_medians[None, :])
        self.tab_means = np.mean(tab_imp, axis=0)
        self.tab_stds = np.std(tab_imp, axis=0)
        self.tab_stds = np.where(self.tab_stds > 1e-6, self.tab_stds, 1.0)

        seq = np.asarray(X_seq, dtype=np.float64)
        flat_seq = seq.reshape(-1, seq.shape[-1])
        self.seq_medians = np.nanmedian(flat_seq, axis=0)
        self.seq_medians = np.where(np.isfinite(self.seq_medians), self.seq_medians, 0.0)
        flat_imp = np.where(np.isfinite(flat_seq), flat_seq, self.seq_medians[None, :])
        self.seq_means = np.mean(flat_imp, axis=0)
        self.seq_stds = np.std(flat_imp, axis=0)
        self.seq_stds = np.where(self.seq_stds > 1e-6, self.seq_stds, 1.0)
        return self

    def transform_tabular(self, X_tab: np.ndarray) -> np.ndarray:
        tab = np.asarray(X_tab, dtype=np.float64)
        imp = np.where(np.isfinite(tab), tab, self.tab_medians[None, :])
        return ((imp - self.tab_means[None, :]) / self.tab_stds[None, :]).astype(np.float32)

    def transform_sequence(self, X_seq: np.ndarray) -> np.ndarray:
        seq = np.asarray(X_seq, dtype=np.float64)
        imp = np.where(np.isfinite(seq), seq, self.seq_medians[None, None, :])
        return ((imp - self.seq_means[None, None, :]) / self.seq_stds[None, None, :]).astype(np.float32)

    def to_dict(self) -> Dict[str, List[float]]:
        return {
            "tab_medians": self.tab_medians.tolist(),
            "tab_means": self.tab_means.tolist(),
            "tab_stds": self.tab_stds.tolist(),
            "seq_medians": self.seq_medians.tolist(),
            "seq_means": self.seq_means.tolist(),
            "seq_stds": self.seq_stds.tolist(),
        }

    @classmethod
    def from_dict(cls, payload: Dict[str, List[float]]) -> "CausalPreprocessor":
        return cls(
            tab_medians=np.asarray(payload["tab_medians"], dtype=np.float64),
            tab_means=np.asarray(payload["tab_means"], dtype=np.float64),
            tab_stds=np.asarray(payload["tab_stds"], dtype=np.float64),
            seq_medians=np.asarray(payload["seq_medians"], dtype=np.float64),
            seq_means=np.asarray(payload["seq_means"], dtype=np.float64),
            seq_stds=np.asarray(payload["seq_stds"], dtype=np.float64),
        )
