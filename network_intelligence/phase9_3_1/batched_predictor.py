"""Phase 9.3.1 Safe Vectorized Batched Phase 8.6 Predictor (Stage C).

Executes bit-exact vectorized inference over the frozen Phase 8.6 bundle:
- Inspects every request independently for OOD, non-finite, and missing core features.
- Excludes invalid rows from batched estimator arrays cleanly.
- Evaluates blockage_model, degradation_model, outage_model, snr_model, and lq_model in one
  vectorized NumPy/Cython batch without altering weights, thresholds, or semantics.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from network_intelligence.phase8_6.predictive_models import (
    CAUSAL_ENHANCED_FEATURE_COLS,
    RF_CAUSAL_FEATURE_COLS,
    CausalPropagationPredictor,
    _safe_float,
)
from network_intelligence.phase9_3_1.prediction_cache import ControlledPredictionCache


@dataclass(frozen=True)
class PredictionRequest:
    uav_id: str
    gnb_id: str
    gnb_idx: int
    feature_row: Dict[str, Any]
    observation_timestamp_s: Optional[float]
    prediction_timestamp_s: Optional[float]
    horizon_s: float = 1.0
    geometry_version: str = "default"
    network_state_token: str = "ONLINE"
    priority_rank: int = 0


class BatchedPhase86Predictor:
    """Safe batched wrapper over CausalPropagationPredictor + optional validated LRU cache."""

    def __init__(
        self,
        predictor: Optional[CausalPropagationPredictor] = None,
        cache: Optional[ControlledPredictionCache] = None,
    ) -> None:
        self.predictor = predictor or CausalPropagationPredictor()
        self.cache = cache

    @property
    def model_identity(self) -> str:
        return self.predictor.MODEL_IDENTITY if self.predictor.available else "persistence_fallback"

    @property
    def block_cols(self) -> List[str]:
        if self.predictor._bundle is not None:
            return list(self.predictor._bundle["blockage_features"])
        return list(CAUSAL_ENHANCED_FEATURE_COLS)

    @property
    def rf_cols(self) -> List[str]:
        if self.predictor._bundle is not None:
            return list(self.predictor._bundle["rf_features"])
        return list(RF_CAUSAL_FEATURE_COLS)

    @staticmethod
    def _eval_fast_pipe_batch(
        spec: Tuple[np.ndarray, Optional[np.ndarray], Optional[np.ndarray], Any],
        x_mat: np.ndarray,
        *,
        proba: bool,
    ) -> np.ndarray:
        stats, mean_, scale_, est = spec
        xi = np.where(np.isnan(x_mat), stats, x_mat)
        if mean_ is not None and scale_ is not None:
            xi = (xi - mean_) / scale_
        if proba:
            return np.asarray(est.predict_proba(xi)[:, 1], dtype=np.float64)
        return np.asarray(est.predict(xi), dtype=np.float64)

    @staticmethod
    def _eval_fast_cal_rf_batch(
        folds: List[Tuple[np.ndarray, List[Any], Any]],
        x_mat: np.ndarray,
    ) -> np.ndarray:
        n = x_mat.shape[0]
        total = np.zeros(n, dtype=np.float64)
        for stats, trees, calibrator in folds:
            xi = np.where(np.isnan(x_mat), stats, x_mat).astype(np.float32)
            s_prob = np.zeros(n, dtype=np.float64)
            for t in trees:
                cnt = t.predict(xi)
                den = cnt[:, 0] + cnt[:, 1]
                s_prob += np.where(den > 0.0, cnt[:, 1] / den, 0.5)
            p_raw = s_prob / max(1, len(trees))
            total += np.asarray(calibrator.predict(p_raw), dtype=np.float64)
        return total / max(1, len(folds))

    def _invalid_dict(
        self,
        *,
        reason: str,
        provenance: str,
        avail_summary: Dict[str, Any],
        req: PredictionRequest,
        elapsed_ms: float = 0.0,
    ) -> Dict[str, Any]:
        blk_thr = float(self.predictor._bundle.get("blockage_threshold", 0.35)) if self.predictor._bundle else 0.50
        return {
            "valid": False,
            "invalid_reason": reason,
            "blockage_prob": None,
            "degradation_prob": None,
            "outage_prob": None,
            "predicted_snr_db": None,
            "predicted_link_quality": None,
            "confidence": 0.0,
            "blockage_threshold": blk_thr,
            "model_identity": self.model_identity,
            "horizon_s": float(self.predictor.HORIZON_S),
            "horizon_steps": int(self.predictor.HORIZON_STEPS),
            "prediction_timestamp_s": req.prediction_timestamp_s,
            "source_observation_timestamp_s": req.observation_timestamp_s,
            "feature_availability": avail_summary,
            "provenance": provenance,
            "inference_ms": round(float(elapsed_ms), 4),
            "cache_hit": False,
        }

    def predict_batch(
        self,
        requests: Sequence[PredictionRequest],
        *,
        use_cache: bool = True,
        max_batch_size: int = 64,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """Execute validated cache lookup + batched vectorized inference over requests."""
        t0 = time.perf_counter()
        n_req = len(requests)
        outputs: List[Optional[Dict[str, Any]]] = [None] * n_req
        b_cols = self.block_cols
        rf_cols = self.rf_cols
        union_cols = list(dict.fromkeys(["pos_x_m", "pos_y_m", "pos_z_m", "speed_mps"] + b_cols + rf_cols))

        valid_queue: List[Tuple[int, PredictionRequest, Optional[Tuple[Any, ...]], Dict[str, Optional[float]], Dict[str, Optional[float]], Dict[str, Any], float]] = []
        tick_hits = 0
        tick_misses = 0

        # 1. Inspect features, verify horizon, and check controlled cache per request
        for idx, req in enumerate(requests):
            row_safe = req.feature_row if isinstance(req.feature_row, dict) else {}

            # Enforce matching 1.0s model horizon strictly (no undocumented horizon aliasing)
            if abs(float(req.horizon_s) - float(self.predictor.HORIZON_S)) > 1e-4:
                outputs[idx] = self._invalid_dict(
                    reason="unsupported_prediction_horizon",
                    provenance="invalid_horizon",
                    avail_summary={"horizon_requested": req.horizon_s, "horizon_supported": self.predictor.HORIZON_S},
                    req=req,
                )
                continue

            b_vals, rf_vals, f_info = self.predictor._inspect_features(row_safe, b_cols, rf_cols)
            avail_summary = {
                "blockage_present": f_info["blockage_present"],
                "blockage_total": f_info["blockage_total"],
                "rf_present": f_info["rf_present"],
                "rf_total": f_info["rf_total"],
                "missing_core_features": f_info["missing_core_features"],
                "missing_rf_features": f_info["missing_rf_features"],
                "ood_flags": f_info["ood_flags"] + f_info["non_finite_keys"],
            }

            if f_info["non_finite_keys"] or f_info["ood_flags"]:
                outputs[idx] = self._invalid_dict(
                    reason="out_of_distribution_or_non_finite_features",
                    provenance="invalid_out_of_distribution",
                    avail_summary=avail_summary,
                    req=req,
                )
                continue

            if f_info["insufficient"]:
                outputs[idx] = self._invalid_dict(
                    reason="insufficient_input_features",
                    provenance="invalid_insufficient_features",
                    avail_summary=avail_summary,
                    req=req,
                )
                continue

            cache_key = None
            if use_cache and self.cache is not None and req.observation_timestamp_s is not None:
                cache_key = self.cache.build_key(
                    uav_id=req.uav_id,
                    gnb_id=req.gnb_id,
                    model_identity=self.model_identity,
                    horizon_s=req.horizon_s,
                    geometry_version=req.geometry_version,
                    network_state_token=req.network_state_token,
                    feature_cols=union_cols,
                    feature_row=row_safe,
                )
                hit_val = self.cache.get(
                    cache_key,
                    current_observation_ts_s=float(req.observation_timestamp_s),
                    prediction_timestamp_s=req.prediction_timestamp_s,
                )
                if hit_val is not None:
                    outputs[idx] = hit_val
                    tick_hits += 1
                    continue
                tick_misses += 1
            else:
                tick_misses += 1

            blk_cov = f_info["blockage_present"] / max(1, f_info["blockage_total"])
            rf_cov = f_info["rf_present"] / max(1, f_info["rf_total"])
            avail_factor = float(np.clip(0.65 * blk_cov + 0.35 * rf_cov, 0.25, 1.0))
            valid_queue.append((idx, req, cache_key, b_vals, rf_vals, avail_summary, avail_factor))

        batch_count = 0
        actual_model_evals = 0
        if valid_queue:
            if self.predictor._bundle is None:
                # Deterministic persistence fallback preserving scalar exact semantics
                for idx, req, cache_key, b_vals, rf_vals, avail_summary, avail_factor in valid_queue:
                    geom_los = bool((_safe_float(b_vals.get("geom_los")) or 1.0) >= 0.5)
                    prev_snr = _safe_float(rf_vals.get("prev_verified_snr_db"))
                    deg_p = 1.0 if (prev_snr is not None and prev_snr < 10.0) or (not geom_los) else 0.05
                    out_p = 1.0 if (prev_snr is not None and prev_snr < 0.0) else 0.02
                    blk_p = 0.85 if not geom_los else 0.10
                    conf = round(float(np.clip(0.55 * avail_factor, 0.15, 0.55)), 4)
                    res = {
                        "valid": True,
                        "invalid_reason": None,
                        "blockage_prob": blk_p,
                        "degradation_prob": deg_p,
                        "outage_prob": out_p,
                        "predicted_snr_db": round(float(np.clip(prev_snr, -35.0, 45.0)), 3) if prev_snr is not None else None,
                        "predicted_link_quality": 0.5,
                        "confidence": conf,
                        "blockage_threshold": 0.50,
                        "model_identity": "persistence_fallback",
                        "horizon_s": float(self.predictor.HORIZON_S),
                        "horizon_steps": int(self.predictor.HORIZON_STEPS),
                        "prediction_timestamp_s": req.prediction_timestamp_s,
                        "source_observation_timestamp_s": req.observation_timestamp_s,
                        "feature_availability": avail_summary,
                        "provenance": "persistence_fallback",
                        "inference_ms": 0.0,
                        "cache_hit": False,
                    }
                    outputs[idx] = res
                    if cache_key is not None and self.cache is not None and req.observation_timestamp_s is not None:
                        self.cache.put(
                            cache_key, value=res, source_timestamp_s=float(req.observation_timestamp_s),
                            wall_time_s=time.perf_counter(), uav_id=req.uav_id, gnb_id=req.gnb_id,
                            model_identity="persistence_fallback", horizon_s=req.horizon_s,
                        )
            else:
                # Partition valid requests cleanly into bounded mini-batches
                fast = self.predictor._fast_evals
                bund = self.predictor._bundle
                blk_thr = float(bund.get("blockage_threshold", 0.35))
                all_fast = all(k in fast for k in ("blockage_model", "degradation_model", "outage_model", "snr_model", "lq_model"))

                for start in range(0, len(valid_queue), max(1, int(max_batch_size))):
                    chunk = valid_queue[start : start + max(1, int(max_batch_size))]
                    m = len(chunk)
                    batch_count += 1
                    actual_model_evals += 1
                    tb0 = time.perf_counter()
                    try:
                        xb = np.array(
                            [[np.nan if item[3][c] is None else float(item[3][c]) for c in b_cols] for item in chunk],
                            dtype=np.float64,
                        )
                        xr = np.array(
                            [[np.nan if item[4][c] is None else float(item[4][c]) for c in rf_cols] for item in chunk],
                            dtype=np.float64,
                        )

                        if all_fast:
                            blk_arr = self._eval_fast_pipe_batch(fast["blockage_model"], xb, proba=True)
                            deg_arr = self._eval_fast_cal_rf_batch(fast["degradation_model"], xr)
                            out_arr = self._eval_fast_cal_rf_batch(fast["outage_model"], xr)
                            snr_arr = self._eval_fast_pipe_batch(fast["snr_model"], xr, proba=False)
                            lq_arr = self._eval_fast_pipe_batch(fast["lq_model"], xr, proba=False)
                        else:
                            df_b = pd.DataFrame([item[3] for item in chunk], columns=b_cols, dtype=float)
                            df_r = pd.DataFrame([item[4] for item in chunk], columns=rf_cols, dtype=float)
                            blk_arr = bund["blockage_model"].predict_proba(df_b)[:, 1]
                            deg_arr = bund["degradation_model"].predict_proba(df_r)[:, 1]
                            out_arr = bund["outage_model"].predict_proba(df_r)[:, 1]
                            snr_arr = bund["snr_model"].predict(df_r)
                            lq_arr = bund["lq_model"].predict(df_r)

                        batch_ms = (time.perf_counter() - tb0) * 1000.0
                        per_item_ms = batch_ms / max(1, m)
                        now_wall = time.perf_counter()

                        for row_k, (idx, req, cache_key, _, _, avail_summary, avail_factor) in enumerate(chunk):
                            blk_p = float(np.clip(blk_arr[row_k], 0.0, 1.0))
                            deg_p = float(np.clip(deg_arr[row_k], 0.0, 1.0))
                            out_p = float(np.clip(out_arr[row_k], 0.0, 1.0))
                            raw_snr = float(snr_arr[row_k])
                            pred_snr = float(np.clip(raw_snr, -35.0, 45.0)) if math.isfinite(raw_snr) else None
                            pred_lq = float(np.clip(lq_arr[row_k], 0.0, 1.0))
                            margin = max(abs(blk_p - blk_thr), abs(deg_p - 0.5), abs(out_p - 0.5))
                            conf = round(float(np.clip((0.52 + margin) * avail_factor, 0.15, 0.99)), 4)

                            res = {
                                "valid": True,
                                "invalid_reason": None,
                                "blockage_prob": round(blk_p, 4),
                                "degradation_prob": round(deg_p, 4),
                                "outage_prob": round(out_p, 4),
                                "predicted_snr_db": round(pred_snr, 3) if pred_snr is not None else None,
                                "predicted_link_quality": round(pred_lq, 4),
                                "confidence": conf,
                                "blockage_threshold": blk_thr,
                                "model_identity": self.model_identity,
                                "horizon_s": float(self.predictor.HORIZON_S),
                                "horizon_steps": int(self.predictor.HORIZON_STEPS),
                                "prediction_timestamp_s": req.prediction_timestamp_s,
                                "source_observation_timestamp_s": req.observation_timestamp_s,
                                "feature_availability": avail_summary,
                                "provenance": "phase8_6_causal_ml",
                                "inference_ms": round(per_item_ms, 4),
                                "cache_hit": False,
                            }
                            outputs[idx] = res
                            if cache_key is not None and self.cache is not None and req.observation_timestamp_s is not None:
                                self.cache.put(
                                    cache_key,
                                    value=res,
                                    source_timestamp_s=float(req.observation_timestamp_s),
                                    wall_time_s=now_wall,
                                    uav_id=req.uav_id,
                                    gnb_id=req.gnb_id,
                                    model_identity=self.model_identity,
                                    horizon_s=req.horizon_s,
                                )
                    except Exception as exc:
                        # Isolate chunk exception into safe explicit invalid predictions (never fabricate values)
                        for idx, req, _, _, _, avail_summary, _ in chunk:
                            outputs[idx] = self._invalid_dict(
                                reason=f"batch_inference_exception:{type(exc).__name__}",
                                provenance="invalid_inference_exception",
                                avail_summary=avail_summary,
                                req=req,
                            )

        final_out = [o if o is not None else self._invalid_dict(reason="unpopulated_slot", provenance="invalid", avail_summary={}, req=requests[i]) for i, o in enumerate(outputs)]
        meta = {
            "total_requests": n_req,
            "valid_evaluated": len(valid_queue),
            "batch_count": batch_count,
            "model_batch_calls": actual_model_evals,
            "mean_batch_size": round(len(valid_queue) / max(1, batch_count), 3) if batch_count > 0 else 0.0,
            "cache_hits": tick_hits,
            "cache_misses": tick_misses,
            "total_batch_wall_ms": round((time.perf_counter() - t0) * 1000.0, 3),
        }
        return final_out, meta
