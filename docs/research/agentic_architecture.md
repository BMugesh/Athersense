# Agentic Architecture

AetherSense employs a 5-agent LangGraph `StateGraph` (`agents/workflows.py`):
1. `ChannelAnalyst`: Classifies propagation regime (`LOS_MULTIPATH`, `NLOS_SHADOW_BOUNDARY_DIFFRACTION`, `NLOS_SPECULAR_MULTIPATH`, `NO_DETECTED_PATH`) and flags dispersion/variation anomalies.
2. `PredictionAnalyst`: Maps ML probabilities to `LOW`/`MODERATE`/`ELEVATED`/`CRITICAL` risk tiers with explicit simulation caveats.
3. `NetworkStrategyAgent`: Recommends preemptive backup failover or beam realignment using only available candidate beams/gNBs.
4. `MonitoringRecoveryAgent`: Detects outage escalation, incomplete recovery, ping-pong oscillation, and missing telemetry.
5. `SupervisoryCoordinator`: Synthesizes all reports into a `GREEN`/`AMBER`/`RED` operational summary with `llm_in_critical_loop = False`.

All 9 Phase 7 validation scenarios passed with `3.259 ms` mean workflow latency.
