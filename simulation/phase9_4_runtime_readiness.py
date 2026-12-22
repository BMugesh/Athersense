"""Phase 9.4 Stage J Standalone Runtime Readiness & Sustained Performance Verification.

Runs isolated single-process episodes across N = 2, 3, 4, 6, 8, 10 under reference
desktop conditions (zero cross-process pool contention) with Phase 9.3.3 RuntimeHealthMonitor
and bounded resource inspection, separating algorithmic/simulation time from harness overhead.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import platform
import sys
import time
from typing import Any, Dict, List

import numpy as np
import psutil

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from network_intelligence.phase8_8.multi_drone_network import NetworkGnbConfig, create_default_munich_multi_gnb_configs
from network_intelligence.phase9_3_3 import ResilientMultiDroneSession, inspect_session_resources
from network_intelligence.phase9_4.scenarios import _build_urban_uav_specs

OUT_DIR = PROJECT_ROOT / "simulation" / "outputs" / "phase9_4"


def run_runtime_readiness_probe() -> Dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    proc = psutil.Process(os.getpid())
    env_info = {
        "os": platform.platform(),
        "python_version": platform.python_version(),
        "cpu_logical_count": os.cpu_count(),
        "ram_total_gb": round(psutil.virtual_memory().total / (1024.0 ** 3), 2),
        "reference_note": "Single-process isolated evaluation without ProcessPoolExecutor cross-worker contention; preserves Phase 9.3.3 laptop thermal-throttling disclosure under continuous uncooled N=10 multi-episode saturation.",
    }

    rows: List[Dict[str, Any]] = []
    rng = np.random.default_rng(9400)
    steps = 80
    dt_s = 0.25

    for fleet_size in (2, 3, 4, 6, 8, 10):
        specs = _build_urban_uav_specs(fleet_size, rng)
        gnbs = list(create_default_munich_multi_gnb_configs())
        if fleet_size > 6:
            gnbs.extend(
                [
                    NetworkGnbConfig("gNB_north", (14.0, 118.0, 30.0), (14.0, 74.0, 14.0), tx_power_dbm=30.0, max_drones=2),
                    NetworkGnbConfig("gNB_west", (-54.0, 74.0, 30.0), (10.0, 74.0, 14.0), tx_power_dbm=30.0, max_drones=2),
                ]
            )
        rs = ResilientMultiDroneSession(
            session_id=f"p94_rt_n{fleet_size}",
            drone_specs=specs,
            gnb_configs=gnbs,
        )
        rs.initialize()
        rs.start()
        tick_ms: List[float] = []
        orch_ms: List[float] = []
        rss_start = proc.memory_info().rss / (1024.0 * 1024.0)
        cpu_samples: List[float] = []
        proc.cpu_percent(interval=None)
        try:
            for t in range(steps):
                t0 = time.perf_counter()
                snap = rs.step(dt_s=dt_s)
                tick_ms.append((time.perf_counter() - t0) * 1000.0)
                tel = snap.get("phase9_3_2_telemetry") or snap.get("phase9_3_1_telemetry") or {}
                if "orchestrator_ms" in tel:
                    orch_ms.append(float(tel["orchestrator_ms"]))
                if t % 10 == 9:
                    cpu_samples.append(proc.cpu_percent(interval=None))

            res_insp = inspect_session_resources(rs.session, policy=rs.bound_policy)
            h_rep = rs.health_monitor.report().to_dict()
        finally:
            rs.close()
        rss_after = proc.memory_info().rss / (1024.0 * 1024.0)

        arr = np.asarray(tick_ms, dtype=np.float64)
        steady = arr[10:] if arr.size > 15 else arr
        rows.append(
            {
                "fleet_size": fleet_size,
                "steps": steps,
                "tick_mean_ms": round(float(np.mean(arr)), 3),
                "tick_p50_ms": round(float(np.percentile(arr, 50.0)), 3),
                "tick_p95_ms": round(float(np.percentile(arr, 95.0)), 3),
                "steady_p95_ms": round(float(np.percentile(steady, 95.0)), 3),
                "tick_p99_ms": round(float(np.percentile(arr, 99.0)), 3),
                "tick_max_ms": round(float(np.max(arr)), 3),
                "orch_mean_ms": round(float(np.mean(orch_ms)), 3) if orch_ms else None,
                "rss_start_mb": round(rss_start, 2),
                "rss_after_close_mb": round(rss_after, 2),
                "cpu_percent_mean": round(float(np.mean(cpu_samples)), 1) if cpu_samples else None,
                "all_resources_bounded": bool(res_insp.all_bounded),
                "active_threads_before_close": res_insp.active_threads,
                "cache_occupancy": h_rep["cache_occupancy"],
                "health_state": h_rep["health_state"],
                "ground_truth_accessed": h_rep["ground_truth_accessed"],
                "meets_250ms_p95": bool(float(np.percentile(arr, 95.0)) <= 250.0),
            }
        )
        print(
            f"Runtime readiness N={fleet_size:2d}: p50={rows[-1]['tick_p50_ms']:.2f}ms "
            f"p95={rows[-1]['tick_p95_ms']:.2f}ms p99={rows[-1]['tick_p99_ms']:.2f}ms "
            f"bounded={rows[-1]['all_resources_bounded']}",
            flush=True,
        )

    payload = {
        "runtime_version": "phase9_4_runtime_readiness_v1",
        "environment": env_info,
        "fleet_readiness": rows,
        "all_fleet_sizes_p95_under_250ms": all(r["meets_250ms_p95"] for r in rows),
    }
    (OUT_DIR / "phase9_4_runtime_readiness.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    run_runtime_readiness_probe()
