# Phase 8.4.7 — Outcome Verification (`VERIFY`) Audit

**Date:** 2026-12-14  
**Source Inspected:** `network_intelligence/phase8_4/orchestrator.py:57-103`, `network_intelligence/phase8_4/decision_log.py:11-20`

---

## 1. Audit of Legacy `VERIFY` Semantics

In the original `ClosedLoopOrchestrator._verify_and_adapt`:
- Whenever `selected_action in ("CHANGE_BEAM", "SWITCH_LINK", "RECOVERY_MODE")`, `self._pending_verify` stored `(dec, cur_snr_now, dec.target_gnb_idx, dec.target_beam_idx)`.
- On the **very next tick (`t + 1`, `0.25 s` later)**, `_verify_and_adapt` computed:
  - `delta_snr = cur_snr(t+1) - pre_snr(t)`
  - `outage_occ = cur_snr(t+1) < outage_threshold_db` (`3.0 dB`)
  - `IMPROVED` if `delta_snr >= 0.5` and not `outage_occ`; `REGRESSED` if `outage_occ` or `delta_snr <= -1.5`; else `NEUTRAL`.

### Critical Flaws Identified

| Question | Legacy Verdict | Root Defect |
|---|---|---|
| Is there a sufficient observation window? | **NO (`0.25 s`)** | A proactive `SWITCH_LINK` triggered `0.75–1.25 s` before a predicted blockage is judged `0.25 s` later — *before* the primary link drops! |
| Is the outcome compared against a meaningful baseline? | **NO** | Compares `new_link(t+1)` against `old_link(t)` instead of `old_link(t+1)` (the **counterfactual baseline**). |
| Are environmental changes confused with action effects? | **YES** | In Demo 3 `f=15->16`, `CHANGE_BEAM B12->B13` gained `+12.97 dB` at `f=15` (`14.23 -> 27.20 dB`), then physical building blockage hit at `f=16` (`B13 -> -1.95 dB`, `B12 -> 7.79 dB`). `VERIFY` blamed the beam switch as `REGRESSED` (`-16.18 dB`). |
| Can an action succeed operationally yet fail to improve SNR? | **YES** | Both `CHANGE_BEAM` in Demo 3 (`f=15`) and `SWITCH_LINK` in Held-Out (`f=05`) executed cleanly (`execution_status == "EXECUTED"`, `1.0` execution success rate) while post-action temporal SNR dropped. |
| Is sensing overhead separated from raw link throughput? | **YES (preserved)** | `benchmark_runner.py` reports both `mean_throughput_raw_mbps` and `mean_throughput_effective_mbps` (`(1 - eta_s) * raw`). |

---

## 2. Separated Metric Framework (Implemented)

In [decision_log.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_4/decision_log.py) and [orchestrator.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_4/orchestrator.py), `ActionOutcomeRecord` and benchmark outputs now separate:
1. **`execution_success_rate`:** Operational execution without exception/rollback.
2. **`counterfactual_snr_db` & `counterfactual_gain_db`:** `cur_snr(t+k) - beam_snrs(t+k, prev_gnb, prev_beam)` — what the action achieved vs. holding the pre-action link/beam.
3. **`environmental_shift_db`:** `counterfactual_snr(t+k) - pre_action_snr(t)` — how much the physical channel changed independently of the action.
4. **`delta_snr_db`:** Raw temporal SNR change (`post - pre`).
5. **Horizon-window `VERIFY` (`4 steps = 1.0 s` for proactive `SWITCH_LINK`, immediate finalize on outage):** Prevents punishing a timely proactive handover before the predicted blockage arrives, while still immediately flagging actual target-link outages (`REGRESSED` -> `+0.75 dB` margin tightening).
6. **Non-neutral vs. all outcome rates:** Reports both `successful_outcome_rate_all` and `successful_outcome_rate_non_neutral` (excluding external environmental blockages labeled `NEUTRAL`).
