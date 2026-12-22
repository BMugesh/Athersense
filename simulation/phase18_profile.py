"""Phase 18 API, simulation throughput, memory & CPU profiling script.

Measures live FastAPI endpoint latencies, Indoor & Multi-UAV step throughput,
and RSS memory footprint using `TestClient` + `psutil`, while preserving the
honest Phase 9.4 N=10 thermal-throttling reference disclosure (258.64 ms p95).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time
from typing import Any, Callable, Dict, List

import numpy as np
import psutil
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.main import app


def _time_calls(fn: Callable[[], Any], n: int = 10) -> Dict[str, float]:
    times_ms: List[float] = []
    for _ in range(n):
        t0 = time.perf_counter()
        res = fn()
        elapsed = (time.perf_counter() - t0) * 1000.0
        if hasattr(res, "status_code"):
            assert res.status_code == 200, f"Unexpected status {res.status_code}"
        times_ms.append(elapsed)
    arr = np.asarray(times_ms, dtype=np.float64)
    return {
        "n": int(n),
        "mean_ms": round(float(np.mean(arr)), 3),
        "p50_ms": round(float(np.percentile(arr, 50)), 3),
        "p95_ms": round(float(np.percentile(arr, 95)), 3),
        "max_ms": round(float(np.max(arr)), 3),
    }


def run_profile() -> Dict[str, Any]:
    proc = psutil.Process(os.getpid())
    client = TestClient(app)

    # Warm-up
    assert client.get("/api/health").status_code == 200
    rss_start_mb = proc.memory_info().rss / (1024 * 1024)

    api_timings = {
        "GET /api/health": _time_calls(lambda: client.get("/api/health"), n=20),
        "GET /api/snapshot": _time_calls(lambda: client.get("/api/snapshot"), n=10),
        "GET /api/indoor/state": _time_calls(lambda: client.get("/api/indoor/state"), n=15),
        "GET /api/research/uav-artifacts": _time_calls(lambda: client.get("/api/research/uav-artifacts"), n=10),
        "GET /api/research/phase12-19": _time_calls(lambda: client.get("/api/research/phase12-19"), n=10),
        "POST /api/indoor/step (1 tick)": _time_calls(lambda: client.post("/api/indoor/step", json={"steps": 1}), n=20),
        "POST /api/network/multi/step (N=4)": _time_calls(
            lambda: client.post("/api/network/multi/step", json={"dt_s": 0.25}), n=12
        ),
    }

    # Measure WebSocket first-frame delivery latency
    ws_uav_ms: List[float] = []
    for _ in range(5):
        t0 = time.perf_counter()
        with client.websocket_connect("/ws/telemetry?mode=full") as ws:
            _ = ws.receive_text()
        ws_uav_ms.append((time.perf_counter() - t0) * 1000.0)

    ws_indoor_ms: List[float] = []
    for _ in range(5):
        t0 = time.perf_counter()
        with client.websocket_connect("/api/indoor/ws") as ws:
            _ = ws.receive_text()
        ws_indoor_ms.append((time.perf_counter() - t0) * 1000.0)

    rss_end_mb = proc.memory_info().rss / (1024 * 1024)

    # Include Phase 9.4 N=10 baseline disclosure
    p94_ready_path = PROJECT_ROOT / "simulation" / "outputs" / "phase9_4" / "phase9_4_runtime_readiness.json"
    p94_ready = json.loads(p94_ready_path.read_text(encoding="utf-8"))
    n10_entry = next((r for r in p94_ready.get("fleet_readiness", []) if r.get("fleet_size") == 10), None)

    report = {
        "phase": "PHASE_18_PERFORMANCE_PROFILE",
        "environment": {
            "os": sys.platform,
            "python_version": sys.version.split()[0],
            "cpu_logical_count": os.cpu_count(),
            "ram_total_gb": round(psutil.virtual_memory().total / (1024 ** 3), 2),
        },
        "rss_start_mb": round(rss_start_mb, 2),
        "rss_end_mb": round(rss_end_mb, 2),
        "rss_delta_mb": round(rss_end_mb - rss_start_mb, 2),
        "api_and_step_latency": api_timings,
        "websocket_first_frame_latency": {
            "uav_ws_telemetry_full_ms": {
                "mean_ms": round(float(np.mean(ws_uav_ms)), 3),
                "p95_ms": round(float(np.percentile(ws_uav_ms, 95)), 3),
            },
            "indoor_ws_ms": {
                "mean_ms": round(float(np.mean(ws_indoor_ms)), 3),
                "p95_ms": round(float(np.percentile(ws_indoor_ms, 95)), 3),
            },
        },
        "preserved_n10_thermal_baseline": n10_entry,
        "notes": [
            "Measurements run in-process via FastAPI TestClient on the reference Windows laptop.",
            "Phase 9.4 N=10 thermal throttling disclosure (258.64 ms p95, +8.6 ms over 250 ms target) is preserved transparently.",
        ],
    }
    out_path = PROJECT_ROOT / "simulation" / "outputs" / "phase18" / "phase18_profile.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(run_profile(), indent=2))
