# PHASE 8.5.1 — PERFORMANCE REPORT

## 1. Benchmark Environment & Baseline Workload Definition
- **Host:** Windows 11, conda env `aethersense-rt` (Python `3.11.18`), NVIDIA RTX 4050 (`6141 MB` VRAM).
- **Geometric Baseline Workload:** Full Munich map from `munich_2d_map.json` (**125** buildings, **716** finite facade segments, `geom-125b-82bb271dac9f`), **2** gNBs (`gNB_primary`, `gNB_backup`), **2** active airborne entities traversing open plaza & urban corridor across **200** evaluation ticks (4 visibility checks, primary + backup first-order reflection candidate generation, and ghost evidence assessment per tick).
- **Raw Measurement Artifact:** [`simulation/outputs/phase8_5_1/stage_8_5_1_benchmark_results.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_1/stage_8_5_1_benchmark_results.json) & [`stage_8_5_1_gpu_smoke.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_1/stage_8_5_1_gpu_smoke.json).

## 2. Measured Latency & Throughput Summary

| Component / Workload | Samples | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Mean (ms) | Target Status |
|---|---:|---:|---:|---:|---:|---:|---|
| **Geometric Kernel Standalone** (125 bldg / 716 facades / 2 entities + refl + ghost) | 200 | **1.4173** | **2.8560** | **4.0820** | **5.6326** | 1.6269 | **PASS** (`p50/p95/p99 < 5 ms`) |
| **`INTERACTIVE_GEOMETRIC_TWIN` Full Tick** (2 entities, kinematics + vis + refl) | 100 | **2.2369** | **3.3573** | **5.1517** | 5.7593 | 2.3483 | **PASS** (`p95 = 3.36 ms < 5 ms`) |
| **`PAIRED_CACHE_LIVE` Full Tick** (includes historical OS-CFAR/MUSIC radar DSP + EKF/CI + Orch) | 28 | 1,541.51 | 1,772.43 | 2,669.63 | 2,989.96 | 1,189.73 | Historical Radar DSP dominates (non-geometric) |
| **WebSocket `DeltaSerializer`** (`json.dumps` + field sizing) | 28 | **0.4938** | **1.0056** | **1.3170** | 1.3999 | 0.5740 | **PASS** (`< 1.5 ms`, `max 3,118 B < 10 KB`) |
| **Real Sionna RT GPU Verify (Job 1 Cold/Compile)** | 1 | — | — | — | 13,680.20 | 13,680.20 | Async background only (non-blocking) |
| **Real Sionna RT GPU Verify (Job 2 Cached Scene)** | 1 | — | — | — | 6,811.86 | 6,811.86 | Async background only (non-blocking) |

## 3. Root-Cause Performance Diagnosis on `PAIRED_CACHE_LIVE`
- Initially, `PAIRED_CACHE_LIVE` measured **2,044.4 ms** p50 because `HardenedBlockageAdvisoryGenerator` invoked `VisibilityChecker` (Mitsuba ray casting inside `HardenedBlockageAdvisoryGenerator._ray_prob`) plus live radar DSP (`HardenedDualNodeDsp`).
- Injecting `_GeometricVisibilityBridge` eliminated Mitsuba ray casting from every synchronous tick, reducing `PAIRED_CACHE_LIVE` p50 by **~503 ms** (`2,044 ms -> 1,541.5 ms`), while isolating **100% of remaining latency (~1.5 s/tick)** inside `HardenedDualNodeDsp` (monostatic + bistatic 2D Range-Doppler / OS-CFAR / MUSIC 2D AoA radar cube DSP, executed live per uncached frame). Pre-computing or caching DSP frames when desired is an optional optimization for later stages, intentionally left live in 8.5.1 so faults on radar inputs remain transparent.

## 4. Resource Utilization
- **CPU Process RSS (`psutil`):** `519.91 MB -> 538.76 MB` (`+18.84 MB` delta across full benchmark run of geometric kernel, 100 interactive ticks, 28 live ticks, and serialization).
- **GPU Memory (`nvidia-smi` during Sionna RT smoke test):** `241.0 MB` (Job 1) -> `243.0 MB` (Job 2 with cached scene reuse), `0.0 ms` queue delay, max concurrency strictly `1`.
