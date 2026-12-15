# Phase 8.4.7 — Controlled Fixes & Experimental Integrity

**Date:** 2026-12-14  
**Modified / Added Modules (`network_intelligence/phase8_4/`):**
- [safety_and_verification.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_4/safety_and_verification.py) (new)
- [decision_log.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_4/decision_log.py)
- [decision_engine.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_4/decision_engine.py)
- [orchestrator.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_4/orchestrator.py)
- Regression tests: [test_phase8_4_7_fixes.py](file:///c:/Mugi/Projects/Athersense/tests/phase8_4/test_phase8_4_7_fixes.py)

---

## 1. Anti-Data-Leakage & No-Overfitting Guarantee

None of the controlled fixes were tuned on `p8_3_1_heldout_backup_viable_blockage` thresholds. Every change derives from a general physical or control-theory principle:

1. **Ghost Safety (`filter_and_rank_tracks`):** Ranks tracks by `(CONFIRMED > LOST, BOTH > PRIMARY_ONLY > BACKUP_ONLY > COASTING, confidence / pos_std_m)` and rejects single-sensor `CONFIRMED` tracks whose estimated 3D coordinates fail geometric LoS visibility from their *own* reporting sensor.
2. **ML-vs-Sensing Consistency Gate (`decision_engine.py`):** When high-confidence `NORMAL` sensing (`decision_confidence >= 0.70`) and strong RF headroom (`cur_snr >= reactive_threshold + 10 dB = 18.0 dB`) agree with low `deg_prob < 0.35` and `out_prob < 0.25`, an isolated `los_to_nlos` blip (`< 0.90`) does not force an immediate handover penalty. High-probability (`>= 0.90`) or corroborated (`CAUTION`/`CRITICAL` or low-SNR) triggers remain active.
3. **RF-Geometry Contradiction Check (`apply_rf_geometry_consistency`):** When `HardenedBlockageAdvisoryGenerator` predicts `CAUTION` solely because `vis_now(primary) == False` (EKF corner-lag), yet live primary RF best-beam SNR is `>= 20.0 dB` with `deg_prob < 0.25`, the physical contradiction suppresses post-exit false warnings.
4. **Counterfactual & Horizon-Window `VERIFY` (`orchestrator.py`):**
   - Evaluates `SWITCH_LINK` over a `4-step` (`1.0 s`) prediction horizon (while finalizing immediately on any outage `cur_snr < outage_threshold_db`), computing `counterfactual_gain_db = max_k (cur_snr(t+k) - beam_snrs(t+k, prev_g, prev_b))`.
   - Separates external environmental blockages (`CHANGE_BEAM` followed by `environmental_shift_db <= -5.0 dB` physical NLoS drop) as `NEUTRAL` rather than penalizing valid beam selections.

---

## 2. Trade-Offs & Safety Preservation

- **Trade-off 1 (Proactive ML-Blip Gate):** If a genuine sudden blockage ever occurred with `0` sensing warning (`NORMAL`, `conf >= 0.70`), `cur_snr >= 18 dB`, `deg_p < 0.35`, and `los_p in [0.44, 0.90)`, handover would wait until either sensing transitions to `CAUTION`/`CRITICAL`, `los_p >= 0.90`, `deg_p >= 0.35`, or `cur_snr < 18 dB`. No outage occurred in any evaluated scenario (`0.0 s` Demo 1, `0.0 s` Held-Out).
- **Trade-off 2 (`4-step` Proactive `SWITCH_LINK` Verification):** A second `SWITCH_LINK` within `1.0 s` before the first completes verification would overwrite `_pending_verify`; prevented in practice by `cooldown_steps = 3` (`0.75 s`) and min-dwell constraints.
- **Safety Gates Untouched:** `CAUTION` still NEVER triggers handover (`handover_recommended == False`), missing backup still blocks speculative `SWITCH_LINK`, cooldown/min-dwell still enforced, tracker `4/5` confirmation untouched.
