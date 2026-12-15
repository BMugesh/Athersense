# Phase 8.4 — Hardware, Runtime & Resource Assessment

## 1. Available Target Hardware Profile
Verified directly during Phase 8.3.1 validation on this machine:
- **OS / Environment:** Windows 11, Conda `aethersense-rt`, Python 3.11.
- **GPU:** NVIDIA RTX 4050 Laptop GPU (`6141 MB` total VRAM; `~347 MB` used by Sionna RT / Mitsuba / Dr.Jit dual-node sim; `~5574 MB` free).
- **Compute Split:**
  - Ray tracing (`RCSSolver`, `PathSolver`, `DynamicChannelSimulator`): **GPU via Dr.Jit 1.5.0 CUDA**.
  - Radar DSP (`RangeDopplerProcessor`, `OS-CFAR`), Trackers (`EKF`, `CI`), Controllers, Decision Engine, Agents, PyTorch ML: **CPU** (`torch 2.15.0+cpu`, `cuda_available = False`).

---

## 2. Computational Budget & Bottleneck Estimates for Phase 8.4

| Workload Component | Estimated Runtime / Latency | Memory / VRAM Footprint | Hardware Safety Assessment |
|---|---|---|---|
| **Closed-Loop Fast Decision Step** (`StateEstimator` + `AdaptiveDecisionEngine` + `VERIFY/ADAPT`) | **`0.5 – 3.0 ms`** per step (CPU) | `< 5 MB` RAM | Well below `250 ms` frame interval; zero GPU dependency. |
| **Dual-Node EKF + CI Tracking (from Phase 8.3.1 measurement)** | **`1.49 – 5.34 ms`** per frame (CPU) | `< 10 MB` RAM | Real-time capable once detections exist. |
| **LangGraph 5-Agent Explainer** | **`2 – 8 ms`** deterministic (`async` thread) | Negligible | Runs asynchronously off-critical-path; non-blocking. |
| **Pre-Cached Closed-Loop Experiment Sweep** (reusing cached Sionna comm & `cached_sionna_obs.pkl`) | **`~15 – 40 s`** for full 4-config comparison | `< 500 MB` RAM | Eliminates redundant `16x832x512` CFAR recomputation via detection caching! |
| **Full Live Sionna + Dual-Node ISAC Simulation** (`100` frames) | **`~8 – 11 min`** (GPU + CPU DSP) | `~350 MB` GPU VRAM, `~2.0 GB` RAM | Must remain bounded batch jobs (`max_frames` safeguard) with background progress reporting. |
| **WebGL Particle World (`64k` points in browser)** | `~6 – 12 ms` GPU frame time (`60 FPS`) | `< 20 MB` WebGL VRAM | Zero contention with Sionna when replaying/streaming; auto-tier downgrade guards low-end GPUs. |

---

## 3. Identified Concurrency & Memory Risks
1. **Simultaneous Live GPU Ray Tracing + High-Load WebGL**: Running live Sionna ray tracing (`DynamicChannelSimulator` / `RCSSolver`) concurrently while WebGL renders 66k particles shares WDDM GPU scheduling on Windows 11. **Mitigation:** Pre-simulate trajectories asynchronously in background worker threads (never blocking FastAPI), or auto-step down WebGL to Tier 1/2 while a live Sionna job runs (`job_status == "RUNNING_SIONNA_JOB"`).
2. **Redundant CFAR Sweeps**: Phase 8.3.1 showed un-cached M/N & stress sweeps took `~20 min` CPU due to repeated `np.partition` on `832 x 512` OS-CFAR cubes. Phase 8.4's validation runner MUST cache extracted CFAR detection lists per `(scenario, cfar_cfg, noise_cfg)` so orchestration policy comparisons run in **seconds**, not 20 minutes.
3. **Unbounded Decision Audit Logs**: Long playback loops could grow in-memory `DecisionRecord` history indefinitely. **Mitigation:** Fixed `collections.deque(maxlen=500)` ring buffer per session.
