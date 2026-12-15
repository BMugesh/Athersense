# Phase 8.5 — Implementation Roadmap (Staged & Reversible)

**Date:** 2026-12-14  
**Note:** Architecture & planning roadmap ONLY. Implementation awaits owner approval of Phase 8.5.

---

## Stage 8.5.1 — Unified `DigitalTwinSession` & Fast Geometric Kernel
- **New isolated package:** `network_intelligence/phase8_5/` (`twin_session.py`, `geometric_channel_kernel.py`, `fault_injector.py`).
- Unify physical GT plane + causal operational `UnifiedNetworkState` on a single monotonic `0.25 s` tick clock.
- Implement `PAIRED_CACHE_LIVE` (live stepping through `HardenedMultiSensorTracker` + `ClosedLoopOrchestrator` on cached Sionna obs/comm) and `INTERACTIVE_GEOMETRIC_TWIN` (`VisibilityChecker` + analytical LoS/diffraction/1st-order facade reflection kernel, `< 5 ms/tick`).
- Fix `decision_engine.py:160` trajectory-beam azimuth tie-breaker to align against target azimuth relative to serving gNB boresight.

## Stage 8.5.2 — Fault Injection, Specular Ghost Filter & Spatial Corridor Memory
- Add deterministic fault-injection hooks (`gnb_fault`, `sensor_blackout`, `multipath_ghost_burst`) for repeatable demos and stress testing.
- Upgrade `filter_and_rank_tracks` with 1st-order facade mirror-locus check (`SPECULAR_MIRROR_GHOST` detection) for open-plaza two-bounce echoes.
- Add bounded spatial corridor margin priors (`[0.0, 4.0] dB` per `15 m × 15 m` grid cell) alongside `ActionOutcomeRecord`.

## Stage 8.5.3 — Backend Twin API, Delta WebSocket & Async Sionna Audit
- Wire `DigitalTwinSession` into `AetherSenseRuntimeService` as an explicit non-destructive runtime mode (`twin_live`) preserving all historical Phase 7 / 8.3 / 8.4 endpoints.
- Add `POST /api/twin/fault` (fault injection) and `POST /api/twin/verify_sionna` (async RTX 4050 ground-truth audit).
- Optimize `/ws/telemetry` with bounded `history[-20:]` / delta sequence updates so WS payload stays `< 10 KB/tick`.

## Stage 8.5.4 — Particle World Living Twin Connection & Validation
- Connect live Twin `twin_live` streams (including fault states, candidate reflection paths, ghost-suppressed markers, and counterfactual verification badges) into `Simulation3DView.tsx` and `OrchestrationWorkspace.tsx` (`60k/20k/6k/2D` budgets preserved).
- Execute the 4-pillar validation suite (paired equivalence, `>= 6` unseen Sionna RT corridors, fault-injection suite, browser FPS/memory audit).

## Subsequent Roadmap (Beyond Phase 8.5)
- **Phase 8.6:** Candidate C (learned geometry-conditioned residual propagation surrogate) + Candidate D (structured autonomous self-healing playbooks & LangGraph `rApp` episodic advisor).
- **Phase 8.7+:** Candidate E (multi-UAV / multi-UE / `K >= 3` gNB scaling) + Candidate B (hierarchical RIC resource arbitration).
