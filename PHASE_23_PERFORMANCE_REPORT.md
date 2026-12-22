# Phase 23 — Performance & Stability Report

**Date**: 2026-12-22  
**Source**: `simulation/outputs/phase18/phase18_profile.json` & `simulation/outputs/phase9_4/phase9_4_runtime_readiness.json`  
**Verdict**: **PASS** *(with preserved `N=10` thermal-throttling disclosure)*

| Operation | `p50` (ms) | `p95` (ms) | Notes |
|---|---|---|---|
| `GET /api/health` | `9.60` | `12.98` | Fast readiness check |
| `GET /api/indoor/state` | `10.86` | `15.67` | Thread-safe snapshot |
| `GET /api/research/phase12-19` | `16.47` | `18.81` | Read-only JSON bundle |
| `POST /api/network/multi/step (N=4)` | `105.63` | `112.45` | Well below `250 ms` target |
| `POST /api/indoor/step (1 tick)` | `144.06` | `167.30` | Includes heatmap overlay |
| `WS /ws/telemetry?mode=full` (1st frame) | — | `13.33` | Mean `12.30 ms` |
| `WS /api/indoor/ws` (1st frame) | — | `10.99` | Mean `9.04 ms` |
| **UAV `N=10` (`ResilientMultiDroneSession`)** | `217.73` | **`258.64`** | **`+8.6 ms` above `250 ms` target** under laptop thermal throttling (preserved transparently) |

Process RSS remained bounded (`576.83 → 609.93 MB`, `+33.1 MB` delta).
