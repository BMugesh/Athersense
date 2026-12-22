# Phase 17 — Frontend Audit

**Date**: 2026-12-22

## Route Preservation & Architecture
Strictly 2D React 19 + TypeScript 5.9 + Vite 6 application (HTML5 Canvas 2D + SVG; zero Three.js/WebGL dependencies). All 6 primary routes preserved plus legacy redirect:
- `/` — `HomePage.tsx` (Dual-domain overview, reactive vs predictive comparison, backend connectivity, disclosures)
- `/uav` — `SimulationsPage.tsx` (Interactive 2D Munich urban workspace, 4 modes, `IntelligenceInspector`, `DecisionTimelinePanel`)
- `/indoor` — `IndoorIntelligencePage.tsx` (Interactive 2D room floor-plan, 30-subcarrier CSI waveform, EKF tracking, SafetyGate)
- `/how-it-works` — `HowItWorksPage.tsx` (Unified technical explainer)
- `/research` — `ResearchValidationPage.tsx` (3 domain tabs: UAV, Indoor, **Phase 12–15 Evidence & Runs**)
- `/about` — `AboutPage.tsx`
- `/simulations` → redirects cleanly to `/uav`

## Audit Findings Verified Resolved
- **Phase 10.2 U-01 (`kv-list` clipping)**: Fixed (`grid-template-columns: minmax(105px, 1fr) minmax(0, auto)` and `overflow-wrap: anywhere` on `.kv-v`).
- **Phase 10.2 U-02 (`LIVE_TWIN` lifecycle button guards)**: Fixed (`Pause`, `Step`, `Stop` properly disabled based on `lifecycleState`).
- **Phase 10.2 U-05 (1280px HUD overlay overlap)**: Fixed (`.sim-canvas-overlay-tl` `max-width: calc(100% - 156px)`).
- **Phase 10.2 U-07 (Passive wheel listener error)**: Fixed (`canvas.addEventListener("wheel", ..., { passive: false })`).
- **Phase 10.2 Stage F #4/#6 (Proposed vs Approved & Counterfactual vs Measured badges)**: Fixed (`Proposed`/`Approved`/`Gate / Exec` columns; `COUNTERFACTUAL ESTIMATE` badge).
- **Phase 17 Additions**:
  - `ZERO-GT CONTROL` and lifecycle badges in `IndoorIntelligencePage.tsx`
  - Configurable co-channel interference selector (`Off`, `-82`, `-78`, `-72 dBm`) wired to `/api/indoor/config`
  - Third tab `Phase 12–15 Evidence & Runs` in `ResearchValidationPage.tsx` wired to `/api/research/phase12-19` and `/api/research/experiments`
