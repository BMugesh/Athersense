# Phase 8.4 — Three.js Integration Feasibility & Performance Budget

## 1. Existing Stack & Gap Audit (`dashboard/`)
Inspected `dashboard/package.json` and `dashboard/src/components/simulation/Simulation3DView.tsx`:
- **Already Installed:** `three@^0.187.0`, `@types/three@^0.187.0`, `react@^19.0.0`, `lucide-react@^1.91.0`, `vite@^6.0.11`. **Zero new NPM dependencies required.**
- **Existing Foundation:** `Simulation3DView.tsx` already implements WebGL initialization, `AetherCameraController` (5 camera modes), custom `GLSL` shaders (`WAVEFRONT`, `SIGNAL_PULSE`, `PARTICLES`, `GRID`), resize observers, disposal cleanup, `prefers-reduced-motion` support, and `Simulation2DView` fallback via `StageErrorBoundary`.
- **Current Gaps vs. Particle World Goal:**
  1. Currently spawns only **`particleCount = 260`** atmospheric dots and uses solid `BoxGeometry` for `buildings.slice(0, 28)` (`backendAdapter.ts:110`).
  2. Polls `GET /api/snapshot` every `450 ms` instead of streaming `/ws/telemetry`, hardcodes `rx1Pos = [34, 82, 18]` and `positionErrorM = 0.7`, and only plots track `[0]`.

---

## 2. Feasibility of ~30,000–66,000 Particles on Target Hardware
Target system: **RTX 4050 Laptop GPU (6 GB VRAM), Windows 11, Chromium/Edge WebGL2**.
1. **Static Urban Point-Cloud Buffer (`~40,000–52,000` points):**
   - Sample vertices along building polygon roof edges, vertical edges, and facade grids across all **125 Munich buildings** from `munich_2d_map.json` ONCE on map load into a single static GPU `THREE.BufferGeometry` (`1` draw call!).
   - Memory: `50,000 vertices * (3 floats pos + 3 floats color + 1 float phase) * 4 bytes = 1.40 MB` VRAM — trivial! Zero per-frame CPU loop!
2. **Dynamic Particle Drone & Uncertainty Cloud (`~3,000–6,000` points):**
   - Pre-generate canonical quadrotor body/rotor point template (`~2,000` particles in local frame) and move the single `THREE.Points` object via `droneCloud.position` and `droneCloud.rotation` matrices (zero buffer re-upload per frame!). Rotor spin & hover drift run purely inside the vertex shader via `uTime` & velocity uniforms!
3. **Propagation / Sensing Field Particles (`~4,000–8,000` points):**
   - Single GPU buffer of path-parameterized `t in [0, 1]` particles animated along active LoS, specular bounce, and radar sensing beams inside GLSL shaders (`~1–3` draw calls total).

**Verdict:** Rendering **~50,000–66,000 total GPU particles** across **< 12 draw calls** runs comfortably at **60 FPS** on an RTX 4050 (`< 15 MB` WebGL VRAM), leaving `> 5.5 GB` VRAM untouched for Sionna RT!

---

## 3. Component Architecture & Performance Tiers

| Tier Preset | Total Particles | Buildings | Drone + Cloud | Field Pulses | Trigger / Intended Device |
|---|---|---|---|---|---|
| **Tier 3 — Full Particle World** | `~64,000` | `52,000` (125 Munich buildings) | `4,000` (2k/drone) | `8,000` | Dedicated GPU (RTX 4050 default on AC) |
| **Tier 2 — Balanced** | `~24,000` | `18,000` | `2,500` | `3,500` | Integrated laptop GPU / battery |
| **Tier 1 — Reduced Particle** | `~6,000` | `4,500` | `800` | `700` | Low-power / FPS drop auto-downgrade (`< 30 FPS` over 2s) |
| **Tier 0 — 2D / Static Fallback** | `0` WebGL | 2D Canvas polygons | 2D vectors | 2D links | `viewMode === "2d"`, WebGL failure, or `prefers-reduced-motion` |

### Additive Dashboard Component Plan (No Rewrite Required)
- **Keep Intact:** `Header.tsx`, `HeroOverlay.tsx`, `SimulationStage.tsx`, `Simulation2DView.tsx`, `CameraPerspectiveBar.tsx`, `OrientationGizmo.tsx`, `pages/*`.
- **Add / Extend Incrementally:**
  1. `dashboard/src/simulation/particleBuilders.ts` — Pure deterministic point-cloud generators for Munich 125-building footprints, quadrotor drone silhouette, and uncertainty shells.
  2. `dashboard/src/api/telemetrySocket.ts` — `/ws/telemetry` WebSocket client with exponential backoff + fallback to REST polling; fixes `backendAdapter.ts` hardcoded `rx1Pos` & `positionErrorM`!
  3. `dashboard/src/components/workspace/` — Collapsible Layer-2 drawers (`DecisionTimelineDrawer.tsx`, `TrackListDrawer.tsx`, `ChannelBeamDrawer.tsx`, `OrchestrationControls.tsx`) mounted cleanly without breaking Hero/Focus modes.
