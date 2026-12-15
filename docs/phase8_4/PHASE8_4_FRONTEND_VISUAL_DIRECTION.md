# Phase 8.4 — Frontend Visual Direction: AetherSense Particle World

## 1. Visual Philosophy: A Living Wireless Intelligence World
AetherSense adopts the atmospheric minimalism of **"Noa Ellsworth: a botanist made of 66,000 dots"** and translates its dark, restrained spatial poetry into **6G wireless sensing and network intelligence**:
- **Atmospheric Space (Verified Palette Alignment with Current `dashboard/src/`)**: Deep moss-black void (`#050608` clear, `#080B0D` ground plane, exponential mist fog) instead of loud neon or generic admin dashboards.
- **Restrained Chromatic Hierarchy**:
  - **Primary LoS / Healthy Sensing Wave:** Soft Cyan (`#55D9E8`)
  - **Fused Track / Bistatic Recovery:** Restrained Teal-Emerald (`#71E6AE`)
  - **CAUTION / Diffraction / Specular Bounce:** Warm Amber (`#E8BB70`)
  - **CRITICAL Blockage / Severe Degradation:** Muted Coral-Red (`#E57D78`)
  - **Structural Typography:** Clean sans display + technical monospace labels only where anchored to spatial objects.

---

## 2. Two-Layer Product Experience Architecture

```mermaid
flowchart LR
    L1["Layer 1: Immersive Particle World Entry"] -->|"Explore / Focused Toggle (Smooth Camera Glide)"| L2["Layer 2: Functional Intelligence Workspace"]
    L2 -->|"Collapsible Drawers + Persistent Spatial Twin"| L2P["Overview | Sensing | Tracks | Channel | Beam/Link | Predictions | Decision Timeline | Controls | System Health"]
    L2 -->|"Fallback Triggers"| F2D["2D Canvas Twin (`Simulation2DView`) / Reduced-Particle Mode"]
```

### Layer 1 — Immersive AetherSense Entry (`HeroOverlay` + Particle Canvas)
- Full-bleed WebGL canvas at 100% viewport featuring Munich's 3D urban skyline rendered as fine glowing spatial point-clouds, particle-constructed UAV(s) in flight, expanding RF sensing wavefront rings from `gNB_primary` (`[8.5, 21, 27]`) and `gNB_backup` (`[-45, 105, 28]`), and live specular/obstructed signal paths.
- Minimal floating editorial overlay (`HeroOverlay`: headline + `"Explore the Simulation"` + `"Understand the Science"`), no dense cards obscuring the spatial scene.

### Layer 2 — Functional Intelligence Workspace (Additive Drawers Over Spatial Stage)
Transitioning into `focusedMode` smoothly glides the camera to the operational vantage and opens modular, toggleable scientific drawers without hiding the 3D/2D spatial canvas:
1. **Network Overview & Three-State Advisory Strip:** Live `NORMAL` / `CAUTION` / `CRITICAL` pill, `estimated_time_to_blockage_s`, active gNB & beam index (`B00..B15`), SNR (dB), effective throughput proxy.
2. **Decision Explainability Timeline (Section 9 Requirement):** Chronological feed of `DecisionRecord` items showing *why* an action was chosen, rejected alternatives (e.g., cooldown/hysteresis blocks), and realized `VERIFY` outcome (`IMPROVED / NEUTRAL / REGRESSED`).
3. **Live Sensing & Multi-Target Tracking Drawer:** Per-track table (`HFUS_001`..), M/N status, sensor contribution badge (`BOTH / PRIMARY_ONLY / BACKUP_ONLY / COASTING`), position uncertainty $\sigma_{\text{pos}}$ (m), velocity vector, plus 3-horizon trajectory forecasts (`250/500/1000 ms`).
4. **Channel Intelligence & Beam Management:** Real-time SNR & delay-spread trend, Phase 4 `degradation_prob` / `outage_prob`, and 16-beam DFT codebook SNR bar spectrum showing selected vs. candidate beams.
5. **Simulation Controls & System Health:** Trajectory selector, `dry_run / advisory_only / controlled_auto` mode selector, WebSocket/REST health status, FPS & particle tier selector (`Full 48k-66k` / `Balanced 16k` / `Low 6k` / `2D Canvas`), and **honest data-source badge** (`DEMO SYNTHETIC` vs. `BACKEND REPLAY` vs. `LIVE SIONNA`).

---

## 3. Telemetry-to-Visual Mapping Specification (Zero Fabricated Telemetry)

| Visual Element | Particle / Shader Construction | Bound `UnifiedNetworkState` Field (Real Backend Only) | Explicit Missing / Fallback State |
|---|---|---|---|
| **Urban Environment** | Extruded building wall/roof surface point-cloud from all `125` `munich_2d_map.json` polygons | `/api/map/geometry` (`buildings[].polygon`, `height_m`) | Minimal demo blocks ONLY in explicit `"DEMO"` mode. |
| **UAV Silhouette(s)** | Instanced / point-cloud quadrotor shell (`~1,500–2,500` dots per active track/drone) | `tracks[].position_m`, `velocity_mps` (and distinct dashed ghost halo if GT exists in replay) | Hidden / single parked outline if zero tracks and no GT. |
| **Fused Track Cloud & Uncertainty** | Volumetric uncertainty ellipsoid particle shell (`~800` soft dots scaled by `position_uncertainty_m`) | `tracks[].position_uncertainty_m`, `track_confidence`, `status` | Expands & dims during `COASTING`; disappears on deletion. |
| **Predicted Trajectory** | Dotted ribbon particles at `+250 / +500 / +1000 ms` colored by `advisory_state` | `tracks[].predicted_trajectory_m`, `advisory_state` | Omitted cleanly (`null`) if trajectory forecast unavailable. |
| **Active Beam Cone & Link Paths** | Instanced pulse particles traveling from active gNB along 16-beam azimuth/zenith angle | `comm_state.current_serving_gnb`, `current_beam_idx`, `primary_snr_db`, `los_available` | Direct path fragments & shifts to muted amber/coral when `los_available == false`. |
| **Sensing Wavefronts** | Radial expanding shader pulses anchored at `gNB_primary` & `gNB_backup` | Emits ONLY when `sensing_state.active_rx_nodes` produces active frame observations | Backup ring dormant unless `gNB_backup` active. |
| **Decision Alert Ripple** | Subtle perimeter ring pulse around affected drone/link | `latest_decision.selected_action` & `advisory_state == "CRITICAL"` | No animation triggered for routine `MAINTAIN`. |
