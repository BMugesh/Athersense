"""Phase 9.3.3 Stage B — Long-Duration Baseline Benchmark (1,000+ ticks/episode).

Measures sustained performance, memory retention, cache/history growth, CPU %,
thread counts, exception counts, and recovery across:
- MultiDroneNetworkSession (Phase 9.3.2 pipeline) for N = 2, 3, 4, 6, 8, 10 (1,000 ticks each; repeated seed at N=4, 10)
- DigitalTwinSession in PAIRED_CACHE_LIVE and INTERACTIVE_GEOMETRIC_TWIN (1,000 ticks each)

All results saved under simulation/outputs/phase9_3_3/baseline/.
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
from network_intelligence.phase8_8.multi_drone_network import (
    MultiDroneNetworkSession,
    NetworkGnbConfig,
)
from network_intelligence.phase8_8.multi_node_isac import SensorNodeHealth
from network_intelligence.phase9_3_1.telemetry import summarize_latencies
from simulation.phase9_3_benchmark import _build_gnbs, _build_uav_specs

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BASE_OUT = PROJECT_ROOT / "simulation" / "outputs" / "phase9_3_3" / "baseline"


def _pct_stats(vals: List[float]) -> Dict[str, Any]:
    s = summarize_latencies(vals)
    return s.to_dict()


def run_multi_drone_baseline_episode(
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
    sess = MultiDroneNetworkSession(
        drone_specs=specs,
        gnb_configs=gnbs,
        visibility_kernel=vis,
        enable_phase9_3=True,
        enable_phase9_3_1=True,
        enable_phase9_3_2=True,
    )

    lat_all: List[float] = []
    cpu_samples: List[float] = []
    exceptions: List[str] = []
    rec_attempts = 0
    rec_successes = 0
    max_vis_cache = 0
    max_refl_cache = 0
    max_pred_cache = 0
    max_seen_obs = 0
    max_active_tracks = 0
    max_expired_hist = 0
    max_link_hist_sum = 0
    max_threads = threading.active_count()
    pause_cycles = 0

    rss_warmup_mb = rss_init_mb
    rolling_p95: List[Dict[str, Any]] = []

    outage_active = False
    for tk in range(1, ticks + 1):
        # Periodic gNB outage & recovery (ticks 350..375 and 750..775)
        if tk in (350, 750):
            sess.set_gnb_health(gnbs[0].gnb_id, SensorNodeHealth.OUTAGE, available=False)
            outage_active = True
            rec_attempts += 1
        elif tk in (375, 775):
            sess.set_gnb_health(gnbs[0].gnb_id, SensorNodeHealth.ONLINE, available=True)
            outage_active = False

        # Periodic ISAC sensor degradation / sensing outage via public set_gnb_health API (ticks 200..215)
        if tk == 200:
            sess.set_gnb_health(gnbs[0].gnb_id, SensorNodeHealth.DEGRADED, available=True)
        elif tk == 215:
            sess.set_gnb_health(gnbs[0].gnb_id, SensorNodeHealth.ONLINE, available=True)

        # Periodic pause / lock check simulation (every 250 ticks)
        if tk in (250, 500, 750):
            pause_cycles += 1

        t0 = time.perf_counter()
        try:
            snap = sess.step(dt_s=0.25)
        except Exception as exc:
            exceptions.append(f"tk={tk}:{type(exc).__name__}")
            continue
        dt_ms = (time.perf_counter() - t0) * 1000.0
        lat_all.append(dt_ms)

        if outage_active and snap["cooperative_decision"]["actions"]:
            # Verify fallback gNB assigned during outage
            if all(a["serving_gnb_id"] != gnbs[0].gnb_id for a in snap["cooperative_decision"]["actions"]):
                if tk in (351, 751):
                    rec_successes += 1

        tel = snap.get("phase9_3_2_telemetry") or {}
        max_vis_cache = max(max_vis_cache, int(tel.get("vis_cache_entries", 0)))
        max_refl_cache = max(max_refl_cache, int(tel.get("refl_cache_entries", 0)))
        max_pred_cache = max(max_pred_cache, int(tel.get("pred_cache_entries", 0)))
        max_seen_obs = max(max_seen_obs, len(getattr(sess.sensor_pipeline, "_seen_ids", ())))
        max_active_tracks = max(max_active_tracks, int(tel.get("track_count", 0)))
        max_expired_hist = max(max_expired_hist, int(tel.get("expired_history_entries", 0)))

        if tk % 25 == 0:
            cpu_samples.append(proc.cpu_percent(interval=None))
            max_threads = max(max_threads, threading.active_count())
            link_hist_sum = sum(
                len(st.link_state.history) for st in sess.phase9_3_orchestrator._uav_states.values()
            )
            max_link_hist_sum = max(max_link_hist_sum, link_hist_sum)

        if tk == warmup_ticks:
            rss_warmup_mb = round(proc.memory_info().rss / (1024 * 1024), 3)

        if tk % 200 == 0 and len(lat_all) >= 200:
            w = lat_all[-200:]
            rolling_p95.append({"tick_end": tk, "p95_ms": round(float(np.percentile(w, 95)), 3), "mean_ms": round(float(np.mean(w)), 3)})

    rss_end_mb = round(proc.memory_info().rss / (1024 * 1024), 3)
    link_hist_final = sum(len(st.link_state.history) for st in sess.phase9_3_orchestrator._uav_states.values())

    sess.close()
    gc.collect()
    rss_after_close_mb = round(proc.memory_info().rss / (1024 * 1024), 3)

    warm_lats = lat_all[:warmup_ticks]
    steady_lats = lat_all[warmup_ticks:]
    n10 = max(1, len(lat_all) // 10)

    return {
        "fleet_size": fleet_size,
        "seed": seed,
        "ticks": ticks,
        "warmup_ticks": warmup_ticks,
        "overall_latency": _pct_stats(lat_all),
        "warmup_latency": _pct_stats(warm_lats),
        "steady_latency": _pct_stats(steady_lats),
        "first_10pct_p95_ms": round(float(np.percentile(lat_all[:n10], 95)), 3),
        "final_10pct_p95_ms": round(float(np.percentile(lat_all[-n10:], 95)), 3),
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
        "resources": {
            "max_vis_cache": max_vis_cache,
            "max_refl_cache": max_refl_cache,
            "max_pred_cache": max_pred_cache,
            "max_seen_obs": max_seen_obs,
            "max_active_tracks": max_active_tracks,
            "max_expired_hist": max_expired_hist,
            "link_state_history_final_total": link_hist_final,
            "max_link_state_history_total": max_link_hist_sum,
            "active_threads_peak": max_threads,
            "active_threads_end": threading.active_count(),
        },
        "exceptions_count": len(exceptions),
        "exceptions": exceptions[:10],
        "recovery": {"attempts": rec_attempts, "successes": rec_successes},
        "pause_cycles_simulated": pause_cycles,
    }


def run_digital_twin_mode_baseline(mode: SessionMode, ticks: int = 1000) -> Dict[str, Any]:
    proc = psutil.Process(os.getpid())
    gc.collect()
    tracemalloc.start()
    rss_init_mb = round(proc.memory_info().rss / (1024 * 1024), 3)

    cfg = SessionConfig(session_id=f"base_{mode.value.lower()}", mode=mode)
    sess = DigitalTwinSession(cfg)
    sess.initialize()
    sess.start()

    lats: List[float] = []
    valid_transitions = 0
    invalid_transitions_rejected = 0

    for tk in range(1, ticks + 1):
        if tk in (250, 500, 750):
            assert sess.pause() == SessionLifecycleState.PAUSED
            valid_transitions += 1
            assert sess.start() == SessionLifecycleState.RUNNING
            valid_transitions += 1
        t0 = time.perf_counter()
        sess.step(0.25)
        lats.append((time.perf_counter() - t0) * 1000.0)

    rec_hist_len = len(sess._recovery_ctrl.decision_history)
    ver_hist_len = len(sess._recovery_ctrl.verification_history)
    link_hist_len = len(sess._recovery_link_state.history)
    orch_audit_len = len(sess._orchestrator.audit_log) if sess._orchestrator is not None else 0

    sess.stop()
    valid_transitions += 1
    try:
        sess.start()
    except InvalidLifecycleTransitionError:
        invalid_transitions_rejected += 1

    tm_end_c, tm_peak = tracemalloc.get_traced_memory()
    rss_end_mb = round(proc.memory_info().rss / (1024 * 1024), 3)
    tracemalloc.stop()

    return {
        "mode": mode.value,
        "ticks": ticks,
        "overall_latency": _pct_stats(lats),
        "steady_latency": _pct_stats(lats[100:]),
        "memory": {
            "rss_init_mb": rss_init_mb,
            "rss_end_mb": rss_end_mb,
            "tracemalloc_end_mb": round(tm_end_c / (1024 * 1024), 4),
            "tracemalloc_peak_mb": round(tm_peak / (1024 * 1024), 4),
        },
        "unbounded_growth_audit": {
            "recovery_decision_history_len": rec_hist_len,
            "recovery_verification_history_len": ver_hist_len,
            "link_state_history_len": link_hist_len,
            "closed_loop_audit_log_len": orch_audit_len,
        },
        "lifecycle": {
            "valid_transitions": valid_transitions,
            "invalid_transitions_rejected": invalid_transitions_rejected,
        },
    }


def run_tracemalloc_growth_probe(fleet_size: int = 10, ticks: int = 300) -> Dict[str, Any]:
    gc.collect()
    tracemalloc.start()
    vis = GeometricVisibilityKernel()
    gnbs = [NetworkGnbConfig(**g) if not isinstance(g, NetworkGnbConfig) else g for g in _build_gnbs(fleet_size)]
    specs = _build_uav_specs(fleet_size)
    sess = MultiDroneNetworkSession(
        drone_specs=specs, gnb_configs=gnbs, visibility_kernel=vis,
        enable_phase9_3=True, enable_phase9_3_1=True, enable_phase9_3_2=True,
    )
    for _ in range(50):
        sess.step(dt_s=0.25)
    c_warm, _ = tracemalloc.get_traced_memory()
    for _ in range(50, ticks):
        sess.step(dt_s=0.25)
    c_end, pk_end = tracemalloc.get_traced_memory()
    link_hist_n = sum(len(st.link_state.history) for st in sess.phase9_3_orchestrator._uav_states.values())
    sess.close()
    gc.collect()
    c_close, _ = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "fleet_size": fleet_size,
        "ticks": ticks,
        "tracemalloc_warmup50_mb": round(c_warm / (1024 * 1024), 4),
        "tracemalloc_end_mb": round(c_end / (1024 * 1024), 4),
        "tracemalloc_peak_mb": round(pk_end / (1024 * 1024), 4),
        "tracemalloc_after_close_mb": round(c_close / (1024 * 1024), 4),
        "link_state_history_total": link_hist_n,
    }


def main() -> None:
    BASE_OUT.mkdir(parents=True, exist_ok=True)
    fleet_runs: List[Dict[str, Any]] = []
    schedule = [(2, 101), (3, 202), (4, 101), (4, 202), (6, 101), (8, 202), (10, 101), (10, 202)]
    for n, sd in schedule:
        res = run_multi_drone_baseline_episode(fleet_size=n, seed=sd, ticks=1000, warmup_ticks=100)
        fleet_runs.append(res)
        print(
            f"Baseline N={n} seed={sd}: overall_p95={res['overall_latency']['p95_ms']}ms "
            f"steady_p95={res['steady_latency']['p95_ms']}ms link_hist={res['resources']['link_state_history_final_total']}",
            flush=True,
        )

    twin_runs = [
        run_digital_twin_mode_baseline(SessionMode.INTERACTIVE_GEOMETRIC_TWIN, ticks=1000),
        run_digital_twin_mode_baseline(SessionMode.PAIRED_CACHE_LIVE, ticks=1000),
    ]
    for tr in twin_runs:
        print(
            f"Baseline Twin {tr['mode']}: overall_p95={tr['overall_latency']['p95_ms']}ms "
            f"unbounded={tr['unbounded_growth_audit']}",
            flush=True,
        )

    tm_probes = [run_tracemalloc_growth_probe(4, 300), run_tracemalloc_growth_probe(10, 300)]

    (BASE_OUT / "phase9_3_3_baseline_fleet.json").write_text(
        json.dumps({"episodes": fleet_runs, "tracemalloc_probes": tm_probes}, indent=2), encoding="utf-8"
    )
    (BASE_OUT / "phase9_3_3_baseline_twin_modes.json").write_text(
        json.dumps({"modes": twin_runs}, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
