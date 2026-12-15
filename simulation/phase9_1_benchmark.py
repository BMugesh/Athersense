"""Phase 9.1 End-to-End Evidence Collector & Performance/Latency Benchmark Runner."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time
from typing import Any, Dict, List

import numpy as np
import psutil

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from network_intelligence.phase8_5.adapters import DeltaSerializer
from network_intelligence.phase8_5.faults import FaultSpec, FaultType
from network_intelligence.phase8_5.session import (
    DigitalTwinSession,
    EntitySpec,
    SessionConfig,
    SessionMode,
    WaypointNode,
)
from network_intelligence.phase8_6 import CausalPropagationPredictor

OUT_DIR = PROJECT_ROOT / "simulation" / "outputs" / "phase9_1"


def _stats_ms(vals: List[float]) -> Dict[str, float]:
    arr = np.asarray(vals, dtype=np.float64)
    if len(arr) == 0:
        return {"mean_ms": 0.0, "p95_ms": 0.0, "max_ms": 0.0}
    return {
        "mean_ms": round(float(np.mean(arr)), 3),
        "p95_ms": round(float(np.percentile(arr, 95)), 3),
        "max_ms": round(float(np.max(arr)), 3),
    }


def _run_trace(sess: DigitalTwinSession, steps: int, mode_label: str) -> Dict[str, Any]:
    ser = DeltaSerializer()
    tick_ms: List[float] = []
    inf_ms: List[float] = []
    ctrl_ms: List[float] = []
    delta_bytes: List[int] = []
    rows: List[Dict[str, Any]] = []

    for _ in range(steps):
        t0 = time.perf_counter()
        sp = sess.step(0.25)
        tick_ms.append((time.perf_counter() - t0) * 1000.0)
        _, nb, _ = ser.serialize_delta(sp, include_static_once=True)
        delta_bytes.append(nb)

        sd = sp.to_dict()
        fc = sd["predictions"].get("phase8_6_forecast") or {}
        if fc.get("inference_ms") is not None:
            inf_ms.append(float(fc["inference_ms"]))
        rec = sd["decisions"].get("recovery_decision") or {}
        if rec.get("latency_ms") is not None:
            ctrl_ms.append(float(rec["latency_ms"]))
        cf = sd["decisions"].get("counterfactual_verification")

        est = sd["link_states"].get("geometric_estimate") or {}
        gs = (
            sd["sensing_state"].get("geometric_sensing")
            or sd["sensing_state"].get("geometric_features")
            or {}
        )
        rows.append(
            {
                "seq": sd["sequence_id"],
                "t_s": sd["simulation_time_s"],
                "mode": mode_label,
                "pos": list(sd["entity_states"][0]["position"]),
                "serving_gnb": sd["link_states"].get("serving_gnb_id"),
                "serving_beam": sd["link_states"].get("serving_beam_idx"),
                "observed_rf_snr_db": sd["link_states"].get("primary_snr_db"),
                "geom_est_primary_snr_db": est.get("primary_estimated_snr_db"),
                "geom_est_backup_snr_db": est.get("backup_estimated_snr_db"),
                "primary_los_geom": est.get("primary_los_geometric"),
                "backup_los_geom": est.get("backup_los_geometric"),
                "nearest_building_dist_m": gs.get("nearest_building_dist_m"),
                "nearest_facade_dist_m": gs.get("nearest_facade_dist_m"),
                "accel_mps2": gs.get("accel_mps2"),
                "visibility_transition_rate_hz": gs.get("visibility_transition_rate_hz"),
                "blockage_prob": fc.get("blockage_prob"),
                "degradation_prob": fc.get("degradation_prob"),
                "predicted_snr_db": fc.get("predicted_snr_db"),
                "prediction_valid": fc.get("valid"),
                "confidence": fc.get("confidence"),
                "feature_availability": fc.get("feature_availability"),
                "selected_action": sd["decisions"].get("selected_action"),
                "safety_approved": rec.get("safety_approved"),
                "rejections": rec.get("rejections"),
                "counterfactual": cf,
            }
        )

    switches = sum(
        1 for i in range(1, len(rows)) if rows[i]["serving_gnb"] != rows[i - 1]["serving_gnb"]
    )
    outage_steps = sum(
        1
        for r in rows
        if (
            (r["observed_rf_snr_db"] is not None and r["observed_rf_snr_db"] < 0.0)
            or (
                r["observed_rf_snr_db"] is None
                and r["serving_gnb"] == "gNB_primary"
                and r["geom_est_primary_snr_db"] is not None
                and r["geom_est_primary_snr_db"] < 0.0
            )
        )
    )
    return {
        "steps": steps,
        "gnb_switches": switches,
        "outage_steps": outage_steps,
        "outage_duration_s": round(outage_steps * 0.25, 3),
        "tick_latency": _stats_ms(tick_ms),
        "ai_inference_latency": _stats_ms(inf_ms),
        "controller_latency": _stats_ms(ctrl_ms),
        "max_delta_bytes": int(max(delta_bytes)) if delta_bytes else 0,
        "timeline": rows,
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    proc = psutil.Process(os.getpid())
    rss_start_mb = proc.memory_info().rss / (1024 * 1024)

    # 1. Interactive healthy negative control
    s_healthy = DigitalTwinSession(
        SessionConfig(
            session_id="p91_ev_healthy",
            mode=SessionMode.INTERACTIVE_GEOMETRIC_TWIN,
            enable_async_verification=False,
            entities=(
                EntitySpec(
                    entity_id="UAV_01",
                    start_pos=(12.0, 52.0, 24.0),
                    waypoints=(WaypointNode((16.0, 54.0, 24.0), duration_s=3.0, label="healthy"),),
                ),
            ),
        ),
        fault_specs=(
            FaultSpec(
                fault_id="minor_fluct",
                fault_type=FaultType.LINK_QUALITY_DEGRADATION,
                start_time_s=0.5,
                duration_s=1.0,
                target_entity="gNB_primary",
                snr_penalty_db=2.0,
                seed=42,
            ),
        ),
    )
    s_healthy.initialize()
    s_healthy.start()
    healthy_res = _run_trace(s_healthy, 12, "INTERACTIVE_GEOMETRIC_TWIN")

    # 2. Interactive Neues Rathaus blockage crossing -> proactive handover
    s_block = DigitalTwinSession(
        SessionConfig(
            session_id="p91_ev_block",
            mode=SessionMode.INTERACTIVE_GEOMETRIC_TWIN,
            enable_async_verification=False,
            entities=(
                EntitySpec(
                    entity_id="UAV_01",
                    start_pos=(12.0, 62.0, 12.0),
                    waypoints=(
                        WaypointNode((-24.0, 62.0, 12.0), duration_s=3.6, label="shadow_cross"),
                        WaypointNode((-24.0, 62.0, 12.0), duration_s=2.0, mode="hover", label="hold"),
                    ),
                ),
            ),
        )
    )
    s_block.initialize()
    s_block.start()
    block_res = _run_trace(s_block, 20, "INTERACTIVE_GEOMETRIC_TWIN")

    # Compute No-Intervention vs Handover SNR improvement on interactive blockage
    no_int_snrs = [
        r["geom_est_primary_snr_db"]
        for r in block_res["timeline"]
        if r["geom_est_primary_snr_db"] is not None
    ]
    achieved_snrs = [
        (r["geom_est_primary_snr_db"] if r["serving_gnb"] == "gNB_primary" else r["geom_est_backup_snr_db"])
        for r in block_res["timeline"]
    ]
    block_res["snr_comparison"] = {
        "mean_no_intervention_snr_db": round(float(np.mean(no_int_snrs)), 3),
        "mean_achieved_snr_db": round(float(np.mean(achieved_snrs)), 3),
        "mean_snr_gain_db": round(float(np.mean(achieved_snrs) - np.mean(no_int_snrs)), 3),
        "min_no_intervention_snr_db": round(float(np.min(no_int_snrs)), 3),
        "min_achieved_snr_db": round(float(np.min(achieved_snrs)), 3),
    }

    # 3. Interactive failed scenario: TELEMETRY_DROPOUT + OOD/empty check
    s_drop = DigitalTwinSession(
        SessionConfig(
            session_id="p91_ev_dropout",
            mode=SessionMode.INTERACTIVE_GEOMETRIC_TWIN,
            enable_async_verification=False,
            entities=(
                EntitySpec(
                    entity_id="UAV_01",
                    start_pos=(12.0, 62.0, 12.0),
                    waypoints=(WaypointNode((-24.0, 62.0, 12.0), duration_s=3.6, label="dropout"),),
                ),
            ),
        ),
        fault_specs=(
            FaultSpec(
                fault_id="comm_dropout",
                fault_type=FaultType.TELEMETRY_DROPOUT,
                start_time_s=0.5,
                duration_s=1.25,
                target_entity="comm",
            ),
        ),
    )
    s_drop.initialize()
    s_drop.start()
    drop_res = _run_trace(s_drop, 12, "INTERACTIVE_GEOMETRIC_TWIN")

    # 4. PAIRED_CACHE_LIVE parity benchmark on heldout backup-viable scenario
    s_paired = DigitalTwinSession(
        SessionConfig(
            session_id="p91_ev_paired",
            mode=SessionMode.PAIRED_CACHE_LIVE,
            scenario_id="p8_3_1_heldout_backup_viable_blockage",
            enable_async_verification=False,
        )
    )
    s_paired.initialize()
    s_paired.start()
    paired_res = _run_trace(s_paired, 21, "PAIRED_CACHE_LIVE")

    # 5. OOD / Empty input checks on CausalPropagationPredictor
    pred = CausalPropagationPredictor()
    empty_check = pred.predict_step({})
    ood_check = pred.predict_step(
        {"altitude_m": -50.0, "speed_mps": 900.0, "distance_to_gnb_m": -10.0, "geom_los": 1.0}
    )

    rss_end_mb = proc.memory_info().rss / (1024 * 1024)
    cpu_pct = proc.cpu_percent(interval=0.1)

    evidence = {
        "healthy_negative_control": healthy_res,
        "interactive_blockage_handover": block_res,
        "interactive_telemetry_dropout": drop_res,
        "paired_cache_live_heldout": paired_res,
        "invalid_input_guards": {
            "empty_input": empty_check,
            "ood_input": ood_check,
        },
    }
    benchmarks = {
        "process_rss_start_mb": round(rss_start_mb, 2),
        "process_rss_end_mb": round(rss_end_mb, 2),
        "process_cpu_percent": round(cpu_pct, 2),
        "interactive_healthy_tick_ms": healthy_res["tick_latency"],
        "interactive_blockage_tick_ms": block_res["tick_latency"],
        "interactive_ai_inference_ms": block_res["ai_inference_latency"],
        "interactive_controller_ms": block_res["controller_latency"],
        "interactive_max_delta_bytes": max(
            healthy_res["max_delta_bytes"], block_res["max_delta_bytes"]
        ),
        "paired_cache_tick_ms": paired_res["tick_latency"],
        "paired_cache_ai_inference_ms": paired_res["ai_inference_latency"],
        "paired_cache_controller_ms": paired_res["controller_latency"],
        "paired_cache_max_delta_bytes": paired_res["max_delta_bytes"],
        "blockage_snr_improvement": block_res["snr_comparison"],
        "healthy_switches": healthy_res["gnb_switches"],
        "blockage_switches": block_res["gnb_switches"],
        "paired_switches": paired_res["gnb_switches"],
    }

    (OUT_DIR / "phase9_1_evidence.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    (OUT_DIR / "phase9_1_benchmarks.json").write_text(json.dumps(benchmarks, indent=2), encoding="utf-8")
    print("Saved Phase 9.1 evidence and benchmarks to:", OUT_DIR)
    print("Benchmarks summary:", json.dumps(benchmarks, indent=2))


if __name__ == "__main__":
    main()
