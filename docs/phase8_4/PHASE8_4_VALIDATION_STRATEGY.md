# Phase 8.4 — Experimental Validation & Benchmarking Strategy

## 1. Paired Experimental Configurations (Fixed Seeds & Trajectories)
All future Phase 8.4 validation experiments under `network_intelligence/phase8_4/` and `simulation/outputs/phase8_4/` must evaluate **four strictly paired configurations** using identical trajectories, Sionna RT cached beam SNRs, random seeds, and initial conditions:

1. **Config 1 — `comm_only_predictive`**: Existing Phase 5/7 deterministic `PredictiveController` baseline.
2. **Config 2 — `comm_plus_sensing_advisory`**: Existing `PredictiveController` + Phase 8.3.1 `HardenedBlockageAdvisoryGenerator` running in `advisory_only` mode (logs warnings & state without altering controller triggers).
3. **Config 3 — `comm_plus_sensing_assisted`**: Confidence-gated static `SensingAdvisory` boost into handover/beam scoring (no `VERIFY`/`ADAPT` feedback).
4. **Config 4 — `closed_loop_orchestration`**: Full 7-stage `OBSERVE -> ESTIMATE -> PREDICT -> DECIDE -> EXECUTE -> VERIFY -> ADAPT` closed-loop engine coordinating beam, link handover, sensing cadence, and bounded adaptation.

*(Note: Reinforcement learning will NOT be introduced unless Config 4 establishes deterministic baselines cleanly first and an explicit RL safety/reward/held-out specification outperforms deterministic policies across unseen scenarios.)*

---

## 2. Evaluation Scenario Suite
- Held-out Phase 8.3/8.3.1 transitions (`p8_3_demo1_obstructed_drone`, `p8_3_demo2_two_node_crossing`, `p8_3_demo3_blockage_advisory`, `p8_3_1_heldout_backup_viable_blockage`).
- Phase 7 expanded multi-trajectory held-out test routes with LoS-to-NLoS transitions, gradual degradation, prolonged shadow, and backup recovery.
- Stress scenarios: `+6/+10 dB` noise, temporary single-sensor blackout, delayed sensing observations, and sudden building-edge blockage where comm ML lags vs. sensing kinematics.

---

## 3. Comprehensive Metric Matrix (Anti-Reward-Hacking Balanced)
A controller that increases mean SNR by switching excessively or suffering more outage is explicitly **not** considered superior:

| Dimension | Required Metrics | Acceptance Criteria Principle |
|---|---|---|
| **Communication** | Mean SNR (dB), P10 SNR (dB), Effective Throughput (Mbps, accounting for $\eta_s$), Outage duration (s), Outage events, Handovers, Beam switches, Unnecessary interventions | Must not increase outage duration or ping-pong handovers to chase SNR. |
| **Sensing** | `Pd`, False alarms/frame, False confirmed tracks, Track continuity, `IDF1`, `IDSW`, 3D Position & Velocity RMSE | Maintain Phase 8.3.1 hardening gains (`<= 1` false confirmed track, `0 IDSW` on Demo 2). |
| **Prediction** | Blockage prediction accuracy, Mean/median warning lead time (s), False-warning rate, NEES/uncertainty calibration, Channel deg ROC-AUC/F1 | `CAUTION` false-warning rate bounded; calibrated uncertainty. |
| **Orchestration** | Decision latency (ms), Action execution latency (ms), Recovery time (s), Successful recovery rate (`% VERIFY=IMPROVED`), Rejected unsafe actions count, Unnecessary actions | Real-time cycle `< 15 ms` CPU (excluding Sionna simulation). |
| **System Resources** | CPU `%` / latency, GPU VRAM (MB), RAM RSS (MB), Backend API & WebSocket p95 latency | No impact on GPU VRAM or backend async responsiveness. |
