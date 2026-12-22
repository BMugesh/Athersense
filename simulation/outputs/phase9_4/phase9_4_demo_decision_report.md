# Phase 9.4 Autonomous 7-Act Demonstration Decision Report (Seed 2026)

## Summary KPIs (7-Act End-to-End Execution)
- Mean SNR: **26.838 dB**
- Min SNR: **3.831 dB**
- 10th Percentile SNR: **24.993 dB**
- Jain's Fairness Mean: **0.9894**
- Outage Entity-Ticks: **0**
- Capacity Violations: **0**
- Counterfactual Verified / Helped: **6 / 4**
- Operational Ground-Truth Leakage: **NONE (`ground_truth_accessed=false`)**

## Key Network Handover & Recovery Decisions
- Tick 11 (t=2.75s, Act 5 - Network Adaptation): UAV_01 switched gNB_primary -> gNB_backup [SWITCH_LINK, safety_approved=True, blk_p=None, true_snr=25.159 dB].
- Tick 13 (t=3.25s, Act 6 - Measurable Outcome): UAV_03 switched gNB_primary -> gNB_backup [SWITCH_LINK, safety_approved=True, blk_p=None, true_snr=25.58 dB].
- Tick 21 (t=5.25s, Act 7 - Failure & Recovery): UAV_01 switched gNB_backup -> gNB_primary [SWITCH_LINK, safety_approved=True, blk_p=0.0008, true_snr=29.621 dB].
- Tick 21 (t=5.25s, Act 7 - Failure & Recovery): UAV_03 switched gNB_backup -> gNB_primary [SWITCH_LINK, safety_approved=True, blk_p=0.0016, true_snr=29.06 dB].