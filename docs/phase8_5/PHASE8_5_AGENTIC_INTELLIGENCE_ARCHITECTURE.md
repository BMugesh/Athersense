# Phase 8.5 — Agentic Intelligence Architecture (Candidate B Assessment)

**Date:** 2026-12-14  
**Assessment Verdict:** **Secondary / Deferred to Phase 8.7+**; retain centralized deterministic control (`AdaptiveDecisionEngine`) for all real-time decisions, aligned with an O-RAN-style split between **Near-RT deterministic control (`< 5 ms`)** and **Non-RT LangGraph supervisory intelligence (`>= 500 ms`)**.

---

## 1. Real-Time Control vs. Multi-Agent Coordination Analysis

| Control Function | Current Latency | Candidate B Multi-Agent Proposal | Architectural Verdict |
|---|---:|---|---|
| **16-Beam Steering** | `< 0.1 ms` | Dedicated Beam Agent | **Keep centralized:** Beam selection and gNB handover share coupled utility (`best_alt_snr - max(cur_snr, best_same_snr - beam_cost)`). Splitting them into separate agents creates oscillation/deadlock unless a coordinator re-merges them. |
| **gNB Link Handover** | `< 0.1 ms` | Dedicated Mobility Agent | **Keep centralized:** Cooldown (`3 steps`), min-dwell, and hysteresis safety gates must be atomic inside `LinkManager`. |
| **Sensing Cadence (`eta_s`)** | `< 0.05 ms` | Dedicated ISAC Scheduler Agent | **Keep centralized:** Direct deterministic mapping from track uncertainty / advisory risk (`NOMINAL_4HZ` vs `PRIORITY_HIGH_CONF`). |
| **LLM / LangGraph Agents** | `~5–1500 ms` | Supervisory Reasoning, Fault Diagnosis, Narrative | **Strictly Non-RT (`llm_in_critical_loop = False`):** LLMs MUST NEVER enter safety-critical real-time control loops. |

---

## 2. Recommended Hierarchical Architecture (O-RAN RIC Mapping)

Rather than peer-to-peer multi-agent negotiation in the fast loop, AetherSense should organize intelligence into **two strict tiers**:

1. **Tier 1 — Real-Time Deterministic Control Plane (`xApp`-equivalent, `< 5 ms`, Zero LLMs):**
   - `ClosedLoopOrchestrator` + `AdaptiveDecisionEngine` + `HardenedMultiSensorTracker` + `HardenedBlockageAdvisoryGenerator`.
   - Owns all per-tick (`0.25 s`) beam switches, handovers, recovery actions, sensing cadence adjustments, and atomic rollback.
2. **Tier 2 — Asynchronous Supervisory Plane (`rApp`-equivalent via LangGraph `agents/workflows.py`, `0.5–5.0 s`):**
   - `channel_analyst` -> `prediction_analyst` -> `strategy_agent` -> `recovery_agent` -> `supervisory_coordinator`.
   - **Phase 8.5+ Role:** Reads bounded `DecisionAuditLog` windows + `ActionOutcomeRecord` histories + Twin health; detects recurring corridor anomalies (e.g., repeated `REGRESSED` handovers at a specific Munich corner or persistent mirror ghost zone); emits **bounded, validated policy parameter recommendations** (e.g., suggesting `advisory_confidence` floor or corridor margin prior within `AdaptiveDecisionConfig` bounds) for operator review or `controlled_auto` bounded uptake — **never bypassing `LinkManager` safety gates**.

---

## 3. Why Multi-Agent Resource Intelligence Is Not Primary in Phase 8.5

With only `2` gNBs and `1` active UAV link in the current communication loop, decentralized multi-agent bidding adds synchronization complexity without an unaddressed resource-contention problem. Multi-agent negotiation only becomes scientifically justified in **Phase 8.7+** when `N >= 4` UAVs and `K >= 3` gNBs compete for shared time-frequency / beam / radar budgets (Candidate E).
