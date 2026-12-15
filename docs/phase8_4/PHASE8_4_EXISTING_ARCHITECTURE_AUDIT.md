# Phase 8.4 — Existing Architecture Audit

**Audit Scope:** Complete AetherSense repository inspection (`simulation/`, `models/`, `controller/`, `agents/`, `sensing/`, `sensing/phase8_3_1/`, `backend/`, `dashboard/src/`, `tests/`), with **50 passing tests** verified in Phase 8.3.1.

---

## 1. Verified Reusable Subsystems (Current State)

| Domain | Verified Modules | Current Capabilities | Coupling / Boundary Status |
|---|---|---|---|
| **Propagation & Map** | `simulation/dynamic_channel_simulator.py`, `scene_utils.py`, `simulation_config.py` | Munich 3D scene (`125` buildings with polygon footprints + heights), 28 GHz / 100 MHz, `gNB_primary` (`[8.5, 21, 27]`) & `gNB_backup` (`[-45, 105, 28]`), 4x4 `PlanarArray`, 16-beam DFT codebook. | Shared geometry via `configs/default_config.json`; `DynamicChannelSimulator` is separate from `DualNodeIsacSimulator`. |
| **Channel AI** | `models/feature_engineering.py`, `degradation_predictor.py`, `model_registry.py`, `saved/` | Causal 1.0 s window (`dt=0.25 s`) predictors for `degradation` (RF), `outage` (RF), `link_quality` (Ridge), `los_to_nlos` (LogReg), `future_snr_db` (Ridge), `future_delay_spread_ns` (GRU). | Strictly causal; consumes comm CSV/DF only, unaware of ISAC radar tracks. |
| **Fast Comm Control** | `controller/predictive_controller.py`, `reactive_controller.py`, `link_manager.py`, `beam_manager.py` | Deterministic `< 0.5 ms` beam/gNB switching (`MAINTAIN`, `CHANGE_BEAM`, `SWITCH_LINK`, `RECOVERY_MODE`) with dwell, cooldown, hysteresis, and forward drop penalties. | Open-loop step evaluation; lacks closed-loop post-action outcome verification (`VERIFY`/`ADAPT`). |
| **ISAC Sensing (8.1–8.3.1)** | `sensing/bistatic/`, `sensing/phase8_3_1/hardened_cfar.py`, `hardened_tracker.py`, `sensing/prediction/trajectory_predictor.py` | Single-pass dual-node `RCSSolver(max_depth=2)`, calibrated `OS-CFAR@1e-6`, Hann sidelobe NMS, SNR-adaptive EKF & Track-Level Covariance Intersection (`HFUS_*` / `CI_*`), CA/Kalman rollout predictor (`250/500/1000 ms`). | Operates independently of `DynamicChannelSimulator` runtime replay and `SupervisoryState`. |
| **Blockage Advisory (8.3.1)** | `sensing/phase8_3_1/hardened_advisory.py` | Three-state `NORMAL` / `CAUTION` / `CRITICAL` advisory (`HardenedBlockageAdvisoryGenerator`), decoupling `CAUTION` warnings from handover authority (`0 CAUTION` auto-handovers). | Only invoked inside offline benchmark scripts (`experiment_runner.py`), not yet wired into `AetherSenseRuntimeService` or LangGraph. |
| **Agents & Backend** | `agents/workflows.py`, `agents/state.py`, `backend/services/runtime_service.py`, `backend/api/routes.py` | 5-node deterministic LangGraph workflow (`SupervisoryAgentWorkflow`), FastAPI REST endpoints (`/api/*`), `/ws/telemetry` (`0.35 s`), async Sionna job thread, `/api/sensing/status` demo trace loader. | Replay traces (`_traj_rows` vs `_sensing_demos`) are unsynchronized; `SupervisoryState` lacks ISAC tracks, uncertainties, and decision audit fields. |
| **Frontend (`dashboard/src/`)** | `App.tsx`, `SimulationStage.tsx`, `Simulation3DView.tsx`, `Simulation2DView.tsx`, `backendAdapter.ts`, `HeroOverlay.tsx` | React 19 + TypeScript + Vite 6 + **Three.js `0.187.0`** prototype already present! Moss-black `#050608` stage, custom GLSL shaders (`WAVEFRONT`, `SIGNAL_PULSE`, `PARTICLES`, `GRID`), 5 camera modes, 2D Canvas fallback, guided story + landing overlay. | Defaults to client synthetic `demo` mode (`260` sparse particles, solid `BoxGeometry` buildings slicing only `28/125` Munich buildings, `rx1` hardcoded `[34,82,18]`, `positionErrorM` hardcoded `0.7`). |

---

## 2. Critical Architectural Weaknesses & Integration Gaps Discovered
1. **Fragmented Comm vs. Sensing State (`runtime_service.py`)**: Channel telemetry replays Phase 3 CSV rows (`_traj_rows`) while `/api/sensing/status` steps separately over `phase8_3_demo_traces.json`. There is no shared synchronized timestamped `UnifiedNetworkState`.
2. **Open-Loop Decisions Without Verification or Adaptation**: `PredictiveController.step()` outputs decisions (`SWITCH_LINK`, `CHANGE_BEAM`) without recording a post-action `VERIFY` window or adapting risk penalties/cooldowns when an early handover underperforms (as observed in Phase 7 & Phase 8.3).
3. **Zero Sensing Visibility in LangGraph (`agents/state.py`)**: `SupervisoryState` only receives `channel_snapshot`, `prediction_snapshot`, and `controller_state`; it cannot explain or audit sensing-driven track confidence, `CAUTION`/`CRITICAL` advisories, or rejected unsafe actions.
4. **Frontend Visual & Telemetry Fidelity Gaps**:
   - `Simulation3DView.tsx` currently renders solid meshes + only `260` floating dots rather than the atmospheric particle-constructed urban/drone/signal world envisioned in Section 10.
   - `backendAdapter.ts` polls `GET /api/snapshot` every `450 ms` instead of using `/ws/telemetry`, truncates Munich to 28 bounding boxes, hardcodes `rx1Pos = [34, 82, 18]` and `positionErrorM = 0.7`, and hides multi-target tracks (`fused_tracks` only reads index `0`), beam indices, controller decisions, and advisory states.
   - No Layer-2 intelligence workspace exists yet for decision audit trails, beam/link history charts, simulation job triggering, or ISAC track inspection.
