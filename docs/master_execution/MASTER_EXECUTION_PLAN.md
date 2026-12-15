# AetherSense Master Execution Plan
## Stage 8.5.3 → Phase 9.0 Unified Predictive Digital Twin & Integrated Demonstrator

**Execution Mode:** Continuous, sequential implementation with strict gate verification before advancing.  
**Target Environment:** Windows 11 + Conda `aethersense-rt` (Python 3.11.18) + Node v24.12.0 / Vite 6.4.6.

## Sequential Phases & Architectural Evolution

1. **Stage 8.5.3 — Integration & Reliability Hardening**
   - Workstream A: Unified state integrity (`DigitalTwinSession` ↔ `StateEstimator` ↔ `ClosedLoopOrchestrator` ↔ `RuntimeService` ↔ `backendAdapter.ts`) with monotonic timestamps, sequence numbers, entity IDs, units, provenance, and out-of-order/stale guards.
   - Workstream B: Predictor reliability investigation (root cause of 0.3333 held-out recall at threshold 0.50; threshold/PR/calibration analysis, cost-sensitive thresholds, multi-trajectory/scenario evaluation, lead-time & noise/missingness robustness, clean separation of geometric-only vs genuine Sionna RF labels).
   - Workstream C: `SafeDspDetectionCache` correctness (full validity key hashing waveform, CFAR, AoA, clutter, noise, sensor geometry, target roster, faults, repeated timestamps, reset/replay; freshness metadata and exact decision parity).
   - Workstream D: Geometry & motion hardening (multi-wing/courtyard vertical facade extraction for `MultiPrismBuildingModel.load_refined_munich()`, sub-stepping / analytical-arc timestep invariance in `motion_integrator.py` for `SMOOTH_TURN`).
   - Workstream E: End-to-end continuous integration verification + Stage 8.5.3 validation docs (`docs/phase8_5_3/`).

2. **Phase 8.6 — Predictive Propagation Intelligence & Autonomous Recovery**
   - Expanded leakage-free propagation dataset & trajectory-grouped models (LR, Calibrated RF, HistGradientBoosting/GB, temporal sequence context) for blockage, outage, degradation, future SNR, link-quality evolution, and beam suitability, benchmarked against persistence & simple baselines.
   - Safety-constrained autonomous recovery controller (`RecoveryController` + `SafetyGate` + `CounterfactualVerifier`) supporting beam switching, link switching, backup gNB selection, handover prep/exec, cooldown, hysteresis, dwell, rollback, timeout, and return-to-preferred-link.
   - Counterfactual verification distinguishing environmental shifts from controller failures, gating future learning strictly on verified outcomes.
   - Frontend exposure of predicted degradation, confidence, recovery rationale, execution, and verification outcome.

3. **Phase 8.7 — Hierarchical Multi-Agent Network Intelligence**
   - Evolve existing LangGraph architecture (`agents/`) into strict 3-level hierarchy:
     - Level 1 Specialists (`ChannelIntelligenceAgent`, `IsacSensingAgent`, `PredictionAgent`, `NetworkStrategyAgent`, `RecoveryAgent`) with typed Pydantic/dataclass I/O, evidence refs, confidence, status, and failure isolation.
     - Level 2 Coordination Agent (`CoordinationAgent`) resolving conflicting recommendations, confidence comparisons, missing evidence, duplicate actions, and constraints.
     - Level 3 Supervisory Agent (`SupervisoryCoordinator`) enforcing policy, approving permitted actions, tracking execution, verifying outcomes, and escalating unresolved conditions.
   - Deterministic critical-loop fallback (zero mandatory LLM dependency), timeout/retry/idempotency/cancellation/audit trail, conflict resolution test suite, and compact frontend agent trace.

4. **Phase 8.8 — Multi-Node, Multi-Drone Network Intelligence**
   - Multi-drone simulation (independent trajectories, altitudes, speeds, dynamic waypoints, simultaneous sensing + comms).
   - Configurable multi-gNB environment (2+ gNBs over Munich geometry, coverage, antenna configs, codebooks, handover relationships) without fabricated RF measurements.
   - Multi-node ISAC extension (multiple sensing sources, covariance-aware fusion, track ownership, sensor health, occlusion handling, duplicate suppression).
   - Coordinated network resource intelligence (drone-to-gNB association, beam allocation, sensing resource coordination, priority/congestion awareness) over deterministic baselines.
   - Frontend multi-drone/multi-gNB selection, entity follow, trajectory/link comparison, and sensing coverage.

5. **Phase 8.9 — End-to-End Integration & Stress Validation**
   - Versioned 20-scenario suite + stress test suite (missing/noisy/delayed telemetry, WS disconnects, backend interruptions, GPU contention/Sionna timeouts, sensor outages, cache invalidation, agent timeouts, invalid/repeated commands, resets, entity spawn/despawn).
   - End-to-end performance budgets and p50/p95/p99/max benchmarks (backend tick, geometry, DSP, ML inference, agent orchestration, controller, WS payload, frontend FPS, CPU RSS, GPU VRAM, recovery time).
   - Full historical regression run + 190/190 + 207/207 checksum verification + reproducible reports & plots (`docs/phase8_9/`).

6. **Phase 9.0 — AetherSense Integrated Demonstrator**
   - Evolve existing `dashboard/src/` (`App.tsx`, `OrchestrationWorkspace.tsx`, `backendAdapter.ts`, `Simulation3DView.tsx`, `cameraController.ts`, `particleBuilders.ts`) into the unified 4-view experience (Living Intelligence Environment, Network Intelligence Workspace with progressive disclosure, 3D POV Camera Control, Intelligence & Decision Timeline).
   - Reproducible end-to-end demonstration scenarios (proactive obstruction handover + verification, AND unsafe handover rejection) + clean-start Windows launcher + full `docs/phase9_0/` deliverables.
