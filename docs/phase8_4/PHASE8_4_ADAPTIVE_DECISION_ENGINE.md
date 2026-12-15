# Phase 8.4 — Adaptive Decision Engine Architecture

## 1. Scope & Safety Philosophy
The Phase 8.4 `AdaptiveDecisionEngine` (`network_intelligence/phase8_4/decision_engine.py`) coordinates beam steering, gNB link handover, sensing node adaptation, and link recovery as deterministic, utility-and-constraint-based optimization **wrapping** (not replacing) `PredictiveController` and `LinkManager`. LLMs are strictly excluded from the real-time loop.

```mermaid
flowchart TD
    U["UnifiedNetworkState"] --> G["Safety & Missingness Gate"]
    G --> B["Beam Evaluator (16-Beam Codebook)"]
    G --> L["Link Handover Evaluator (Primary vs Backup)"]
    G --> S["Sensing Cadence / Node Selector"]
    G --> R["Recovery Manager"]
    B & L & S & R --> O["Constraint & Cost Scorer (Hysteresis, Cooldown, Min Dwell)"]
    O --> A["DecisionRecord (Selected Action + Rejected Alternatives + Rationale)"]
```

---

## 2. Five Coordinated Decision Sub-Engines

### A. Beam Management
- Computes forward expected beam utility across the verified 16-beam DFT codebook:
  $$J_{\text{beam}}(b) = \widehat{\text{SNR}}_{t+1}(g, b) - \mathbb{I}[b \neq b_t]\cdot C_{\text{beam}} - \lambda_{\text{ang}}\cdot\Delta\theta_{\text{traj}}(b)$$
  where $\Delta\theta_{\text{traj}}(b)$ penalizes beams pointing away from the predicted Kalman rollout vector $\hat{\mathbf{p}}_{t+H}$ only when track confidence exceeds `0.70`.
- Enforces existing `LinkManager.can_switch_beam()` dwell (`min_dwell_steps`) and minimum `beam_switch_cost_db`.

### B. Link Management (Handover Utility with Blockage Margin)
- Evaluates candidate handover to `gNB_backup` using **joint comm + sensing evidence**:
  $$\Delta U_{\text{HO}} = \widehat{\text{SNR}}_{\text{backup}} - \big(\text{SNR}_{\text{primary}} - P_{\text{drop}} - \gamma_{\text{blk}}\cdot\mathbb{I}[\text{CRITICAL}]\big) - (C_{\text{gnb}} + H_{\text{db}} + C_{\text{adapt}})$$
  where $C_{\text{adapt}}$ is bounded adaptive penalty learned conservatively in Stage `ADAPT` when recent early handovers yielded negative post-action SNR delta.
- Rejects handover whenever: `advisory_state == "CAUTION"`, `backup_snr_db is None`, `cooldown_remaining > 0`, or $\Delta U_{\text{HO}} \le 0$.

### C. Adaptive Sensing Configuration (Physically Realizable Only)
Operates solely over capabilities verified in `DualNodeIsacSimulator` & `HardenedDualNodeDsp`:
1. **Priority / Duty-Cycle Scheduling:** When tracks are stable in open LoS (`BOTH` active, `pos_unc < 1.5 m`, `block_prob < 0.2`), adaptive schedule can stay at nominal `4 Hz` (`dt=0.25 s`) or reduce bistatic DSP `aoa_method` load (`bartlett` default); when uncertainty spikes (`pos_unc > 4.0 m`), `LOST` coasting begins, or `CAUTION` fires, elevates sensing priority (e.g., enables both RX processing + `music_2d` peak refinement + triggers single-node backup attention).
2. **Constraint:** Never invents beam-steered radar TX waveforms or hardware capabilities not yet supported by `RCSSolver`.

### D. Joint ISAC Resource Trade-off Abstraction (Simulated)
Models an explicit **documented simulation budget** parameter `sensing_overhead_fraction` $\eta_s \in [0, 0.20]$ representing time/subcarrier pilot occupancy when high-cadence ISAC probing is requested:
$$R_{\text{comm,eff}} = (1 - \eta_s)\cdot B \log_2(1 + \text{SNR}_{\text{lin}})$$
Explicitly documented as a link-budget abstraction (not claiming physical 3GPP NR frame scheduling). Elevating radar cadence incurs $\Delta\eta_s$ throughput overhead, forcing the decision engine to justify high-rate sensing vs. throughput loss.

### E. Deterioration Detection & Recovery
- Triggers `RECOVERY_MODE` when serving SNR breaches `critical_snr_db` or consecutive post-switch misses occur.
- Logs post-recovery SNR trajectory over the next `[1..4]` frames (`VERIFY`) to prevent ping-pong loops back to a still-obstructed primary gNB.

---

## 3. Supported Execution Modes
1. **`dry_run`**: Scores all candidate actions and emits `DecisionRecord` with zero controller mutation.
2. **`advisory_only`**: Emits `DecisionRecord` + warnings to UI/agents; communication remains strictly controlled by `comm_only_predictive`.
3. **`controlled_auto`**: Executes validated beam, link, and sensing cadence actions through guarded interfaces.
