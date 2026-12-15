# Phase 8.5 — Candidate Capability Comparison & Evidence-Based Scoring

**Date:** 2026-12-14  
**Evaluated Candidates:**
- **A:** Predictive Network Digital Twin (Continuous Synchronized Closed-Loop Twin)
- **B:** Multi-Agent Network Resource Intelligence
- **C:** Environment-Aware Propagation Intelligence (Hybrid Geometry + Surrogate Channel Foresight)
- **D:** Autonomous Network Recovery (Explainable Multi-Step Self-Healing)
- **E:** Multi-Target, Multi-Node Intelligence

---

## 1. Evidence-Based Scoring Matrix (1 = Poor/High Risk, 5 = Optimal/Low Risk)

| Criterion (Weight) | Cand. A: Predictive Digital Twin | Cand. B: Multi-Agent Resource Intel | Cand. C: Env-Aware Propagation Intel | Cand. D: Autonomous Recovery | Cand. E: Multi-Target Multi-Node |
|---|---:|---:|---:|---:|---:|
| **Technical Feasibility** (15%) | **5** (reuses 8.4 loop + `VisibilityChecker`) | 3 (coordination overhead, risk of oscillation) | 4 (hybrid geometric+surrogate feasible; ML training needs RT data) | 4 (clean state-machine extension) | 2 (`O(N*K)` Sionna RT bottleneck) |
| **Reuse of Existing Infrastructure** (15%) | **5** (`UnifiedNetworkState`, `ClosedLoopOrchestrator`, Particle World, WS) | 3 (replaces centralized `AdaptiveDecisionEngine`) | 4 (reuses `VisibilityChecker`, 125 footprints, Phase 4 features) | 4 (reuses `RECOVERY_MODE`, `VERIFY`, `recovery_agent`) | 3 (tracker multi-target; comm controller single-UE) |
| **Demonstration Value** (15%) | **5** (live interactive what-if, fault injection, unified Particle World) | 3 (mostly internal arbitration logs) | 4 (3D shadow/reflection prediction overlays) | 4 (visible fault->recovery->verify loop) | 4 (multi-drone fleet) |
| **Real-World Relevance** (10%) | **5** (6G Network Digital Twin standard alignment) | 3 (centralized RIC xApp/rApp more realistic than decentralized agents) | 5 (site-specific 3D geometry channel prediction) | 5 (closed-loop self-healing RIC) | 4 (multi-UE / multi-gNB cell coordination) |
| **Hardware Fit (RTX 4050 / 16 GB)** (15%) | **5** (`< 5 ms` fast-tick loop + async Sionna RT) | 4 (deterministic low RAM; LLM must stay off-loop) | 3 (Sionna RT dataset generation takes hours on RTX 4050) | 5 (`< 1 ms` deterministic playbooks) | 2 (multi-UE RT + 2D FFT scales poorly on 6 GB VRAM) |
| **Low Validation Complexity** (10%) | **4** (paired replay equivalence + live scenario determinism) | 2 (non-stationarity across competing agents) | 3 (needs held-out multi-corridor RT ground truth) | 4 (fault-injection deterministic tests) | 2 (combinatorial multi-UE interference & ID swaps) |
| **Low Regression Risk** (10%) | **5** (additive `LIVE_TWIN` engine alongside `REPLAY`) | 2 (disrupts `AdaptiveDecisionEngine` safety guarantees) | 3 (new model pipeline risks coupling with Phase 4) | 4 (localized to recovery state machine) | 2 (breaks single-UE `LinkState` & API schemas) |
| **Measurable Outcomes** (10%) | **5** (zero replay desync, interactive mode fidelity, `< 15 ms` tick) | 3 (hard to outperform deterministic scorer on 2 gNBs) | 5 (eliminates `f=05` ML blips & mirror ghosts) | 4 (faster outage recovery, fewer repeated failures) | 3 (fleet throughput vs fairness) |
| **Weighted Total (max 5.00)** | **4.85** | **2.90** | **3.85** | **4.25** | **2.70** |

---

## 2. Primary Phase 8.5 Recommendation

**Selected Primary Direction: Candidate A — Continuous Predictive Network Digital Twin** (incorporating a **lightweight deterministic Geometric Visibility & Fast Channel Evaluator** from Candidate C as its `< 5 ms` real-time propagation kernel, while reserving full Sionna RT for asynchronous ground-truth verification).

### Why Candidate A Beats Other Candidates as the Immediate Next Step
1. **Fixes the #1 Architectural Flaw Exposed in Phase 8.4.6:** Right now `runtime_service.py` serves three disconnected static JSON files (`traj_07`, `p8_3_demo1`, `p8_3_1_heldout`). Even when the user clicks `dry_run`, `advisory_only`, or switches scenarios, no real closed-loop state evolution runs in the backend. Candidate A turns AetherSense into **one unified, live-stepping Digital Twin** where `OBSERVE -> ESTIMATE -> PREDICT -> DECIDE -> EXECUTE -> VERIFY -> ADAPT` actually executes step-by-step and drives the Particle World.
2. **Enables Safe Validation of Candidates C, D, B, E:** Without a continuous Twin runtime supporting deterministic scenario stepping, counterfactual replay, and fault injection (e.g., gNB failure, sensor dropout, ghost injection, sharp corner turn), neither Environment-Aware Propagation (C) nor Autonomous Recovery (D) can be rigorously evaluated online.
3. **Hardware-Realistic:** Runs the Twin tick loop at `4–10 Hz` (`< 5 ms` per tick) on CPU using cached/geometric-surrogate channel states, keeping the RTX 4050 free for on-demand asynchronous Sionna RT validation jobs and smooth `75+ FPS` WebGL rendering.

---

## 3. Staged Roadmap Placement of Other Candidates
- **Phase 8.5 (Primary):** Candidate A — Continuous Predictive Network Digital Twin (with deterministic 3D geometric LoS/reflection kernel).
- **Phase 8.6:** Candidate C (full hybrid geometric + lightweight learned channel surrogate) + Candidate D (structured autonomous self-healing playbooks & spatial corridor memory).
- **Phase 8.7+:** Candidate B (O-RAN RIC-aligned hierarchical policy arbitration: slow LangGraph `rApp` policy guidance over fast deterministic `xApp` control) + Candidate E (multi-drone / multi-UE / `K > 2` gNB scaling).
