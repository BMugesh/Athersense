# AetherSense Research Edition — API Reference

All endpoints are served from `http://127.0.0.1:8000` (`backend/main.py`) with `real_hardware: false`.

## Health & Core UAV (`/api/*`)
- `GET /api/health` — Backend, dataset, model, and report status.
- `GET /api/snapshot` — Full UAV state snapshot.
- `GET /api/map/geometry`, `GET /api/trajectories` — Munich scene & cached trajectories.
- `POST /api/simulation/start|stop|seek` — Replay playback controls.
- `GET /api/twin/session`, `GET /api/twin/delta`, `POST /api/twin/start|pause|resume|stop|reset|step|fault|verify|command` — Digital Twin session FSM & fault injection.
- `GET /api/network/multi`, `GET /api/network/multi/scenarios`, `POST /api/network/multi/step|reset|obstacles|command|gnb_health|spawn|despawn`, `DELETE /api/network/multi/obstacles/{obstacle_id}` — Multi-UAV interactive fleet.
- `GET /api/phase9_4/demonstrator` — Read-only 7-Act demonstrator trace & KPIs.
- `WS /ws/telemetry?mode=full|delta` — Real-time UAV telemetry stream (`sequence_id`, `boot_epoch`).

## Indoor Wi-Fi 5 GHz CSI (`/api/indoor/*`)
- `GET /api/indoor/catalog` — 5 layouts, 8 scenarios, 5 GHz material table, horizons, safety config.
- `GET /api/indoor/state` — Full current snapshot (`lifecycle_state`, `ground_truth_accessed_in_control`, `csi_frames`, `tracks`, `links`, `coverage_grid`, `dynamic_obstacles`, `ap_tx_power_offsets_db`, `ap_availability_override`).
- `GET /api/indoor/metrics` — Compact metrics summary.
- `POST /api/indoor/start|pause|resume|stop` — Lifecycle FSM transitions (`409` on invalid transition).
- `POST /api/indoor/reset` — Reset with validated `layout_id`, `scenario_type`, `horizon_s`, `seed`, `total_steps`, `dt_s`, `interference_dbm`, toggles (`400` on invalid input).
- `POST /api/indoor/step` — Advance `1..20` ticks.
- `POST /api/indoor/config` — Update `horizon_s`, `interference_dbm`, `clear_interference`, `packet_drop_prob`, toggles without resetting tick.
- `GET /api/indoor/benchmark` — Saved Phase 11 benchmark JSON.
- `WS /api/indoor/ws` — `{type: "indoor_state", data}` on state advance, `{type: "heartbeat", ...}` otherwise.

## Research Artifacts & Experiment Store (`/api/research/*`)
- `GET /api/research/uav-artifacts` — Phase 8.6, 9.3, 9.3.3, 9.4 summaries + caveats.
- `GET /api/research/phase12-19` — Combined Phase 12–15, 20, and 21 summaries.
- `GET /api/research/phase20-21` — Dedicated Phase 20 & Phase 21 bundles.
- `GET /api/research/experiments?domain=...&limit=1..200` — List saved experiments.
- `POST /api/research/experiments` — Save experiment (`domain`, `scenario_id`, `seed`, `policy`, `model_version`, `dataset_version`, `config`, `metrics`, `event_traces` capped at `200`).
- `GET /api/research/experiments/{id}`, `DELETE /api/research/experiments/{id}` — Retrieve/delete run (`400` invalid ID / path traversal, `404` missing).
