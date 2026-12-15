# 06. Digital Twin & Simulation Engine Validation Report

**Audit Date:** 2026-12-15  
**Scope:** World-state creation, Munich 3D geometry engine, time progression, state transitions, causal propagation through pipeline, determinism, and dual simulation mode parity.  
**Overall Digital Twin Status:** `PARTIAL`

---

## 1. Dual-Mode Architectural Audit (`DigitalTwinSession`)

`network_intelligence/phase8_5/session/digital_twin_session.py` implements two runtime modes over a shared 3D Munich mesh (`MultiPrismBuildingModel`: `2,366` components, `38,934` triangles, `8,366` extracted vertical facades, version `munich-mesh-2366m-38934t-711df398abe1`):

| Verification Dimension | `PAIRED_CACHE_LIVE` Mode | `INTERACTIVE_GEOMETRIC_TWIN` Mode | Verdict |
| :--- | :--- | :--- | :--- |
| **World-State & Topology** | Loads Munich mesh + `gNB_primary`/`gNB_backup` + cached Sionna `.pkl`/`.npz` frames | Initializes Munich mesh + free-flight kinematic UAV responding to `SET_WAYPOINT` / `CHANGE_SPEED` | `PASS` |
| **Obstacle Move / Position Change Propagation** | Evaluated on fixed cached trajectories + runtime `FaultInjector` (`BUILD_BLOCKAGE`, `TELEMETRY_DROPOUT`, etc.) | Moving UAV recalculates `GeometricVisibilityKernel` (`LOS`/`NLOS`), `blocker`, `reflection_candidates`, and `primary_fspl_db` | `PARTIAL` |
| **Sensing Output Update** | Runs cached `HardenedDualNodeDsp` + `HardenedMultiSensorTracker` | **`radar_available = False`**, `fused_tracks = []` | `PARTIAL` / `FAIL` |
| **AI Prediction Execution** | Runs `CausalPropagationPredictor` (`1.0s` forecast) — **BUT** passes `15.0m` hardcoded building/facade distances AND zeroes `deg_prob * 0.0` in Phase 8.4 `ml_forecast` | **`phase8_6_forecast = None`**, `advisory = None` — **NO AI inference runs** | `FAIL` |
| **Decision Engine Execution** | Executes BOTH `ClosedLoopOrchestrator` (blind to `deg_prob`) and `AutonomousRecoveryController` + `CounterfactualVerifier` | **`selected_action = None`**, `executed = False`, `decision_record = None` | `PARTIAL` / `FAIL` |
| **Live Sionna Verification Hook** | `/api/twin/verify` triggers `DefaultSionnaSinglePointRunner` (`~5.73s` warm) | Same — updates `verification_state`, though **`delay_spread_ns` reads wrong key (`0.0`)** | `PARTIAL` |

---

## 2. Specific End-to-End Propagation Evidence (from `evidence_03`)

1. **Dual-Controller Asymmetry Observed (`p8_3_1_heldout_backup_viable_blockage`, `evidence_03` L560–801):**
   - From `seq=1` to `seq=17` (`t=0.25s..4.25s`), `orchestrator_ml_deg_prob` stays **`0.0` at every single step** (`orchestrator_deg_prob_always_zero: true`) because `digital_twin_session.py#L936` multiplies `p86_pred["degradation_prob"] * 0.0`.
   - Meanwhile at `seq=8` (`t=2.0s`), `phase8_6_blk_prob` spikes to **`0.9725`** (`deg_prob=0.8389`) while `primary_snr_db` is still `18.10 dB`. `AutonomousRecoveryController` switches from `MAINTAIN` to **`HANDOVER_PREPARE`** (`seq=8..11`), whereas `ClosedLoopOrchestrator` stays blind (`MAINTAIN`) until `seq=12` (`t=3.0s`) when SNR crashes to `6.75 dB` and both reactive/predictive switch to `gNB_backup` (`28.19 dB`). Both counters yield `SWITCH_LINK` on `seq=12` (`cf_label = "IMPROVED"`).
2. **Interactive Twin Propagation Failure (`evidence_03` L802–939):**
   - Stepping `INTERACTIVE_GEOMETRIC_TWIN` across 9 steps updates `pos`, `vis_primary`, `vis_backup`, and `geom_est_los`, confirming the mesh visibility kernel reacts to kinematic position changes. However, for all 9 steps: `primary_snr_db = null`, `phase8_6_forecast_present = false`, `decision_selected_action = null`, `fused_tracks_count = 0` (`interactive_twin_runs_ai_or_decisions = false`).
3. **Multi-Drone Twin Truth Leakage (`evidence_03` L940–952):**
   - `MultiDroneNetworkSession` tracks `UAV_01` at `[11.7578, 73.9395, 10.0135]` (GT) vs `[11.336, 73.588, 9.121]` (EKF track), proving noisy radar tracks exist, **yet `uses_truth_entities_in_allocator = true`** (`multi_drone_network.py#L218`).

---

## 3. Determinism, Simulation Fidelity & State Transitions

- **Spatial Determinism:** Sweeping `[x, 62.0, 12.0]` across `Neues_Rathaus` (`evidence_01` L870–906) deterministically transitions `LOS -> NLOS` between `x=-8.0 m` and `x=-14.0 m`, and raising `[ -26, 62, z]` from `8.0 m` to `45.0 m` deterministically clears `Dallmayr` roof blockage (`NLOS -> LOS`).
- **Time Progression & Delta Budget:** `/api/twin/step` and `/api/twin/delta` maintain monotonic `sequence_id` and `simulation_time_s`, keeping WebSocket delta frames at `3,846` bytes (`< 10 KB` budget vs `42,943` bytes full snapshot, `evidence_04` L352–395).
- **Sionna Live GPU Physics Agreement:** 4/4 live probes (`evidence_01` L908–957) agree with `GeometricVisibilityKernel` LoS/NLoS status while computing full multipath link budget (`22.46 dB` LoS vs `2.84 dB` NLoS).
- **Key Twin Limitation:** Moving a drone into a new location in `INTERACTIVE_GEOMETRIC_TWIN` does **not** automatically drive Sionna RT channel states, AI blockage forecasts, or autonomous switching unless `/api/twin/verify` is explicitly polled per pose (~`5.7s`/call) outside the decision loop.
