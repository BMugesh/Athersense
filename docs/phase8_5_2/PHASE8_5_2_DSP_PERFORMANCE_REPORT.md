# PHASE 8.5.2 — PAIRED_CACHE_LIVE DSP PERFORMANCE REPORT

## 1. Sub-Stage Component Profiling
Measured across all **21** frames of `p8_3_1_heldout_backup_viable_blockage` inside [`dsp_cache_adapter.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/adapters/dsp_cache_adapter.py) (full raw log: [`dsp_profile_report.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_2/dsp_profile/dsp_profile_report.json)):

| DSP Sub-Stage (Per Frame) | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Mean (ms) |
|---|---:|---:|---:|---:|---:|
| `obs_pickle_load` (once on init) | — | — | — | 9.43 | — |
| `wf_generate` (OFDM frame) | 2.63 | 4.30 | 4.37 | 4.39 | 2.75 |
| `rsm_synthesize_mono` | **208.18** | 267.85 | 292.96 | 299.24 | 201.69 |
| `clutter_and_rdp_mono` (2D Range-Doppler) | **341.74** | 430.82 | 446.48 | 450.39 | 351.81 |
| `os_cfar_detect_mono` | **243.75** | 320.10 | 332.81 | 335.99 | 252.92 |
| `aoa_localization_mono` | 0.79 | 1.30 | 1.50 | 1.54 | 0.66 |
| `rsm_synthesize_bistatic` | **199.80** | 272.70 | 332.29 | 347.19 | 207.04 |
| `clutter_and_rdp_bistatic` | **333.94** | 500.97 | 576.12 | 594.91 | 359.45 |
| `os_cfar_detect_bistatic` | **243.22** | 266.69 | 322.66 | 336.65 | 246.14 |
| `aoa_localization_bistatic` | 0.72 | 1.01 | 1.05 | 1.06 | 0.72 |

**Root Cause:** Nearly 99% of `PAIRED_CACHE_LIVE` tick latency came from recomputing identical dual-node radar synthesis (`~408 ms`), 2D Range-Doppler / clutter suppression (`~676 ms`), and 2D OS-CFAR (`~487 ms`) over static, immutable cached `SensingFrameObservation` objects (`obs_list`).

## 2. Safe Intermediate Detection Cache & Before/After Comparison
Implemented `SafeDspDetectionCache` under `network_intelligence/phase8_5/adapters/dsp_cache_adapter.py`:
- Keys detections strictly on `sha256(scenario_id | obs_cache_stat | cfar_method | pfa | aoa_method | clutter_method | tx_gnb)`.
- Stores exact historical `AnnotatedDetection` lists without altering any DSP algorithm, threshold, or historical `sensing/` file.
- Labels freshness/provenance cleanly in `sensing_state.dsp_source` (`"cached_intermediate_detections"` vs `"live_dsp_synthesized"`).

| Full Session Metric (`20` ticks) | Before (Live Uncached DSP) | After (`SafeDspDetectionCache`) | Change / Parity |
|---|---:|---:|---|
| **p50 Tick Latency** | `1,590.11 ms` | **`36.16 ms`** | **`43.98x` speedup** |
| **p95 Tick Latency** | `1,731.85 ms` | **`46.87 ms`** | **`36.95x` speedup** |
| **p99 Tick Latency** | `2,787.47 ms` | **`57.44 ms`** | **`48.52x` speedup** |
| **Exact `fused_tracks` & `decisions` & `link_states` parity** | Baseline | Identical | **`true` (100% match)** |
| **CPU RSS Memory (`psutil`)** | `537.63 MB` before profiler | `724.16 MB` after full profiler run | `+186.53 MB` delta |
