# Phase 8.0 — ISAC Architecture Design & Comparison (`PHASE8_ISAC_ARCHITECTURE.md`)

## 1. Candidate Sensing Architectures Evaluated

### Architecture A — Bistatic Sensing (`gNB_primary` TX $\to$ Target $\to$ `gNB_backup` RX)
- **Setup:** `gNB_primary` (`[8.5, 21, 27]`) transmits downlink OFDM frames; `gNB_backup` (`[-45, 105, 28]`, `99.9 m` baseline) acts as a passive sensing receiver observing bistatic reflections from target drones.
- **Physics:** Measures bistatic range sum $R_{\Sigma} = R_{\text{tx}} + R_{\text{rx}} = c\tau_{\text{bi}}$ (defining a 3D prolate spheroid) and bistatic Doppler $f_D = -\frac{f_c}{c}(\mathbf{v}\cdot\hat{u}_{\text{tx}} + \mathbf{v}\cdot\hat{u}_{\text{rx}})$.

### Architecture B — Monostatic Sensing (`gNB_primary` Co-Located TX / RX)
- **Setup:** `gNB_primary` operates a co-located sensing receiver sharing its `[8.5, 21, 27]` site and $4\times 4$ `PlanarArray` geometry (with a separate co-located `Receiver` in Sionna RT and an analytical TX-RX self-interference/clutter term).
- **Physics:** Measures round-trip range $R = c\tau/2$, radial velocity $v_r = -c f_D / (2 f_c)$, and 2D Arrival Angle $(\theta, \phi)$ via the $4\times 4$ RX array, yielding direct 3D polar coordinates $(R, \theta, \phi) \to (x, y, z)$.

### Architecture C — Hybrid Multistatic (Monostatic Primary + Bistatic Backup Extension)
- **Setup:** Primary monostatic detection/tracking at `gNB_primary` (Phase 8.1–8.2), later fused with bistatic measurements at `gNB_backup` (Phase 8.3) to mitigate NLoS shadow blind spots behind Neues Rathaus.

---

## 2. Architecture Trade-Off Matrix

| Criterion | Architecture A: Bistatic Only (`gNB_primary` $\to$ `gNB_backup`) | Architecture B: Monostatic (`gNB_primary` Co-Located) |
| :--- | :--- | :--- |
| **Physical Realism** | Avoids full-duplex TX-RX self-interference; however, requires sub-nanosecond LO/clock synchronization between spatially separated gNBs. | Shared oscillator eliminates inter-gNB clock/phase offset; physically requires full-duplex SIC or TDD/pulsed isolation (buildings/ground static clutter sit at $f_D = 0\text{ Hz}$). |
| **Sionna RT Compatibility** | Verified (`RCSSolver` computes `gNB_bi_rx` echoes). | Verified (`RCSSolver` computes co-located `gNB_mono_rx` echoes at exact $2R/c$ delay and $-2f_c v_r/c$ Doppler). |
| **Implementation Complexity** | High localization math: single bistatic ellipsoid + wide $4\times 4$ beamwidth ($\sim 25^\circ$) yields large geometric dilution of precision (GDOP) near the baseline. | Moderate and well-conditioned: direct spherical-to-Cartesian $(R, \theta, \phi)$ inversion per detection. |
| **GPU Resource Requirements** | Similar `RCSSolver` pass (~`2–3 s/step`), requires two separate arrays/clutter checks. | Low-moderate (`~2.2 s` warm `RCSSolver` + `~4.5 s` static `PathSolver` cached once per static scene if TX/RX don't move!). |
| **Target Localization Potential** | **Poor as standalone single-pair:** A target on the TX-RX baseline has $R_\Sigma = d_{\text{baseline}}$ (degenerate ellipsoid); requires simultaneous LoS on **both** gNB links. | **Strong:** Needs LoS to only `gNB_primary`; direct 3D localization $(R, \theta, \phi)$ anywhere in unoccluded plaza/corridors. |
| **Multi-Target Tracking Potential** | Harder association due to ambiguous bistatic range-sum crossings and NLoS dual-leg dropouts. | Clean Range-Doppler-Angle separation; standard EKF in Cartesian coordinates with polar measurement model $(R, \theta, \phi, v_r)$. |
| **Integration with AetherSense** | Does not directly align with `gNB_primary`'s existing 16-beam codebook steering. | Directly reuses `gNB_primary` (`[8.5, 21, 27]`), its $4\times 4$ `PlanarArray`, and `BeamCodebook` steering vectors. |
| **Future Scalability** | Extends cleanly as a secondary receiver in multistatic fusion. | Extends natively to multistatic fusion (`gNB_primary` mono + `gNB_backup` bi) in a **single** `RCSSolver` call! |

---

## 3. Architectural Recommendation

**Recommendation:** Adopt **Architecture B (Monostatic Sensing at `gNB_primary`)** for Phase 8.1–8.2, engineered with multi-receiver data structures so **Architecture C (Monostatic + Bistatic `gNB_backup` fusion)** can be enabled in Phase 8.3 without rewriting the simulator.

**Engineering Rationale:**
1. A single bistatic TX–RX pair has fundamental geometric identifiability limitations (ellipsoidal ambiguity along the baseline and $2\times$ blockage vulnerability where both legs must be clear).
2. Monostatic sensing at `gNB_primary` provides unambiguous 3D polar localization $(R, \theta, \phi)$ and radial velocity $v_r$ using a shared clock, directly leverages the existing $4\times 4$ array and `BeamCodebook`, and cleanly isolates moving UAVs from static Munich building clutter (`PathSolver`, $f_D = 0\text{ Hz}$).
3. Because `RCSSolver` evaluates all receivers in one scene pass, adding `gNB_backup` as a second sensing receiver in Phase 8.3 eliminates the Neues Rathaus NLoS shadow blind spot via multistatic track fusion.

---

## 4. Modular System & Interface Architecture

```mermaid
flowchart LR
    subgraph SIM["Independent Simulation Layer (Sionna RT 2.2.1)"]
        S1["Comm Simulator\n(Existing DynamicChannelSimulator)"]
        S2["Sensing Simulator (New)\n(TR38901SensingTarget + RCSSolver + Clutter PathSolver)"]
        GT["Ground Truth Registry\n(target_id, pos, vel, visibility)"]
    end

    subgraph DSP["Sensing Signal-Processing Pipeline (Phase 8.1+)"]
        D1["OFDM Sensing Grid\n& Noise/Clutter Injection"]
        D2["Static Clutter Removal\n& 2D Range-Doppler FFT"]
        D3["2D CFAR Detector\n& Beamspace/MUSIC AoA"]
        D4["Cartesian Localizer\n& Multi-Target EKF Tracker"]
    end

    subgraph INTEL["AI, Control & Supervision"]
        AI["Trajectory Predictor\n(CV/CA/KF/GRU)"]
        CTRL["Existing Predictive Controller\n(Isolated Comm Fallback)"]
        AG["LangGraph 5-Agent\nSupervisory Coordinator"]
    end

    subgraph APP["FastAPI + React 2D Digital Twin"]
        API["REST + /ws/telemetry\n(/api/snapshot + optional sensing)"]
        UI["DigitalTwinMap + Range-Doppler Panel"]
    end

    S2 --> D1 --> D2 --> D3 --> D4 --> AI
    GT -. "Offline Evaluation Only\n(Zero Leakage)" .-> D4
    S1 --> CTRL
    AI -. "Optional Advisory\n(Non-blocking)" .-> CTRL
    CTRL --> AG
    AI --> AG
    D4 --> API
    AG --> API --> UI
```

**Fault Isolation Guarantee:** Communication (`DynamicChannelSimulator` $\to$ `PredictiveController`) remains completely independent of sensing (`SensingSimulator` $\to$ `EKFTracker`). If sensing is disabled or encounters an error, the communication pipeline continues operating without degradation.

---

## 5. Planned 2D Digital Twin Dashboard Integration (Task 9 — Blueprint Only)

The existing React + Vite + HTML5 Canvas dashboard (`dashboard/src/`) will be extended **additively** (preserving 2D Canvas, avoiding any 3D rewrite) via an optional `snapshot.sensing` payload:

| UI Component | Planned Additive Extension |
| :--- | :--- |
| **`OverviewBar.jsx`** | Add a KPI card for `ISAC Sensing`: Active Track Count, Detection Mode (`LIVE` vs `REPLAY`), Mean Post-CFAR SNR, and $P_d$/FAR summary. |
| **`DigitalTwinMap.jsx`** | Render optional overlay layers (togglable checkboxes): (1) Monostatic sensing coverage sector / NLoS shadow polygon around `gNB_primary`; (2) **Ground-Truth Targets** (hollow triangle + `target_id`); (3) **Detected / Tracked Targets** (solid cyan/amber circle + `track_id`, confidence halo, velocity vector arrow $\hat{\mathbf{v}}$, and predicted future path dashed arc); (4) Preserve existing comm gNB markers, serving beam cone, and comm LoS/NLoS trail. |
| **New `SensingPanel.jsx`** | Compact panel beside/below `ControlPanel`: (1) **2D Range–Doppler Heatmap** (Canvas/SVG downsampled e.g. $64 \times 64$ bins with CFAR detection markers); (2) **Active Tracks Table** (`track_id`, estimated `[x, y, z]`, speed, heading, range, radial velocity, confidence, predicted +500 ms position). |
| **`AgentPanel.jsx`** | Display sensing-aware supervisory notes (e.g., non-cooperative target proximity, occlusion coasting status) when `sensing_snapshot` is active. |

