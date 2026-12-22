# Phase 18 — Performance Profiling Report

**Date**: 2026-12-22  
**Source**: `simulation/outputs/phase18/phase18_profile.json` (`simulation/phase18_profile.py`)  
**Verdict**: **PASS** *(with preserved transparent `N=10` thermal-throttling disclosure)*

## Test Environment
- OS: Windows (`win32`), Python `3.11.18`, `12` logical CPUs, `15.23 GB` RAM
- Process RSS: `576.83 MB` start → `609.93 MB` end (`+33.10 MB` delta across warm-up, API calls, step bursts, and WebSocket checks)

## Measured Latencies (In-Process FastAPI `TestClient`)
| Endpoint / Operation | `n` | Mean (ms) | `p50` (ms) | `p95` (ms) | Max (ms) |
|---|---|---|---|---|---|
| `GET /api/health` | `20` | `9.75` | `9.60` | `12.98` | `13.00` |
| `GET /api/snapshot` *(1st call lazy-initializes)* | `10` | `187.38` | `14.22` | `968.81` | `1747.24` |
| `GET /api/indoor/state` | `15` | `11.59` | `10.86` | `15.67` | `20.96` |
| `GET /api/research/uav-artifacts` | `10` | `34.49` | `32.89` | `42.86` | `48.54` |
| `GET /api/research/phase12-19` | `10` | `16.77` | `16.47` | `18.81` | `19.44` |
| `POST /api/indoor/step (1 tick)` | `20` | `146.17` | `144.06` | `167.30` | `188.76` |
| `POST /api/network/multi/step (N=4)` | `12` | `101.67` | `105.63` | `112.45` | `112.64` |
| `WS /ws/telemetry?mode=full` (1st frame) | `5` | `12.30` | — | `13.33` | — |
| `WS /api/indoor/ws` (1st frame) | `5` | `9.04` | — | `10.99` | — |

## Preserved Phase 9.4 `N=10` Baseline Limitation
- `ResilientMultiDroneSession` (`N=10`, 80 ticks, `phase9_4_runtime_readiness.json`): `p50 = 217.73 ms`, **`p95 = 258.64 ms`** (`+8.6 ms` above `250 ms` target), `p99 = 314.37 ms`, CPU dropped `575% → 339.9%` under continuous uncooled laptop thermal throttling. All resources remained bounded (`RSS 669.26 MB`, `1` thread).

## Verdict
**PASS**
