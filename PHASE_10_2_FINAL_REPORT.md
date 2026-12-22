# AetherSense Phase 10.2 — Product Acceptance & Human Usability Validation Report

**Date**: 2026-12-17  
**Workspace**: `c:\Mugi\Projects\Athersense`  
**Phase 10.1 Baseline Preserved**: Yes (Zero product code, AI model, dataset, or research artifact modifications performed during Phase 10.2 acceptance audit.)  
**Final Verdict**: **PARTIAL PASS**  
*(Stages A, B, C, E, and F audited empirically against source and live Chromium viewports `1440×900`, `1280×720`, and `768×1024`; zero fabricated participant data. Verdict cannot reach `PASS` because Stage D live human participant sessions require 3–5 external human evaluators and identified layout/labeling defects remain to be patched.)*

---

## 1. Product Acceptance Methodology

Phase 10.2 evaluated the Phase 10.1 verified build (`dist/assets/index-CRWz8kt3.js`) served from the live FastAPI backend (`http://127.0.0.1:8000`) across six verification lenses:

1. **First-Impression Comprehension (Stage A)**: Structural and copy audit of [`HomePage.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/pages/HomePage.tsx) and [`Hero2DNetworkPreview.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/components/home/Hero2DNetworkPreview.tsx) for 30–60 second conceptual clarity.
2. **Technical Explanation Accessibility (Stage B)**: Audit of [`HowItWorksPage.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/pages/HowItWorksPage.tsx) and [`ProblemComparison2D.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/components/explainer/ProblemComparison2D.tsx) across all 7 technical stages.
3. **Simulation Workspace Usability (Stage C)**: Control discoverability, affordances, state-transition feedback, inspector clarity, and Before/After interpretation across [`SimulationsPage.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/pages/SimulationsPage.tsx), [`Canvas2DViewport.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/components/visualization/Canvas2DViewport.tsx), [`IntelligenceInspector.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/components/inspectors/IntelligenceInspector.tsx), and [`DecisionTimelinePanel.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/components/timeline/DecisionTimelinePanel.tsx).
4. **External Human Testing Protocol (Stage D)**: Standardized unassisted participant task script prepared for 3–5 unfamiliar testers (no synthetic/fabricated human responses recorded).
5. **Visual & Responsive Audit (Stage E)**: Automated live Chromium inspection across Desktop (`1440×900`), Laptop (`1280×720`), and Tablet (`768×1024`), checking overflow, clipping, overlaps, keyboard `:focus-visible`, and console behavior against [`index.css`](file:///c:/Mugi/Projects/Athersense/dashboard/src/styles/index.css) and [`TopNav.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/components/navigation/TopNav.tsx).
6. **Scientific Communication Audit (Stage F)**: Line-by-line verification of the six mandatory simulation-vs-hardware and counterfactual-vs-measured distinctions.

---

## 2. Page-by-Page Assessment (Stages A, B, C)

### 2.1 Page 1 — HOME (`#/`) (Stage A)
Evaluated against the five 30–60 second comprehension questions:

| Question | Assessment | Evidence & Clarity Rating |
|---|---|---|
| **1. What AetherSense is** | **Clear** | Eyebrow `AI-POWERED NETWORK INTELLIGENCE & 2D DIGITAL TWIN` + hero lead states it uses environmental observations, predictive inference, and Digital Twin simulation to replace degrading links. |
| **2. What network problem it solves** | **Clear** | Hero animated 2D preview + `01 · THE PROBLEM` (urban occlusion causing 15–30 dB loss, dynamic shadow edges, reactive post-collapse handovers) + [`ProblemComparison2D.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/components/explainer/ProblemComparison2D.tsx) make blockage obvious in <15 seconds. |
| **3. Why AI prediction is necessary** | **Mostly Clear** | Section `02 · THE SOLUTION` contrasts `Observe → React → Recover` (`REACTIVE`) against `Observe → Fuse → Predict → Optimize → Verify → Adapt`, explaining 1.0 s lookahead eliminates transition outage windows. However, an unfamiliar non-RF reader still encounters `SNR`, `gNB`, `28 GHz LoS` without inline glosses. |
| **4. What the Digital Twin contributes** | **Moderately Clear** | Stage 10 (`Digital Twin State Update`) & `04 · BACKEND RUNTIME OVERVIEW` demonstrate synchronized state with `BACKEND ONLINE (NO INVENTED TELEMETRY)`, though a non-expert has to click Stage 10 in Section `03` to see how the twin maintains geometry + ground-truth isolation. |
| **5. What makes AetherSense different** | **Clear** | Explicit safety gating (`Stage 08`), post-action counterfactual checking (`Stage 09`), and anti-fake-telemetry honesty stand out immediately from generic dashboards. |

**Page 1 Verdict**: Core concept is understandable within ~45 seconds for technical visitors; first-time non-specialist comprehension suffers minor friction from unexplained RF/ML acronyms (`ISAC`, `GNSS/IMU`, `EKF`, `Covariance Intersection`, `Jain fairness`) and a literal backtick string `` (`python run_aethersense.py serve`) `` in the offline alert (`HomePage.tsx#L342`).

### 2.2 Page 2 — HOW IT WORKS & WHY (`#/how-it-works`) (Stage B)
| Concept | Coverage in `HowItWorksPage.tsx` | Accessibility Assessment |
|---|---|---|
| **Environmental sensing** | Section B (`RESEARCH PROVENANCE NOTICE`, 3 cards: `Simulated ISAC Radar`, `Simulated GNSS / IMU`, `Quality & Uncertainty`) | Clear hardware-vs-simulation disclaimer and timestamp/covariance explanation. |
| **Data fusion** | Section C (`Track Association & Lifecycle` + `Live Backend Fused Tracks` table) | Accurate (`EKF + COVARIANCE INTERSECTION`, clutter suppression), but relies on text + table without a 2D fusion diagram, and renders raw backticks around `` `TENTATIVE` → `CONFIRMED`... ``. |
| **AI prediction** | Section D (`Phase 8.6` card + `Fleet Per-UAV Causal Forecasts` table) | Shows live `phase8_6` outputs & causal lookahead rationale clearly; raw backticks appear around `` `phase8_6_predictors.joblib` ``. |
| **Network optimization** | Section E (`Phase 9.3 Fleet Optimization` card) | Explains fairness & capacity balancing vs greedy crowding cleanly, though switching costs (`4.0 dB gNB / 1.5 dB beam`) and Jain fairness lack an illustrative 2D multi-UAV allocation diagram. |
| **Safety verification & Counterfactuals** | Section F (`Safety Gate & Counterfactual Verification` card) | Accurately names `DeterministicSafetyGate` & `CounterfactualVerifier`, but displays raw backticks in prose and lacks a visual gate accept/reject flow diagram. |
| **Digital Twin updates** | Section G & H + `D8_COMBINED_ADVERSE` paired table | Shows synchronized pipeline + verified `STATIC` (`-30.0 dB P10`) vs `REACTIVE` vs `FULL_AETHERSENSE` KPIs; includes clean 3-row table with horizontal overflow wrapper. |

**Page 2 Verdict**: Technically faithful to the backend and accessible in structure, but heavy on prose after Section A (only Section A has a 2D SVG diagram) and impacted by 8 unparsed Markdown backtick sequences inside JSX text (`lines 145, 221, 315, 316, 349, 351, 382, 383`).

### 2.3 Page 3 — SIMULATIONS (`#/simulations`) (Stage C)
Evaluated across all required operator tasks:
- **Selecting simulation modes**: The 4 top mode pills (`Live Multi-UAV`, `Live Twin Session`, `Recorded Replay`, `Phase 9.4 7-Act Demo`) with distinct colored mode banners clearly separate live sessions, cached replay, and recorded trace.
- **Starting / pausing / stepping / resetting**: Works intuitively in `Live Multi-UAV`, `Recorded Replay`, and `Phase 9.4 7-Act Demo`. **Usability friction in `Live Twin Session`**: `Step`, `Pause`, `Resume/Start`, and `Stop` buttons remain enabled regardless of `SESSION` lifecycle state (`SimulationsPage.tsx#L858-L915`). Clicking `Step` immediately after loading `Paired Cache Live Twin` (which starts in `SESSION: PAUSED`) sends `POST /api/twin/step` and fails with an unexpected `HTTP 400 Bad Request` error alert instead of disabling `Step` or prompting `Resume` first.
- **Changing environmental conditions & adding obstacles**: `Scenario Presets` dropdown + `Clutter` checkbox work well, and the `LOCAL PREVIEW (UNCOMMITTED)` -> `Commit to Backend` / `Discard` separation prevents false commit impressions. **Discoverability friction**: clicking `Place Obstacle` toggles crosshair cursor on the canvas (`Canvas2DViewport.tsx`) without displaying an instructional prompt banner ("Click on the 2D canvas to place preview obstacle") or live hover coordinates near the sidebar button.
- **Moving UAVs (`SET_WAYPOINT`)**: **Labeling defect**: the three numeric coordinate inputs (`wpX`, `wpY`, `wpZ`) have no visible `X (m)`, `Y (m)`, `Z (m)` labels once populated (`SimulationsPage.tsx#L1258-L1279`), and in `LIVE_TWIN` (`lines 1448-1451`) lack both `placeholder` and `aria-label` attributes. Meanwhile `Despawn Selected` silently stays disabled until the user guesses they must click a UAV icon on the canvas.
- **Signal visualization & Camera**: Crisp top-down Munich 125-building footprint, clear color legend (`Healthy Path`, `Degrading Path`, `Poor / Obstructed`, `Selected Alternative`, `Inactive / Previous`), pointer pan/zoom + `+`/`-`/`Fit`/`Reset` buttons work well, except wheel zooming emits Chromium's passive listener console error (`Unable to preventDefault inside passive event listener invocation`).
- **AI Predictions & Decision Rationale**: The `AI Predict` plain-language box (`Why Is This Link Expected to Degrade?`) and `Optimize` (`Fleet Allocation Table` + `Recorded Reason`) explain decisions clearly when visible, though right-column clipping at `1280px` & `1440px` hides `LIVE_TWIN` prediction values (`Section 6`).
- **Before / After Comparison**: Clear in `Live Multi-UAV` (`Nearest Baseline` vs `Coordinated`) and `Phase 9.4 7-Act Demo` (`Paired D8 Same-Seed Benchmark`). However, `Before vs After Optimization` returns empty during `Recorded Replay` (`IntelligenceInspector.tsx#L671-L721`), and conflates counterfactual estimates with measured metrics under the `MEASURED` badge (`Section 7`).
- **Decision Timeline**: Bottom `AUDITABLE INTELLIGENCE PIPELINE TIMELINE` provides unambiguous `01..10` stage ordering and `OBSERVED / PROPOSED / APPROVED / EXECUTED / REJECTED / VERIFIED` badges.

---

## 3. User Testing Methodology and Actual Findings (Stage D)

> [!IMPORTANT]
> **Strict Honesty Disclosure**: No external human participants were recruited or tested during this automated agent session (`0 / 3–5` participants completed). In strict compliance with `"Do not fabricate user testing results"`, no simulated personas or invented session outcomes are included below.

### Standardized Unassisted Human Testing Protocol (Ready for Execution)
Recruit **3–5 participants unfamiliar with AetherSense** (suggested mix: 2 engineering/CS non-RF peers, 1 RF/networks practitioner, 1 general technical user). Do **not** explain the UI beforehand. Provide only `http://127.0.0.1:8000/#/` and ask them to think aloud while attempting the 5 tasks below:

1. **Task 1 (60s Concept Check — HOME)**: Without scrolling past Section `03` or leaving Home, explain in your own words: *What problem does AetherSense solve, how is its loop different from traditional networks, and does it use real drones right now?*
2. **Task 2 (Pipeline & Safety Check — HOW IT WORKS & WHY)**: Find where raw sensor clutter is removed, what triggers a handover, and what happens if the AI is uncertain.
3. **Task 3 (Environment Obstruction — SIMULATIONS → `Live Multi-UAV`)**: Load the dynamic obstruction scenario (`D3_DYNAMIC_OBSTRUCTION`), place an obstacle in front of a UAV without accidentally losing track of whether it is saved, run at least 4 ticks, and identify which UAV switched stations and why.
4. **Task 4 (Twin Fault & AI Prediction — `Live Twin Session`)**: Load `Paired Cache Live Twin`, inspect the AI prediction, inject a `PRIMARY_GNB_LOSS` fault, step forward, and explain whether the system executed a recovery decision and how you verified it.
5. **Task 5 (Evidence Distinction — `Recorded Replay` & `Phase 9.4 7-Act Demo`)**: Compare a live simulation mode against the Phase 9.4 7-Act Demo and state which numbers come from offline/recorded traces versus live analytical estimates.

### Observed Automation-Verified Confusion Risks (Pre-Human Baseline)
Based on Stage B–F inspection, unfamiliar users are predicted to encounter these friction points during Task 3 & Task 4:
- **Unlabeled `X/Y/Z` waypoint fields** in `LIVE_MULTI` / `LIVE_TWIN`.
- **Silent `400 Bad Request`** when clicking `Step` right after loading `Paired Cache Live Twin` (`SESSION: PAUSED`).
- **`Place Obstacle` two-step mode** having no visible canvas banner prompt.
- **Clipped right-column values** in `Live Twin Session` -> `AI Predict` on `1280px`/`1440px` laptops/desktops.

---

## 4. Task Completion Results

| Participant | Role / Background | Task 1 (Home) | Task 2 (Explainer) | Task 3 (Multi-UAV) | Task 4 (Live Twin) | Task 5 (Evidence Split) | Assistance / Notes |
|---|---|---|---|---|---|---|---|
| P1–P5 (3–5 External Testers) | Unfamiliar human participants | **PENDING** | **PENDING** | **PENDING** | **PENDING** | **PENDING** | Stage D awaits external human recruitment; 0 results fabricated. |

---

## 5. Consolidated Usability Issues

| ID | Severity | Location | Issue Description | Impact on New Visitor |
|---|---|---|---|---|
| **U-01** | **High** | `IntelligenceInspector.tsx` / `index.css` (`.kv-list`) | At `1440×900` and `1280×720`, `phase8_6_causal_propagation_bundle_v1` widens the `auto` value column `42.68 px` past the panel edge at `1280px`, clipping `VALID`, `0.2%`, `0.9%`, `1.9%`, `17.68 dB`, and `96.1%`. | User cannot read AI risk probabilities or confidence in `Live Twin Session` on standard laptops/desktops. |
| **U-02** | **Medium** | `SimulationsPage.tsx#L877-L915` | `Step`, `Pause`, `Resume`, `Stop` in `LIVE_TWIN` ignore `lifecycleState`; clicking `Step` while `PAUSED` throws `HTTP 400`. | First-time user hits a confusing red error banner right after loading the Twin. |
| **U-03** | **Medium** | `SimulationsPage.tsx#L1258-L1280`, `#L1448-L1451` | Waypoint `X / Y / Z` inputs lack visible axis labels (`LIVE_TWIN` also lacks `placeholder` and `aria-label`). | Users see 3 bare numbers `[24] [82] [16]` without knowing coordinate axes or ENU units. |
| **U-04** | **Medium** | `SimulationsPage.tsx#L1146-L1154` | Clicking `Place Obstacle` shows no explicit instruction banner ("Click canvas to position preview obstacle"). | Users expect an obstacle to appear immediately on click rather than clicking the map afterward. |
| **U-05** | **Medium** | `SimulationsPage.tsx` overlay at `1280×720` | In `Live Multi-UAV`, `.sim-canvas-overlay-tl` overlaps `.sim-canvas-overlay-tr` by `12.48 px`, hiding `#25` of `TICK #25` behind `+`. | Obscures current tick counter on 1280px laptop screens. |
| **U-06** | **Medium** | `HomePage.tsx#L342`, `HowItWorksPage.tsx`, `SimulationsPage.tsx#L1097`, `IntelligenceInspector.tsx#L352` | Raw Markdown backticks (e.g., `` `TENTATIVE` ``, `` `phase8_6_predictors.joblib` ``, `` `python run_aethersense.py serve` ``) render verbatim inside JSX text nodes. | Looks unpolished and reduces perceived engineering finish. |
| **U-07** | **Low** | `Canvas2DViewport.tsx#L215` | React `onWheel` calls `e.preventDefault()` on a passive listener, logging console errors on wheel zoom. | Console warning noise during canvas interaction. |
| **U-08** | **Low** | `IntelligenceInspector.tsx#L167-L187` & `TopNav.tsx` | At `1440px`/`1280px`, `Metrics & B/A` inspector tab wraps to row 2; at `768px`, an opened mobile nav drawer remains open across hash/CTA route changes until manually toggled closed because `mobileOpen` only closes inside drawer item `onClick`. | Minor layout inconsistency. |
| **U-09** | **Low** | `IntelligenceInspector.tsx#L671-L721` | `Before vs After Optimization` shows empty placeholder in `Recorded Replay` mode rather than comparing the active trajectory's Predictive vs Reactive vs Static summary. | Empty panel during `Recorded Replay` exploration. |

---

## 6. Visual and Responsive Audit (Stage E)

Verified directly in live Chromium across **Desktop (`1440×900`)**, **Laptop (`1280×720`)**, and **Tablet (`768×1024`)** on `#/`, `#/how-it-works`, and `#/simulations`:

| Viewport | Page / Mode | Dimensions & Layout | Pass / Defect |
|---|---|---|---|
| **Desktop `1440×900`** | `#/` & `#/how-it-works` | `html` width `1424.8 px` (scroll bar `15.2 px`), single-row TopNav `54.8 px`, 0 horizontal overflow, all 14 cards & 3 tables fit cleanly. | **PASS** |
| **Desktop `1440×900`** | `#/simulations` (`Live Multi-UAV`) | Left `300×620 px`, Canvas `752.8×608.8 px`, Right `370×620 px`, Bottom timeline `1424.8×245.6 px`; TL/TR canvas overlays separated by `77.5 px` gap. | **PASS** |
| **Desktop `1440×900`** | `#/simulations` (`Live Twin` `AI Predict`) | `.kv-v` (`1161.08..1427.48 px`) overflows panel right (`1424.80 px`), clipping all 8 right-aligned values; `Metrics & B/A` tab wraps onto row 2. | **FAIL (U-01, U-08)** |
| **Laptop `1280×720`** | `#/` & `#/how-it-works` | `html` width `1264.8 px`, single-row TopNav `54.8 px`, 0 horizontal overflow, all cards & tables clean. | **PASS** |
| **Laptop `1280×720`** | `#/simulations` (`Live Multi-UAV`) | Left `270×440 px`, Canvas `662.8×450.05 px`, Right `330×440 px`. Top-left overlay (`520.88 px`) overlaps top-right zoom controls (`134.4 px`) by `12.48 px`. | **FAIL (U-05)** |
| **Laptop `1280×720`** | `#/simulations` (`Live Twin` `AI Predict`) | `.kv-v` (`1041.08..1307.48 px`) overflows right edge (`1264.80 px`) by `42.68 px`, hiding `VALID`, `0.2%`, `0.9%`, `1.9%`, `17.68 dB`, `96.1%`. | **FAIL (U-01)** |
| **Tablet `768×1024`** | `#/` & `#/how-it-works` | `html` width `752.8 px`, hamburger menu (`31.6×31.6 px`) clears badge by `20.8 px`, opens `752.8×125.2 px` drawer cleanly; 28/28 table cells fit without clipping (`675.2 px` in `712.8 px`). | **PASS** |
| **Tablet `768×1024`** | `#/simulations` (`Multi` & `Live Twin`) | Single-column stacked layout (`752.8 px` wide): top controls `752.8×822.3 px`, canvas `752.8×440 px`, inspector `752.8×299–852 px` (`AI Predict` unclipped), timeline table scrolls cleanly inside internal container (`1084.38 px` table in `752.8 px` panel). | **PASS** |

- **Accessibility & Contrast**: Crisp `:focus-visible` `2px` cyan outline confirmed on buttons and tabs; prefers-reduced-motion CSS rule present; small badge/HUD element heights (`17.05–24 px`) remain readable in monospace, though `AI Predict` horizontal clipping (`U-01`) fails Desktop/Laptop content accessibility.

---

## 7. Scientific Communication Audit (Stage F)

| Required Distinction | Current Frontend Status | Exact Evidence & Gap (If Any) |
|---|---|---|
| **1. Software simulation vs. physical RF measurements** | **PASS** | [`HowItWorksPage.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/pages/HowItWorksPage.tsx#L78-L87) states explicitly: *"does not connect to physical RF transceivers, radar arrays, or real UAVs"*; Hero diagram marks `NON-LIVE PREVIEW`. |
| **2. Synthetic sensing vs. physical sensor observations** | **PASS** | [`HomePage.tsx`](file:///c:/Mugi/Projects/Athersense/dashboard/src/pages/HomePage.tsx#L34-L47) (`Simulated Sensing Returns`, `Simulated Onboard Telemetry`) and `HowItWorksPage` (`SYNTHETIC` / `TELEMETRY` badges) distinguish synthetic ISAC & GNSS/IMU returns clearly. |
| **3. AI predictions vs. observed measurements** | **PASS** | `AI Predict` isolates `Current Est SNR` from `Predicted 1s SNR`, and `MiniLineChart` uses solid (`Current Mean SNR`) vs dashed violet (`Predicted SNR`) lines. |
| **4. Recommended decisions vs. executed decisions** | **PARTIAL** | `DecisionTimelinePanel` separates `PROPOSED` / `APPROVED` / `EXECUTED` / `REJECTED`, and `Live Twin` shows `Proposed → Selected`. However, `Multi-UAV` `Fleet Allocation Table` (`IntelligenceInspector.tsx#L586-L595`) renders only `approved_action` and `OK/NO` without displaying `proposed_action` side-by-side when safety modifies an action. |
| **5. Analytical geometric estimates vs. fresh Sionna RT results** | **PASS** | Workspace source pills distinguish `3D MESH + ANALYTICAL ISAC/RF`, `GEOMETRIC ESTIMATE (UNVERIFIED)`, `CACHED SIONNA RT`, `PAIRED CACHE + LIVE FUSION`, plus explicit inspector card `ANALYTICAL GEOMETRIC ESTIMATE · NOT SIONNA RT`. |
| **6. Counterfactual estimates vs. experimentally measured improvements** | **FAIL / NEEDS CORRECTION** | In [`IntelligenceInspector.tsx#L618-L667`](file:///c:/Mugi/Projects/Athersense/dashboard/src/components/inspectors/IntelligenceInspector.tsx#L618-L667), the `Before vs After Optimization` panel displays the badge **`MEASURED`** while showing counterfactual replay estimates (`Counterfactual (Stay)` and **`Measured Gain vs Stay`** for `counterfactual_gain_db`). An unfamiliar user may mistake counterfactual stay estimates for direct experimental measurements rather than model/replay counterfactual comparisons. |

---

## 8. Recommended Corrections (Prioritized)

1. **[P0 — Visual Clipping Fix (`U-01`)]**: Add `min-width: 0; overflow-wrap: anywhere;` to `.kv-v` and change `.kv-list` in [`index.css`](file:///c:/Mugi/Projects/Athersense/dashboard/src/styles/index.css#L618-L633) to `grid-template-columns: minmax(110px, 1fr) minmax(0, auto)` so long identifiers (`phase8_6_causal_propagation_bundle_v1`) wrap cleanly instead of pushing probabilities off-screen at `1280×720` and `1440×900`.
2. **[P0 — Scientific Terminology Accuracy (`Stage F #6`)]**: Update [`IntelligenceInspector.tsx#L617-L667`](file:///c:/Mugi/Projects/Athersense/dashboard/src/components/inspectors/IntelligenceInspector.tsx#L617-L667) to separate counterfactual stay baselines (`COUNTERFACTUAL ESTIMATE` badge, `"Est. Counterfactual Gain vs Stay"`) from measured paired benchmarks (`PAIRED MEASURED BENCHMARK` badge).
3. **[P1 — Twin Toolbar Lifecycle Guards (`U-02`)]**: Disable `Step` and `Pause` in `LIVE_TWIN` when `lifecycleState !== "RUNNING"` (or surface `"Resume session to step"` tooltip), matching the backend state-machine guards cleanly.
4. **[P1 — Waypoint Labels & Obstacle Placement Prompt (`U-03`, `U-04`)]**: Add explicit `X (m)`, `Y (m)`, `Z (m)` labels + `aria-label` to waypoint inputs in both `LIVE_MULTI` and `LIVE_TWIN`, and render an inline canvas banner (`"Click anywhere on the 2D map to preview obstacle"`) when `placingObstacle` is active.
5. **[P1 — Laptop Canvas HUD Overlap (`U-05`)]**: Wrap `.sim-canvas-overlay-tl` max-width (`calc(100% - 160px)`) or shorten the source badge at `<=1280px` so `.sim-canvas-overlay-tl` never collides with `.sim-canvas-overlay-tr` zoom buttons.
6. **[P1 — Render Styled `<code>` Tags Instead of Backticks (`U-06`)]**: Replace literal `` `...` `` substrings in JSX prose across `HomePage.tsx`, `HowItWorksPage.tsx`, `SimulationsPage.tsx`, and `IntelligenceInspector.tsx` with semantic `<code>` spans.
7. **[P2 — Passive Wheel Listener (`U-07`) & Multi-UAV Proposed vs Executed Column (`Stage F #4`)]**: Attach non-passive `{ passive: false }` native `wheel` listener on the canvas element in `Canvas2DViewport.tsx`, and add a `Proposed` column alongside `Approved` in `Fleet Allocation Table` (plus close mobile drawer on `App` route changes).
8. **[P2 — Execute External Stage D Study]**: Run the Section 3 5-task protocol with 3–5 unfamiliar human participants once `P0–P1` fixes land.

---

## 9. Host-Verified Screenshots

1. **Tablet `768×1024` — `SIMULATIONS` (`Live Twin Session` -> `AI Predict` + `:focus-visible`)**:  
   [`final_step_44.png`](file:///C:/Users/Mugi/.gemini/antigravity/brain/e32decd8-c0de-4955-bcc8-460c99dee46f/browser_evidence/7e6a1b7a-8e76-42a2-a8ad-ce98099482f1/final_step_44.png)  
   Shows clean tablet stacking, clear `:focus-visible` outline on `AI Predict`, unclipped `phase8_6_causal_propagation_bundle_v1` at `768px` width, and the causal evidence list.
2. **Desktop (`1280+`) — `SIMULATIONS` (`Phase 9.4 7-Act Demo` Act 7/7, from Phase 10.1 post-rebuild verification)**:  
   [`final_step_42.png`](file:///C:/Users/Mugi/.gemini/antigravity/brain/e32decd8-c0de-4955-bcc8-460c99dee46f/browser_evidence/aafb26cf-a388-4ed8-8fcb-8a0ba737493f/final_step_42.png)  
   Shows the `RECORDED TRACE` isolation badges, Munich 2D building polygons, `PAIRED D8 SAME-SEED BENCHMARK` comparison, and `Auditable Intelligence Pipeline Timeline`.

---

## 10. Final Verdict

**PARTIAL PASS**

- **Accepted**: Conceptual clarity on `HOME` and `HOW IT WORKS & WHY`, strict 2D fidelity, zero page-level horizontal overflow (`1440×900`, `1280×720`, `768×1024`), genuine simulation-vs-hardware transparency, and working multi-mode backend integration.
- **Blocking Full `PASS`**:
  1. Stage D live human testing with 3–5 unfamiliar participants was not executed (cannot be simulated without fabricating results).
  2. Empirical `1440×900` / `1280×720` `AI Predict` `.kv-v` clipping (`U-01`), `1280×720` HUD overlap (`U-05`), unguarded `PAUSED` `Step` control (`U-02`), unlabeled waypoint inputs (`U-03`), literal JSX backticks (`U-06`), and counterfactual-vs-measured badge wording (`Stage F #6`) should be corrected before final sign-off.
