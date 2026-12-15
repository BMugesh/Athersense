# Phase 8.5 — Current Capability Assessment

**Date:** 2026-12-14  
**Scope:** Architecture & planning baseline following Phase 8.4.6 (Visual & Integration Audit) and Phase 8.4.7 (Held-Out Failure Investigation). **No implementation code created in Phase 8.5.**

---

## 1. Verified Implemented Stack (Phases 2 – 8.4.7)

| Layer | Verified Modules | Measured Performance / Capability | Verified Limitations |
|---|---|---|---|
| **3D Environment & Propagation** | `simulation/munich_scene.py`, `dynamic_channel_simulator.py`, `simulation/outputs/munich_2d_map.json` | 125 Munich building footprints (`height_m` `4.10–90.57 m`), 28 GHz / 100 MHz Sionna RT, `gNB_primary` & `gNB_backup`, 16-beam DFT codebook. | Live Sionna RT takes `~5–8 s/frame` on RTX 4050 (`783 MB` RSS, `100%` CPU fallback when LLVM); cannot run synchronously at `4 Hz` (`0.25 s/tick`). |
| **Communication ML** | `models/degradation_predictor.py`, `feature_engineering.py`, `model_registry.py` | 5 causal predictors (`degradation` RF, `outage` RF, `link_quality` Ridge, `los_to_nlos` LogReg, `future_snr_db` Ridge/GRU). | Purely 1D RF-history features; blind to Munich 3D geometry and UAV velocity (caused `f=05` premature `0.738` blip in Held-Out). |
| **ISAC Sensing & Fusion** | `sensing/phase8_3_1/hardened_cfar.py`, `hardened_tracker.py`, `hardened_advisory.py`, `sensing/fusion/track_fusion.py` | Monostatic + bistatic OFDM radar, OS-CFAR (`Pfa=1e-6`), Bartlett/MUSIC AoA, EKF + Hungarian, sequential EKF (`0.047–0.876` true-target NEES) & Track-Level CI, 3-state advisory (`NORMAL`/`CAUTION`/`CRITICAL`). | Monostatic `Pd_nlos = 0.0`; 90° corner turn induces EKF lag (`2.2–4.0 m`); open-plaza 2-bounce mirror ghosts (`HFUS_007` in `tight_crossing_fast`, `42–52 m` error) remain unoccluded. |
| **Closed-Loop Orchestration** | `network_intelligence/phase8_4/` (`unified_state.py`, `state_estimator.py`, `decision_engine.py`, `orchestrator.py`, `decision_log.py`, `safety_and_verification.py`) | 7-stage loop (`OBSERVE->ESTIMATE->PREDICT->DECIDE->EXECUTE->VERIFY->ADAPT`), `0.12–0.17 ms` decision latency, `dry_run`/`advisory_only`/`controlled_auto`, atomic rollback, counterfactual 4-step `VERIFY`, occluded ghost filter, RF-geometry lag check. | Single-UE / single-link (`gNB_primary`/`gNB_backup`) resource allocation; `decision_engine.py:160` trajectory-beam tie-breaker compares beam azimuth to `0.0` instead of target azimuth; `N=3` paired benchmark trajectories. |
| **Supervisory Agents** | `agents/` (`workflows.py`, `channel_analyst.py`, `prediction_analyst.py`, `strategy_agent.py`, `recovery_agent.py`, `supervisor.py`) | Deterministic 5-node LangGraph `StateGraph`; `llm_in_critical_loop = False`. | Read-only narrative summarizer; does not feed back into corridor memory or twin state. |
| **Backend & Particle World UI** | `backend/` (`main.py`, `routes.py`, `runtime_service.py`), `dashboard/src/` (React 19, TS, Three.js `0.187.0`, custom GLSL) | **79.05 FPS** (`60k` tier, 3 active tracks, 125 Munich buildings), **75.86 FPS** during background Sionna RT, **93.97 FPS** 2D fallback, automatic `webglcontextlost` fallback, monotonic WS `sequence_id`. | `runtime_service.py` stitches 3 separate static JSON replays (`_traj_rows`, `_sensing_demos`, `_orch_traces`) modulo frame count rather than stepping one unified live digital twin. |

---

## 2. Structural Gap Analysis

Phase 8.4.6 and 8.4.7 proved that AetherSense has all individual physical, ML, radar, control, and visualization organs working cleanly (`64/64` tests passing), but exposes **three architectural gaps** blocking the transition to a genuine closed-loop intelligent wireless environment:

1. **Replay Fragmentation (No Continuous Twin Loop):** `AetherSenseRuntimeService` reads three decoupled static datasets (`dynamic_drone_channel_dataset.csv`, `phase8_3_demo_traces.json`, `phase8_4_orchestration_traces.json`). Switching execution mode in the UI projects labels onto pre-recorded traces rather than executing a live, interactive closed-loop simulation where actions alter the actual serving link, sensing cadence, and future state.
2. **Geometry-Blind Channel Forecasting & Specular Ghost Blindness:** Communication ML ignores 3D building geometry (`f=05` delay-spread false trigger), while radar tracking lacks 1st/2nd-order wall-reflection geometry checks (allowing open-plaza 2-bounce mirror ghosts like `HFUS_007`).
3. **Single-Step / Episodic Memory Limits:** `ClosedLoopOrchestrator` holds a scalar `adaptive_margin_offset_db` across the whole map rather than spatial/corridor-conditioned reliability priors, and `DecisionEngine` only serves 1 UAV at a time.
