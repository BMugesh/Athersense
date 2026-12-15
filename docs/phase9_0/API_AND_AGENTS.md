# AetherSense Phase 9.0 — API Reference & Hierarchical Agent Documentation

## 1. Backend REST & WebSocket API ([`backend/api/routes.py`](file:///c:/Mugi/Projects/Athersense/backend/api/routes.py))

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/health` | `GET` | Service readiness, dataset & ML model status (`status == "ok"`). |
| `/api/map/geometry` | `GET` | Full Munich 125-building footprint & height map plus gNB coordinates. |
| `/api/snapshot` | `GET` | Complete unified telemetry snapshot (`drone`, `channel`, `sensing`, `orchestration`, `prediction`, `agents`, `decisions`, `twin`, `multi_network`, `simulation`). |
| `/api/simulation/start` | `POST` | Start continuous backend playback / closed-loop progression (`playback_interval_s`). |
| `/api/simulation/stop` | `POST` | Pause backend simulation loop cleanly. |
| `/api/orchestration/mode` | `POST` | Switch execution mode (`dry_run`, `advisory_only`, `controlled_auto`) or scenario ID. |
| `/api/orchestration/decisions` | `GET` | Chronological `DecisionRecord` history with rationale & rejected alternatives. |
| `/api/agents/report` | `GET` | Latest Level 1–3 [`SupervisoryDecision`](file:///c:/Mugi/Projects/Athersense/agents/protocol.py) and audit trace. |
| `/api/twin/step` | `POST` | Advance `DigitalTwinSession` by `dt_s` deterministically. |
| `/api/twin/command` | `POST` | Submit validated `EntityControlCommand` (`PAUSE_ENTITY`, `RESUME_ENTITY`, `CHANGE_SPEED`, `SET_ALTITUDE`, `SET_WAYPOINT`). |
| `/api/twin/fault` | `POST` | Toggle simulated fault injection (`LINK_DROP`, `SENSOR_OUTAGE`, `GPS_DRIFT`). |
| `/api/twin/verify` | `POST` | Queue asynchronous Sionna RT verification job without blocking control loop. |
| `/api/twin/reset` | `POST` | Reset twin session (`PAIRED_CACHE_LIVE` or `INTERACTIVE_GEOMETRIC_TWIN`). |
| `/api/network/multi` | `GET` | Multi-drone, 3-gNB coordinated snapshot (ground truth vs raw ISAC vs fused tracks vs assignments). |
| `/api/network/multi/step` | `POST` | Step multi-drone simulation with optional clutter ghost injection. |
| `/api/network/multi/spawn` | `POST` | Spawn additional UAV (`entity_id`, `start_pos`, `waypoint_pos`, `priority`). |
| `/api/network/multi/despawn` | `POST` | Remove dynamically spawned UAV. |
| `/api/network/multi/gnb_health` | `POST` | Set gNB node health (`ONLINE`, `DEGRADED`, `OUTAGE`). |
| `/api/network/multi/command` | `POST` | Issue motion command to any UAV in multi-drone network. |
| `/api/network/multi/reset` | `POST` | Restore default 3-UAV, 3-gNB Munich configuration. |
| `/ws/telemetry?mode=full\|delta` | `WS` | Real-time telemetry stream (`full` ~32 KB; `delta` ~3.8 KB). |

---

## 2. Hierarchical Multi-Agent Responsibilities ([`agents/`](file:///c:/Mugi/Projects/Athersense/agents/workflows.py))

| Level | Agent | Module | Typed Responsibility & Failure Isolation |
|---|---|---|---|
| **L1** | `ChannelIntelligenceAgent` | [`channel_analyst.py`](file:///c:/Mugi/Projects/Athersense/agents/channel_analyst.py) | Evaluates primary vs backup SNR, LoS/NLoS state, multipath, and delay spread; wrapped in retry/timeout isolator. |
| **L1** | `IsacSensingAgent` | [`sensing_agent.py`](file:///c:/Mugi/Projects/Athersense/agents/sensing_agent.py) | Evaluates radar availability, staleness, confirmed tracks, track confidence, and uncertainty radius. |
| **L1** | `PredictionAgent` | [`prediction_analyst.py`](file:///c:/Mugi/Projects/Athersense/agents/prediction_analyst.py) | Evaluates causal 1 s blockage, degradation, outage probabilities, and predicted SNR trajectory. |
| **L1** | `NetworkStrategyAgent` | [`strategy_agent.py`](file:///c:/Mugi/Projects/Athersense/agents/strategy_agent.py) | Proposes beam alignment, handover preparation, link switching, or dwell maintenance using beam candidates + backup viability. |
| **L1** | `RecoveryAgent` | [`recovery_agent.py`](file:///c:/Mugi/Projects/Athersense/agents/recovery_agent.py) | Monitors controller recovery state, rollback history, and counterfactual verification status. |
| **L2** | `CoordinationAgent` | [`coordinator.py`](file:///c:/Mugi/Projects/Athersense/agents/coordinator.py) | Resolves conflicts (e.g., beam disagreement, unsafe handover vs blocked backup, missing sensing evidence) into [`CoordinationProposal`](file:///c:/Mugi/Projects/Athersense/agents/protocol.py). |
| **L3** | `SupervisoryCoordinator` | [`supervisor.py`](file:///c:/Mugi/Projects/Athersense/agents/supervisor.py) | Approves final policy-compliant action, maintains 7-entry `audit_trace`, flags `escalation_required`, and guarantees `llm_in_critical_loop = False`. |
