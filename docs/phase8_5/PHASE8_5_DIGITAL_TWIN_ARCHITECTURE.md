# Phase 8.5 — Predictive Network Digital Twin Architecture (Candidate A)

**Date:** 2026-12-14  
**Role in Phase 8.5:** **Primary Recommended Capability** (Architecture & Planning Only).

---

## 1. Objective: From Disjoint Static Replays to a Continuously Synchronized Twin

Currently, `AetherSenseRuntimeService` replays three unaligned static files (`dynamic_drone_channel_dataset.csv`, `phase8_3_demo_traces.json`, `phase8_4_orchestration_traces.json`). Phase 8.5 replaces this stitched replay with a **unified `DigitalTwinSession`** synchronizing physical environment, UAV kinematics, RF propagation, ISAC sensing, closed-loop control, and the Particle World on a single monotonic clock.

```
+-----------------------------------------------------------------------------+
|                        DigitalTwinSession (4 Hz / 0.25 s tick)              |
|                                                                             |
|  [Physical World State]      [RF & Sensing Providers]   [Closed-Loop Core]  |
|   - Munich 125 Buildings      - Mode 1: Paired Cache     - StateEstimator   |
|   - gNB_primary, gNB_backup   - Mode 2: Geometric Fast   - AdaptiveDecision |
|   - UAV(s) Kinematics           Surrogate + Noise        - ClosedLoopOrch   |
|   - Injected Faults           - Mode 3: Async Sionna RT  - Counterfactual   |
|     (gNB down, blockage,        Truth Verification         VERIFY / ADAPT   |
|      sensor drop)                                                           |
+-------------------------------------+---------------------------------------+
                                      | UnifiedNetworkState + TwinDiagnostics
                                      v
+-----------------------------------------------------------------------------+
|   FastAPI /ws/telemetry (seq_id, delta/state)  <-->  LangGraph rApp (Async) |
+-------------------------------------+---------------------------------------+
                                      | WebSocket (<= 2.8 Hz / tick-driven)
                                      v
+-----------------------------------------------------------------------------+
|   Three.js Living Particle World (60k/20k/6k + 2D Fallback)                 |
|   - 125 Munich buildings      - Multi-track UAV clouds & uncertainty shells |
|   - Live serving beam/gNB     - Real-time decision & fault-recovery overlays|
+-----------------------------------------------------------------------------+
```

---

## 2. Synchronized State Layers

The Twin maintains two coupled views in one immutable `TwinTickSnapshot`:
1. **Physical Ground-Truth / Environment Plane (Twin-Internal, labeled explicitly as GT):**
   - Exact Munich building meshes (`125` polygons + `height_m`), gNB poses/health (`online` / `faulted`), true UAV kinematics `(x, y, z, vx, vy, vz)`, true primary/backup LoS visibility, and per-beam ground-truth SNRs (from paired Sionna cache or fast geometric-surrogate evaluator, asynchronously auditable by Sionna RT).
2. **Operational Network Plane (Strictly Causal — Observed by Controller & Agents):**
   - `UnifiedNetworkState` populated strictly from causal sensor detections (`HardenedMultiSensorTracker`), causal RF measurements + Phase 4/geometric forecasts, `ControllerSnapshot`, `ThreeStateAdvisorySummary`, and `SensingResourceState`.
   - **Invariant:** Controllers and Particle World "estimated" visuals NEVER read physical GT directly; GT is exposed solely for error metrics (`positionErrorM`, `MOTP`, `counterfactual_gain_db`) and transparent ground-truth overlay toggles.

---

## 3. Three Twin Execution Backends (Seamless Mode Switching)

| Twin Mode | RF & Radar Source | Tick Cost | Primary Use Case |
|---|---|---|---|
| **`PAIRED_CACHE_LIVE`** | Cached Sionna comm `beam_snrs` + cached `DualNodeFrameObservation`s, stepped **live** through `HardenedMultiSensorTracker` + `ClosedLoopOrchestrator` | `< 3 ms/tick` (DSP cached) or `~80 ms/tick` (DSP live) | Interactive `dry_run` / `advisory_only` / `controlled_auto` execution where switching modes or injecting gNB faults genuinely alters link/controller evolution. |
| **`INTERACTIVE_GEOMETRIC_TWIN`** | Real-time UAV waypoint flight + `VisibilityChecker` 3D ray-casts + fast calibrated Friis/diffraction/reflection surrogate | `< 5 ms/tick` | Custom user-drawn UAV trajectories, corner-speed stress tests, and multi-fault experiments without waiting `5–8 s/frame` for Sionna RT. |
| **`ASYNC_SIONNA_VERIFY`** | Background `DynamicChannelSimulator` + `DualNodeIsacSimulator` on RTX 4050 | `~5–8 s/frame` (async worker) | Ground-truth physics audit of any `INTERACTIVE_GEOMETRIC_TWIN` trajectory, flagging surrogate divergence. |

---

## 4. Connection to the Particle World

- Every `TwinTickSnapshot` emits synchronized `tx_gnb`, `backup_gnb`, active `tracks[]` (each with `status`, `position_m`, `velocity_mps`, `position_uncertainty_m`, `predicted_trajectory_m`, `is_suspected_ghost`), `serving_gnb`, `serving_beam_idx`, `beam_snrs_serving[16]`, `advisory_state`, `latest_decision`, and `fault_flags`.
- Removing the Phase 8.4 `self.current_step % len(frames)` mismatch ensures velocity, path counts, beam spectrum, radar tracks, and orchestration decisions all come from the **same physical instant** `timestamp_s`.
