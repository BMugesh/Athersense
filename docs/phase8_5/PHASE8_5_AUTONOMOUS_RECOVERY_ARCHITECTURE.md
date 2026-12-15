# Phase 8.5 — Autonomous Network Recovery Architecture (Candidate D Assessment)

**Date:** 2026-12-14  
**Role:** **Phase 8.6 Evolution** building directly on Phase 8.4.7's counterfactual `VERIFY` and atomic rollback.

---

## 1. Current Self-Healing Baseline vs. Target Architecture

Currently, recovery in `AdaptiveDecisionEngine` (`RECOVERY_MODE`) executes single-step failover/realignment when `cur_snr < critical_snr_db` (`3.0 dB` / `critical_snr_db`), and `ClosedLoopOrchestrator` adjusts one global scalar `adaptive_margin_offset_db` (`+0.75 / -0.25 dB`).

Target Phase 8.6 autonomous recovery adds **structured root-cause attribution, bounded playbooks, and spatial corridor memory** while guaranteeing **explainability, boundedness, and reversibility**:

```
Degradation / Outage Detected (cur_snr < reactive_thresh or critical)
   |
   v
[1. Deterministic Root-Cause Classifier]
   |-- Cause A: Beam Misalignment (other beam on serving gNB >= +4 dB)
   |-- Cause B: Urban LoS Blockage (advisory CAUTION/CRITICAL + backup viable)
   |-- Cause C: Dual-Link Blind Spot (both gNBs NLoS -> best-reflection beam + max sensing)
   |-- Cause D: Sensor/Track Loss (sensing_age stale or track LOST -> PRIORITY_HIGH_CONF)
   |-- Cause E: gNB Hardware/Link Fault (serving gNB timeout/NaN -> emergency failover)
   |
   v
[2. Bounded Recovery Playbook Execution] (max 2 actions/episode, cooldown-protected, atomic rollback)
   |
   v
[3. Horizon Counterfactual VERIFY (1.0 s)] -> Did recovery beat counterfactual & avoid outage?
   |
   v
[4. Bounded Spatial Corridor Memory] (h3/grid cell 10m x 10m: capped margin prior in [0, +4 dB])
```

---

## 2. Safety, Boundedness & Reversibility Guarantees

1. **Strict Action Bounds:** Recovery playbooks may only select from verified primitives (`CHANGE_BEAM`, `SWITCH_LINK`, `RECOVERY_MODE`, `PRIORITY_HIGH_CONF`), never inventing unverified RF parameters or exceeding `max_adaptive_margin_db = 4.0 dB`.
2. **Ping-Pong & Thrashing Prevention:** `LinkManager` cooldown (`3 steps`) and per-episode retry cap (`max_recovery_attempts = 2`) prevent oscillation during dual-link blind spots (e.g. Demo 3 `f=16..23`).
3. **Atomic Reversibility:** Every recovery step preserves `copy.deepcopy(link_state)` rollback on execution failure plus explicit `post_action_verification` audit logging.
4. **Spatial Corridor Memory (Instead of Global Scalar Margin):** Currently, one regressed handover in corridor X penalizes `adaptive_margin_offset_db` everywhere on the map. Indexing bounded margin priors (`[0.0, 4.0] dB`) by quantized `(x // 15, y // 15, gnb_pair)` spatial cell ensures localized learning without degrading unrelated corridors.
