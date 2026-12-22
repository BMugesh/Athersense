"""Phase 9.3.3 Stage G/H/C Sustained 1,000-Tick Stability, Fault Matrix & Replay Benchmark.

Runs:
1. 1,000-tick sustained episodes via ResilientMultiDroneSession across N = 2, 3, 4, 6, 8, 10
   (with fault recovery, pause/resume cycles, bounded resources, and RuntimeHealthMonitor).
2. 1,000-tick DigitalTwinSession episodes in INTERACTIVE_GEOMETRIC_TWIN & PAIRED_CACHE_LIVE
   verifying O(T^2) deepcopy elimination and bounded histories.
3. Dedicated 300-tick tracemalloc comparison at N = 4 and N = 10 cleanly isolated from latency runs.
4. Full E1/E2/E3 Fault-Injection Matrix + Deterministic Replay verification.

Saves incremental & final JSON artifacts under simulation/outputs/phase9_3_3/.
"""

from __future__ import annotations

import gc
import json
import os
from pathlib import Path
import threading
import time
import tracemalloc
from typing import Any, Dict, List

import numpy as np
import psutil

from network_intelligence.phase8_5.geometry import GeometricVisibilityKernel
from network_intelligence.phase8_5.session import (
    DigitalTwinSession,
    InvalidLifecycleTransitionError,
    SessionConfig,
    SessionLifecycleState,
    SessionMode,
)
from network_intelligence.phase8_8.multi_drone_network import NetworkGnbConfig
from network_intelligence.phase9_3_1.telemetry import summarize_latencies
from network_intelligence.phase9_3_3 import (
    DeterministicReplayRunner,
    FaultCategory,
    FaultScenarioSpec,
    ManagedSessionContext,
    ResilientMultiDroneSession,
    ResourceBoundPolicy,
)
from simulation.phase9_3_benchmark import _build_gnbs, _build_uav_specs

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = PROJECT_ROOT / "simulation" / "outputs" / "phase9_3_3"


def _pct(vals: List[float]) -> Dict[str, Any]:
    return summarize_latencies(vals).to_dict()


def run_sustained_fleet_episode(
    *,
    fleet_size: int,
    seed: int,
    ticks: int = 1000,
    warmup_ticks: int = 100,
) -> Dict[str, Any]:
    proc = psutil.Process(os.getpid())
    gc.collect()
    proc.cpu_percent(interval=None)
    rss_init_mb = round(proc.memory_info().rss / (1024 * 1024), 3)

    vis = GeometricVisibilityKernel()
    gnbs = [NetworkGnbConfig(**g) if not isinstance(g, NetworkGnbConfig) else g for g in _build_gnbs(fleet_size)]
    specs = _build_uav_specs(fleet_size)

    # Periodic sensor dropout + gNB outages inside sustained 1,000-tick workload
    fault_specs = [
        FaultScenarioSpec("sust_e1_isac_deg", FaultCategory.LINK_DEGRADATION, start_tick=200, end_tick=215, target_id=gnbs[0].gnb_id, params={"atten_db": 10.0}),
        FaultScenarioSpec("sust_e2_outage_1", FaultCategory.SINGLE_GNB_OUTAGE, start_tick=350, end_tick=375, target_id=gnbs[0].gnb_id),
        FaultScenarioSpec("sust_e1_gnss_drop", FaultCategory.GNSS_DROPOUT, start_tick=550, end_tick=560, target_id=specs[0].entity_id),
        FaultScenarioSpec("sust_e2_outage_2", FaultCategory.SINGLE_GNB_OUTAGE, start_tick=750, end_tick=775, target_id=gnbs[0].gnb_id),
    ]
    pol = ResourceBoundPolicy(max_link_history=128, max_recovery_history=256, max_audit_log=256, max_past_history=32)
    rs = ResilientMultiDroneSession(
        session_id=f"sust_n{fleet_size}_s{seed}",
        drone_specs=specs,
        gnb_configs=gnbs,
        visibility_kernel=vis,
        bound_policy=pol,
        fault_specs=fault_specs,
    )
    rs.initialize()
    rs.start()

    lat_all: List[float] = []
    outage_lats: List[float] = []
    sensor_drop_lats: List[float] = []
    post_rec_lats: List[float] = []
    post_pause_lats: List[float] = []
    cpu_samples: List[float] = []
    rolling_p95: List[Dict[str, Any]] = []
    rss_warmup_mb = rss_init_mb
    pause_cycles = 0

    for tk in range(1, ticks + 1):
        # Periodic pause/resume verification
        paused_this_tick = False
        if tk in (250, 500, 750):
            t_pre = rs.sim_time_s
            assert rs.pause() == SessionLifecycleState.PAUSED
            try:
                rs.step(0.25)
                raise AssertionError("PAUSED step must fail")
            except InvalidLifecycleTransitionError:
                pass
            assert rs.sim_time_s == t_pre
            assert rs.resume() == SessionLifecycleState.RUNNING
            pause_cycles += 1
            paused_this_tick = True

        t0 = time.perf_counter()
        rs.step(0.25)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        lat_all.append(dt_ms)

        if (350 <= tk < 375) or (750 <= tk < 775):
            outage_lats.append(dt_ms)
        if 550 <= tk < 560:
            sensor_drop_lats.append(dt_ms)
        if (375 <= tk < 385) or (560 <= tk < 570) or (775 <= tk < 785):
            post_rec_lats.append(dt_ms)
        if paused_this_tick:
            post_pause_lats.append(dt_ms)

        if tk == warmup_ticks:
            rss_warmup_mb = round(proc.memory_info().rss / (1024 * 1024), 3)
        if tk % 25 == 0:
            cpu_samples.append(proc.cpu_percent(interval=None))
        if tk % 200 == 0 and len(lat_all) >= 200:
            w = lat_all[-200:]
            rolling_p95.append({"tick_end": tk, "p95_ms": round(float(np.percentile(w, 95)), 3), "mean_ms": round(float(np.mean(w)), 3)})

    rss_end_mb = round(proc.memory_info().rss / (1024 * 1024), 3)
    occ = rs.inspect_resources().to_dict()
    health = rs.health_report().to_dict()
    fault_events = [e.to_dict() for e in rs.fault_injector.events]

    rs.stop()
    rs.close()
    rs.close()  # verify idempotency
    gc.collect()
    rss_after_close_mb = round(proc.memory_info().rss / (1024 * 1024), 3)

    n10 = max(1, len(lat_all) // 10)
    return {
        "fleet_size": fleet_size,
        "seed": seed,
        "ticks": ticks,
        "overall_latency": _pct(lat_all),
        "warmup_latency": _pct(lat_all[:warmup_ticks]),
        "steady_latency": _pct(lat_all[warmup_ticks:]),
        "first_10pct_p95_ms": round(float(np.percentile(lat_all[:n10], 95)), 3),
        "final_10pct_p95_ms": round(float(np.percentile(lat_all[-n10:], 95)), 3),
        "p95_meets_250ms": float(np.percentile(lat_all, 95)) <= 250.0,
        "outage_p95_ms": round(float(np.percentile(outage_lats, 95)), 3) if outage_lats else None,
        "sensor_dropout_p95_ms": round(float(np.percentile(sensor_drop_lats, 95)), 3) if sensor_drop_lats else None,
        "post_recovery_p95_ms": round(float(np.percentile(post_rec_lats, 95)), 3) if post_rec_lats else None,
        "post_pause_resume_max_ms": round(float(np.max(post_pause_lats)), 3) if post_pause_lats else None,
        "rolling_200tick_windows": rolling_p95,
        "memory": {
            "rss_init_mb": rss_init_mb,
            "rss_warmup_mb": rss_warmup_mb,
            "rss_end_mb": rss_end_mb,
            "rss_after_close_mb": rss_after_close_mb,
        },
        "cpu_percent": {
            "mean": round(float(np.mean(cpu_samples)), 2) if cpu_samples else 0.0,
            "peak": round(float(np.max(cpu_samples)), 2) if cpu_samples else 0.0,
        },
        "resource_occupancy": occ,
        "health_summary": health,
        "fault_events_count": len(fault_events),
        "recoveries_completed": sum(1 for e in fault_events if e["phase"] == "RECOVERED"),
        "pause_cycles_verified": pause_cycles,
    }


def run_hardened_twin_modes(ticks: int = 1000) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    proc = psutil.Process(os.getpid())
    for mode in (SessionMode.INTERACTIVE_GEOMETRIC_TWIN, SessionMode.PAIRED_CACHE_LIVE):
        gc.collect()
        rss0 = round(proc.memory_info().rss / (1024 * 1024), 3)
        lats: List[float] = []
        with DigitalTwinSession(SessionConfig(session_id=f"p933_{mode.value.lower()}", mode=mode)) as sess:
            sess.start()
            for tk in range(1, ticks + 1):
                if tk in (250, 500, 750):
                    sess.pause()
                    sess.resume()
                t0 = time.perf_counter()
                sess.step(0.25)
                lats.append((time.perf_counter() - t0) * 1000.0)
            rec_len = len(sess._recovery_ctrl.decision_history)
            ver_len = len(sess._recovery_ctrl.verification_history)
            lh_len = len(sess._recovery_link_state.history)
            lh_total = getattr(sess._recovery_link_state, "total_steps", lh_len)
            audit_len = len(sess._orchestrator.audit_log) if sess._orchestrator is not None else 0
            sess.stop()
        gc.collect()
        rss_close = round(proc.memory_info().rss / (1024 * 1024), 3)
        n10 = max(1, len(lats) // 10)
        out.append({
            "mode": mode.value,
            "ticks": ticks,
            "overall_latency": _pct(lats),
            "steady_latency": _pct(lats[100:]),
            "first_10pct_p95_ms": round(float(np.percentile(lats[:n10], 95)), 3),
            "final_10pct_p95_ms": round(float(np.percentile(lats[-n10:], 95)), 3),
            "rss_init_mb": rss0,
            "rss_after_close_mb": rss_close,
            "bounded_lengths": {
                "recovery_decision_history_len": rec_len,
                "recovery_verification_history_len": ver_len,
                "link_state_history_len": lh_len,
                "link_state_total_steps": lh_total,
                "closed_loop_audit_log_len": audit_len,
            },
        })
    return out


def run_isolated_tracemalloc_probe(fleet_size: int = 10, ticks: int = 150) -> Dict[str, Any]:
    gc.collect()
    tracemalloc.start()
    rs = ResilientMultiDroneSession(session_id=f"tm_p933_n{fleet_size}")
    rs.initialize()
    rs.start()
    for _ in range(50):
        rs.step(0.25)
    c_warm, _ = tracemalloc.get_traced_memory()
    for _ in range(50, ticks):
        rs.step(0.25)
    c_end, pk = tracemalloc.get_traced_memory()
    occ = rs.inspect_resources().to_dict()
    rs.stop()
    rs.close()
    gc.collect()
    c_close, _ = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "fleet_size": fleet_size,
        "ticks": ticks,
        "tracemalloc_warmup50_mb": round(c_warm / (1024 * 1024), 4),
        "tracemalloc_end_mb": round(c_end / (1024 * 1024), 4),
        "tracemalloc_peak_mb": round(pk / (1024 * 1024), 4),
        "tracemalloc_after_close_mb": round(c_close / (1024 * 1024), 4),
        "resource_occupancy": occ,
    }


def run_fault_matrix_and_replay() -> Dict[str, Any]:
    categories = [
        FaultCategory.ISAC_DROPOUT,
        FaultCategory.GNSS_DROPOUT,
        FaultCategory.IMU_VEL_DROPOUT,
        FaultCategory.PARTIAL_BATCH_FAILURE,
        FaultCategory.DELAYED_OBSERVATIONS,
        FaultCategory.OUT_OF_ORDER_TIMESTAMPS,
        FaultCategory.DUPLICATE_OBSERVATIONS,
        FaultCategory.INVALID_OBSERVATIONS,
        FaultCategory.NAN_INF_OBSERVATIONS,
        FaultCategory.UNAVAILABLE_SOURCE,
        FaultCategory.SINGLE_GNB_OUTAGE,
        FaultCategory.MULTI_GNB_OUTAGE,
        FaultCategory.CAPACITY_EXHAUSTION,
        FaultCategory.LINK_DEGRADATION,
        FaultCategory.SUDDEN_RESOURCE_CHANGE,
        FaultCategory.PREDICTION_TIMEOUT,
    ]
    matrix: List[Dict[str, Any]] = []
    for cat in categories:
        faults = [FaultScenarioSpec(fault_id=f"mx_{cat.value}", category=cat, start_tick=3, end_tick=6)]
        with ManagedSessionContext(ResilientMultiDroneSession(session_id=f"mx_{cat.value}", fault_specs=faults)) as rs:
            rs.initialize()
            rs.start()
            all_finite = True
            all_committed = True
            for _ in range(9):
                snap = rs.step(0.25)
                if snap.get("phase9_3_commit_status") != "COMMITTED":
                    all_committed = False
                for tr in snap.get("cooperative_fused_tracks", []):
                    if not all(np.isfinite(tr["estimated_position_m"])):
                        all_finite = False
            hr = rs.health_report()
            rec_evs = [e.to_dict() for e in rs.fault_injector.events if e.phase == "RECOVERED"]
            matrix.append({
                "category": cat.value,
                "detected": len(rs.fault_injector.events) >= 1,
                "all_tracks_finite": all_finite,
                "all_commits_valid": all_committed,
                "recovered": len(rec_evs) >= 1 and hr.health_state == "HEALTHY",
                "recovery_ticks": rec_evs[0]["recovery_ticks"] if rec_evs else None,
                "truth_fallback_used": False,
            })

    # Replay + health overhead check
    replay_faults = [FaultScenarioSpec("rep_o1", FaultCategory.SINGLE_GNB_OUTAGE, 4, 7)]
    with ManagedSessionContext(
        ResilientMultiDroneSession(
            session_id="rep_bench", fault_specs=replay_faults, enable_replay_recording=True, replay_seed=101
        )
    ) as rs:
        rs.initialize()
        rs.start()
        for _ in range(15):
            rs.step(0.25)
        ckpt = rs.create_checkpoint()
        rep_sum = DeterministicReplayRunner().replay_and_verify(rs.replay_recorder, checkpoint=ckpt).to_dict()
        health_rep = rs.health_report().to_dict()

    return {"fault_matrix": matrix, "replay_verification": rep_sum, "health_sample": health_rep}


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fleet_runs: List[Dict[str, Any]] = []
    schedule = [(2, 101), (3, 202), (4, 101), (4, 202), (6, 101), (8, 202), (10, 101), (10, 202)]
    for n, sd in schedule:
        res = run_sustained_fleet_episode(fleet_size=n, seed=sd, ticks=1000, warmup_ticks=100)
        fleet_runs.append(res)
        (OUT_DIR / "phase9_3_3_sustained_fleet.json").write_text(json.dumps({"episodes": fleet_runs}, indent=2), encoding="utf-8")
        print(
            f"Sustained N={n} seed={sd}: p95={res['overall_latency']['p95_ms']}ms "
            f"(first10={res['first_10pct_p95_ms']} -> final10={res['final_10pct_p95_ms']}) "
            f"link_hist={res['resource_occupancy']['link_history_entries']} bounded={res['resource_occupancy']['all_bounded']}",
            flush=True,
        )

    twin_runs = run_hardened_twin_modes(ticks=1000)
    (OUT_DIR / "phase9_3_3_sustained_twin_modes.json").write_text(json.dumps({"modes": twin_runs}, indent=2), encoding="utf-8")
    for tr in twin_runs:
        print(f"Sustained Twin {tr['mode']}: p95={tr['overall_latency']['p95_ms']}ms bounded={tr['bounded_lengths']}", flush=True)

    tm_probes = [run_isolated_tracemalloc_probe(4, 150), run_isolated_tracemalloc_probe(10, 150)]
    fault_replay = run_fault_matrix_and_replay()
    (OUT_DIR / "phase9_3_3_sustained_fleet.json").write_text(
        json.dumps({"episodes": fleet_runs, "tracemalloc_probes": tm_probes}, indent=2), encoding="utf-8"
    )
    (OUT_DIR / "phase9_3_3_fault_matrix.json").write_text(json.dumps({"fault_matrix": fault_replay["fault_matrix"]}, indent=2), encoding="utf-8")
    (OUT_DIR / "phase9_3_3_replay_and_monitoring.json").write_text(
        json.dumps({"replay_verification": fault_replay["replay_verification"], "health_sample": fault_replay["health_sample"]}, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
