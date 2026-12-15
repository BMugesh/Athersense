# PHASE 8.5.1 — ASYNC SIONNA VERIFICATION REPORT

## 1. Architecture & Isolation (`ASYNC_SIONNA_VERIFY`)
Implemented under [`network_intelligence/phase8_5/verification/`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/verification/__init__.py):
- [`verification_config.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/verification/verification_config.py): Enforces `max_concurrent_jobs == 1`, queue cap (`default 4`), `job_timeout_s`, and `max_result_age_s`.
- [`verification_job.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/verification/verification_job.py): Defines `VerificationJobState` (`QUEUED`, `RUNNING`, `COMPLETED`, `FAILED`, `CANCELLED`), recursive `MappingProxyType`-frozen `ImmutableVerificationInput`, and `VerificationJob`.
- [`verification_queue.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/verification/verification_queue.py): Thread-safe bounded queue with `(session_id, source_sequence_id)` deduplication and clean eviction/cancellation.
- [`sionna_verification_service.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/verification/sionna_verification_service.py): Runs a single-worker `ThreadPoolExecutor(max_workers=1)` wrapping either test runners (unit tests) or `DefaultSionnaSinglePointRunner(reuse_cached_scene=True)` (single-frame Sionna RT scene reuse).

## 2. Mocked Unit Test Results
Verified in [`tests/phase8_5_1/test_async_sionna_verification.py`](file:///c:/Mugi/Projects/Athersense/tests/phase8_5_1/test_async_sionna_verification.py):
- Concurrency cap strictly verified (`max_observed_concurrent == 1`); duplicate sequence requests reuse existing job ID without double-execution.
- `session.step(dt_s)` remained completely non-blocking (`< 50 ms`) while worker thread ran.
- Exceptions inside worker produce `FAILED` `VerificationResult` without failing or halting `DigitalTwinSession`.
- Outdated completions (`age > max_result_age_s`) are explicitly flagged `stale_discarded = True` and never overwrite newer state.
- Hung jobs abort via bounded timeout guard (`"timed out"`) and clean up cleanly.

## 3. Real Sionna RT GPU Smoke Test Results (`RTX 4050`)
Executed via `DefaultSionnaSinglePointRunner` against live Munich 3D geometry in [`simulation/outputs/phase8_5_1/stage_8_5_1_gpu_smoke.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_5_1/stage_8_5_1_gpu_smoke.json):

| Metric | Job 1 (Scene Init + First Compile) | Job 2 (Cached Scene Reuse) |
|---|---|---|
| Status | `COMPLETED` | `COMPLETED` |
| Backend Kind | `sionna_rt_gpu` | `sionna_rt_gpu` |
| Max Concurrent Observed | 1 | 1 |
| Queue Delay | 0.0 ms | 0.0 ms |
| Execution Duration | **13,680.20 ms** (13.68 s) | **6,811.86 ms** (6.81 s) |
| GPU VRAM Used (`nvidia-smi`) | **241.0 MB** | **243.0 MB** |
| Primary / Backup LoS (Sionna) | `True` / `True` | `True` / `True` |
| Primary / Backup SNR Proxy | 17.81 dB / 14.46 dB | 15.31 dB / 17.15 dB |
| Visibility Agreement vs. Geometric Kernel | `False` (courtyard convex hull) | `False` (courtyard convex hull) |
| Main Session Concurrently Advancing | Yes (`15` steps during GPU work) | Yes |

Cached base-scene reuse halved real Sionna RT execution latency (`13.68 s -> 6.81 s`) with almost zero incremental VRAM growth (`241 MB -> 243 MB`).
