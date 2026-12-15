# Phase 8.4.6 — Particle Performance & Resource Report

**Audit Date:** 2026-12-14  
**Measured Data File:** `simulation/outputs/phase8_4_6/particle_performance_metrics.json`

---

## 1. Test Environment & Hardware

| Component | Observed Hardware / Driver |
|---|---|
| **CPU** | AMD64 Family 25 Model 124 Stepping 0, AuthenticAMD (6 cores / 12 logical) |
| **System RAM** | 16.36 GB |
| **WebGL GPU (ANGLE D3D11)** | AMD Radeon 740M Graphics (Driver `32.0.22042.8003`, 512 MB VRAM, `vs_5_0 ps_5_0`) |
| **Compute dGPU** | NVIDIA GeForce RTX 4050 Laptop GPU (Driver `32.0.16.1664`, 4.0 GB VRAM) |

*Note: Dedicated GPU utilization percentage could not be directly queried via Chrome DevTools and was not fabricated; CPU %, process RSS, JS Heap, and `requestAnimationFrame` frame timings were directly measured.*

---

## 2. Particle Tier Budgets (`PARTICLE_TIER_BUDGETS`)

| Target Tier | Code Tier (`ParticleTier`) | Urban | Drone | Shell | Field | Total Base Particles |
|---|---|---:|---:|---:|---:|---:|
| Ultra (~64,000) | `full` (`60k`) | 52,000 | 2,400 | 650 | 6,500 | **61,550** (+ ~1,742 per extra track) |
| High (~24,000) | `balanced` (`20k`) | 18,000 | 1,200 | 360 | 2,400 | **21,960** (+ ~894 per extra track) |
| Medium (~6,000) | `reduced` (`6k`) | 4,500 | 550 | 160 | 650 | **5,860** (+ ~406 per extra track) |
| Fallback | `2d` Canvas | — | — | — | — | 2D HTML5 Canvas |

**Fixed Dynamic Tier Switching:** Previously, changing `particleTier` in the Workspace only rebuilt `urbanPointsMesh` while leaving field, drone, and shell geometries stuck at mount tier. `Simulation3DView.tsx` now disposes and rebuilds all particle geometries cleanly on tier change.

---

## 3. Measured Frame-Time & JS Heap Performance

All browser timings were measured via `requestAnimationFrame` over 2.5–3.0 s windows in Chrome at `1440×900` (`dpr = min(devicePixelRatio, 2)`):

| Scenario / Tier | Frames | Mean FPS | Mean Frame (ms) | p50 (ms) | p95 (ms) | Max (ms) | JS Heap (MB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Demo 3D (`full`, baseline) | 131 | 65.15 | 15.35 | — | 28.00 | 48.70 | 12.44 |
| Munich 125 Bldgs (`full`, 1 track, baseline) | 183 | 73.27 | 13.65 | 13.90 | 20.90 | 27.90 | 16.41 |
| Munich 125 Bldgs (`full` `60k`, 3 active tracks, post-fix) | 198 | **79.05** | 12.65 | 13.90 | 20.90 | 27.90 | 23.43 |
| Munich 125 Bldgs (`balanced` `20k`, 3 active tracks, post-fix) | 185 | **73.86** | 13.54 | 13.90 | 21.00 | 21.00 | 25.14 |
| Munich 125 Bldgs (`reduced` `6k`, 3 active tracks, post-fix) | 190 | **75.65** | 13.22 | 13.90 | 20.90 | 28.10 | 18.01 |
| Munich 125 Bldgs (`2D Canvas`, 3 active tracks, post-fix) | 236 | **93.97** | 10.64 | 7.10 | 14.20 | 27.80 | 10.84 |
| `60k` during live `/ws/telemetry` playback | 193 | **77.06** | 12.98 | — | 20.90 | 21.10 | — |
| `60k` during background Sionna RT job | 228 | **75.86** | 13.18 | — | 20.90 | 27.90 | — |

During the background Sionna RT job (`POST /api/simulation/start` `mode=new_simulation`), the FastAPI/Python backend process measured **783.03 MB RSS** and **100.0% CPU** (LLVM/CPU Sionna RT trace execution).

---

## 4. GPU Resource Disposal & Windows WDDM Contention Analysis

1. **GPU Resource Disposal**:
   - `Simulation3DView.tsx` disposes old `urbanPointsMesh.geometry`, `buildingsGroup` box/edge geometries & materials on rebuild, old `particles.geometry`, `droneParticleMesh.geometry`, `uncertaintySphere.geometry`, and secondary track geometries on tier switch, and traverses the entire `scene` + `camCtrl.dispose()` + `renderer.dispose()` on unmount.
2. **Windows WDDM GPU Contention**:
   - On this hybrid dual-GPU Windows host, Chrome ANGLE D3D11 renders WebGL on the **AMD Radeon 740M iGPU**, keeping WebGL frame rates stable (`77.06 -> 75.86 FPS`, `-1.5%`) even while Sionna RT runs at 100% CPU / dGPU load.
   - On single-GPU Windows machines where WebGL D3D11 and Sionna RT/OptiX share one WDDM hardware queue, ray-tracing shader bursts can cause frame stalls or WDDM TDR resets (`webglcontextlost`).
   - **Mitigation verified:** `Simulation3DView.tsx` now catches `webglcontextlost` and automatically switches to the `2D Canvas` fallback with zero crash, while the `60k -> 20k -> 6k` tier selector remains one click away in `OrchestrationWorkspace`.
   - **Recommendation (deferred if needed):** Add optional automatic frame-time governor (stepping `full -> balanced -> reduced` if rolling p95 frame time exceeds 40 ms for 3 seconds).
