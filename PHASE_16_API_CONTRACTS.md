# Phase 16 — API Contracts

**Date**: 2026-12-22

## Indoor Wi-Fi CSI Endpoints (`/api/indoor/*`)
| Method & Path | Purpose | Errors |
|---|---|---|
| `GET /api/indoor/catalog` | Returns 5 layouts, 8 scenarios, 5 GHz material table, horizons, safety config, `real_hardware: false`. | — |
| `GET /api/indoor/state` | Returns full current snapshot (`session_id`, `boot_epoch`, `sequence_id`, `lifecycle_state`, `ground_truth_accessed_in_control`, `csi_frames`, `tracks`, `links`, `coverage_grid`, `dynamic_obstacles`, `ap_tx_power_offsets_db`, `ap_availability_override`). | — |
| `GET /api/indoor/metrics` | Compact metrics summary with provenance and epoch metadata. | — |
| `POST /api/indoor/start` | Transitions `INITIALIZED`/`PAUSED`/`STOPPED` → `RUNNING` (auto-resets if `STOPPED`). | `409` invalid state |
| `POST /api/indoor/pause` | Transitions `RUNNING` → `PAUSED`. | `409` invalid state |
| `POST /api/indoor/resume` | Transitions `PAUSED` → `RUNNING`. | `409` invalid state |
| `POST /api/indoor/stop` | Transitions active session → `STOPPED`. | `409` already stopped |
| `POST /api/indoor/reset` | Resets session with validated `layout_id`, `scenario_type`, `horizon_s`, `seed`, `total_steps`, `dt_s`, `interference_dbm`, toggles. | `400` validation |
| `POST /api/indoor/step` | Advances `1..20` discrete simulation ticks. | `400` validation |
| `POST /api/indoor/config` | Updates live toggles (`horizon_s`, `interference_dbm`, `clear_interference`, `packet_drop_prob`, etc.) without resetting tick. | `400` validation |
| `GET /api/indoor/benchmark` | Returns saved Phase 11 indoor benchmark report (`indoor_wifi_benchmark_report.json`). | `404` missing file |
| `WS /api/indoor/ws` | Streams `{type: "indoor_state", data}` on new `(boot_epoch, sequence_id)` and lightweight `{type: "heartbeat", ...}` frames otherwise. | Graceful close |

## Research & Experiment Store Endpoints (`/api/research/*`)
| Method & Path | Purpose | Errors |
|---|---|---|
| `GET /api/research/uav-artifacts` | Compact read-only summaries of Phase 8.6, 9.3, 9.3.3, 9.4 artifacts + caveats. | — |
| `GET /api/research/phase12-19` | Read-only Phase 12–15 evidence bundle (tests, catalogue, generalization, calibration, benchmarks, ablations, Holm-Bonferroni stats). | — |
| `GET /api/research/experiments` | Lists saved experiment runs (`?domain=...&limit=1..200`), omitting full trace arrays. | `400` bad domain |
| `POST /api/research/experiments` | Persists a validated simulation experiment record (`event_traces` capped at 200). | `400` validation |
| `GET /api/research/experiments/{id}` | Retrieves full stored experiment including traces. | `400` bad ID, `404` missing |
| `DELETE /api/research/experiments/{id}` | Deletes stored experiment record. | `400` bad ID, `404` missing |

## Existing UAV Endpoints (Preserved Unchanged)
`/api/health`, `/api/snapshot`, `/api/simulation/*`, `/api/twin/*`, `/api/network/multi/*`, `/api/phase9_4/demonstrator`, `/api/map/geometry`, `/api/trajectories`, `/api/orchestration/*`, `/api/sensing/*`, `/api/predictions/latest`, `/api/controller/*`, `/api/experiments/summary`, `WS /ws/telemetry?mode=full|delta`.
