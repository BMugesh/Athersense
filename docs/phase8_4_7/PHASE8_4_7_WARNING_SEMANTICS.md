# Phase 8.4.7 — Warning Semantics & False-Warning Rate Audit

**Date:** 2026-12-14  
**Source Inspected:** `network_intelligence/phase8_4/benchmark_runner.py:210-219,292`, `sensing/phase8_3_1/hardened_advisory.py:81-175`

---

## 1. Exact Definition of the Legacy `0.455` False-Warning Rate

In `benchmark_runner.py` (`run_paired_policies_on_scenario`, lines 210–219 and 292):

```python
if adv_s is not None and adv_s.advisory_state in ("CAUTION", "CRITICAL"):
    ...
    future_nlos = ~raw_los[t : min(n_t, t + 6)]
    if not np.any(future_nlos):
        false_warn_cnt += 1
```

And the reported rate is:

$$\text{false\_warning\_rate} = \frac{\text{false\_warn\_cnt}}{\max(\text{caution\_cnt} + \text{critical\_cnt},\ 1)}$$

For Scenario C (`p8_3_1_heldout_backup_viable_blockage`):
- `caution_cnt = 9`, `critical_cnt = 2` -> **Denominator = `11` warning frames** (NOT warning opportunities, NOT time steps, NOT blockage episodes).
- `false_warn_cnt = 5` (frames `f=15, 16, 17, 18, 19`).
- Exact ratio: `5 / 11 = 0.454545... -> 0.455`.

---

## 2. Structural Ambiguities in Legacy Warning Evaluation

Inspecting the baseline chronological traces ([chronological_traces.json](file:///c:/Mugi/Projects/Athersense/simulation/outputs/phase8_4_7/chronological_traces.json)) exposes four distinct warning semantics collapsed into one number:

| Scenario | Physical NLoS Episodes | Pre-Blockage TP Frames | In-Blockage Monitoring Frames (`raw_los[t]=False`) | Post-Exit FP Frames (`raw_los[t:t+6]=True`) | `CAUTION` w/ Backup Blocked (`bk_los < 0.60`) |
|---|---:|---:|---:|---:|---:|
| **Demo 1** | 1 (`[12..21]`) | 5 (`f=7..11`) | 5 (`f=12,13,16,17,18`) | 0 | 4 |
| **Demo 3** | 1 (`[16..23]`) | 5 (`f=11..15`) | 2 (`f=16,17`) | 0 | 6 |
| **Held-Out** | 1 (`[12..14]`) | 3 (`f=9..11`) | 3 (`f=12..14`) | **5 (`f=15..19`)** | 6 |

Key issues identified:
1. **Repeated counting:** All 3 scenarios have **only 1 physical blockage episode**, yet the legacy metric counts 7–11 frame-level warnings, mixing pre-blockage lead warnings (`f=09..11`) with post-onset monitoring frames (`f=12..14`).
2. **No separation of non-actionable warnings:** In Demo 3, 6 of 7 `CAUTION` warnings had `backup_los_prob < 0.60` (backup link was blocked or unavailable), meaning they were monitoring alerts, not actionable handover failures.
3. **Root cause of the 5 false warnings (`f=15..19`) in Held-Out:** At `f=13`, the UAV executes a sharp 90° corner turn (`vel = [-9, -2] -> [-1.5, +4] m/s`). EKF momentum plus NLoS detection drop (`f=12..14`) leaves the EKF position estimate `2.2–4.0 m` behind the building corner (`x = -18.3..-21.3 m` vs GT `x = -16.1..-17.6 m`, `vis_now(primary) == False`) while still carrying westward velocity (`-7.6..-5.25 m/s`). Consequently, `HardenedBlockageAdvisoryGenerator` predicts `block_prob = 1.0, ttc = 0.25 s` for 5 consecutive frames (`f=15..19`) **even though the real UAV is already flying in clear LoS (`primary_best_snr = 23.21..29.51 dB`, `deg_prob = 0.09..0.14`)**.
4. **Warning prevention vs. false alarm:** Note that in `benchmark_runner.py`, `raw_los` reflects physical primary-link LoS along the trajectory (unaffected by backup handover), so switching to backup does not change `raw_los` — a true warning for a primary blockage remains physically true in `raw_los` even after handover.

---

## 3. Consistent Event-Level + Frame-Level Taxonomy Implemented

`evaluate_warning_taxonomy` in [safety_and_verification.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_4/safety_and_verification.py) separates:
1. `physical_blockage_episodes` & `warned_episodes` (`event_episode_recall`)
2. `late_episodes` (episodes with no pre-onset warning)
3. `true_positive_pre_blockage_frames` vs `duplicate_pre_blockage_frames`
4. `in_blockage_monitoring_frames` (`raw_los[t] == False`)
5. `false_positive_frames` (`raw_los[t:t+6]` all `True`)
6. `non_actionable_backup_warnings` (`backup_los_prob < 0.60`)
7. Both `per_frame_false_warning_rate_all` and `pre_blockage_false_warning_rate` (excluding mid-blockage monitoring from the pre-blockage precision denominator).
