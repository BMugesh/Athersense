# Phase 8.4 — Closed-Loop Orchestration Architecture

## 1. Seven-Stage Control Loop
Phase 8.4 organizes wireless communication, ISAC sensing, and AI prediction into a deterministic synchronous fast cycle (`dt = 0.25 s`, zero LLM calls in critical path) alongside an asynchronous supervisory LangGraph loop:

```mermaid
flowchart LR
    OBS["1. OBSERVE (Channel + Dual-Node Radar + Controller)"] --> EST["2. ESTIMATE (EKF/CI Tracker + UnifiedNetworkState)"]
    EST --> PRD["3. PREDICT (Phase 4 ML + CA/KF Rollout + Ray Blockage)"]
    PRD --> DEC["4. DECIDE (Utility/Cost Scoring + Safety Gates -> DecisionRecord)"]
    DEC --> EXE["5. EXECUTE (Guarded LinkManager / Beam / Sensing Cadence)"]
    EXE --> VER["6. VERIFY (Post-Action SNR, Outage & Track Outcome Check)"]
    VER --> ADP["7. ADAPT (Bounded Margin & Sensing Cadence Adjustment)"]
    ADP -. next step .-> OBS
    VER -. async snapshot .-> LG["LangGraph 5-Agent Supervisor (Explainability Only)"]
```

---

## 2. Precise Stage Specifications & Safety Invariants

| Stage | Inputs | Processing | Outputs | Failure / Fallback Invariant |
|---|---|---|---|---|
| **1. OBSERVE** | Comm `beam_snrs_t`, `DualNodeFrameObservation` / DSP detections | Timestamp alignment & finite checks | Raw timestamped observation bundle | Missing sensing frames preserve comm-only operation; NaNs kept explicit. |
| **2. ESTIMATE** | Observation bundle + prior tracks | `HardenedMultiSensorTracker` (`4/5`), SNR-adaptive EKF/CI, `StateEstimator` | `UnifiedNetworkState` | Out-of-order delayed packets dropped safely; stale sensors exponentially downweight confidence. |
| **3. PREDICT** | `UnifiedNetworkState` + `4`-step causal history | Phase 4 RF/Ridge/LogReg comm forecast + `KalmanRolloutPredictor` + Munich ray-cast | Forecasts (`P_deg`, `P_out`, `block_prob`, `ttc_s`, `advisory_state`) | Unconfident/tentative tracks force `CAUTION`, never `CRITICAL`. |
| **4. DECIDE** | Forecasts + `LinkState` constraints | `AdaptiveDecisionEngine` scores candidate beams, links, sensing cadences | `DecisionRecord` (`selected_action`, `rejected_alternatives`, `reason`) | Safety gate rejects any action violating hysteresis, dwell, cooldown, or `backup_snr_db is None`. |
| **5. EXECUTE** | Validated `DecisionRecord` | Invokes `LinkManager` / `SensingOrchestrator` atomic transaction | Updated `LinkState` & `SensingSchedule` | Exception during execution rolls back `LinkState` atomically and logs `EXEC_FAILED`. |
| **6. VERIFY** | Pre-action state + post-action `[t+1..t+2]` telemetry | Computes realized $\Delta\text{SNR} = \text{SNR}_{t+1} - \text{SNR}_t$, outage avoidance, and track continuity | `ActionOutcomeRecord` (`IMPROVED | NEUTRAL | REGRESSED`) | Zero silent assumptions: negative gain recorded faithfully. |
| **7. ADAPT** | Rolling window of `ActionOutcomeRecord` | Conservative bounded adaptation: e.g., if `>2` recent early handovers regressed $\Delta\text{SNR} < -1.5\text{ dB}$, tighten `handover_margin_db` (`+1.0 dB`, clamped `[0, 4.0] dB`) and reduce false sensing boost; if unexpected NLoS outage occurred, tighten `CRITICAL` readiness or boost sensing cadence temporarily. | Bounded adaptive offsets `(delta_ho_margin_db, sensing_cadence_mode)` | Parameters bounded strictly within pre-approved safety ranges; instant reset on trajectory change. |

---

## 3. Explainability `DecisionRecord` Structure
Every control cycle produces an immutable audit record exposing plain-language reasoning without leaking internal code symbols:
- `decision_id: str`
- `timestamp_s: float`
- `execution_mode: str` (`dry_run | advisory_only | controlled_auto`)
- `state_summary: Dict` (serving link, SNR, track ID/confidence, uncertainty, `advisory_state`)
- `predictions: Dict` (predicted blockage prob, `ttc_s`, channel `deg_prob`, expected ΔSNR)
- `available_actions: List[str]` & `rejected_alternatives: List[Dict[str, str]]` (exact rejection rule, e.g., `"Cooldown active (0.50 s remaining)"` or `"CAUTION state cannot trigger handover"`)
- `selected_action: str`, `decision_confidence: float`, `rationale_bullets: List[str]`
- `execution_status: str` (`EXECUTED | SKIPPED_DRY_RUN | REJECTED | ROLLED_BACK`)
- `post_action_verification: Optional[Dict]` (`delta_snr_db`, `outage_prevented`, `outcome_label`)
