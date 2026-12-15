"""Phase 8.9 Stress Testing, Performance Benchmarking & Regression Integrity."""

from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any, Dict, List

from fastapi.testclient import TestClient
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import psutil

from agents.workflows import SupervisoryAgentWorkflow
from backend.main import app
from controller.link_manager import LinkState
from network_intelligence.phase8_5.adapters.dsp_cache_adapter import SafeDspDetectionCache
from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel, ReflectionKernel
from network_intelligence.phase8_5.session import (
    DigitalTwinSession,
    EntityControlCommand,
    EntitySpec,
    MotionCommandType,
    SessionConfig,
    SessionMode,
)
from network_intelligence.phase8_5.session.trajectory_validation import InvalidMotionCommandError
from network_intelligence.phase8_6 import (
    AutonomousRecoveryController,
    CausalPropagationPredictor,
    SafetyPolicyConfig,
)
from network_intelligence.phase8_8 import DronePriority, MultiDroneNetworkSession, SensorNodeHealth
from network_intelligence.phase8_9.scenario_suite import run_all_20_scenarios


PROJECT_ROOT = Path(__file__).resolve().parents[2]


PERFORMANCE_BUDGETS_MS: Dict[str, float] = {
    "simulation_tick_p95_ms": 250.0,  # 4 Hz operational simulation tick period
    "geometry_check_p95_ms": 2.5,
    "reflection_lookup_p95_ms": 7.5,
    "dsp_cache_key_p95_ms": 1.0,
    "prediction_inference_p95_ms": 165.0,
    "agent_orchestration_p95_ms": 25.0,
    "recovery_controller_p95_ms": 5.0,
    "end_to_end_decision_p95_ms": 185.0,
}


def _pct_stats(samples_ms: List[float]) -> Dict[str, float]:
    arr = np.asarray(samples_ms, dtype=np.float64)
    return {
        "n": int(arr.size),
        "p50_ms": round(float(np.percentile(arr, 50)), 4),
        "p95_ms": round(float(np.percentile(arr, 95)), 4),
        "p99_ms": round(float(np.percentile(arr, 99)), 4),
        "max_ms": round(float(np.max(arr)), 4),
        "mean_ms": round(float(np.mean(arr)), 4),
    }


def run_stress_tests() -> Dict[str, Any]:
    """Execute deterministic API, concurrency, timeout, invalid command, and WS stress checks."""
    checks: Dict[str, bool] = {}
    details: Dict[str, Any] = {}

    # 1. Multi-agent timeout & exception fault isolation
    wf = SupervisoryAgentWorkflow()
    isolated = wf.run({
        "request_id": "stress_agent_faults",
        "scenario_id": "stress_agent_faults",
        "trajectory_id": "stress",
        "timestamp_s": 1.0,
        "channel_snapshot": {"snr_proxy_db": 18.0, "los_available": True, "path_count": 3},
        "prediction_snapshot": {"degradation_prob": 0.35, "outage_prob": 0.1, "los_to_nlos_prob": 0.45, "predicted_snr_db": 15.0, "predicted_link_quality": 0.7},
        "controller_state": {"serving_gnb_id": "gNB_primary", "serving_beam_idx": 0, "measured_snr_db": 18.0, "last_action": "MAINTAIN"},
        "beam_candidates": [{"beam_id": 0, "snr_db": 18.0}],
        "sensing_tracks": [],
        "three_state_advisory": {"advisory_state": "CAUTION", "predicted_blockage_prob": 0.45},
        "sensing_meta": {"radar_available": True, "sensing_stale": False},
        "injected_faults": {"IsacSensingAgent": "TIMEOUT", "ChannelIntelligenceAgent": "RAISE"},
    })
    checks["agent_timeout_isolated"] = (
        isolated["sensing_report"]["status"] == "TIMEOUT"
        and isolated["channel_report"]["status"] == "FAILED"
        and isolated["supervisory_decision"]["policy_approved"] is True
    )

    # 2. Invalid motion commands & repeated idempotent commands
    sess = DigitalTwinSession(
        SessionConfig(mode=SessionMode.INTERACTIVE_GEOMETRIC_TWIN, enable_async_verification=False)
    )
    sess.initialize()
    sess.start()
    invalid_caught = False
    try:
        sess.apply_command(
            EntityControlCommand(
                command_type=MotionCommandType.SET_ALTITUDE,
                entity_id="UAV_01",
                altitude_m=-15.0,
            )
        )
    except (InvalidMotionCommandError, ValueError):
        invalid_caught = True
    checks["invalid_command_rejected"] = invalid_caught

    # Repeated identical speed command + reset cycles
    for _ in range(5):
        sess.apply_command(
            EntityControlCommand(
                command_type=MotionCommandType.CHANGE_SPEED,
                entity_id="UAV_01",
                speed_mps=12.0,
            )
        )
    snap_cmd = sess.step(0.25)
    checks["repeated_commands_stable"] = snap_cmd.sequence_id == 1

    # 3. Dynamic spawn/despawn & outage stress in multi-drone network
    mn = MultiDroneNetworkSession()
    for k in range(3):
        mn.spawn_drone(
            EntitySpec(entity_id=f"STRESS_UAV_{k}", start_pos=(5.0 + k * 4.0, 30.0, 20.0), waypoints=()),
            priority=DronePriority.HIGH,
        )
    mn.set_gnb_health("gNB_backup", SensorNodeHealth.OUTAGE)
    mn.set_gnb_health("gNB_east", SensorNodeHealth.DEGRADED)
    snap_stress = mn.step(0.25, include_clutter_ghost=True)
    mn.despawn_drone("STRESS_UAV_1")
    snap_after = mn.step(0.25)
    checks["spawn_despawn_outage_ok"] = (
        snap_stress["metrics"]["drone_count"] == 6
        and snap_after["metrics"]["drone_count"] == 5
        and snap_after["metrics"]["suppressed_ghost_or_dup_count"] >= 1
    )

    # 4. Cache invalidation parity on fault signature change
    cm = SafeDspDetectionCache()
    k1, _, _ = cm.build_cache_key("p8_3_1_heldout_backup_viable_blockage", [{"ts": 0.0}], None, None, fault_signature="none")
    k2, _, _ = cm.build_cache_key("p8_3_1_heldout_backup_viable_blockage", [{"ts": 0.0}], None, None, fault_signature="f1:drop")
    checks["cache_invalidates_on_fault"] = k1 != k2

    # 5. FastAPI REST/WebSocket stress (disconnects, malformed requests, resets)
    ws_full_sizes: List[int] = []
    ws_delta_sizes: List[int] = []
    with TestClient(app) as client:
        bad = client.post("/api/twin/command", json={"command_type": "INVALID_CMD", "entity_id": "UAV_01"})
        checks["api_rejects_malformed_cmd"] = bad.status_code == 400

        rst = client.post("/api/twin/reset", json={"mode": "PAIRED_CACHE_LIVE"})
        checks["api_reset_ok"] = rst.status_code == 200

        # Trigger async Sionna verification request back-to-back cleanly
        v1 = client.post("/api/twin/verify", json={"reason": "stress_1"})
        v2 = client.post("/api/twin/verify", json={"reason": "stress_2"})
        checks["async_verify_contention_safe"] = v1.status_code == 200 and v2.status_code == 200

        # WebSocket connect, read, abrupt disconnect, reconnect
        for mode_q, bag in [("full", ws_full_sizes), ("delta", ws_delta_sizes)]:
            with client.websocket_connect(f"/ws/telemetry?mode={mode_q}") as ws:
                msg = ws.receive_text()
                bag.append(len(msg.encode("utf-8")))
            # Reconnect immediately
            with client.websocket_connect(f"/ws/telemetry?mode={mode_q}") as ws2:
                msg2 = ws2.receive_text()
                bag.append(len(msg2.encode("utf-8")))

    checks["ws_disconnect_reconnect_ok"] = len(ws_full_sizes) == 2 and len(ws_delta_sizes) == 2
    details["ws_full_payload_bytes"] = ws_full_sizes
    details["ws_delta_payload_bytes"] = ws_delta_sizes
    return {"passed": all(checks.values()), "checks": checks, "details": details}


def run_performance_benchmarks(n_ticks: int = 40) -> Dict[str, Any]:
    """Measure p50, p95, p99, max across subsystems and verify performance budgets."""
    geom = GeometricVisibilityKernel()
    refl = ReflectionKernel(visibility_kernel=geom)
    predictor = CausalPropagationPredictor()
    ctrl = AutonomousRecoveryController(["gNB_primary", "gNB_backup"], SafetyPolicyConfig())
    wf_bench = SupervisoryAgentWorkflow()
    ls = ctrl.link_manager.init_state(0, 0)
    dsp_cache = SafeDspDetectionCache()

    sess = DigitalTwinSession(
        SessionConfig(
            mode=SessionMode.PAIRED_CACHE_LIVE,
            scenario_id="p8_3_1_heldout_backup_viable_blockage",
            enable_async_verification=False,
        )
    )
    sess.initialize()
    sess.start()

    tick_ms: List[float] = []
    geom_ms: List[float] = []
    refl_ms: List[float] = []
    cache_ms: List[float] = []
    pred_ms: List[float] = []
    agent_ms: List[float] = []
    ctrl_ms: List[float] = []
    e2e_ms: List[float] = []

    dummy_beams = np.full((2, 16), 18.0, dtype=np.float32)

    for i in range(n_ticks):
        t_tick0 = time.perf_counter()
        snap = sess.step(0.25)
        tick_ms.append((time.perf_counter() - t_tick0) * 1000.0)

        t_g0 = time.perf_counter()
        geom.check_visibility("gNB_primary", (8.5, 21.0, 27.0), "UAV_01", (-12.0 + i * 0.5, 65.0, 14.0))
        geom_ms.append((time.perf_counter() - t_g0) * 1000.0)

        t_r0 = time.perf_counter()
        refl.generate_candidates("gNB_primary", (8.5, 21.0, 27.0), "UAV_01", (-12.0 + i * 0.5, 65.0, 14.0))
        refl_ms.append((time.perf_counter() - t_r0) * 1000.0)

        t_k0 = time.perf_counter()
        dsp_cache.build_cache_key("p8_3_1_heldout_backup_viable_blockage", [{"idx": i}], None, None)
        cache_ms.append((time.perf_counter() - t_k0) * 1000.0)

        t_e0 = time.perf_counter()
        t_p0 = time.perf_counter()
        gv = snap.geometric_visibility["per_entity"].get("UAV_01", {}).get("gNB_primary", {})
        fc = predictor.predict_step(
            {
                "prev_verified_snr_db": float(snap.link_states.get("primary_snr_db") or 12.0),
                "snr_proxy_db": float(snap.link_states.get("primary_snr_db") or 12.0),
                "path_count": 3,
                "los_available": bool(snap.link_states.get("los_available", True)),
                "geom_los": bool(gv.get("status") == "LOS"),
                "geom_clearance_m": 4.0,
                "proj_geom_nlos_0_5s": 0.0,
                "proj_geom_nlos_1_0s": 0.0,
                "proj_obstruction_ratio": 0.0,
                "backup_snr_db": 18.0,
                "backup_los_available": True,
                "drone_speed_mps": 10.0,
                "drone_altitude_m": 16.0,
                "tx_dist_m": 45.0,
            }
        )
        pred_ms.append((time.perf_counter() - t_p0) * 1000.0)

        t_c0 = time.perf_counter()
        rec = ctrl.step(
            link_state=ls,
            step_index=i + 1,
            timestamp_s=(i + 1) * 0.25,
            beam_snrs_t=dummy_beams,
            prediction=fc,
            primary_los_viable=True,
            backup_los_viable=True,
        )
        ctrl_ms.append((time.perf_counter() - t_c0) * 1000.0)

        t_a0 = time.perf_counter()
        wf_bench.run({
            "request_id": f"bench_req_{i}",
            "scenario_id": "bench",
            "trajectory_id": "bench",
            "timestamp_s": (i + 1) * 0.25,
            "channel_snapshot": {"snr_proxy_db": 15.0, "los_available": True, "path_count": 3, "backup_los_available": True, "backup_best_beam_snr_db": 18.0},
            "prediction_snapshot": {"degradation_prob": float(fc.get("degradation_prob") or 0.0), "outage_prob": float(fc.get("outage_prob") or 0.0), "los_to_nlos_prob": float(fc.get("blockage_prob") or 0.0), "predicted_snr_db": fc.get("predicted_snr_db"), "predicted_link_quality": float(fc.get("predicted_link_quality") or 0.8)},
            "controller_state": {"serving_gnb_id": "gNB_primary", "serving_beam_idx": 0, "measured_snr_db": 15.0, "last_action": rec.selected_action},
            "beam_candidates": [{"beam_id": 0, "snr_db": 15.0}],
            "sensing_tracks": [dict(t) for t in snap.fused_tracks],
            "three_state_advisory": {"advisory_state": "NORMAL", "predicted_blockage_prob": fc.get("blockage_prob", 0.0), "confidence": fc["confidence"]},
            "sensing_meta": {"radar_available": True, "sensing_stale": False},
        })
        agent_ms.append((time.perf_counter() - t_a0) * 1000.0)
        e2e_ms.append((time.perf_counter() - t_e0) * 1000.0)

    proc = psutil.Process()
    rss_mb = round(proc.memory_info().rss / (1024 * 1024), 2)

    stats = {
        "simulation_tick": _pct_stats(tick_ms),
        "geometry_check": _pct_stats(geom_ms),
        "reflection_lookup": _pct_stats(refl_ms),
        "dsp_cache_key": _pct_stats(cache_ms),
        "prediction_inference": _pct_stats(pred_ms),
        "recovery_controller": _pct_stats(ctrl_ms),
        "agent_orchestration": _pct_stats(agent_ms),
        "end_to_end_decision": _pct_stats(e2e_ms),
        "process_rss_mb": rss_mb,
    }
    budgets_met = {
        "simulation_tick_p95_ms": stats["simulation_tick"]["p95_ms"] <= PERFORMANCE_BUDGETS_MS["simulation_tick_p95_ms"],
        "geometry_check_p95_ms": stats["geometry_check"]["p95_ms"] <= PERFORMANCE_BUDGETS_MS["geometry_check_p95_ms"],
        "reflection_lookup_p95_ms": stats["reflection_lookup"]["p95_ms"] <= PERFORMANCE_BUDGETS_MS["reflection_lookup_p95_ms"],
        "dsp_cache_key_p95_ms": stats["dsp_cache_key"]["p95_ms"] <= PERFORMANCE_BUDGETS_MS["dsp_cache_key_p95_ms"],
        "prediction_inference_p95_ms": stats["prediction_inference"]["p95_ms"] <= PERFORMANCE_BUDGETS_MS["prediction_inference_p95_ms"],
        "agent_orchestration_p95_ms": stats["agent_orchestration"]["p95_ms"] <= PERFORMANCE_BUDGETS_MS["agent_orchestration_p95_ms"],
        "recovery_controller_p95_ms": stats["recovery_controller"]["p95_ms"] <= PERFORMANCE_BUDGETS_MS["recovery_controller_p95_ms"],
        "end_to_end_decision_p95_ms": stats["end_to_end_decision"]["p95_ms"] <= PERFORMANCE_BUDGETS_MS["end_to_end_decision_p95_ms"],
    }
    return {
        "budgets_ms": PERFORMANCE_BUDGETS_MS,
        "budgets_met": budgets_met,
        "all_budgets_met": all(budgets_met.values()),
        "metrics": stats,
    }


def run_phase8_9_validation(output_dir: Path | None = None) -> Dict[str, Any]:
    out = output_dir or (PROJECT_ROOT / "simulation" / "outputs" / "phase8_9")
    out.mkdir(parents=True, exist_ok=True)

    scenarios = run_all_20_scenarios()
    stress = run_stress_tests()
    bench = run_performance_benchmarks(n_ticks=40)

    payload = {
        "scenarios": scenarios,
        "stress": stress,
        "benchmarks": bench,
        "overall_passed": bool(scenarios["all_passed"] and stress["passed"] and bench["all_budgets_met"]),
    }

    with open(out / "phase8_9_validation_results.json", "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)

    # Save reproducible p50 / p95 / max latency chart
    stages = [
        ("Sim Tick", bench["metrics"]["simulation_tick"]),
        ("Geometry", bench["metrics"]["geometry_check"]),
        ("Reflection", bench["metrics"]["reflection_lookup"]),
        ("Predict", bench["metrics"]["prediction_inference"]),
        ("Recovery", bench["metrics"]["recovery_controller"]),
        ("Agents", bench["metrics"]["agent_orchestration"]),
        ("E2E Loop", bench["metrics"]["end_to_end_decision"]),
    ]
    labels = [s[0] for s in stages]
    p50s = [s[1]["p50_ms"] for s in stages]
    p95s = [s[1]["p95_ms"] for s in stages]

    x = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(9, 4.5), dpi=130)
    ax.bar(x - 0.18, p50s, width=0.35, label="p50 (ms)", color="#55D9E8")
    ax.bar(x + 0.18, p95s, width=0.35, label="p95 (ms)", color="#71E6AE")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Latency (ms)")
    ax.set_title("AetherSense Phase 8.9 Subsystem Latency Profile (p50 vs p95)")
    ax.grid(axis="y", alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "phase8_9_latency_summary.png")
    plt.close(fig)

    return payload


if __name__ == "__main__":
    summary = run_phase8_9_validation()
    print(
        f"Scenarios={summary['scenarios']['passed_scenarios']}/{summary['scenarios']['total_scenarios']} "
        f"Stress={summary['stress']['passed']} Budgets={summary['benchmarks']['all_budgets_met']}"
    )
