# AetherSense Phase 10.0–10.1: Baseline Freeze & Complete Intelligence Integration Verification Report

**Date**: 2026-12-17  
**Workspace**: `c:\Mugi\Projects\Athersense`  
**Final Verdict**: **PASS** (Full-stack backend intelligence, REST/WebSocket synchronization, strictly 2D frontend, and negative/regression suites verified after final fixes; simulation-only boundaries documented honestly.)

---

## 1. Baseline Information (Stage A)

Before running integration fixes or tests, a non-destructive Git baseline and SHA-256 artifact manifest were recorded:

- **Base `HEAD` Commit**: `75d6803c358f535bf559ba92019421325ff2959` (`first commit`)
- **Frozen Baseline Branch**: `phase10-0-baseline`
- **Frozen Baseline Tag**: `phase10.0-baseline`
- **Baseline Commit**: `1b0da995f879a1dcbbdd2637367153185abf4c66`
- **SHA-256 Artifact Manifest**: [`simulation/outputs/phase10_1/baseline_manifest.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase10_1/baseline_manifest.json) (`64` tracked files)
  - `models/saved/`: `15` files — **0 modified, 0 missing**
  - `datasets/`: `30` files — **0 modified, 0 missing**
  - `simulation/outputs/phase8_6/`: `4` files — **0 modified, 0 missing**
  - `simulation/outputs/phase9_4/`: `12` files — **0 modified, 0 missing**
  - `dashboard/dist/`: `3` build files (`index-DQKAKim9.css` unchanged; `index.html` and `index-CDVwcJKH.js` updated by production rebuild to `index-CRWz8kt3.js` after Stage B fixes)

Post-verification hash check against `baseline_manifest.json` confirmed **100% preservation of all 61 AI models, datasets, Phase 8.6 artifacts, and Phase 9.4 experiment artifacts**.

---

## 2. Architecture Audit (Stage B)

### 2.1 Strictly 2D Frontend Architecture
- **Stack**: React + TypeScript + Vite (`tsc --noEmit`, ESLint, Vitest), Canvas 2D top-down simulation viewport (`pointer` drag pan, cursor-anchored wheel zoom, reset view) and 2D SVG architectural/signal diagrams. No Three.js or WebGL 3D frameworks are installed or used.
- **Navigation**: Strictly **3** primary routes:
  1. **HOME** (`#/`) — Concept overview, Problem vs Solution comparison, 10-stage interactive pipeline, live runtime summary (or explicit disconnected state).
  2. **HOW IT WORKS & WHY** (`#/how-it-works`) — Unified 2D engineering explanation covering simulated ISAC/GNSS/IMU observation, cooperative fusion, Phase 8.6 prediction, Phase 9.3 optimization, safety & counterfactual verification, Digital Twin sync, and Phase 9.4 outcomes.
  3. **SIMULATIONS** (`#/simulations`) — Full interactive 2D Digital Twin Workspace separating **Live Multi-UAV**, **Live Twin Session**, **Recorded Replay**, and **Phase 9.4 7-Act Demo** with explicit data-source badges (`3D MESH + ANALYTICAL ISAC/RF`, `PAIRED CACHE + LIVE FUSION`, `CACHED SIONNA RT`, `RECORDED TRACE`).
- **Centralized Client Layer**: Typed REST modules under `dashboard/src/services/api/` and singleton reconnect-managed WebSocket client under `dashboard/src/services/websocket/` feeding `SimulationsPage.tsx`, `IntelligenceInspector.tsx`, and timeline/chart components.

### 2.2 Stage B Audit Findings & Documented Minimal Fixes
Inspecting live REST and `/ws/telemetry?mode=full` payloads identified three concrete frontend synchronization/display gaps, which were fixed cleanly without altering backend intelligence logic:

1. **`LIVE_TWIN` Fused Track Rendering Gap** ([`SimulationsPage.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/pages/SimulationsPage.tsx#L625))  
   `PAIRED_CACHE_LIVE` returned `fused_tracks` (e.g., `HFUS_001`) on twin snapshots, but the `LIVE_TWIN` canvas adapter previously passed `tracks: []`. Fixed to map `twin.fused_tracks` into `CanvasTrackNode[]` with `position_std_m`, `lifecycle_state`, and predicted path coordinates.
2. **Phase 8.6 & Recovery Metadata Omission in `Live Twin Session`** ([`aethersense.ts`](file:///c:/Mugi/Projects/Athersense/dashboard/src/types/aethersense.ts), [`IntelligenceInspector.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/components/inspectors/IntelligenceInspector.tsx#L395-L427))  
   Added typed fields `prediction_timestamp_s`, `model_identity` on `phase8_6_forecast`, and `recovery_state` on `recovery_decision`, and surfaced `model_identity`, `horizon_s`, and `prediction_timestamp_s` in the `LIVE_TWIN` `AI Predict` inspector panel.
3. **Timeline/History Deduplication Key Collision on Reset** ([`SimulationsPage.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/pages/SimulationsPage.tsx#L290-L314))  
   `lastRecordedSeqRef` previously keyed only on `sequence_id + simulation_time_s`, risking skipped timeline/chart updates when switching scenarios or resetting back to `seq 0/1`. Updated dedup keys to include `scenario_id` + `environment_version` (Multi-UAV) and `session_id` + `mode` (Twin).

---

## 3. Integration Verification Matrix

| Subsystem | Backend Source | API / WS Contract | Frontend Consumer | Verification Evidence |
|---|---|---|---|---|
| **Session Lifecycle** | [`TwinRuntimeAdapter`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/adapters/runtime_adapter.py), [`AetherSenseRuntimeService`](file:///c:/Mugi/Projects/Athersense/backend/services/runtime_service.py) | `POST /api/twin/start`, `/pause`, `/resume`, `/stop`, `/reset`; `POST /api/simulation/start`, `/pause`, `/resume`, `/reset`, `/step` | Top toolbar lifecycle controls & session badge | Pytest (`test_frontend_integration_endpoints.py`), Stage C twin `twin_primary`, browser `SESSION: PAUSED` / `RUNNING` transitions |
| **REST Integration & Health** | [`backend/api/routes.py`](file:///c:/Mugi/Projects/Athersense/backend/api/routes.py) | `GET /api/health`, `/api/snapshot`, `/api/scenarios`, `/api/replay/*` | `dashboard/src/services/api/*`, App header & inspector | Browser `HTTP 200` on `/api/health` & REST endpoints; Vitest API error normalization tests |
| **WebSocket Telemetry** | [`/ws/telemetry`](file:///c:/Mugi/Projects/Athersense/backend/api/routes.py) | `/ws/telemetry?mode=full`, `telemetry_frame`, `boot_epoch`, `sequence_id` | WebSocket client & `SimulationsPage.tsx` | Verified WS `sequence_id=14` match with REST Multi-UAV state; Negative tests for backoff, dupes & `boot_epoch` reset |
| **Environment Mutation** | [`DynamicObstacleVisibilityKernel`](file:///c:/Mugi/Projects/Athersense/backend/services/runtime_service.py), [`MultiDroneNetworkSession`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_8/multi_drone_network.py) | `GET /api/network/multi/scenarios`, `POST /api/network/multi/obstacles` | Left sidebar `Place Obstacle` (`Preview Local` vs `Commit Backend`) | Stage C `USER_OBS_EXP10` + browser `USER_OBS_7908` (`LOCAL PREVIEW (UNCOMMITTED)` -> `HTTP 200` commit & `environment_version` update) |
| **Sensing & Cooperative Fusion** | [`Phase932RealTimePipeline`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_8/multi_drone_network.py), [`cooperative_fusion.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_2/cooperative_fusion.py) | Multi-UAV `tracks[]`, `sensing_summary`; Twin `fused_tracks[]` (`HFUS_001`) | Canvas2D track circles (`FTRK_*`, `HFUS_001`), uncertainty rings, Entity Inspector | Stage C `seq 1..14` (`raw_obs=12`, `confirmed=4`); browser verified `HFUS_001 (C)` rendered on `PAIRED_CACHE_LIVE` canvas |
| **Phase 8.6 AI Prediction** | [`DigitalTwinSession`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/session/digital_twin_session.py), `phase8_6_causal_propagation_bundle_v1` | `phase8_6_forecast` / `predictions[]` (`predicted_snr_db`, `blockage_prob`, `degradation_prob`, `confidence`, `horizon_s`, `model_identity`) | `AI Predict` inspector tab, Current vs Predicted SNR chart | Stage C (`blockage_prob=0.9725`, `predicted_snr_db=7.87` at `seq 8`) & browser `AI Predict` showing `1.00 s @ 1.00 s`, `92.3%` confidence |
| **Phase 9.3 Fleet Optimization** | `AcceleratedPhase93Orchestrator`, [`fleet_optimizer.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_3/fleet_optimizer.py) | `optimization` (`solver`, `objective_before/after`, `jains_fairness`), `decisions[]` | `Optimize` & `Metrics & B/A` inspector tabs, handover links | Stage C `slot_expanded_hungarian_plus_bounded_swaps` (`obj 0.551467 -> 1.55453`, `Jain 0.999746`); browser `D3` `Fairness 0.999` |
| **Deterministic Safety Gate** | `SafetyGate`, `AutonomousRecoveryController` | `safety_approved`, `safety_rejections`, `recovery_decision` | `Optimize` badges, Bottom Auditable Decision Timeline | Stage C (`safety_approved=true` on `SWITCH_LINK` / `RECOVERY_MODE`); Stage D `NegativeCases.test.tsx` rejected-decision rendering |
| **Counterfactual Verification** | `CounterfactualVerifier` | `counterfactuals[]` / `counterfactual_verifications[]` (`cf_gain_db`, `outcome_label`, `failure_attribution`) | Timeline verification rows & Counterfactual / B/A displays | Stage C (`UAV_01_1500` `+18.576 dB`, `UAV_02_1500` `+17.296 dB`; twin `rec_00011` `RECOVERY_SUCCESS`) |
| **Async Sionna & Digital Twin State** | [`TwinRuntimeAdapter`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/adapters/runtime_adapter.py) | `POST /api/twin/fault`, `POST /api/twin/verify`, `GET /api/twin/snapshot` | Twin session controls (`Inject Fault`, `Async Sionna Verify`) | Stage C `ver_90f75f6f1ac6` & browser `ver_1f1fb434b7be` (`HTTP 200`, `queued: true`); `PRIMARY_GNB_LOSS` -> `RECOVERY_MODE` |
| **Phase 9.4 Demonstrator** | [`phase9_4/demonstrator.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_4/demonstrator.py) | `GET /api/phase9_4/demonstrator` (read-only 7-Act contract) | `Phase 9.4 7-Act Demo` tab (`Prev`, `Play 7-Act`, `Next`, Act 1–7 buttons) | Live browser walkthrough Act 1 -> Act 4 -> Act 7 (`RECORDED TRACE`, `EVAL_TRUTH_ISOLATED`, host-verified `final_step_42.png`) |

---

## 4. End-to-End Experiment Evidence (Stage C)

Controlled dynamic-obstruction experiments were executed and logged verbatim to [`simulation/outputs/phase10_1/e2e_dynamic_obstruction_trace.json`](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase10_1/e2e_dynamic_obstruction_trace.json), alongside post-build live browser verification:

### 4.1 Multi-UAV Dynamic Obstruction Chain (`D3_DYNAMIC_OBSTRUCTION`, Seed `2026`, `N=4`)
1. **Initialization (`seq 1`, `t = 0.0s`)**:  
   `raw_obs = 12`, `onboard_obs = 4`, `suppressed = 8`, `track_counts = {active_total: 4, tentative: 4, confirmed: 0}`, `gnb_loads = {gNB_primary: 2, gNB_backup: 1, gNB_east: 1}`, `obj_before = -0.633974 -> obj_after = 1.475468`, `jains_fairness = 0.998754`, `commit_status = "COMMITTED"`, `ground_truth_isolated = true`.
2. **Track Confirmation & Dynamic Shutter Entry (`seq 2..7`, `t = 0.25s..1.5s`)**:  
   All 4 tracks transition to `confirmed = 4`. At `seq 5` (`t = 1.0s`), scenario dynamic obstacle `DYN_SHUTTER_01` enters (`env_version = munich-mesh-2366m-38934t-711df398abe1|dyn:DYN_SHUTTER_01:(20.0, 53.5, -2.0):(28.0, 58.5, 30.0)`). At `seq 7` (`t = 1.5s`), `UAV_01` on `gNB_primary` reports `est_snr_db = 29.083`, `pred_snr_1s_db = 18.374`, `blk_prob = 0.0002`, `pred_valid = true`, `pred_conf = 0.99`.
3. **User Environment Mutation -> Optimization -> Safety (`seq 8`, `t = 1.5s`)**:  
   User injects `USER_OBS_EXP10` (`[10.0, 50.0, 14.0]`, half-extents `[6.0, 4.0, 16.0]`) via `POST /api/network/multi/obstacles`:  
   - `env_version` updates to `munich-mesh-2366m-38934t-711df398abe1|dyn:DYN_SHUTTER_01:(17.6, 56.2, -2.0):(25.6, 61.2, 30.0)|USER_OBS_EXP10:(4.0, 46.0, -2.0):(16.0, 54.0, 30.0)`.
   - `solver = "slot_expanded_hungarian_plus_bounded_swaps"` raises fleet objective `0.551467 -> 1.55453` (`jains_fairness = 0.999746`).
   - `gNB_primary` offloads cleanly: `gnb_loads = {gNB_primary: 0, gNB_backup: 2, gNB_east: 2}`, `commit_status = "COMMITTED"`.
4. **Counterfactual Verification (`seq 9`, `t = 1.75s`)**:  
   Verifies real SNR gain from the autonomous switches (`actual` vs simulated no-switch `counterfactual`), then streams through `seq 14` over `/ws/telemetry?mode=full`.

### 4.2 Digital Twin Fault & Recovery Run (`session_id = "twin_primary"`, `PAIRED_CACHE_LIVE`)
- **Scenario**: `p8_3_1_heldout_backup_viable_blockage`, `execution_mode = "controlled_auto"`.
- **Step `seq 5` (`t = 1.25s`)**: Injected fault `api_fault_PRIMARY_GNB_LOSS_100` (`PRIMARY_GNB_LOSS`, `1.0s..3.0s`) triggers `recovery_state = "EMERGENCY_RECOVERY"`, `selected_action = "RECOVERY_MODE"`, `safety_approved = true`.
- **Step `seq 8` (`t = 2.0s`)**: `phase8_6_causal_propagation_bundle_v1` predicts severe risk (`valid = true`, `horizon_s = 1.0`, `blockage_prob = 0.9725`, `degradation_prob = 0.8496`, `outage_prob = 0.0284`, `predicted_snr_db = 7.87`, `confidence = 0.99`).
- **Step `seq 12` (`t = 3.0s`)**: Failover executes `SWITCH_LINK -> gNB_backup` beam `11`, counterfactual verifies prior `rec_00011` (`RECOVERY_SUCCESS`, `outage_before: true -> outage_after: false`), and `POST /api/twin/verify` queues async Sionna job `ver_90f75f6f1ac6` (`state: "RUNNING"`).

### 4.3 Post-Rebuild Live Browser E2E Check (`index-CRWz8kt3.js`)
- Verified `D3_DYNAMIC_OBSTRUCTION`: local preview (`LOCAL PREVIEW (UNCOMMITTED)`, `0 ACTIVE`) clearly separated from backend commit (`POST /api/network/multi/obstacles` HTTP `200`, `USER_OBS_7908`, `1 ACTIVE` -> `2 ACTIVE` after `DYN_SHUTTER_01`, `TICK #25`, `Fairness 0.999`, `120` timeline events).
- Verified `PAIRED_CACHE_LIVE`: `HFUS_001 (C)` rendered on Canvas2D; `AI Predict` surfaced `phase8_6_causal_propagation_bundle_v1`, `1.00 s @ 1.00 s`, `VALID`, `92.3%` confidence; `PRIMARY_GNB_LOSS` fault scheduled (`sequence_id: 2`) -> stepped to `Seq #4` (`Action RECOVERY_MODE permitted under safety policy`); `Async Sionna Verify` returned HTTP `200` (`job_id: "ver_1f1fb434b7be"`).
- Verified `Recorded Replay` (`CACHED SIONNA RT`, `Step 3 / 60`, `random_forest v1.0.0`) and `Phase 9.4 7-Act Demo` (`ACT 1/7` -> `ACT 4/7` -> `ACT 7/7`, `7-Act Mean / P10 SNR: 26.84 dB / 24.99 dB`, `0 / 0` outages/capacity violations).

---

## 5. Decision Traces (Auditable Pipeline Samples)

### Multi-UAV Fleet Decisions (`seq 8` @ `t = 1.5s` -> `seq 9` @ `t = 1.75s`)
| Entity | Tick | Action | Safety Gate | Post-Action Link & Counterfactual Evidence |
|---|---|---|---|---|
| `UAV_01` | `1.5s -> 1.75s` | `SWITCH_LINK -> gNB_backup` | `safety_approved = true` | `est_snr_db = 26.585`; CF `UAV_01_1500`: `IMPROVED (CONTROLLER_SUCCESS)`, `actual = 26.578 dB` vs `cf = 8.002 dB` (**`cf_gain = +18.576 dB`**, `env_shift = -0.272 dB`, `pre = 8.274 dB`) |
| `UAV_02` | `1.5s -> 1.75s` | `SWITCH_LINK -> gNB_east` | `safety_approved = true` | `est_snr_db = 26.63`; CF `UAV_02_1500`: `IMPROVED (CONTROLLER_SUCCESS)`, `actual = 26.732 dB` vs `cf = 9.436 dB` (**`cf_gain = +17.296 dB`**, `env_shift = -0.017 dB`, `pre = 9.453 dB`) |
| `UAV_03` | `1.5s` | `MAINTAIN gNB_east` | `safety_approved = true` | `est_snr_db = 28.016 dB` |
| `UAV_04` | `1.5s` | `MAINTAIN gNB_backup` | `safety_approved = true` | `est_snr_db = 26.459 dB` |

### Digital Twin Session Controller Trace (`twin_primary`)
- **`rec_00001` (`seq 1`, `t = 0.25s`)**: `recovery_state = "NOMINAL"`, `proposed/selected = "MAINTAIN"`, `serving = gNB_primary B12` (`cur_snr_db = 29.055`, `predicted_snr_db = 17.684`, `safety_approved = true`, `executed = false`).
- **`rec_00011` -> CF (`seq 12`, `t = 3.0s`)**: `RECOVERY_MODE -> RECOVERY_SUCCESS (CONTROLLER_SUCCESS)`, `outage_before = true -> outage_after = false` (`outage_change = -1`, `helped = true`, `recovery_time_s = 0.25`).
- **`rec_00012` (`seq 12`, `t = 3.0s`)**: `recovery_state = "FAILOVER_ACTIVE"`, `proposed/selected = "SWITCH_LINK"` (`gNB_primary B12` -> `gNB_backup B11`, `cur_snr_db = 7.985`, `predicted_snr_db = 10.004`, `blockage_prob = 0.991`, `confidence = 0.99`, `safety_approved = true`, `executed = true`). Rationale: *"Predicted risk (P_blk=0.99, P_deg=0.81): proposing handover to gNB_backup B11 (28.19 dB). All backup viability, confidence, and cooldown gates passed."*

---

## 6. Digital Twin Synchronization Evidence

- **REST ↔ WebSocket Parity**: Verified in `e2e_dynamic_obstruction_trace.json` at `seq 14`: `/ws/telemetry?mode=full` delivered `ws_synced_sequence_id = 14`, `ws_synced_scenario_id = "D3_DYNAMIC_OBSTRUCTION"`, and `ws_synced_obstacles` containing `USER_OBS_EXP10`.
- **Environment Versioning**: Every obstacle addition or dynamic obstacle step updates `environment_version` monotonically (`|dyn:DYN_SHUTTER_01:...|USER_OBS_EXP10:...`), preventing stale UI state after scenario resets or mutations.
- **Ground-Truth Isolation**: Operational multi-UAV optimization and timeline paths run with `ground_truth_isolated = true`; Phase 9.4 chart tags explicitly isolate `GUIDED_DEMO` and `EVAL_TRUTH_ISOLATED`.

---

## 7. Negative Testing Results (Stage D)

All 8 negative scenarios are automated in [`tests/test_frontend_integration_endpoints.py`](file:///c:/Mugi/Projects/Athersense/tests/test_frontend_integration_endpoints.py#L115-L147) (`test_negative_invalid_commands_transitions_and_sync_errors`) and [`dashboard/src/test/NegativeCases.test.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/test/NegativeCases.test.tsx):

| Negative Scenario | Verification Coverage | Observed Behavior |
|---|---|---|
| 1. **Backend Disconnection** | `App.test.tsx` + `NegativeCases.test.tsx` | Displays explicit `DISCONNECTED` badge and zero fabricated live values. |
| 2. **WebSocket Interruption & Reconnection** | `NegativeCases.test.tsx` | Bounded reconnect backoff, duplicate `sequence_id` suppression, and `boot_epoch` change reset verified. |
| 3. **Stale Telemetry Detection** | `NegativeCases.test.tsx` | Surfaces visible stale-telemetry warning badge when telemetry timestamp exceeds freshness threshold. |
| 4. **Invalid Simulation Commands** | `test_negative_invalid_commands_transitions_and_sync_errors` + `NegativeCases.test.tsx` | Backend rejects invalid obstacle/waypoint/scenario commands with structured `4xx` errors; frontend displays normalized alert banner without faking state. |
| 5. **Invalid Session Transitions** | `test_negative_invalid_commands_transitions_and_sync_errors` | Transition guards reject disallowed `TwinSession` lifecycle requests (`409` / `400`). |
| 6. **Prediction Failures** | `NegativeCases.test.tsx` | Invalid predictor outputs (`valid: false`, reason displayed) render honestly without invented confidence scores. |
| 7. **Decision / Safety Rejection** | `NegativeCases.test.tsx` | Rejected safety decisions (`safety_approved: false`) render explicit rejection status & rationale rather than executed handover. |
| 8. **Twin Synchronization / Async Verify Failure** | `test_negative_invalid_commands_transitions_and_sync_errors` + `NegativeCases.test.tsx` | Missing/invalid sync requests & HTTP `409` errors propagate cleanly without silent swallowing. |

---

## 8. Regression Results (Stage E — After Final Edits)

Every check below was re-run **after** the final Stage B and Stage D edits:

| Check | Command | Outcome |
|---|---|---|
| **TypeScript Check** | `npm run typecheck` (`tsc --noEmit`) | **PASS** (exit `0`, `0` errors) |
| **ESLint** | `npm run lint` (`eslint src`) | **PASS** (exit `0`, `0` errors) |
| **Frontend Unit & Negative Tests** | `npm run test` (`vitest run`) | **PASS** — `4` files, **`10 passed`** in `8.34s` (`formatting.test.ts` 4, `App.test.tsx` 2, `NegativeCases.test.tsx` 3, `SimulationsPage.test.tsx` 1) |
| **Frontend Production Build** | `npm run build` (`vite build`) | **PASS** in `5.30s` — `dist/assets/index-CRWz8kt3.js` (`371.18 kB`), `dist/assets/index-DQKAKim9.css` (`10.53 kB`), `dist/index.html` (`1.62 kB`) |
| **Complete Backend Pytest Suite** | `python -m pytest -q` | **PASS** — **`231 passed`** in `387.49s (0:06:27)` (`0` failed, `0` skipped) |
| **Live Browser Verification** | `browser` subagent at `http://127.0.0.1:8000/?v=phase10_1#/` | **PASS** — `index-CRWz8kt3.js` HTTP `200`, `0` console errors, `0` failed HTTP requests, all 3 pages & 4 Simulation modes verified |

---

## 9. Screenshots / Visual Evidence

- **Post-Rebuild Host-Verified Live Browser Screenshot (Phase 9.4 7-Act Demo — Act 7/7)**:  
  [`final_step_42.png`](file:///C:/Users/Mugi/.gemini/antigravity/brain/e32decd8-c0de-4955-bcc8-460c99dee46f/browser_evidence/aafb26cf-a388-4ed8-8fcb-8a0ba737493f/final_step_42.png)  
  Confirms the rebuilt bundle rendering `GUIDED DEMONSTRATION · PHASE 9.4 (SEED 2026)`, `ACT 7/7 · RECORDED TRACE`, `PAIRED D8 SAME-SEED BENCHMARK (20 STEPS, N=4)`, `7-Act Mean / P10 SNR: 26.84 dB / 24.99 dB`, Munich 125 Buildings 2D polygon mesh, and `BACKEND CONNECTED · WS LIVE`.

---

## 10. Known Limitations

1. **Simulation-Only Platform**: All UAV motion, ISAC/GNSS/IMU telemetry, RF propagation, and Sionna ray tracing are software-simulated; no physical UAVs or live SDR/RF hardware are connected.
2. **Propagation Model Fidelity Tiers**: Interactive Multi-UAV runs (`3D MESH + ANALYTICAL ISAC/RF`) use fast geometric/obstacle-visibility channel estimates; `Recorded Replay` streams cached Sionna RT trajectories (`CACHED SIONNA RT`); full Sionna verification inside `Live Twin Session` runs asynchronously (`POST /api/twin/verify`) rather than blocking interactive UI ticks.
3. **Interactive Waypoint Mode Boundary**: Direct 2D waypoint steering (`Set Waypoint`) applies to `INTERACTIVE_GEOMETRIC_TWIN` sessions, whereas `PAIRED_CACHE_LIVE` replays fixed paired ray-traced trajectories with live fault/fusion/recovery execution.
4. **Long Model Identifier Clipping**: At `1280px` viewport width inside `Live Twin Session`, `phase8_6_causal_propagation_bundle_v1` horizontally clips in the right inspector column (`phase8_6_causal_propagation_b`).
5. **Rapid Playwright Script Stress / Initial Font Load**: During browser stress automation, one tight polling script briefly timed out (triggering honest `BACKEND DISCONNECTED` state followed by clean auto-reconnect to `WS LIVE`), and initial page transition cancelled one in-flight `GET /api/snapshot` while `fonts.gstatic.com` succeeded on retry.

---

## 11. Final Verdict

**PASS**

All Phase 10.0–10.1 gates passed after final code edits:
- Non-destructive Git baseline (`phase10.0-baseline`) and 64-artifact SHA-256 manifest verified (`0` regressions to existing AI models, datasets, or Phase 8.6 / 9.4 scientific artifacts).
- Complete E2E intelligence flow verified both programmatically (`e2e_dynamic_obstruction_trace.json`) and visually in the live Chromium browser against the rebuilt production bundle (`index-CRWz8kt3.js`), with `231 passed` backend tests and `10 passed` frontend tests.
