# Architecture Decisions Record (ADR)

## ADR-001: Preserve Existing Core Engines & Evolve In-Place
- **Context:** AetherSense already has proven Sionna RT datasets, `DigitalTwinSession`, `ClosedLoopOrchestrator`, `HardenedDualNodeDsp`, `HardenedMultiSensorTracker`, LangGraph `SupervisoryAgentWorkflow`, FastAPI `AetherSenseRuntimeService`, and the Three.js Particle World frontend (`App.tsx`, `OrchestrationWorkspace.tsx`, `backendAdapter.ts`, `Simulation3DView.tsx`, `cameraController.ts`).
- **Decision:** All upgrades from Stage 8.5.3 through Phase 9.0 extend existing modules and shared schemas rather than building parallel apps or duplicating state streams.
- **Consequences:** Backward compatibility with legacy REST/WS contracts and historical tests is preserved.

## ADR-002: Deterministic Critical Control Loop (No Mandatory LLM in Real-Time Path)
- **Context:** Real-time wireless beam/link handover and safety gating require bounded latency and deterministic replay.
- **Decision:** Level 1–3 hierarchical agents, predictive propagation models, and recovery safety gates execute deterministically without requiring external LLM API calls. Optional LLM narrative enrichment remains strictly non-blocking and off the critical path.

## ADR-003: Strict Provenance Separation (Observed RF vs Geometric Estimate vs Predicted vs Verified)
- **Context:** Mixing analytical geometric FSPL or unverified geometric reflections with genuine Sionna RT measurements corrupts evaluation and misleads operators.
- **Decision:** Every state field and timeline event carries explicit provenance (`observed_rf`, `geometric_estimate`, `predicted`, `executed`, `verified`), and `missing_rf_label` rows never enter RF SNR training or evaluation.
