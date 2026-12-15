# Phase 8.5 — Scalability Assessment (Candidate E & System Limits)

**Date:** 2026-12-14  
**Scope:** Scaling bottlenecks across UAV count $N$, UE count $M$, gNB count $K$, particle budget, and backend telemetry.

---

## 1. Algorithmic & Compute Scaling Matrix

| Subsystem | Current (`N=1..2`, `K=2`) | Complexity wrt $N$ targets, $K$ gNBs | Bottleneck & Mitigation |
|---|---|---|---|
| **Sionna RT Ray Tracing** (`DynamicChannelSimulator` + `DualNodeIsacSimulator`) | `~5–8 s/frame` (`1–2` targets, `2` gNBs) | $\mathcal{O}(N \cdot K \cdot N_{\text{rays}})$ | **Hard real-time ceiling:** Cannot run live at 4 Hz for $N>1$. Mitigated by fast `<5 ms` geometric surrogate in Twin + async Sionna verification. |
| **OFDM Radar DSP** (`HardenedDualNodeDsp`) | `~60–90 ms/frame` (2 nodes) | $\mathcal{O}(K \cdot (N_{\text{sc}} N_{\text{sym}} \log + N_{\text{det}} N_{\theta\phi}))$ | Scales with $K$ RX nodes, independent of $N$ targets (except AoA calls per detection). Switching all nodes to `music_2d` simultaneously spikes AoA cost; restrict `music_2d` to `PRIORITY_HIGH_CONF` ROIs. |
| **Multi-Sensor EKF & Hungarian** (`HardenedMultiSensorTracker`) | `< 1 ms/frame` | $\mathcal{O}(N^3 + N \cdot D)$ | Scales effortlessly up to $N \le 30$ targets (`< 5 ms`). Beyond $N=30$, replace global dense Hungarian with spatial k-d tree clustering before assignment. |
| **Closed-Loop Decision Engine** (`AdaptiveDecisionEngine`) | `~0.14 ms/tick` | Currently $\mathcal{O}(K \cdot B)$ for $N=1$ UE; becomes $\mathcal{O}(N \cdot K \cdot B)$ | For $N>1$ active UAVs, single-UE `LinkState` must be keyed per `ue_id`, and shared gNB beam/RB contention requires a multi-UE scheduler (`Phase 8.7+`). |
| **WebSocket `/ws/telemetry`** | `~100 KB` full snapshot w/ `history[]` | $\mathcal{O}(T_{\text{steps}})$ payload growth per tick | **Measured risk:** `get_channel_history()` grows linearly with trajectory length `T_steps`. Phase 8.5 Twin should emit incremental **delta frames** (latest state + bounded tail `history[-20:]`) so WS bandwidth stays constant (`< 8 KB/frame`). |
| **Three.js Particle World** | `~61.5k` base + `~1.7k` per extra track (`79 FPS`) | $\mathcal{O}(N_{\text{urban}} + N \cdot N_{\text{drone}})$ | Pooled `MAX_EXTRA_TRACKS = 7` runs cleanly at 75+ FPS on Radeon 740M. For $N > 8$ drones, use `THREE.InstancedMesh` or a single batched `Points` buffer for all drones rather than separate draw calls per drone. |

---

## 2. Candidate E (Multi-Target, Multi-Node Intelligence) Verdict

Scaling to larger fleets ($N \ge 5$ UAVs, $M$ ground UEs, $K \ge 4$ gNBs) introduces **shared RF/radar resource contention** (beam time-division, RB allocation, cooperative sensor scheduling, and cross-target ghost disambiguation). Because `DynamicChannelSimulator`, `LinkManager`, and `AdaptiveDecisionEngine` are currently single-UE architected, attempting Candidate E before building the continuous Digital Twin backbone (Candidate A) and geometry-aware surrogate (Candidate C) would trigger major breaking rewrites across Phases 3–8.4. Candidate E is therefore scoped for **Phase 8.7+**.
