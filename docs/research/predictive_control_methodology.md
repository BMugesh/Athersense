# Predictive Control Methodology

AetherSense evaluates three deterministic control policies over identical 16-beam Sionna RT CFR-derived SNRs (`beam_snrs_db`):
1. **No Intervention:** Fixed initial `(gNB_primary, initial_best_beam)`.
2. **Reactive Controller:** Evaluates beam/gNB switching only after observed serving SNR drops below `10.0 dB` (or `< 2.0 dB` critical).
3. **Predictive Controller:** Applies forward risk penalties to `gNB_primary` using `pred_los_to_nlos_prob`, `pred_snr_db`, `pred_degradation_prob`, and `pred_outage_prob`, enabling preemptive beam steering (`CHANGE_BEAM`) or backup handover (`SWITCH_LINK`) while enforcing `min_dwell_steps = 2`, `cooldown_steps = 3`, and `hysteresis_db = 2.0 dB`.
