# Phase 8.5 — Hardware & Resource Plan

**Date:** 2026-12-14  
**Verified Target Workstation:**
- **CPU:** AMD64 (6 cores / 12 logical threads)
- **System RAM:** `16.36 GB`
- **Compute dGPU:** NVIDIA GeForce RTX 4050 Laptop GPU (`6,141 MB` total VRAM, Driver `32.0.16.1664`)
- **Display/WebGL iGPU:** AMD Radeon 740M Graphics (`512 MB` dedicated + WDDM shared, ANGLE D3D11)
- **OS & Runtime:** Windows 11, Conda `aethersense-rt` (Python 3.11; PyTorch CPU; Sionna RT / Mitsuba / Dr.Jit on RTX 4050 GPU; Node/Vite 6 / React 19 / Three.js `0.187.0`).

---

## 1. Resource Budget Allocation for Phase 8.5 Digital Twin

| Process / Workload | Target Memory (RAM / VRAM) | Target CPU / GPU | Timing Budget | Notes |
|---|---|---|---|---|
| **FastAPI + `DigitalTwinSession` (`PAIRED_CACHE_LIVE` / `INTERACTIVE_GEOMETRIC_TWIN`)** | `<= 650 MB` CPU RSS; `0 MB` dGPU VRAM | `< 15%` CPU (1–2 threads) | **`< 5 ms` per 4 Hz tick** | Runs continuous closed-loop tick + WebSocket broadcast without touching RTX 4050. |
| **Async Sionna RT Verification Worker (`ASYNC_SIONNA_VERIFY`)** | `~780–1,100 MB` CPU RSS; `173–600 MB` RTX 4050 VRAM (observed `173 MB` during Phase 8.4) | Single background worker (`max_concurrent_jobs = 1`) | `~5–8 s/frame` (off-loop async) | Strictly capped at `1` concurrent Sionna RT job to avoid 16 GB RAM exhaustion and WDDM TDR timeouts. |
| **LangGraph Supervisory Plane (`agents/workflows.py`)** | `< 50 MB` incremental RSS | `< 5%` CPU | `0.5–5.0 s` async interval | Runs outside the `0.25 s` tick lock; deterministic rule fallback ensures zero cloud API dependency. |
| **Browser Three.js Particle World (`60k` / `20k` / `6k`)** | `18–35 MB` JS Heap; `< 40 MB` WebGL buffers | Radeon 740M iGPU (`~73–79 FPS` measured) | **`< 16.6 ms` frame (`>= 60 FPS`)** | Hybrid iGPU/dGPU split prevents Sionna RT from stalling WebGL; `webglcontextlost` -> 2D Canvas fallback protects single-GPU hosts. |

---

## 2. Operational Constraints & Guardrails (No New Hardware Required)

1. **No Mandatory Cloud GPUs or Linux/WSL Dependencies:** The entire Phase 8.5 Digital Twin architecture executes natively on the existing Windows/Conda `aethersense-rt` environment.
2. **Cache Management:** Paired Sionna scenario caches (`~20–80 MB` each) stay bounded under `simulation/outputs/phase8_5/` with explicit LRU eviction (`max_cached_scenarios = 10` in memory) so FastAPI RSS never grows unboundedly above `~1.0 GB`.
3. **Batching & Concurrency Cap:** Never launch parallel Sionna RT + PyTorch training jobs concurrently while the 3D WebGL dashboard is recording benchmarks on single-GPU Windows configurations.
