# AetherSense — Phase 19 Complete AI Usability Evaluation Package (Consolidated Single Document)

> **EVALUATION TYPE: AI-SIMULATED BLIND USABILITY AUDIT — NOT A HUMAN PARTICIPANT STUDY**
>
> This single consolidated document compiles all 10 Phase 19 AI-simulated usability deliverables verbatim from disk without altering any original report or real human participant file (PHASE_19_PARTICIPANT_LOG.csv, PHASE_19_TASK_RESULTS.csv).

**Overall Acceptance Status:**
- AI USABILITY AUDIT: COMPLETED
- PHASE 19 HUMAN USABILITY: PENDING
- OVERALL RESEARCH RELEASE: PARTIAL PASS

## Table of Contents

1. [Section 1 — Executive Synthesis Report](#section-1-executive-synthesis-report) — PHASE_19_AI_USABILITY_SYNTHESIS_REPORT.md
2. [Section 2 — Remediation & Verification Report](#section-2-remediation-verification-report) — PHASE_19_AI_USABILITY_REMEDIATION_REPORT.md
3. [Section 3 — Blind Evaluator 01: Non-Technical College Student](#section-3-blind-evaluator-01-non-technical-college-student) — PHASE_19_AI_AGENT_01_NON_TECHNICAL_STUDENT.md
4. [Section 4 — Blind Evaluator 02: Engineering Student](#section-4-blind-evaluator-02-engineering-student) — PHASE_19_AI_AGENT_02_ENGINEERING_STUDENT.md
5. [Section 5 — Blind Evaluator 03: UAV & Wireless Technology Enthusiast](#section-5-blind-evaluator-03-uav-wireless-technology-enthusiast) — PHASE_19_AI_AGENT_03_UAV_WIRELESS_ENTHUSIAST.md
6. [Section 6 — Blind Evaluator 04: Software Developer](#section-6-blind-evaluator-04-software-developer) — PHASE_19_AI_AGENT_04_SOFTWARE_DEVELOPER.md
7. [Section 7 — Blind Evaluator 05: Completely General Visitor](#section-7-blind-evaluator-05-completely-general-visitor) — PHASE_19_AI_AGENT_05_GENERAL_VISITOR.md
8. [Section 8 — Structured Data: AI Agent Participant Log (CSV)](#section-8-structured-data-ai-agent-participant-log-csv) — PHASE_19_AI_AGENT_PARTICIPANT_LOG.csv
9. [Section 9 — Structured Data: AI Agent Task Results (CSV)](#section-9-structured-data-ai-agent-task-results-csv) — PHASE_19_AI_AGENT_TASK_RESULTS.csv
10. [Section 10 — Structured Data: AI Agent Findings (JSON)](#section-10-structured-data-ai-agent-findings-json) — PHASE_19_AI_AGENT_FINDINGS.json

---

## Section 1 — Executive Synthesis Report
*Source file:* PHASE_19_AI_USABILITY_SYNTHESIS_REPORT.md (287 lines, 49,006 bytes)

## PHASE 19 — AI-Simulated Blind Usability Audit Synthesis Report

> [!IMPORTANT]
> **EVALUATION TYPE: AI-SIMULATED BLIND USABILITY AUDIT — NOT A HUMAN PARTICIPANT STUDY**
>
> All observations, task outcomes, quotes, and System Usability Scale (SUS) scores in this report originate solely from five isolated AI browser evaluator sessions simulating first-time visitor profiles. **Zero real human participants are recorded here.** These findings must **NOT** be copied into `PHASE_19_PARTICIPANT_LOG.csv` or `PHASE_19_TASK_RESULTS.csv`, and they do **NOT** satisfy Phase 19's external human usability requirement.

---

### 1. Executive Summary & Acceptance Status

#### Acceptance Verdicts
- **AI USABILITY AUDIT: COMPLETED**
- **PHASE 19 HUMAN USABILITY: PENDING**
- **OVERALL RESEARCH RELEASE: PARTIAL PASS**

#### High-Level Synthesis
Five independent, blind AI browser agents—spanning a completely general visitor through a software developer and a UAV/wireless enthusiast—evaluated the live AetherSense web application at `http://127.0.0.1:8000/` with zero access to source code, ML models, or project documentation.

Across all **5 simulated profiles** and **25 task attempts** (`5 tasks × 5 agents`), every task reached `COMPLETED` status (`25 COMPLETED`, `0 PARTIAL`, `0 FAILED`, `0 NOT_EXECUTABLE`), with `NONE` assistance required and `HIGH` evaluator self-reported confidence. However, "completion" frequently reflected evaluator persistence through friction rather than effortless comprehension: all five profiles encountered heavy RF/ML/statistical jargon, unexplained live prediction anomalies, visual clipping/label pile-ups, and state-synchronization glitches.

At the same time, **scientific honesty and simulation-only transparency were unanimously praised** (5/5 agents). Every profile cleanly understood that AetherSense is a software simulation with no physical UAV/SDR/Wi-Fi hardware connected, clearly distinguished the **UAV (28 GHz urban)** domain from the **Indoor (5 GHz Wi-Fi CSI)** domain, and spotted key limitations including the auxiliary simulated ranging dependency for indoor tracking.

#### Cross-Check Counts & Task Summary
| Metric | Value | Source Cross-Check |
|---|---:|---|
| Simulated AI Profiles Evaluated | `5` | `PHASE_19_AI_AGENT_PARTICIPANT_LOG.csv` (`5` rows, `counts_toward_human_requirement = FALSE`) |
| Real Human Participants Recorded | `0` | `PHASE_19_AI_AGENT_FINDINGS.json` (`real_human_participants_recorded: 0`) |
| Total Tasks Attempted | `25` | `PHASE_19_AI_AGENT_TASK_RESULTS.csv` (`5` tasks × `5` agents) |
| Tasks `COMPLETED` / `PARTIAL` / `FAILED` / `NOT_EXECUTABLE` | `25 / 0 / 0 / 0` | `PHASE_19_AI_AGENT_PARTICIPANT_LOG.csv` |
| Wall-Clock Task Time | `NOT_MEASURABLE` (25/25) | AI browser step execution cannot substitute for human timing |
| Assistance Required | `NONE` (25/25) | Blind isolated sessions |
| Cataloged Defects (`PHASE_19_AI_AGENT_FINDINGS.json`) | `13` (`2 P0`, `5 P1`, `5 P2`, `1 P3`) | See Section 11 for full register & remediation scope |

#### AI-Simulated SUS Summary (Brooke 1986 Formula)
> *All SUS values below are AI-simulated questionnaire outputs—NOT human SUS measurements.*

| Agent ID | Profile | Q1 | Q2 | Q3 | Q4 | Q5 | Q6 | Q7 | Q8 | Q9 | Q10 | Odd Sum − 5 | 25 − Even Sum | Exact SUS (`/ 100`) | Note |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `AI_AGENT_01` | Non-Technical College Student | 2 | 4 | 3 | 4 | 4 | 3 | 2 | 3 | 2 | 4 | 8 | 7 | **37.5** | Matches report prose |
| `AI_AGENT_02` | Engineering Student | 3 | 3 | 3 | 4 | 4 | 3 | 3 | 2 | 3 | 4 | 11 | 9 | **50.0** | Matches report prose |
| `AI_AGENT_03` | UAV & Wireless Enthusiast | 3 | 3 | 3 | 4 | 3 | 3 | 2 | 2 | 3 | 4 | 9 | 9 | **45.0** | Raw prose accidentally printed `50.0`; exact Brooke recalculation is **`45.0`** |
| `AI_AGENT_04` | Software Developer | 3 | 3 | 3 | 4 | 3 | 3 | 2 | 3 | 3 | 4 | 9 | 8 | **42.5** | Matches report prose |
| `AI_AGENT_05` | Completely General Visitor | 2 | 4 | 2 | 5 | 3 | 3 | 2 | 4 | 2 | 5 | 6 | 4 | **25.0** | Matches report prose |
| **Aggregate** | **All 5 AI Profiles** | **2.6** | **3.4** | **2.8** | **4.2** | **3.4** | **3.0** | **2.2** | **2.8** | **2.6** | **4.2** | **8.6** | **7.4** | **Mean: 40.0** | Median: `42.5` · Min: `25.0` · Max: `50.0` |

*Per-item pattern:* The two weakest items across all five profiles were **Q4** (*"I think that I would need the support of a technical person to be able to use this system"*, mean `4.2 / 5`) and **Q10** (*"I needed to learn a lot of things before I could get going"*, mean `4.2 / 5`), paired with **Q7** (*"learn to use this system very quickly"*, mean `2.2 / 5`). The strongest item was **Q5** (*"various functions were well integrated"*, mean `3.4 / 5`). There is a **25.0-point spread** between technical (`50.0` Engineering Student) and non-technical (`25.0` Completely General Visitor) profiles.

#### Host-Verified Testing Conditions & Release Version Observation
- **Target URL:** `http://127.0.0.1:8000/` (server started before Agent 01 via `run_aethersense.py serve --host 127.0.0.1 --port 8000`, serving existing `dashboard/dist/index.html` built `2026-12-22`).
- **Execution Isolation:** 5 sequential, fresh browser subagent sessions with zero shared context. Agent 03's prompt parenthetically named the 4 `#/uav` mode labels to encourage checking secondary modes; Agents 01, 02, 04, and 05 received zero mode-name hints.
- **Host-Verified Origin & Evidence:**
  - `AI_AGENT_01`: `0a009fda-25bd-4eb8-9a81-c52a785ac799` · `http://127.0.0.1:8000` (blocked: `none`) · `browser_evidence/0a009fda-25bd-4eb8-9a81-c52a785ac799/final_step_54.png`
  - `AI_AGENT_02`: `428504c8-3d8a-48e8-9921-a5f4ba7da483` · `http://127.0.0.1:8000` (blocked: `none`) · `browser_evidence/428504c8-3d8a-48e8-9921-a5f4ba7da483/final_step_36.png`
  - `AI_AGENT_03`: `c4704386-44ab-4dd6-ad91-989c171227a7` · `http://127.0.0.1:8000` (blocked: `none`) · `browser_evidence/c4704386-44ab-4dd6-ad91-989c171227a7/final_step_43.png`
  - `AI_AGENT_04`: `b47a366d-f3f0-43c1-b596-d61884362e61` · `http://127.0.0.1:8000` (blocked: `none`) · `browser_evidence/b47a366d-f3f0-43c1-b596-d61884362e61/final_step_53.png`
  - `AI_AGENT_05`: `e380a6e8-a0a9-4700-b7bd-845bfbd7c3bd` · `http://127.0.0.1:8000` (blocked: `none`) · `browser_evidence/e380a6e8-a0a9-4700-b7bd-845bfbd7c3bd/final_step_39.png`
- **HTTP / Console Health:** All routes returned HTTP `200 OK` with zero console errors or blank/failed pages reported across all 5 sessions (`AI_AGENT_02` logged 11 initial 200s and 39 requests `< 400`; `AI_AGENT_04` logged `failedOrErrorReqs: []`).
- **Release / Version Visibly Displayed:** **None (5/5 agents).** No top-level application version string (`vX.Y.Z`) appears in the header, footer, or homepage. Only internal research/artifact identifiers appear: `Phase 8.6`, `9.2`, `9.3`, `9.3.1–9.3.3`, `9.4`, `12–21`, `indoor_ekf_fresnel_risk_v1`, `phase21_dataset_manifest_v1`, `random_forest v1.0.0` (inside `Recorded Replay`), and git commit `0e7a4d75` (on `#/research`).

---

### 2. Individual Profile Summaries

| Agent ID & Profile | Tasks (`T1–T5`) | Easiest / Most Confusing | Key Strengths Noted | Top Pain Points | SUS (Exact) |
|---|---|---|---|---|---:|
| **`AI_AGENT_01`**<br>Non-Technical College Student | `5 / 5 COMPLETED`<br>*(low stats comprehension on T4)* | Easiest: `#/indoor`, `#/`<br>Confusing: `#/research`, `#/uav` technical panels | Clear sim-only banner; `WHAT IS CSI?` box; `Sensing Pipeline Flow`; wall reflection `REFLECT_S`; 7-Act Demo | Heavy RF/ML/stats jargon; `-10.9 dB` drop at `0.0%` blockage risk; flattened `Jain Fairness` chart; `COUNTERFACTUA` clip; map overlaps; `100%` obstruction while `QUIET` | **37.5** |
| **`AI_AGENT_02`**<br>Engineering Student | `5 / 5 COMPLETED` | Easiest: `#/indoor`, `#/how-it-works`<br>Confusing: `#/uav` live inspector, specialist `#/research` stats | Scientific honesty; live 30-subcarrier plots; `DeterministicSafetyGate` & `LLM in Control Loop: FALSE`; zero HTTP/console errors | `#/research` `"0 outages"` caveat vs `Phase 15`/`20C` `128` outages; stale `Recorded Reason` & Act 7 `Tick 16`; `12.0` vs `12.7 dB` indoor drop; `DELAYED` at `59.1 dB`; table clip; missing `<h1>` | **50.0** |
| **`AI_AGENT_03`**<br>UAV & Wireless Enthusiast | `5 / 5 COMPLETED`<br>*(partial feature failures in 2 UAV modes)* | Easiest: `#/indoor`, `#/about`, `#/`<br>Confusing: `#/uav` | Honest anti-hype disclosures; domain separation; `REFLECT_S/N/W` + `cooldown_active` audit log; reproducible hashes (`0e7a4d75`) | `Live Twin Session` stuck `NOT_CREATED`; `Recorded Replay` disabled; `D3`→`D6` mixed timeline & inverted SNR x-axis; empty `—` columns on `#/research`; `~11 dB` offset hidden | **45.0**<br>*(prose: `50.0`)* |
| **`AI_AGENT_04`**<br>Software Developer | `5 / 5 COMPLETED` | Easiest: `#/`, `#/about`, 7-Act Demo once found<br>Confusing: `#/uav` live mode, `#/how-it-works` | Provenance & zero-GT isolation; blue/emerald domain styling; tablet responsiveness (`768×1024`); rich filters | `Indoor Research Results` opens `UAV Research` tab + keeps `Intelligence Systems` highlighted; `APPROVEDEXEC` clip; stale `Recorded Reason`; Act 5 `INVALID`+`SWITCH_LINK`; missing `<h1>`/`<main>` | **42.5** |
| **`AI_AGENT_05`**<br>Completely General Visitor | `5 / 5 COMPLETED`<br>*(heavy reliance on 7-Act Demo for T2)* | Easiest: `#/about`, top `#/`, `WHAT IS CSI?`, 7-Act Demo<br>Confusing: `#/research`, bottom `#/how-it-works`, default `Live Multi-UAV` | Exceptional transparency; domain separation; 7-Act narrative; `"WHAT IS CSI?"` card | Overwhelming jargon (`slot_expanded_hungarian_plus_bounded_swaps`); default `D6 Tick #6 INVALID`; `INTERACTIVE_GEOMETRIC_T` clip; `How It Works` highlight stuck on `#/about`; tiny dim CSI axis labels | **25.0** |

Source reports: [PHASE_19_AI_AGENT_01_NON_TECHNICAL_STUDENT.md](file:///c:/Mugi/Projects/Athersense/PHASE_19_AI_AGENT_01_NON_TECHNICAL_STUDENT.md), [PHASE_19_AI_AGENT_02_ENGINEERING_STUDENT.md](file:///c:/Mugi/Projects/Athersense/PHASE_19_AI_AGENT_02_ENGINEERING_STUDENT.md), [PHASE_19_AI_AGENT_03_UAV_WIRELESS_ENTHUSIAST.md](file:///c:/Mugi/Projects/Athersense/PHASE_19_AI_AGENT_03_UAV_WIRELESS_ENTHUSIAST.md), [PHASE_19_AI_AGENT_04_SOFTWARE_DEVELOPER.md](file:///c:/Mugi/Projects/Athersense/PHASE_19_AI_AGENT_04_SOFTWARE_DEVELOPER.md), [PHASE_19_AI_AGENT_05_GENERAL_VISITOR.md](file:///c:/Mugi/Projects/Athersense/PHASE_19_AI_AGENT_05_GENERAL_VISITOR.md).

---

### 3. Cross-Agent Recurring Problems (2+ Agents)

| Problem | Agents | Route(s) | Visible Evidence Cited |
|---|---:|---|---|
| **Unexplained ~11 dB live SNR prediction drop on `#/uav` `AI Predict`** | **5 / 5** (`01, 02, 03, 04, 05`) | `#/uav` | `29.42 → 18.48 dB` (`-10.9 dB`, `01/02`), `28.34 → 17.93 dB` (`-10.4 dB`, `03`), `30.00 → 18.37 dB` (`-11.6 dB`, `05`) and `-11.2 dB` in `D3` (`05`) displayed under `"Why Is This Link Expected to Degrade? CAUSAL EVIDENCE"` with `Blockage Risk (1s) 0.0–0.1%`, `Degradation Risk (1s) 1.1–1.2%`, and `"Direct geometric LoS is currently clear."` The ~11 dB Sionna-RT-vs-16-beam regressor scale offset is disclosed only on `#/research`. |
| **Overwhelming unexplained RF/ML/stats jargon & internal labels** | **5 / 5** (`01, 02, 03, 04, 05`) | `#/`, `#/uav`, `#/indoor`, `#/research` | Unexplained acronyms (`gNB`, `ISAC`, `EKF/CI`, `CSI` on `#/`, `OFDM`, `Brier`, `ECE`, `Holm p`, `Cohen's d`, `UT/UL`, `Causal ACI`, `PDR`) and leaked internal names (`Phase 8.6/9.3/9.4`, `indoor_wifi/`, `domain_calibration.py`, `/api/indoor/*`, `pytest / vitest`). |
| **2D map/floor-plan label collisions** | **5 / 5** (`01, 02, 03, 04, 05`) | `#/uav`, `#/indoor` | On `#/uav`, `UAV_01..04` and `FTRK_0001..0004` pile up in the center of the Munich map (white circle around `UAV_01` hits `F` in `FTRK_0001 (T)`, `01`); on `#/indoor`, `HUMAN_01 (GT)`, `ITRK_001 (C)`, and `DESK_BANK_A Wood (-4.5 dB)` overlap (`01`, `04`). |
| **Table clipping, badge truncation & tab wrapping** | **5 / 5** (`01, 02, 03, 04, 05`) | `#/uav`, `#/indoor` | `Fleet Allocation Table` clips `Approved` and `Gate / Exec` (`APPROVEDEXEC` concatenated, `02/03/04`); `COUNTERFACTUAL` clips as `COUNTERFACTUA` (`01`); `INTERACTIVE_GEOMETRIC_TWIN` clips as `INTERACTIVE_GEOMETRIC_T` (`05`); `Metrics & B/A` (`02/05`) and `Tracking & Stats` (`02/05`) wrap onto 2 lines; left sidebar clips `Single-Bounce Wall Reflections` at `1280×800` (`03/04/05`). |
| **API-only `0 RECORDS` empty state for Persisted Experiment Runs** | **5 / 5** (`01, 02, 03, 04, 05`) | `#/research` | `Stored Runs P16: 0` / `0 RECORDS` instructs visitors to call `POST /api/research/experiments` with no UI creation button (`04`) and looks like missing experiments to non-developers (`01`). |
| **No top-level application release version displayed** | **5 / 5** (`01, 02, 03, 04, 05`) | All routes | Zero `vX.Y.Z` string in header, footer, or homepage; only internal IDs (`phase21_dataset_manifest_v1`, `0e7a4d75`, `indoor_ekf_fresnel_risk_v1`, `random_forest v1.0.0`). |
| **Stale `Recorded Reason` in `Phase 9.4 7-Act Demo` (`Optimize` tab)** | **3 / 5** (`02, 04, 05`) | `#/uav` | Frozen on earlier `"Retained gNB_primary B05..."` (`02`) or `"Retained gNB_east B03..."` (`04`) text across Acts 2–7 even while the allocation table shows `CHANGE_BEAM` or `SWITCH_LINK` to `gNB_backup B4`. |
| **Missing semantic `<h1>` headings / `<main>` landmark** | **3 / 5** (`02, 03, 04`) | `#/uav`, `#/indoor` | `#/uav` lacks both `<h1>` and `<main>` (`03`, `04`); `#/indoor` lacks `<h1>` (`02`, `04`). |
| **Preset-switch state pollution (`D3` ↔ `D6`)** | **2 / 5** (`03, 05`) | `#/uav` | Mixed timeline events (`120 events` in `03`, `58 events` across `D6`+`D3` in `05`) and inverted SNR chart x-axis (`1.3s` left, `0.5s` right in `03`). |
| **Broken `Indoor Research Results` cross-link tab/nav state** | **2 / 5** (`04, 05`) | `#/indoor` → `#/research` | Clicking `Indoor Research Results` opens `#/research` on the **`UAV Research`** tab instead of **`Indoor Research`**; `04` also observed **`Intelligence Systems`** staying highlighted in top nav. |
| **Inconsistent Research link/button labels** | **2 / 5** (`01, 03`; noted by `04` prompt mismatch) | `#/`, `#/uav`, `#/indoor`, `#/research` | Same `#/research` destination labeled `Research & Validation`, `View Research & Validation`, `UAV Research Artifacts`, and `Indoor Research Results` (`Phase 12–21 Evidence & Runs` tab). |
| **Persistent unexplained `inter_uav_separation_below_threshold` flag** | **3 / 5** (`02, 03, 04`; also term listed by `05`) | `#/uav` | Shown on UAVs in Ticks #4–#6 (`02`) and Acts 2–7 even when `VALID` and LoS clear (`04`), without explaining threshold or impact. |
| **Act 7 tick mismatch in `Phase 9.4 7-Act Demo`** | **2 / 5** (`02, 03`) | `#/uav` | Act 7 narrative describes outage at `ticks 17–20` and recovery at `ticks 21–24`, yet clicking Act 7 lands on `Tick 16 / 24 · t = 4.00s`. |
| **Unexplained `Movement Detection: QUIET` during active blockage/CSI shifts** | **2 / 5** (`01, 04`) | `#/indoor` | `01`: `Obstruction Prob 100.0%` & `Persistent Blockage YES` while `Movement Detected: NO` / `3. Movement Detection (QUIET)` (stationary blocker); `04`: `QUIET` on inspected ticks despite `CSI Variation 0.30`. |
| **Default `#/uav` entry opens paused in confusing `D6` `INVALID` state** | **2 / 5** (`04, 05`) | `#/uav` | Opens paused at `Tick #5` (`04`) or `Tick #6` (`05`) of `D6_GNB_OUTAGE` with `UAV_01` `INVALID` (`Prediction marked invalid/unavailable`) and `MAINTAIN`. *(Note: `02` reported opening in `Live Multi-UAV` Ticks #4–#6 with all `MAINTAIN`, and `03` hit `D6` Tick #5 `REJECTED`.)* |
| **Ablation delta sign convention unexplained** | **2 / 5** (`02, 03`) | `#/research` | Rows such as `- ABL_NO_ML_PREDICTION` (`Δ Mean SNR -0.102`, `Δ Min SNR -0.484`, `Δ p95 Latency +82.33 ms`) do not state in prose whether negative means "worse than full system." |
| **`REGRESSED (CONTROLLER_FAILURE)` alarming wording** | **2 / 5** (`01, 05`) | `#/uav` | Appears during `D3_DYNAMIC_OBSTRUCTION` (`actual=27.6 dB vs cf=29.9 dB, gain -2.3 dB`); reads like a software crash to non-engineers (`01`). |

---

### 4. Single-Profile Unique Findings

| Finding | Caught By | Why That Profile Caught It | Visible Evidence |
|---|---|---|---|
| **Contradictory `"all reported indoor policies recorded 0 outages"` caveat vs `Phase 15`/`20C`** | `AI_AGENT_02` (Engineering Student) | Cross-checked quantitative claims across all three `#/research` tabs (`Indoor Research` vs `Phase 12–21 Evidence & Runs`). | Top `CRITICAL RESEARCH CAVEATS` banner states `"0 outages"` across all indoor policies, contradicting `Phase 15` (`STATIC: 128`) and `Phase 20C` (`STATIC: 128`, `SENSING_PRIORITY: 2`). |
| **`Live Twin Session` fails to create session & `Recorded Replay` controls disabled** | `AI_AGENT_03` (UAV & Wireless Enthusiast) | Mode-name prompt encouragement led Agent 03 to systematically open all 4 `#/uav` workspace modes. | `Load Interactive Geometric Twin` left `SESSION: NOT_CREATED` (`—` fields, `0 events`); `Start Replay`, `Reset`, and `Sionna RT Trajectories` combobox all `disabled`. |
| **Dual-scale `Fairness & Tick Latency` chart flattens `Jain Fairness`** | `AI_AGENT_01` (Non-Technical Student) | Opened `Metrics & B/A` visually as a newcomer trying to read the chart directly. | `Jain Fairness (0-1)` (`~0.99`) shares `-1` to `144` y-axis with `Tick Latency (ms)` (up to `144 ms`), flattening Fairness along the bottom. |
| **Transient disabled `Step +0.25s` during preset load (no spinner)** | `AI_AGENT_01` (Non-Technical Student) | Immediately clicked `Step +0.25s` after switching to `D3_DYNAMIC_OBSTRUCTION`. | Click failed with `element is disabled` while `Start` / `Step +0.25s` / `Reset` temporarily locked with no loading cue. |
| **Homepage narrow wrap (`-> VERIFY`) & unexpected mobile menu under `1280×800` HUD** | `AI_AGENT_01` (Non-Technical Student) | Observed viewport rendering anomalies across `568×770` and HUD `1280×800`. | `OPERATING PRINCIPLE` wrapped `-> VERIFY` onto line 2; mobile hamburger (`Open navigation menu`) rendered even while HUD reported `1280×800`. |
| **Loop order inconsistency (`#/` vs `#/how-it-works`)** | `AI_AGENT_02` (Engineering Student) | Compared architectural pipeline labels verbatim across pages. | `#/` states `PREDICT -> OPTIMIZE -> ADAPT -> VERIFY`; `#/how-it-works` states `Observe → Fuse → Predict → Optimize → Verify → Adapt`. |
| **Indoor math mismatch (`Expected Drop 12.0 dB` vs `12.7 dB`) & `DELAYED` at `59.1 dB`** | `AI_AGENT_02` (Engineering Student) | Audited displayed telemetry numbers for internal arithmetic consistency. | `DEV_CONF`: `"Current → Predicted SNR 49.9 → 37.2 dB"` (`12.7 dB` drop) vs `"Expected Drop 12.0 dB"`; `DEV_WS1`: `Packet Status: DELAYED` at `59.1 dB` SNR (`RSSI -32.4 dBm`, `Movement Detected: NO`). |
| **`"Live"` wording ambiguity vs simulation badge** | `AI_AGENT_02` (Engineering Student) | Scrutinized system status terminology (`BACKEND CONNECTED`, `WS LIVE`, `LIVE SNAPSHOT`). | `"Live Multi-UAV"` and `"WS LIVE"` beside `"HARDWARE NOT CONNECTED"` briefly prompted checking what was physically live. |
| **`ALTERNATIVE ROUTE SELECTED` wording implies multi-hop routing** | `AI_AGENT_03` (UAV & Wireless Enthusiast) | Brought RF/wireless handover terminology awareness to homepage diagram. | Homepage UAV diagram says `ALTERNATIVE ROUTE SELECTED: gNB_backup` rather than base-station handover (`association + beam selection`). |
| **Empty `—` columns on `#/research` tables** | `AI_AGENT_03` (UAV & Wireless Enthusiast) | Audited `Phase 9.4 Primary N=4` and `Controlled Ablations` column-by-column. | `Worst-UAV (dB)`, `Handovers`, and `Δ Worst-UAV (dB)` display only `—`. |
| **SafetyGate `cooldown_active` hidden from `SafetyGate & Execution` card** | `AI_AGENT_03` (UAV & Wireless Enthusiast) | Stepped through Tick 13 after a `2.75 s` `UNNECESSARY_SWITCH (-1.8 dB)`. | Rejection reason `[cooldown_active]` only surfaced in the lower audit table. |
| **Act 5 paradox (`INVALID` + `SWITCH_LINK` committed)** | `AI_AGENT_04` (Software Developer) | Cross-referenced `AI Predict` and `Optimize` panels on the exact same tick. | `AI Predict` showed `Confidence / Valid: 74.2% / INVALID` (`fallback/hold safety rules apply`) while `Optimize` committed `UAV_01 SWITCH_LINK` to `gNB_backup B4` (`APPROVEDEXEC`). |
| **Indoor `1 actor` → `2 confirmed` EKF tracks + `UNNECESSARY_SWITCH (-2.7 dB)`** | `AI_AGENT_04` (Software Developer) | Audited tracking cardinality against actor count in `CONFERENCE_ROOM`. | Tick 7 showed `1 actor` yet `2 confirmed` tracks and `LAPTOP_B` switched (`utility gain +6.27 dB, P_obs=1.00`, counterfactual `-2.7 dB`). |
| **Nested sidebar scrollbars on `#/uav` & `#/how-it-works` live dashes** | `AI_AGENT_04` (Software Developer) | Inspected layout scroll containers and snapshot values at `1440×900`. | Dual nested sidebar scrollbars inside outer scroll; `#/how-it-works` showed `Twin Proposed -> Approved: —` and `Twin Safety Approved: —` beside `4 / 4`. |
| **Top-bar highlight stuck on `How It Works` while visiting `#/about`** | `AI_AGENT_05` (Completely General Visitor) | Checked navigation state during top-bar exploration. | Teal active outline stayed on `How It Works` on `#/about`. |
| **Tiny dim CSI chart axis labels** | `AI_AGENT_05` (Completely General Visitor) | Inspected visual legibility of `#/indoor` plots as a layperson. | Axis ticks (`1511`, `1666`, `Subcarrier 1`) described as tiny and dim. |
| **`slot_expanded_hungarian_plus_bounded_swaps` raw algorithm string** | `AI_AGENT_05` (Completely General Visitor) | Encountered internal solver identifier in `#/uav` UI copy. | Unexplained snake_case solver name exposed verbatim. |
| **Badge truncation (`INTERACTIVE_GEOMETRIC_T`)** | `AI_AGENT_05` (Completely General Visitor) | Opened `Live Twin Session` sidebar. | `INTERACTIVE_GEOMETRIC_TWIN` clipped right edge as `INTERACTIVE_GEOMETRIC_T`. |
| **Faint active tab styling & scenario filter below fold** | `AI_AGENT_02` (Engineering Student) | Navigated `#/research` tabs and tried filtering scenarios. | Active tab indicator looked faint/ambiguous; `Filter UAV scenario` dropdown sits below the fold (`05` also noted filters below fold). |
| **Text concatenation of adjacent badges in accessibility/text reads** | `AI_AGENT_02` (Engineering Student) | Inspected rendered text structure on `#/`. | `PREDICTOPTIMIZEADAPTVERIFY`, `HARDWARE NOT CONNECTEDPHYSICAL VALIDATION NOT COMPLETED`. |

---

### 5. Technical Terminology & Acronym Barrier Analysis

| Category | Exact Terms Observed in UI | Who Struggled | Plain-Language Translation Needed |
|---|---|---|---|
| **Wireless / RF Core** | `28 GHZ URBAN`, `5 GHZ WI-FI CSI`, `SIMULATED RF`, `gNB` (`gNB_primary/backup/east`), `OFDM`, `30 SUBC` / `20 MHz OFDM`, `CSI Unwrapped Phase (rad)`, `RMS Delay Spread`, `RSSI -42.1 dBm`, `SNR (dB)`, `transient Fresnel shadowing`, `Co-Channel Interference`, `LoS/NLOS`, `Single-Bounce Specular Wall Reflections`, `B3/B4/B5/B12` | Non-technical (`01, 05`) severely; Eng/Dev (`02, 04`) partly (`CSI`, `gNB`, `Fresnel`, `OFDM`, `RMS Delay Spread`) | Short tooltips/glossary: e.g., `gNB` = 5G base-station tower; `CSI` = fine-grained Wi-Fi wave snapshot; `SNR` = signal strength above noise (higher = clearer); `LoS` = clear straight line; `B3/B4` = directional antenna beam IDs. |
| **Sensing, Tracking & Fusion** | `ISAC`, `GNSS/IMU`, `EKF/CI`, `Covariance Intersection`, `FTRK_0001 (TENTATIVE)/(T)/(C)`, `ITRK_001 (C)`, `GT`, `ZERO-GT CONTROL`, `EVAL_TRUTH_ISOLATED`, `radar=false`, `SIM_ISAC_ARRAY + CSI`, `auxiliary ranging detections`, `Clutter`, `Coasting`, `P_obs` | All 5 profiles (`01–05`) on `ISAC`, `EKF/CI`, `ZERO-GT`, `FTRK`/`ITRK` | Explain `(T)` = Tentative / `(C)` = Confirmed; `ZERO-GT` = system does not peek at hidden true positions; translate `"auxiliary ranging detections"` to `"a separate simulated distance sensor alongside Wi-Fi"` (`01`). |
| **ML, Statistics & Benchmarks** | `F1`, `ROC-AUC`, `Brier`, `ECE`, `MAE`, `RMSE`, `R²`, `P10 SNR`, `Jain Fairness`, `PDR`, `Wilcoxon p`, `Cohen's d`, `Holm-Bonferroni` / `p_holm`, `95% CI`, `Conformal 90% Cov (UT / UL)`, `Causal ACI`, `Abs-RF MAE (Intf)`, `Delta-Ridge MAE (Intf)`, `SNR_DELTA_1 FIXED`, `Zero Leakage`, `Pareto Frontier`, `HistGradientBoosting`, `CalibratedRandomForest`, `TemporalContextMLP`, `ABL_NO_*`, `ABL_UNACCELERATED`, `p50/p95/p99`, `RSS Close (MB)` | Non-technical (`01, 05`) almost total barrier; Technical (`02, 03, 04`) still lacked `UT/UL`, `ACI`, `Brier`, `ECE`, `Holm p`, `Cohen's d`, `PDR`, `Jain Fairness` formula | Add `↑ higher better / ↓ lower better` column cues, 1-sentence plain-English takeaway above every benchmark table, and compact glossary popovers for `Brier`, `ECE`, `ACI`, `UT/UL`, `Holm p`, `Cohen's d`. |
| **Control & Safety Internals** | `CounterfactualVerifier`, `CF Verified / Est. Helped`, `EXEC vs HELD`, `REGRESSED (CONTROLLER_FAILURE)`, `inter_uav_separation_below_threshold`, `hysteresis`, `dwell`, `cooldown`, `slot_expanded_hungarian_plus_bounded_swaps`, `LEGACY_REPLAY`, `Metrics & B/A` | `01, 05` struggled broadly; `02, 03, 04` struggled with `EXEC/HELD`, `inter_uav_separation_below_threshold`, `Metrics & B/A` | Expand `Metrics & B/A` to `Metrics & Before/After`; reword `REGRESSED (CONTROLLER_FAILURE)` to avoid implying a crash; explain `hysteresis`/`cooldown`/`inter_uav_separation_below_threshold`. |
| **Internal Project / Code Leaks** | `Phase 8.6`, `9.2`, `9.3`, `9.3.1–9.3.3`, `9.4`, `12–21`, `indoor_wifi/`, `domain_calibration.py`, `/api/indoor/*`, `POST /api/research/experiments`, `simulation/outputs/...json`, `pytest / vitest`, `SDR`, `Wi-Fi NIC`, `Sionna RT`, `device-free CSI-only localization` | All 5 profiles (`01–05`) | Replace internal phase/path names in visitor-facing headings with descriptive capability names; tuck API/file paths inside collapsible "Developer / Reproducibility Details" drawers. |

---

### 6. UAV Experience (`#/uav`) Usability Issues

1. **Broken/disabled secondary modes (`P0`, `AI_AGENT_03`):**
   - `Live Twin Session`: clicking `Load Interactive Geometric Twin` left `SESSION: NOT_CREATED`, all fields `—`, and `0 events`.
   - `Recorded Replay`: `Start Replay`, `Reset`, and `Sionna RT Trajectories` combobox were all `disabled`.
2. **Hidden ~11 dB live regressor scale offset (`P1`, 5/5 agents):**
   - Every profile saw `-10.4` to `-11.6 dB` predicted SNR drops under `"Why Is This Link Expected to Degrade? CAUSAL EVIDENCE"` with `Blockage Risk (1s) 0.0–0.1%` and clear LoS. Nothing inside `#/uav` mentions the ~11 dB Sionna-RT-vs-16-beam offset (only `#/research` discloses it).
3. **State synchronization & preset-switch bugs (`P1`, 4/5 agents):**
   - Stale `Recorded Reason` across `Phase 9.4 7-Act Demo` Acts 2–7 (`02, 04, 05`).
   - Act 7 narrative references `ticks 17–24`, but clicking Act 7 lands on `Tick 16 / 24` (`02, 03`).
   - Switching `D3` ↔ `D6` keeps old timeline rows (`120 events` / `58 events`) and inverts SNR chart x-axis (`1.3s` left, `0.5s` right) (`03, 05`).
   - Act 5 shows `INVALID` (`fallback/hold safety rules apply`) simultaneously with `SWITCH_LINK` (`APPROVEDEXEC`) (`04`).
   - Preset switch briefly disabled `Step +0.25s` without a loading indicator (`01`).
4. **Flattened dual-scale chart (`P1`, `AI_AGENT_01`):**
   - `Fairness & Tick Latency` plots `Jain Fairness (0-1)` (`~0.99`) and `Tick Latency (ms)` (`up to 144 ms`) on the same `-1` to `144` y-axis.
5. **Confusing default landing mode (`02, 04, 05`):**
   - Opens paused on `D6_GNB_OUTAGE` (`Tick #5/#6`) with `INVALID` prediction states (`04, 05`) or `MAINTAIN` across all UAVs (`02`). Visitors (`01, 04, 05`) strongly preferred the `Phase 9.4 7-Act Demo` narrative once they discovered it.
6. **Layout, truncation & canvas overlap (`P2`, 5/5 agents):**
   - `UAV_01..04` and `FTRK_*` labels pile up in the Munich map center (`01–05`); `gNB_east` sits near the right edge (`01`).
   - `Fleet Allocation Table` clips `Approved` and `Gate / Exec` (`APPROVEDEXEC`) (`02, 03, 04`).
   - `INTERACTIVE_GEOMETRIC_TWIN` clips as `INTERACTIVE_GEOMETRIC_T` (`05`).
   - `Metrics & B/A` wraps to 2 rows (`02, 05`).
   - Nested internal sidebar scrollbars inside outer scroll (`04`).
7. **Unexplained status labels (`01, 02, 03, 04, 05`):**
   - `REGRESSED (CONTROLLER_FAILURE)` sounds like a crash (`01, 05`); `inter_uav_separation_below_threshold` persists unexplained (`02, 03, 04`); `D6 Tick #5` shows `Prediction marked invalid/unavailable` without guidance (`03, 04, 05`).

---

### 7. Indoor Experience (`#/indoor`) Usability Issues

Overall, `#/indoor` was **rated easiest to understand** by Agents `01`, `02`, and `03` (and top-tier by `05`) thanks to its `"WHAT IS CSI? (SIMULATED)"` card, 5-step `Sensing Pipeline Flow`, and intuitive 2D room floor plan with specular wall reflections (`REFLECT_S/N/W`). Remaining issues:

1. **Broken cross-link navigation (`P1`, `04, 05`):**
   - `Indoor Research Results` navigates to `#/research` but opens the **`UAV Research`** tab instead of **`Indoor Research`**, and leaves **`Intelligence Systems`** highlighted in the top nav (`04`).
2. **Apparent state & math contradictions (`P2`, `01, 02, 04`):**
   - `Obstruction Prob 100.0%` & `Persistent Blockage YES` while `Movement Detected: NO` / `3. Movement Detection (QUIET)` — no label distinguishes **stationary blockage** from an empty room (`01, 02`).
   - `CSI Variation 0.30` while `Movement Detection` stayed `QUIET` (`04`).
   - `DEV_CONF`: `"Current → Predicted SNR 49.9 → 37.2 dB"` (`12.7 dB` drop) vs `"Expected Drop 12.0 dB"` (`02`).
   - `Packet Status: DELAYED` shown at `59.1 dB` SNR (`RSSI -32.4 dBm`, `Movement Detected: NO`) with no explanation (`02`).
   - `1 actor` yet `2 confirmed` EKF tracks, and `LAPTOP_B` executed `SWITCH_AP` (`utility gain +6.27 dB`) later scored `UNNECESSARY_SWITCH (-2.7 dB)` (`04`).
3. **Slow initial feedback on default scenario (`01, 05`):**
   - Default `Single-Person Crossing` stayed `0%` risk / `NO` movement for the first 8 steps (`2.00 s`, `01`); first step of `Sudden Blockage` also showed `0.00` CSI variation / `0%` risk (`05`).
4. **Layout, clipping, readability & canvas overlap (`P2`, 5/5 agents):**
   - `COUNTERFACTUAL` header clipped as `COUNTERFACTUA` in `AUDITABLE INDOOR DECISION & VERIFICATION LOG` (`01`).
   - Left sidebar clips `Single-Bounce Wall Reflections` at bottom edge of `1280×800` (`03, 04, 05`).
   - `Tracking & Stats` tab wraps to 2 lines (`02, 05`).
   - `HUMAN_01 (GT)`, `ITRK_001 (C)`, and `DESK_BANK_A Wood (-4.5 dB)` overlap on the 2D floor plan (`01, 04`).
   - Tiny dim CSI chart axis labels (`1511`, `1666`, `Subcarrier 1`) (`05`).
   - `SafetyGate` rejection reason (`cooldown_active`) is hidden in the lower audit table rather than shown in `SafetyGate & Execution` (`03`).
   - `Evaluated Candidate Configs` and audit table sit below the fold at `1280×800` (`03`).

---

### 8. Research Evidence (`#/research`) Interpretation Problems

1. **Direct Factual Caveat Contradiction (`P0`, `AI_AGENT_02`):**
   - The top `CRITICAL RESEARCH CAVEATS` banner states: *"Indoor closed-loop SNR improvements must not be described as outage prevention because **all reported indoor policies recorded 0 outages**."*
   - While true for the **baseline clean indoor benchmark** (`Indoor Research` tab), this **directly contradicts** the `Phase 12–21 Evidence & Runs` tab, where **`Phase 15`** reports `STATIC: 128` outage steps and **`Phase 20C`** reports `STATIC: 128` and `SENSING_PRIORITY: 2` outage steps (values also independently quoted by Agents `01`, `03`, and `05`).
   - *Fix:* Narrow the caveat wording to specify *"baseline indoor benchmark (`0` outages across all policies)"* vs *"adverse-regime benchmarks (`Phase 15` / `Phase 20C`, where `STATIC` recorded `128` outage steps)"*.
2. **Empty `—` Table Columns (`P2`, `AI_AGENT_03`):**
   - `Phase 9.4 Primary N=4 Policy Comparison` shows empty `—` values for `Worst-UAV (dB)` and `Handovers`, and `Controlled Ablations` shows empty `—` for `Δ Worst-UAV (dB)`.
3. **API-Only `0 RECORDS` Empty State (`P2`, 5/5 agents):**
   - `Persisted Experiment Runs` / `Stored Runs P16: 0` displays `0 RECORDS` and instructs visitors to use `POST /api/research/experiments`. Non-developers misread this as missing data (`01`), and developers noted no UI control exists to save a run (`04`).
4. **Heavy Statistical Density & Unexplained Directionality (`P1`, 5/5 agents):**
   - Visitors could read concrete headline numbers (`D8_COMBINED_ADVERSE`, `Phase 15`, `Phase 20A/20B`), and engineers appreciated the negative-result honesty (`COOPERATIVE_REACTIVE` near-tie, `Counterfactual Verifier` delta `0.000`, persistence beating `Delta-Ridge` on clean unseen rooms, `N=10` `258.64 ms` p95 vs `250 ms`).
   - However, non-technical visitors (`01, 05`) could not interpret `Brier`, `ECE`, `ROC-AUC`, `Holm p`, `Cohen's d`, `Causal ACI`, or `Conformal 90% Cov (UT / UL)` without intuition, plain-English takeaways, or `↑ / ↓` direction markers. Ablation delta signs (`- ABL_NO_ML_PREDICTION: -0.102 dB`) also lack prose explanation (`02, 03`).
5. **Minor Navigation & Styling Friction:**
   - Faint/ambiguous active tab styling (`02`), `Filter UAV scenario` dropdown placed below the fold (`02, 05`), and dense 9-column horizontal scroll tables (`01, 04, 05`).

---

### 9. Trust, Provenance, and Simulation-Disclosure Evaluation

#### What Worked Exceptionally Well (5/5 Agents)
- **100% unambiguous simulation-only disclosure:** Persistent banners (`SIMULATION MODE · SIMULATED RF ENVIRONMENT · SIMULATED CSI · HARDWARE NOT CONNECTED · PHYSICAL VALIDATION NOT COMPLETED`), footers, chart badges, `Real Hardware: FALSE`, `LLM in Control Loop: FALSE (DETERMINISTIC)`, and `#/about` (`Future Physical Validation Roadmap — NOT YET COMPLETED`).
- **Clear domain separation:** Every agent immediately distinguished 28 GHz urban UAV from 5 GHz indoor Wi-Fi CSI.
- **Anti-hype honesty:** Every agent independently noticed and praised disclosure of:
  - Indoor tracking **not** claiming pure device-free CSI-only localization (uses simulated auxiliary ranging detections; CSI-only movement FNR `38.99%`),
  - 2D-only indoor ray tracing,
  - `N=10` p95 latency (`258.64 ms`) slightly exceeding the `250 ms` target,
  - Baseline indoor `0` outages and near-ties with simpler baselines (`COOPERATIVE_REACTIVE` / `GREEDY_NON_COOP`),
  - Provenance hashes/commit IDs (`0e7a4d75`, `phase21_dataset_manifest_v1`).

#### Subtle Trust & Provenance Ambiguities
1. **Cross-page caveat contradiction (`02`):** `#/research` `"0 outages"` banner vs `Phase 15`/`20C` `128` outages can undermine trust if a reviewer spots the conflict.
2. **Hidden ~11 dB live UAV offset (`01–05`):** Seeing `-11 dB` predicted drops at `0.0%` blockage risk with no inline disclaimer makes the predictor look broken until reading `#/research`.
3. **`"Live"` labels beside `"HARDWARE NOT CONNECTED"` (`02`):** `WS LIVE`, `Live Multi-UAV`, and `LIVE SNAPSHOT` could momentarily suggest physical telemetry; consider `WS SIM` / `Live Sim (Multi-UAV)`.
4. **Homepage `"ALTERNATIVE ROUTE SELECTED"` (`03`):** Could imply multi-hop network routing rather than base-station handover.
5. **Missing release version string (`01–05`):** No top-level app version (`vX.Y.Z`) makes citing the audited build harder outside internal git/manifest IDs.

---

### 10. Navigation, Semantic Accessibility, and Responsiveness Problems

| Area | Issue | Viewport(s) Observed | Agent(s) |
|---|---|---|---|
| **Semantic HTML / Landmarks** | `#/uav` missing both `<h1>` and `<main>` landmark; `#/indoor` missing `<h1>` | `1280×800`, `1440×900` | `02, 03, 04` |
| **Adjacent Badge Concatenation** | Text reads concatenate adjacent badges (`PREDICTOPTIMIZEADAPTVERIFY`, `HARDWARE NOT CONNECTEDPHYSICAL VALIDATION NOT COMPLETED`, `APPROVEDEXEC`) | `1280×800`, `1440×900` | `02, 04` |
| **Active Nav / Tab Sync** | `Indoor Research Results` opens `#/research` on `UAV Research` tab + leaves `Intelligence Systems` highlighted (`04`); `How It Works` outline stays stuck on `#/about` (`05`); faint active tab styling on `#/research` (`02`) | `1280×800`, `1440×900` | `02, 04, 05` |
| **Desktop Wide (`1440×900`)** | `#/` all 3 CTAs above fold (clean). `#/uav` has nested sidebar scrollbars + clipped `Fleet Allocation Table` (`APPROVEDEXEC`) + overlapping labels. `#/indoor` clips bottom sidebar item. | `1440×900` | `04` |
| **Standard Laptop (`1280×800`)** | `#/uav`: `Fleet Allocation Table` clips `Approved`/`Gate / Exec`; `Metrics & B/A` wraps; `INTERACTIVE_GEOMETRIC_T` clips. `#/indoor`: left sidebar clips `Single-Bounce Wall Reflections`; `Tracking & Stats` wraps; `COUNTERFACTUA` clips; audit table below fold. **Note:** `AI_AGENT_01` saw unexpected mobile hamburger menu rendering even while HUD reported `1280×800`. | `1280×800` | `01, 02, 03, 05` |
| **Tablet (`768×1024`)** | `#/` collapses cleanly to hamburger, all 3 CTAs visible; `#/research` wraps cleanly with dense multi-metric cells. | `768×1024` | `04` |
| **Narrow Viewport (`568×770`)** | `OPERATING PRINCIPLE: PREDICT -> OPTIMIZE -> ADAPT -> VERIFY` wraps `-> VERIFY` awkwardly onto line 2. Narrow phone (`<400px`) was not tested. | `568×770` | `01` |

---

### 11. Prioritized Defect Register & Frontend/UX Remediation Plan

> **Strict Remediation Scope:** All recommendations below are scoped strictly to **frontend UI/UX, copy, layout, routing, and client-side state fixes** (plus diagnosing the UI trigger/binding for `Live Twin Session` / `Recorded Replay` without modifying frozen scientific artifacts, Phase 10.1 hashes, ML models, or backend scientific logic).

| ID | Sev | Category | Issue & Evidence | Agents | Concrete Remediation Action (Frontend / UX Scoped) |
|---|---|---|---|---:|---|
| **`F-01`** | **P0** | Scientific Accuracy / Copy | Contradictory `"all reported indoor policies recorded 0 outages"` caveat on `#/research` vs `Phase 15` (`STATIC: 128`) & `Phase 20C` (`STATIC: 128`, `SENSING_PRIORITY: 2`). | `02` *(numbers also read by `01,03,05`)* | Update the caveat copy on `#/research` to explicitly distinguish the **baseline indoor benchmark** (`0` outages across all policies) from the **adverse-regime benchmarks (`Phase 15` / `Phase 20C`)**, where `STATIC` recorded `128` outage steps. Keep frozen JSON/artifact data untouched. |
| **`F-02`** | **P0** | Broken Secondary UAV Modes | `#/uav` `Live Twin Session` (`Load Interactive Geometric Twin` → `SESSION: NOT_CREATED`, `—`, `0 events`) and `Recorded Replay` (`Start Replay`, `Reset`, trajectory combobox all `disabled`). | `03` | Audit frontend session-creation API request/state binding and replay asset-availability guard; show an explicit status/error message (e.g., loading, missing local replay file, or API failure) instead of silent `NOT_CREATED` / unexplained disabled controls. Do **not** alter backend scientific logic. |
| **`F-03`** | **P1** | Misleading Prediction UI | `#/uav` `AI Predict` shows `-10.4` to `-11.6 dB` drop under `"Why Is This Link Expected to Degrade?"` at `0.0–0.1%` blockage risk with clear LoS; ~11 dB Sionna-vs-16-beam offset only appears on `#/research`. | `01–05` (5/5) | Add an **inline calibration-offset notice** directly inside `#/uav` `AI Predict` explaining the ~11 dB regressor scale offset, and suppress or reword `"Why Is This Link Expected to Degrade?"` when `Blockage Risk < 5%` and LoS is clear. |
| **`F-04`** | **P1** | State Sync & Preset Switching | Stale `Recorded Reason` in `Phase 9.4 7-Act Demo` (`Optimize` tab); Act 7 lands at `Tick 16` describing `ticks 17–24`; `D3`↔`D6` switch mixes timeline rows (`58`/`120 events`) and inverts SNR chart x-axis (`1.3s` left, `0.5s` right); Act 5 `INVALID` + `SWITCH_LINK` shown together. | `02–05` (4/5) | Bind `Recorded Reason` to the active tick record; jump Act 7 to `Tick 17+` (or show clear `"Press Play"` cue); **reset timeline buffer & chart series on preset/mode switch** and sort chart x-axis ascending; add explicit fallback rationale when `INVALID` overlaps an executed action. |
| **`F-05`** | **P1** | Comprehension / Jargon | Heavy unexplained RF/ML/stats acronyms & internal names (`Phase 8.6/9.3/9.4`, `indoor_wifi/`, `slot_expanded_hungarian_plus_bounded_swaps`, `Brier`, `ECE`, `ACI`, `UT/UL`, `Holm p`, `Cohen's d`, `gNB`, `CSI`, `ISAC`, `EKF/CI`). | `01–05` (5/5) | Add compact inline tooltips + a collapsible plain-English Glossary across routes; add `1`-sentence takeaways and `↑ higher / ↓ lower is better` markers above `#/research` tables; replace leaked directory/phase/solver names with descriptive labels in primary UI copy (keep technical IDs in collapsible details). |
| **`F-06`** | **P1** | Broken Navigation / Active State | `Indoor Research Results` button on `#/indoor` opens `#/research` on **`UAV Research`** tab and leaves **`Intelligence Systems`** highlighted; `How It Works` outline stuck on `#/about`. | `04, 05` (2/5) | Pass tab query/hash parameter (e.g., `#/research?tab=indoor`) from `Indoor Research Results` and `UAV Research Artifacts`; drive navbar active-item styling directly from the current hash route; standardize Research button labels. |
| **`F-07`** | **P1** | Data Visualization | `Fairness & Tick Latency` chart on `#/uav` `Metrics & B/A` plots `Jain Fairness (0-1)` (`~0.99`) and `Tick Latency (ms)` (up to `144 ms`) on the same `-1` to `144` y-axis, flattening Fairness. | `01` | Split into **two separate charts** or add a **dual y-axis** (`0–1` left for Fairness, `0–max ms` right for Latency). |
| **`F-08`** | **P2** | Layout / Clipping / Wrapping | `Fleet Allocation Table` clips `Approved`/`Gate / Exec` (`APPROVEDEXEC`); `COUNTERFACTUAL` clips as `COUNTERFACTUA`; `INTERACTIVE_GEOMETRIC_TWIN` clips as `INTERACTIVE_GEOMETRIC_T`; `Metrics & B/A` and `Tracking & Stats` wrap to 2 rows; left sidebar clips `Single-Bounce Wall Reflections` at `1280×800`; nested sidebar scrollbars on `#/uav`; unexpected mobile menu under `1280×800` HUD; narrow `-> VERIFY` wrap (`568×770`). | `01–05` (5/5) | Enable clean horizontal scroll/responsive column spacing (and separator spacing between `APPROVED` and `EXEC`), widen badge/tab containers (`whitespace-nowrap` with shorter labels like `Metrics` or scrollable tabs), compact sidebar padding, remove nested inner scrollbars where avoidable, and audit responsive breakpoint CSS. |
| **`F-09`** | **P2** | 2D Canvas Readability | `UAV_01..04` / `FTRK_*` labels collide in Munich map center; `HUMAN_01 (GT)` / `ITRK_001 (C)` / `DESK_BANK_A` overlap on `#/indoor`; tiny dim CSI axis labels. | `01–05` (5/5) | Add deterministic label collision offsets/leader lines (or toggleable secondary track labels) on both 2D canvases; increase font size and contrast of CSI plot axis ticks. |
| **`F-10`** | **P2** | Status Clarity / Minor Math Display | Indoor: `Obstruction 100%` while `Movement: QUIET` (stationary blocker); `Expected Drop 12.0 dB` vs `49.9→37.2 dB` (`12.7 dB`); `Packet Status: DELAYED` at `59.1 dB`; `cooldown_active` hidden in lower table; `1 actor` vs `2 confirmed` tracks. UAV: `REGRESSED (CONTROLLER_FAILURE)` alarming; `inter_uav_separation_below_threshold` unexplained; disabled `Step` lacked spinner. `#/how-it-works`: `Verify→Adapt` vs `#/` `ADAPT→VERIFY`; unexplained `—` snapshot dashes. | `01, 02, 03, 04, 05` | Distinguish **`Stationary Blockage`** from **`Quiet / Empty`**; verify frontend rounding/label source for `Expected Drop` vs delta; add concise tooltip for `DELAYED` and `inter_uav_separation_below_threshold`; surface `SafetyGate` rejection reason directly in the `SafetyGate & Execution` card; reword `REGRESSED (CONTROLLER_FAILURE)` to non-crash phrasing (e.g., `Counterfactual Worse Than Hold`); unify pipeline stage order between `#/` and `#/how-it-works`; add brief loading indicator on preset switch. |
| **`F-11`** | **P2** | Accessibility / Semantic HTML | Missing `<h1>` on `#/uav` and `#/indoor`; missing `<main>` landmark on `#/uav`; adjacent badge text concatenation (`PREDICTOPTIMIZEADAPTVERIFY`, `APPROVEDEXEC`). | `02, 03, 04` | Wrap main view content in `<main>`, add visually clean `<h1>` headings on `#/uav` and `#/indoor`, and add whitespace/separators or `aria-label` attributes between adjacent badges. |
| **`F-12`** | **P2** | Empty States / Columns | `#/research` shows empty `—` columns (`Worst-UAV (dB)`, `Handovers`, `Δ Worst-UAV (dB)`) and API-only `Stored Runs P16: 0` (`POST /api/research/experiments`). | `01–05` (5/5) | Hide or explain columns with no data in the frozen schema (tooltip: *"Not recorded in Phase 9.4 artifact"*); reframe `0 RECORDS` as `"No local runs saved yet"` and collapse `POST /api/research/experiments` inside a `"Developer API"` disclosure. |
| **`F-13`** | **P3** | Metadata / Trust Polish | No top-level release version string; `"Live"` / `WS LIVE` wording beside `"SIMULATION MODE"`; inconsistent Research button labels; `"ALTERNATIVE ROUTE SELECTED"` on `#/`. | `01–05` (5/5) | Display a top-level release/build version badge in the footer (referencing commit `0e7a4d75` + UI version), consider `"WS SIM"` / `"Live Sim (Multi-UAV)"`, unify Research CTA labels, and rename `"Alternative Route Selected"` to `"Alternative Base Station Selected"`. Also consider spotlighting the guided **`Phase 9.4 7-Act Demo`** as the recommended first-time `#/uav` entry point (`01, 04, 05`). |

#### Recommended Remediation Sequence
1. **Immediate (Before Human Testing):** Fix `F-01` (caveat wording contradiction), `F-02` (`Live Twin Session` & `Recorded Replay` init/disabled state), `F-03` (inline ~11 dB `#/uav` disclosure), `F-04` (stale `Recorded Reason`, preset-switch reset, inverted SNR axis, Act 7 tick), `F-06` (`Indoor Research Results` tab/nav routing), and `F-07` (`Jain Fairness` chart scale).
2. **Pre-Release UX Polish:** Resolve `F-08` (clipping/wrapping/breakpoints), `F-09` (2D label collisions + CSI tick legibility), `F-10` (stationary-blockage & status wording + loading cue), `F-11` (`<h1>`/`<main>` landmarks), and `F-12` (empty columns & `0 RECORDS` wording).
3. **Final Onboarding & Release Metadata:** Ship `F-05` (glossary, tooltips, plain-English takeaways, `↑/↓` indicators) and `F-13` (release version footer, `"Live Sim"` clarity, consistent nav labels). Re-run a quick automated/AI smoke check after rebuilding `dashboard/dist`, **then** recruit external human participants for the real Phase 19 study.

---

### 12. Honest Methodology Limitations & Human-Testing Protection Statement

#### Methodology Limitations
- **AI Simulation ≠ Human Cognition:** AI browser evaluators systematically read DOM text, cross-check numbers faster than typical first-time visitors, and do not experience genuine human eye-tracking friction, cognitive fatigue, impatience, or real-world spatial intuition.
- **Unmeasurable Human Metrics:** All `25 / 25` task times are `NOT_MEASURABLE`; true task-completion duration, hesitation, abandonment, and help-seeking behavior can only come from human sessions.
- **Minor Prompt Asymmetry:** Agent 03's prompt parenthetically listed the 4 `#/uav` mode labels to encourage checking secondary modes; Agents 01, 02, 04, and 05 had zero mode-name hints. (Notably, that asymmetry is also what uncovered `F-02` in `Live Twin Session` and `Recorded Replay`.)
- **Coverage & Scope Gaps:** Read-only evaluation—none of the 5 agents invoked `POST /api/research/experiments`, stepped every UAV (`9`) × Indoor (`8`) scenario to completion, or executed full 24–79 tick real-time playback. Narrow smartphone viewports (`<400px`) were not tested, and hover-only tooltips (if present) were not systematically probed. Agent 01 experienced unexpected narrow menu rendering while HUD reported `1280×800`, limiting its desktop-width verification.
- **No Source / Model Access:** By strict blind-audit protocol, no frontend/backend source code, ML models, or project documentation were inspected when writing this synthesis. Root causes of `F-02`, `F-04`, and `F-10` must be confirmed by engineers during remediation.

#### Human-Testing Protection Statement
> **Zero records from this AI-simulated audit may be merged into real human participant evidence.**
> - `PHASE_19_PARTICIPANT_LOG.csv` and `PHASE_19_TASK_RESULTS.csv` were **NOT** modified and remain reserved exclusively for consented, external human participants.
> - None of the five original AI agent reports (`PHASE_19_AI_AGENT_01_*.md` through `PHASE_19_AI_AGENT_05_*.md`) were modified.
> - All AI records remain strictly isolated in `PHASE_19_AI_AGENT_PARTICIPANT_LOG.csv`, `PHASE_19_AI_AGENT_TASK_RESULTS.csv`, `PHASE_19_AI_AGENT_FINDINGS.json`, and this synthesis report.
> - Final Phase 19 acceptance remains **`PHASE 19 HUMAN USABILITY: PENDING`** and **`OVERALL RESEARCH RELEASE: PARTIAL PASS`** until real external human usability testing is completed.

---

## Section 2 — Remediation & Verification Report
*Source file:* PHASE_19_AI_USABILITY_REMEDIATION_REPORT.md (79 lines, 11,932 bytes)

## PHASE 19 — AI Usability Remediation & Verification Report

> **EVALUATION TYPE: AI-SIMULATED BLIND USABILITY AUDIT — NOT A HUMAN PARTICIPANT STUDY**
>
> All remediations below respond exclusively to defects verified by the five isolated AI-simulated blind evaluators and synthesized in `PHASE_19_AI_USABILITY_SYNTHESIS_REPORT.md`. AI-simulated findings do **not** satisfy the external human participant requirement.

---

### 1. Status & Scope Summary

| Gate | Verdict |
|---|---|
| `AI USABILITY AUDIT` | **`COMPLETED`** (5 isolated browser agents, 25/25 tasks completed) |
| `PHASE 19 HUMAN USABILITY` | **`PENDING`** (0 genuine external human participants recorded; `PHASE_19_PARTICIPANT_LOG.csv` & `PHASE_19_TASK_RESULTS.csv` untouched) |
| `OVERALL RESEARCH RELEASE` | **`PARTIAL PASS`** |

- **Scope:** Strictly frontend UI/copy/navigation/visualization/accessibility fixes inside `dashboard/`.
- **Backend scientific logic modified:** **None.**
- **Frozen scientific artifacts modified:** **None** (`64 / 64` SHA-256 hashes in `PHASE_12_BASELINE_MANIFEST.json` matched with `0` mismatches and `0` missing).

---

### 2. Before-and-After Evidence for Fixed Issues

| Defect ID | Severity | File(s) Modified | Before (Blind Audit Observation) | After (Verified Post-Remediation) | Status |
|---|---|---|---|---|---|
| `F-01` | P0 | `ResearchValidationPage.tsx` | Top caveat banner stated `"all reported indoor policies recorded 0 outages"`, directly contradicting `Phase 15` (`STATIC: 128`) and `Phase 20C` (`STATIC: 128`, `SENSING_PRIORITY: 2`). | Caveat accurately distinguishes **baseline** indoor (`0` outages across all policies) from harder **adverse-regime** `Phase 15` & `Phase 20C` stress tests (`STATIC: 128`, `SENSING_PRIORITY: 2`, `FULL_INDOOR_AETHERSENSE: 0`). Indoor KPI card also notes baseline vs adverse. | **FIXED & VERIFIED** |
| `F-02` | P0 | `SimulationsPage.tsx`, `useAetherSenseBackend.ts` | Clicking `Load Interactive Geometric Twin` left `SESSION: NOT_CREATED` (all `—`) and `Recorded Replay` controls disabled with no loading cue; backend `/api/twin/reset` returned `200 OK` and `INITIALIZED` state starts with `null` estimates until tick 1. | Added visible `UPDATING...` status badge while `busy`, safe `refreshNow()` fallback if `snapshot` is null on twin patch, and inline tip on `LIVE_TWIN` (`t = 0.00 s`): `"Session ready at t = 0.00 s. Press Start or Step above to populate link & prediction readouts."` Verified `SESSION: INITIALIZED` in post-remediation browser check. | **FIXED & VERIFIED** *(note: `Recorded Replay` live step playback still requires manual user click)* |
| `F-03` | P1 | `formatting.ts`, `IntelligenceInspector.tsx` | All `5/5` agents saw `-10.4` to `-11.6 dB` predicted SNR drops under `"Why Is This Link Expected to Degrade?"` at `0.0%` blockage risk and clear LoS; ~11 dB Sionna-vs-16-beam offset was hidden on `#/research`. | Added inline amber **`Scale Note (~11 dB offset)`** inside `#/uav` `AI Predict`; separated genuine risk from clear-geometry scale-offset gap in `buildPredictionExplanation()`; dynamic card heading switches to **`Forecast Evidence & Interpretation`** when risk is low/clear. | **FIXED & VERIFIED** |
| `F-04` | P1 | `SimulationsPage.tsx`, `IntelligenceInspector.tsx` | Stale `Recorded Reason` persisted across `Phase 9.4 7-Act Demo` Acts 2–7; switching `D3`↔`D6` mixed timeline rows (`58`/`120`) and inverted SNR chart x-axis; Act 7 landed at Tick 16 describing ticks 17–24. | Scoped `Recorded Reason` strictly to `isMulti` (never rendered in `GUIDED_DEMO`); cleared `LIVE_MULTI` history/timeline buffers and `lastRecordedSeqRef` on preset switch and `Reset` (verified `0 events` on `D3` → `D1`); updated Act 7 narrative to clarify Tick 16 precedes ticks 17–20 outage & 21–24 recovery. | **FIXED & VERIFIED** |
| `F-05` | P1 | `HomePage.tsx`, `ResearchValidationPage.tsx`, `HowItWorksPage.tsx`, `IndoorIntelligencePage.tsx` | Heavy unexplained jargon (`RF`, `CSI`, `gNB`, `EKF/CI`, `OFDM`, `Brier`, `ECE`, `Holm p`, `ACI`, `UT/UL`) and leaked internal labels (`indoor_wifi/`, `Phase 8.6/9.3`). | Added collapsible plain-English glossaries on `#/` (`RF`, `SNR`, `gNB`, `CSI`, `EKF/CI`, `SafetyGate`) and `#/research` (`PLAIN-ENGLISH METRIC GUIDE` with ↑/↓ direction cues); replaced homepage `indoor_wifi/` → `Independent Indoor Pipeline` and Phase labels with descriptive wording; clarified `—` and ablation delta signs on `#/research`. | **FIXED & VERIFIED** |
| `F-06` | P1 | `App.tsx`, `IndoorIntelligencePage.tsx`, `ResearchValidationPage.tsx`, `index.css` | `Indoor Research Results` button navigated to `#/research` on the **`UAV Research`** tab with `Intelligence Systems` still highlighted. | Implemented hash query routing (`#/research?tab=indoor` / `tab=uav`), updated `IndoorIntelligencePage` CTA to `Indoor Research & Benchmarks` (`tab=indoor`), and verified `aria-selected="true"` on Indoor tab + `Research & Validation` active in top navbar. Sharpened active tab contrast in `index.css`. | **FIXED & VERIFIED** |
| `F-07` | P1 | `IntelligenceInspector.tsx` | `Jain Fairness (0-1)` (~0.99) and `Tick Latency (ms)` (up to 144 ms) shared a single `-1..144` y-axis, flattening Fairness into an unreadable line. | Split into two separate charts: **`Jain Fairness (0–1)`** (`minY: 0, maxY: 1.05`) and **`Tick Latency (ms)`** (`minY: 0`). Verified 3 separate SVGs in `Before/After`. | **FIXED & VERIFIED** |
| `F-08` | P2 | `IntelligenceInspector.tsx`, `SimulationsPage.tsx`, `IndoorIntelligencePage.tsx`, `index.css` | Concatenated `APPROVEDEXEC`, clipped `INTERACTIVE_GEOMETRIC_T`, clipped `COUNTERFACTUA` header, and wrapped inspector tabs. | Separated `APPROVED` / `EXEC` badges via flex gap; wrapped `Twin Session Controls` header so `INTERACTIVE_GEOMETRIC_TWIN` displays cleanly unclipped; compacted Indoor audit table (`COUNTERFACTUAL` completely unclipped at `1440×900`); widened right column at `1280px` and compacted `.panel-tab`. *(Minor remaining scroll clip on `#/uav` `Optimize` noted below.)* | **MOSTLY FIXED & VERIFIED** |
| `F-09` | P2 | `Canvas2DViewport.tsx`, `IndoorRoomCanvas.tsx`, `CsiWaveformChart.tsx` | Overlapping `UAV_01..04`/`FTRK_*` labels on `#/uav`; overlapping `HUMAN_01`/`ITRK_001` on `#/indoor`; dim `8px` `#64748b` CSI chart axis ticks. | Added greedy screen-space bounding-box label collision avoidance + dark pill backdrops in `Canvas2DViewport.tsx`; added dark text stroke outline (`paintOrder="stroke"`) in `IndoorRoomCanvas.tsx`; brightened CSI chart axis ticks to `#94a3b8` / `9.5px`. | **FIXED & VERIFIED** |
| `F-10` | P2 | `IndoorIntelligencePage.tsx`, `IntelligenceInspector.tsx`, `HowItWorksPage.tsx` | Ambiguous `QUIET` during stationary blockage, unexplained `Packet Status: DELAYED`, unexplained `12.0` vs `12.7 dB`, missing `(C)/(T)` legend, cryptic `Metrics & B/A`, loop order wording difference. | Added `QUIET · STATIONARY BLOCKER` state in pipeline flow, tooltips for `Packet Status: DELAYED` and `Expected Drop`, `(C) Conf · (T) Tent` hint, renamed tab to **`Before/After`**, clarified `—` on `#/how-it-works` live snapshot, and aligned loop phrasing. | **FIXED & VERIFIED** |
| `F-11` | P2 | `SimulationsPage.tsx`, `IndoorIntelligencePage.tsx` | `#/uav` lacked `<h1>` and `<main>`; `#/indoor` lacked `<h1>`. | Added semantic `<main>` and `<h1>` (`2D DIGITAL TWIN WORKSPACE`) on `#/uav`, and semantic `<h1>` (`INDOOR 5 GHZ WI-FI CSI · SIMULATION MODE`) on `#/indoor`. | **FIXED & VERIFIED** |
| `F-12` | P2 | `ResearchValidationPage.tsx` | Empty `—` columns and API-only `0 RECORDS` copy on `#/research`. | Explained `—` cells (not emitted by frozen summary table) and softened `Persisted Experiment Runs` empty state to explain static benchmarks are loaded from saved files while custom runs are API-submitted. | **FIXED & VERIFIED** |
| `F-13` | P3 | `App.tsx`, `TopNav.tsx`, `Hero2DNetworkPreview.tsx`, `index.html` | No release version displayed; `WS LIVE` wording; `ALTERNATIVE ROUTE SELECTED` wording; `/favicon.ico` 404 on every load. | Added **`v1.0.0`** to persistent footer, relabeled `WS LIVE` → **`WS SIM STREAM`**, relabeled `ALTERNATIVE ROUTE SELECTED` → **`HANDOVER SELECTED: gNB_backup`**, and added inline SVG data-URI favicon (0 `/favicon.ico` 404s during navigation). | **FIXED & VERIFIED** |

---

### 3. Automated & Browser Verification Results

#### Frontend Quality Gates (`dashboard/`)
- **TypeScript (`npm run typecheck` / `tsc --noEmit`):** **PASS** (exit code `0`, 0 errors).
- **ESLint (`npm run lint` / `eslint src`):** **PASS** (exit code `0`, 0 errors, 0 warnings).
- **Unit Tests (`npm test` / `vitest run`):** **PASS** — `5` test files passed, **`13 / 13` tests passed** (7.25 s).
  - `src/test/formatting.test.ts` (4 tests)
  - `src/test/IndoorPage.test.tsx` (2 tests)
  - `src/test/NegativeCases.test.tsx` (3 tests)
  - `src/test/SimulationsPage.test.tsx` (1 test — updated tab assertion `"Metrics & B/A"` → `"Before/After"`)
  - `src/test/App.test.tsx` (3 tests)
- **Production Build (`npm run build`):** **PASS** — `dist/index.html` (1.97 kB), `dist/assets/index-Btp98EmW.css` (15.00 kB), `dist/assets/index-BVvcpr2i.js` (480.22 kB), built in 6.40 s.
- **Backend Regression Tests:** Not required (0 backend files modified).

#### Post-Remediation Browser Verification (`http://127.0.0.1:8000/`)
- **Host-verified origin:** `http://127.0.0.1:8000` (blocked origins: `none`).
- **Screenshot evidence:** `browser_evidence/fd9f737c-ee79-42c8-8e10-c4ea84a5bcce/final_step_55.png`.
- **Console errors:** `0` across all 4 routes (`#/`, `#/uav`, `#/indoor`, `#/research`).
- **HTTP ≥ 400 errors during normal navigation:** `0` (inline SVG favicon eliminated automatic `/favicon.ico` 404 requests).
- **Desktop `1440×900`:** All fixes verified **PASS** (footer `v1.0.0`, plain-English glossaries, `HANDOVER SELECTED`, `WS SIM STREAM`, `<h1>`/`<main>`, inline ~11 dB scale note, separate `Jain Fairness` & `Tick Latency` charts, cleared timeline on preset change, `INITIALIZED` tip + unclipped `INTERACTIVE_GEOMETRIC_TWIN`, `#/research?tab=indoor` deep-link + nav highlight, unclipped `COUNTERFACTUAL`, corrected outage caveat).
- **Tablet `768×1024`:** Hamburger drawer toggles cleanly (`aria-expanded`), vertical stacking clean across all 4 routes, **`0` page-level horizontal overflow** (`body` width `752.8px <= 768px`).

---

### 4. Remaining Minor Issues (Disclosed Honestly)
1. **`#/uav` `Optimize` tab horizontal scroll at `1440×900`:** Inside the `380px` desktop inspector panel (`315.2px` inner scroll box), the 5-column `Fleet Allocation Table` (`383.9px` wide in Act 5) still requires scrolling horizontally to see the full right edge of the `APPROVED` / `EXEC` badges (appears as `APPR` at `scrollLeft = 0`).
2. **`#/uav` table wrapper class consistency:** `Fleet Allocation` and `Auditable Timeline` use inline `overflow-x: auto` wrappers rather than `.table-scroll` (no page-level overflow occurs at `768×1024`).
3. **Direct `/favicon.ico` GET request:** Still returns FastAPI `404 {"detail":"Not Found"}` if requested directly by URL (normal browser loads use the inline SVG `<link rel="icon">` with 0 404s).
4. **Full `Recorded Replay` automation & `Persisted Experiment Runs` UI creation:** Not modified in this frontend-only remediation pass.
5. **External Human Usability Testing (`PHASE_19_PARTICIPANT_LOG.csv`, `PHASE_19_TASK_RESULTS.csv`):** Still **`PENDING`** (`0` genuine external human participants).

---

### 5. Frozen Artifact Integrity & Human Data Protection
- **`PHASE_12_BASELINE_MANIFEST.json` SHA-256 verification:** `TOTAL=64`, **`MATCHED=64`**, `MISMATCHES=0`, `MISSING=0`.
- **`PHASE_19_PARTICIPANT_LOG.csv` & `PHASE_19_TASK_RESULTS.csv`:** Confirmed untouched (`git diff --name-only` returned empty).
- **AI-simulated data files stored separately:** `PHASE_19_AI_AGENT_PARTICIPANT_LOG.csv`, `PHASE_19_AI_AGENT_TASK_RESULTS.csv`, `PHASE_19_AI_AGENT_FINDINGS.json`.

---

## Section 3 — Blind Evaluator 01: Non-Technical College Student
*Source file:* PHASE_19_AI_AGENT_01_NON_TECHNICAL_STUDENT.md (175 lines, 20,175 bytes)

## PHASE 19 — AI Agent 01 Blind Usability Evaluation Report

> **EVALUATION TYPE: AI-SIMULATED BLIND USABILITY AUDIT — NOT A HUMAN PARTICIPANT STUDY**
>
> Findings in this report are generated by an isolated AI-based browser evaluator simulating a first-time visitor profile. They must NOT be entered into real human participant records (`PHASE_19_PARTICIPANT_LOG.csv`, `PHASE_19_TASK_RESULTS.csv`) and do NOT satisfy the external human participant acceptance requirement.

---

### 1. Metadata & Testing Conditions
- **Agent ID:** `AI_AGENT_01`
- **Assigned Profile:** Non-Technical College Student (undergraduate, no specialist knowledge of wireless networking, RF, or AetherSense)
- **Target URL:** `http://127.0.0.1:8000/`
- **Execution Mode:** Fresh, isolated browser subagent session executed first with zero prior context.
  - **Subagent ID:** `0a009fda-25bd-4eb8-9a81-c52a785ac799`
  - **Host-Verified Origin:** `http://127.0.0.1:8000` (blocked origins: `none`)
  - **Host-Verified Screenshot:** `browser_evidence/0a009fda-25bd-4eb8-9a81-c52a785ac799/final_step_54.png`
- **Server Startup Note:** AetherSense was not running when the evaluation began and was started via `run_aethersense.py serve --host 127.0.0.1 --port 8000` (using existing `dashboard/dist/index.html` built 2026-12-22).
- **Release / Version Visibly Displayed:** **None visibly displayed.** No software release/version string appears in the header, footer, or homepage. Only internal research identifiers appear (`Phase 8.6`, `Phase 9.3`, `Phase 9.4`, `Phase 12–21`, `indoor_ekf_fresnel_risk_v1`, `phase21_dataset_manifest_v1`, git commit `0e7a4d75` on `#/research`).
- **HTTP / Console / Loading Errors:**
  - Initial navigation to `http://127.0.0.1:8000/` returned **HTTP 200 OK**.
  - Header consistently showed `BACKEND CONNECTED` (and `BACKEND CONNECTED · WS LIVE` on `#/uav`).
  - No console errors or blank/failed pages were observed.
  - Transient UI friction on `#/uav`: switching `Scenario Presets` to `D3_DYNAMIC_OBSTRUCTION` temporarily disabled `Start` / `Step +0.25s` / `Reset` without a clear loading indicator, causing an immediate click on `Step +0.25s` to fail (`element is disabled`).

---

### 2. Route & Navigation Check

| Route | Exact Visible Nav / Button Label(s) | URL Reached | Load Status | Navigation Issues / Friction |
|---|---|---|---|---|
| `#/` | `Home`, `AetherSense Home` (`AETHERSENSE` logo button) | `http://127.0.0.1:8000/#/` | Loaded (HTTP 200 OK) | Despite HUD reporting `Viewport: 1280x800`, rendered screenshots frequently showed the narrow mobile hamburger layout (`Open navigation menu`) rather than the desktop bar. |
| `#/uav` | `UAV Intelligence (28 GHz)` (menu) / `Explore UAV Intelligence` (homepage CTA) | `http://127.0.0.1:8000/#/uav` | Loaded | Preset dropdown briefly disabled `Step +0.25s` during reload with no clear loading cue. |
| `#/indoor` | `Indoor Intelligence (5 GHz Wi-Fi CSI)` (menu) / `Explore Indoor Intelligence` (homepage CTA) | `http://127.0.0.1:8000/#/indoor` | Loaded | Reachable cleanly via menu and homepage CTA. |
| `#/research` | `Research & Validation` (menu) / `View Research & Validation` (homepage CTA) / `UAV Research Artifacts` (`#/uav`) / `Indoor Research Results` (`#/indoor`) | `http://127.0.0.1:8000/#/research` | Loaded | Inconsistent button naming across sub-pages (`UAV Research Artifacts` vs `Indoor Research Results` vs `Research & Validation`). |
| `#/how-it-works` *(extra)* | `How It Works` (menu) | `http://127.0.0.1:8000/#/how-it-works` | Loaded | Very long technical deep-dive focused heavily on the UAV 28 GHz pipeline. |
| `#/about` *(extra)* | `About AetherSense` (menu) | `http://127.0.0.1:8000/#/about` | Loaded | Clear summary of principles and simulation-only scope. |

---

### 3. Individual Task Results

#### TASK 1 — UNDERSTAND THE CONCEPT (`#/`)
- **Task ID:** `TASK_1`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** From the homepage, AetherSense is a software-simulated research platform (not connected to real drones or Wi-Fi routers) that tests ways to keep wireless connections from dropping before something blocks the signal. Instead of waiting for a connection to go bad and then reacting, it watches the environment, predicts when a signal might get blocked (e.g., a drone behind a building, or a person walking across a room in front of Wi-Fi), picks a better tower, access point, or signal path ahead of time, and checks whether that switch actually helped.
- **Navigation Mistakes / Friction:** Narrow/mobile hamburger menu appeared even when HUD reported `Viewport: 1280x800`.
- **Confusing Terminology:** `SIMULATED RF ENVIRONMENT`, `SIMULATED CSI`, `28 GHZ URBAN`, `5 GHZ WI-FI CSI`, `Multi-gNB communication towers`, `Multi-UAV cooperative EKF/CI`, `Munich 3D urban building mesh`, `Dynamic obstacle mutations`, `Phase 8.6 causal link forecasting`, `Phase 9.3 fleet-wide optimization`, `30-subcarrier OFDM CSI plots`, `Deterministic SafetyGate control`, `Independent indoor_wifi/`.
- **Misunderstood Concepts:** Could tell UAV and Indoor are separate demos, but `CSI`, `gNB`, `EKF/CI`, and `Phase 8.6/9.3` were unexplained on `#/`.
- **Missing Information:** Plain-English glossary or tooltips for `RF`, `CSI`, `gNB`, `EKF/CI`, `OFDM`, `SNR`; explanation of why `Phase 8.6` / `Phase 9.3` matter.
- **Actual Interface Problems:** At `568x770` width, `OPERATING PRINCIPLE: PREDICT -> OPTIMIZE -> ADAPT -> VERIFY` wraps `-> VERIFY` awkwardly onto a second line.
- **Supporting Evidence:** H1 `"AetherSense — Predictive, Environment-Aware Wireless Intelligence"`; banner `"SIMULATION MODE · SIMULATED RF ENVIRONMENT · SIMULATED CSI · HARDWARE NOT CONNECTED PHYSICAL VALIDATION NOT COMPLETED"`; diagram `"DIRECT LOS PATH · PREDICTING RISK"` with `UAV_01`, `UAV_02`, `gNB_primary`, `gNB_backup`, `OBSTRUCTION`.
- **Suggested Improvement:** Replace internal jargon on `#/` with plain-English bullets and add short tooltips defining `CSI`, `gNB`, and `RF`.
- **Confidence:** `HIGH`

#### TASK 2 — UAV INTELLIGENCE (`#/uav`)
- **Task ID:** `TASK_2`
- **Completion Status:** `COMPLETED` *(with high confusion on the AI Predict explanation)*
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Multiple drones fly over a 2D map of buildings in Munich connected to ground towers (`gNB_primary`, `gNB_backup`, `gNB_east`), each capped at 2 drones. Simulated radar (`ISAC`) and GPS/motion sensors (`GNSS/IMU`) track each drone, check if buildings block direct line of sight, and run a `Phase 8.6 Causal ML` model to predict signal quality (`SNR`) and blockage risk 1 second ahead. When a link is crowded or predicted to degrade, `Optimize` chooses `CHANGE_BEAM` or `SWITCH_LINK` if `Safety Gate` approves.
- **Navigation Mistakes / Friction:** Preset switch to `D3_DYNAMIC_OBSTRUCTION` temporarily disabled `Step +0.25s` without a clear loading indicator. Of 4 workspace modes, it was not obvious that `Phase 9.4 7-Act Demo` is the easiest guided explanation.
- **Confusing Terminology:** `gNB_primary`, `gNB_backup`, `gNB_east`, `28 GHZ`, `SNR (dB)`, `ISAC`, `GNSS/IMU`, `EKF/CI`, `FTRK_0001 (TENTATIVE)` / `(T)` / `(C)`, `Phase 8.6 Causal ML`, `Jain Fairness (0-1)`, `Tick Latency (ms)`, `CounterfactualVerifier`, `REGRESSED (CONTROLLER_FAILURE)`, `P10 SNR`, `Cap Violations`, `B12`/`B02`, `Metrics & B/A`.
- **Misunderstood Concepts:** Major contradiction in `AI Predict`: `Blockage Risk (1s) 0.0%`, `Degradation Risk (1s) 1.1%`, and `"Direct geometric LoS is currently clear."` appeared directly above `"Why Is This Link Expected to Degrade? CAUSAL EVIDENCE"` with `"Forecast SNR shift: 29.4 dB -> 18.5 dB (-10.9 dB)."` (Only `#/research` later revealed an ~11 dB regressor scale offset.) Also `REGRESSED (CONTROLLER_FAILURE)` sounded like a system crash.
- **Missing Information:** Inline disclaimer in `AI Predict` explaining the ~11 dB scale mismatch; plain definitions of `gNB`, `SNR`, `Jain Fairness`, `TENTATIVE` vs `CONFIRMED`.
- **Actual Interface Problems:**
  - **Severe 2D map label overlap:** `UAV_01..04` and `FTRK_0001..0004` pile on top of each other in `D3_DYNAMIC_OBSTRUCTION` Tick #4; white circle around `UAV_01` overlaps `F` in `FTRK_0001 (T)`; `gNB_east` sits near right edge.
  - **Unreadable dual-scale chart:** `Fairness & Tick Latency` in `Metrics & B/A` plots `Jain Fairness (0-1)` (~0.99) and `Tick Latency (ms)` (up to 144 ms) on the same y-axis (`-1` to `144`), flattening Fairness into an unreadable line along the bottom.
  - **Abbreviated tab name:** `Metrics & B/A`.
- **Supporting Evidence:** `"Current Est SNR 29.42 dB"`, `"Predicted 1s SNR 18.48 dB"`, `"Blockage Risk (1s) 0.0%"`, `"Degradation Risk (1s) 1.1%"`, `"Why Is This Link Expected to Degrade? CAUSAL EVIDENCE"`; `"gNB_primary 2 / 2 UAVs"`, `"Fairness 0.999"`.
- **Suggested Improvement:** Give `Jain Fairness (0–1)` its own axis/chart, add smart map label offsets, and suppress or clarify `"Why Is This Link Expected to Degrade?"` when blockage risk is near 0% (and surface the ~11 dB offset inline).
- **Confidence:** `HIGH`

#### TASK 3 — INDOOR INTELLIGENCE (`#/indoor`)
- **Task ID:** `TASK_3`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** The `"WHAT IS CSI? (SIMULATED)"` box clearly explains that Channel State Information measures how a Wi-Fi signal changes between a router and a device. When a person moves through the room, they disturb those Wi-Fi waves (amplitude/phase across 30 sub-channels). Combined with simulated distance-ranging detections, the system detects movement, tracks the person (`EKF Tracking`), predicts if they will block a direct Wi-Fi line (`Obstruction Risk`), and proactively switches beams or APs (e.g., bouncing off a wall via `REFLECT_S`) when `SafetyGate` approves.
- **Navigation Mistakes / Friction:** Default `Single-Person Crossing` stayed `Movement Detected: NO` and `Obstruction Risk: 0%` for the first 8 steps (2.00 s), requiring a switch to `Sudden Blockage` and `DEV_CONF` to see obstruction and beam switching.
- **Confusing Terminology:** `ZERO-GT CONTROL`, `30 SUBC`, `20 MHz OFDM`, `CSI Unwrapped Phase (rad)`, `RMS Delay Spread`, `RSSI -42.1 dBm`, `SNR 48.2 dB`, `Amp / Phase / RSSI Δ`, `transient Fresnel shadowing`, `Co-Channel Interference`, `EKF Track + Std`, `ITRK_001`, `Counterfactual`, `LLM in Control Loop: FALSE (DETERMINISTIC)`, `SINGLE-BOUNCE SPECULAR WALL REFLECTIONS`.
- **Misunderstood Concepts:** In `Sudden Blockage` Tick 7 (`DEV_CONF`), `Predict & Control` showed `RISK ELEVATED` (`Obstruction Prob 100.0%`, `Persistent Blockage YES`), while `CSI & Sensing` showed `Movement Detected: NO` and `Sensing Pipeline Flow` showed `3. Movement Detection (QUIET)` — felt contradictory because it wasn't obvious the person had *stopped* right in front of the receiver.
- **Missing Information:** Plain-English explanation of `CSI Unwrapped Phase`, `RMS Delay Spread`, `Fresnel shadowing`, `dBm`, `RSSI`, `SNR`, `ZERO-GT CONTROL`, and stationary blockage vs empty room.
- **Actual Interface Problems:**
  - **2D room label overlap:** `HUMAN_01 (GT)`, `ITRK_001 (C)`, and `DESK_BANK_A Wood (-4.5 dB)` overlapped; `HUMAN_01 (GT)` and `ITRK_001 (C)` overlapped near `AP_SW`.
  - **Table header horizontal truncation:** `AUDITABLE INDOOR DECISION & VERIFICATION LOG (5)` clipped `COUNTERFACTUAL` on the right edge as **`COUNTERFACTUA`**.
- **Supporting Evidence:** Pipeline Flow (Tick 7, `DEV_CONF`): `"1. Human Movement (1 actor) -> 2. CSI Variation (0.17) -> 3. Movement Detection (QUIET) -> 4. EKF Tracking (1 confirmed) -> 5. Obstruction Risk (100%)"`; Decision log: `"DEV_CONF | CHANGE_BEAM | APPROVED | AP_SW B3 (REFLECT_S) | IMPROVED (+1.8 dB)"`.
- **Suggested Improvement:** Distinguish `"Stationary Blockage"` from `"Quiet / Empty"`, add 1-sentence explanations for `CSI Phase` and `RMS Delay Spread`, and fix horizontal clipping of `COUNTERFACTUAL`.
- **Confidence:** `HIGH`

#### TASK 4 — RESEARCH EVIDENCE (`#/research`)
- **Task ID:** `TASK_4`
- **Completion Status:** `COMPLETED` *(low comprehension of statistical metrics due to jargon)*
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** On `D8_COMBINED_ADVERSE` (`Phase 9.4 Primary N=4`, 30 paired seeds), `STATIC_ALLOCATION` drops to `-30.00 dB` with `16.00` outage ticks and `60.00` capacity violations, while greedy/reactive methods cause ~36 capacity violations; `FULL_AETHERSENSE` achieves `26.13 dB` Mean SNR, `15.21 dB` Min SNR, `0.00` Outage Ticks, and `0.03` Cap Violations. On Indoor standard benchmarks, all policies had `0` outages (so the page warns not to claim outage prevention), whereas in `Phase 15` adverse regime `STATIC` had `128` outage steps vs `0` for `FULL_INDOOR_AETHERSENSE`. Limitations: 100% simulated, indoor tracking uses auxiliary ranging detections, 2D-only ray tracing, UAV ~11 dB regressor scale offset, and `N=10` latency (`258.64 ms` p95) slightly missed the `250 ms` target.
- **Navigation Mistakes / Friction:** Huge wall of tables across three dense tabs; `Persisted Experiment Runs` showed `0 RECORDS` with API instruction (`POST /api/research/experiments`).
- **Confusing Terminology:** `F1`, `ROC-AUC`, `Brier`, `ECE`, `MAE`, `RMSE`, `R²`, `P10 SNR`, `Jain Fairness`, `PDR`, `Wilcoxon p`, `Cohen's d`, `Holm-Bonferroni`, `Conformal 90% Cov (UT / UL)`, `SNR_DELTA_1 FIXED`, `Zero Leakage`, `Abs-RF MAE (Intf)`, `Delta-Ridge MAE (Intf)`, `Causal ACI`, `Pareto Frontier`, `HistGradientBoosting`, `CalibratedRandomForest`, `TemporalContextMLP`, `ABL_NO_*`, `p50/p95/p99`, `RSS Close (MB)`, `pytest / vitest`.
- **Misunderstood Concepts:** No intuition for whether `Brier 0.0152` or `ECE 0.1014` is good or bad; `0 RECORDS` initially looked like experiments were missing.
- **Missing Information:** 1-sentence plain-English takeaways above tables and "higher/lower is better" column indicators.
- **Actual Interface Problems:** Dense multi-column tables overflow horizontally in narrow scroll containers; raw file paths (`domain_calibration.py`, `simulation/outputs/...json`, `POST /api/research/experiments`) exposed in UI copy.
- **Supporting Evidence:** `"CRITICAL RESEARCH CAVEATS — SIMULATION-ONLY EVIDENCE"`; `Primary Episodes P9.4: 1440`, `Ablation Episodes P9.4: 535`, `Fleet Scaling Runs P9.4: 600`, `Stored Runs P16: 0`.
- **Suggested Improvement:** Add plain-language takeaway callouts and "↑ higher better / ↓ lower better" indicators on table headers; tuck developer API instructions inside a collapsible drawer.
- **Confidence:** `HIGH`

#### TASK 5 — TRUST AND LIMITATIONS
- **Task ID:** `TASK_5`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Clearly tested **only in software simulation, NOT on real hardware**, stated prominently across homepage banner, footers, chart badges, `Real Hardware: FALSE`, `#/research` caveats, and `#/about` (`Future Physical Validation Roadmap — NOT YET COMPLETED`). Key limitation noticed: indoor tracking **cannot locate people using Wi-Fi CSI alone**—it relies on simulated ranging detections alongside CSI disturbance detection (which also has `38.99%` FNR in the benchmark), and ray tracing is 2D only.
- **Navigation Mistakes / Friction:** None for finding simulation status; detailed limitations required opening `#/research` or `#/about`.
- **Confusing Terminology:** `SDR`, `Wi-Fi NIC`, `Sionna RT`, `device-free CSI-only localization`, `ranging detections`.
- **Supporting Evidence:** Footer `"SIMULATION ONLY · NO PHYSICAL UAV OR WI-FI HARDWARE CONNECTED"`; `#/indoor` `"Pure device-free CSI-only localization is not claimed."`; `#/research` `"False Negative Rate (FNR) 38.99%"`.
- **Suggested Improvement:** Maintain the strong honesty; translate `"auxiliary ranging detections"` to `"a separate simulated distance sensor alongside Wi-Fi"`.
- **Confidence:** `HIGH`

---

### 4. Positive Findings
1. Unambiguous, consistent simulation-only disclosure across every page and domain separation notice.
2. Clear visual framing of `PREDICT -> OPTIMIZE -> ADAPT -> VERIFY` and Indoor `Sensing Pipeline Flow`.
3. Dedicated plain-English `"WHAT IS CSI? (SIMULATED)"` card on `#/indoor`.
4. Interactive 2D maps, wall reflection path (`REFLECT_S`), and guided `Phase 9.4 7-Act Demo`.
5. Reliable backend loading with zero crashes across all 6 routes.

### 5. Negative Findings
1. Overwhelming RF/ML/statistics jargon without definitions or tooltips.
2. Misleading `"Why Is This Link Expected to Degrade?"` alert on `#/uav` (~11 dB drop at `0.0%` blockage risk, offset hidden on `#/research`).
3. Apparent contradiction on `#/indoor` (`Obstruction Prob 100.0%` while `Movement Detected: NO` / `QUIET`).
4. Flattened `Jain Fairness` line in dual-axis `Fairness & Tick Latency` chart on `#/uav`.
5. Label collisions on both 2D maps (`UAV_01..04`/`FTRK_*`; `HUMAN_01`/`ITRK_001`/`DESK_BANK_A`).
6. Clipped `COUNTERFACTUAL` header (`COUNTERFACTUA`), awkward `-> VERIFY` wrap on narrow homepage, and narrow mobile menu rendered unexpectedly.
7. Raw developer paths (`indoor_wifi/`, `domain_calibration.py`, `POST /api/research/experiments`, `pytest / vitest`, `Phase 8.6/9.3/9.4`) exposed in user-facing UI.

---

### 6. Post-Test Questionnaire
1. **What do you think AetherSense actually does?** A research simulator testing AI and math rules to predict wireless drops (drones in a city or indoor Wi-Fi) and switch to a better tower/AP/bounce path before cutouts.
2. **Which section was easiest to understand?** **Indoor Intelligence (`#/indoor`)** (with homepage overview) thanks to `"WHAT IS CSI?"`, `Sensing Pipeline Flow`, and the 2D room floor plan.
3. **Which section was most confusing?** **Research & Validation (`#/research`)**, followed by technical panels on **UAV Intelligence (`#/uav`)**.
4. **Could you distinguish UAV Intelligence from Indoor Intelligence?** **Yes, very clearly.**
5. **Were the AI predictions and network decisions understandable?** **Partially** — decisions made sense visually, but prediction alerts (`-11 dB` at `0%` blockage; `100%` obstruction while `QUIET`) were confusing.
6. **Did you understand what the research metrics meant?** **Mostly no** beyond `Accuracy`, `Outage Steps`, `Throughput (Mbps)`, and `SNR`.
7. **Was it clear which capabilities were simulated rather than physically validated?** **Yes, 100% clear.**
8. **What would you improve first?** Add plain-English explanations/tooltips for acronyms and metrics (plus the ~11 dB `#/uav` caveat), fix overlapping map labels, and fix the flattened `Jain Fairness` chart.

---

### 7. System Usability Scale (SUS — AI-Simulated)
> *AI-simulated questionnaire output — NOT a human SUS measurement.*

| # | Item | Rating (1–5) | Contribution |
|---|---|---:|---:|
| 1 | I think that I would like to use this system frequently. | 2 | 1 |
| 2 | I found the system unnecessarily complex. | 4 | 1 |
| 3 | I thought the system was easy to use. | 3 | 2 |
| 4 | I think that I would need the support of a technical person to be able to use this system. | 4 | 1 |
| 5 | I found the various functions in this system were well integrated. | 4 | 3 |
| 6 | I thought there was too much inconsistency in this system. | 3 | 2 |
| 7 | I would imagine that most people would learn to use this system very quickly. | 2 | 1 |
| 8 | I found the system very cumbersome to use. | 3 | 2 |
| 9 | I felt very confident using the system. | 2 | 1 |
| 10 | I needed to learn a lot of things before I could get going with this system. | 4 | 1 |

**Total SUS Score:** `(8 + 7) × 2.5 = 37.5 / 100`

---

### 8. Testing Limitations
- Narrow rendered layout appeared even when browser HUD reported `Viewport: 1280x800`, preventing verification of wide multi-column desktop layouts.
- Read-only scope: did not invoke `POST /api/research/experiments` or step all 9 UAV × 8 Indoor scenarios to completion.
- Hover-only tooltips (if any) were not systematically probed.
- Actual wall-clock task timings were not measurable (`NOT_MEASURABLE`).

---

## Section 4 — Blind Evaluator 02: Engineering Student
*Source file:* PHASE_19_AI_AGENT_02_ENGINEERING_STUDENT.md (172 lines, 17,441 bytes)

## PHASE 19 — AI Agent 02 Blind Usability Evaluation Report

> **EVALUATION TYPE: AI-SIMULATED BLIND USABILITY AUDIT — NOT A HUMAN PARTICIPANT STUDY**
>
> Findings in this report are generated by an isolated AI-based browser evaluator simulating a first-time visitor profile. They must NOT be entered into real human participant records (`PHASE_19_PARTICIPANT_LOG.csv`, `PHASE_19_TASK_RESULTS.csv`) and do NOT satisfy the external human participant acceptance requirement.

---

### 1. Metadata & Testing Conditions
- **Agent ID:** `AI_AGENT_02`
- **Assigned Profile:** Engineering Student (undergraduate familiar with basic networking, software, and electronics; not an expert in wireless propagation or ML; zero prior knowledge of AetherSense)
- **Target URL:** `http://127.0.0.1:8000/`
- **Execution Mode:** Fresh, isolated browser subagent session executed sequentially after Agent 01 with zero shared context.
  - **Subagent ID:** `428504c8-3d8a-48e8-9921-a5f4ba7da483`
  - **Host-Verified Origin:** `http://127.0.0.1:8000` (blocked origins: `none`)
  - **Host-Verified Screenshot:** `browser_evidence/428504c8-3d8a-48e8-9921-a5f4ba7da483/final_step_36.png`
- **Viewport Tested:** `1280×800`
- **Release / Version Visibly Displayed:** **None visibly displayed** as an application release version string. Internal identifiers observed: `phase21_dataset_manifest_v1`, commit `0e7a4d75`, `indoor_ekf_fresnel_risk_v1`, and phase tags (`Phase 8.6`, `9.2`, `9.3`, `9.3.1–9.3.3`, `9.4`, `12–21`).
- **HTTP / Console / Loading Errors:** **0 HTTP errors** (all 11 initial requests on `#/` returned HTTP 200; all 39 captured network requests through `#/research` returned `< 400`); no console or visible page errors observed.

---

### 2. Route & Navigation Check

| Route | Visible Nav Label(s) | URL Reached | Load Status | Navigation / Structural Notes |
|---|---|---|---|---|
| `#/` | `AetherSense Home` (`AETHERSENSE`), `Home` | `http://127.0.0.1:8000/#/` | Loaded (HTTP 200, H1 present) | `/` resolves cleanly to `#/`. |
| `#/uav` | `Intelligence Systems` → `UAV Intelligence`; `Explore UAV Intelligence`; `Open UAV Intelligence` | `http://127.0.0.1:8000/#/uav` | Loaded cleanly | **Missing `<h1>` heading** (uses badge text only). |
| `#/indoor` | `Intelligence Systems` → `Indoor Intelligence`; `Explore Indoor Intelligence`; `Open Indoor Intelligence` | `http://127.0.0.1:8000/#/indoor` | Loaded cleanly | **Missing `<h1>` heading**. |
| `#/research` | `Research & Validation`; `View Research & Validation`; `UAV Research Artifacts` | `http://127.0.0.1:8000/#/research` | Loaded cleanly (H1 present) | 3 internal tabs (`UAV Research`, `Indoor Research`, `Phase 12–21 Evidence & Runs`). |
| `#/how-it-works` *(extra)* | `How It Works` | `http://127.0.0.1:8000/#/how-it-works` | Loaded cleanly (H1 present) | Links to UAV, Indoor, and 2D workspace. |
| `#/about` *(extra)* | `About AetherSense` | `http://127.0.0.1:8000/#/about` | Loaded cleanly (H1 present) | Links to UAV and Indoor. |

---

### 3. Individual Task Results

#### TASK 1 — UNDERSTAND THE CONCEPT (`#/`)
- **Task ID:** `TASK_1`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Software-only simulation and research platform for proactive wireless network management following `PREDICT -> OPTIMIZE -> ADAPT -> VERIFY`: senses environmental changes, forecasts upcoming degradation, optimizes across base stations/APs and beams under safety rules, and counterfactually verifies outcomes across two separate domains (28 GHz urban UAV and 5 GHz indoor Wi-Fi CSI).
- **Navigation Mistakes / Friction:** None on `#/`.
- **Confusing Terminology:** `ISAC`, `CSI`, `OFDM`, `gNB`, `EKF/CI`, `Phase 8.6`, `Phase 9.3`, `indoor_wifi/`, `3 train vs. 2 held-out layouts`.
- **Technical Inconsistencies:**
  - `#/` orders the loop `PREDICT -> OPTIMIZE -> ADAPT -> VERIFY`, whereas `#/how-it-works` lists `"Observe → Fuse → Predict → Optimize → Verify → Adapt"` (putting `Verify` before `Adapt`).
  - `"BACKEND CONNECTED"` / `"ONLINE"` / `"LOADED / LOADED"` next to `"HARDWARE NOT CONNECTED"` briefly prompted checking what was "live."
- **Actual Interface Problems:** Minor text concatenation on adjacent badges/spans in text reads (`PREDICTOPTIMIZEADAPTVERIFY`, `HARDWARE NOT CONNECTEDPHYSICAL VALIDATION NOT COMPLETED`).
- **Supporting Evidence:** H1 `"AetherSense — Predictive, Environment-Aware Wireless Intelligence"`; `"Scientific Separation"` and `"Simulation Disclosure"` cards.
- **Suggested Improvement:** Add inline tooltips for `CSI`, `ISAC`, `gNB`, `EKF/CI` on `#/` and unify stage ordering between `#/` and `#/how-it-works`.
- **Confidence:** `HIGH`

#### TASK 2 — UAV INTELLIGENCE (`#/uav`)
- **Task ID:** `TASK_2`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Simulates 4 UAVs over a 125-building 3D Munich map with 3 base stations (`gNB_primary`, `gNB_backup`, `gNB_east`, capped at 2 UAVs each). Synthetic `ISAC` radar + `GNSS/IMU` feed Cooperative `EKF + Covariance Intersection (CI)` tracking (ground truth isolated). Strictly causal `Phase 8.6` ML predictors forecast `Blockage Risk (1s)`, `Degradation Risk (1s)`, and `Predicted 1s SNR`. In the `Phase 9.4 7-Act Demo`, `DEMO_DYNAMIC_WALL` blocks `gNB_primary`, prompting `FleetWideOptimizer` to propose `SWITCH_LINK` to `gNB_backup`, gated by `DeterministicSafetyGate`, and evaluated by `CounterfactualVerifier`.
- **Navigation Mistakes / Friction:** Default `Live Multi-UAV` (Ticks #4–#6) kept all UAVs on `MAINTAIN`; switching to `Phase 9.4 7-Act Demo` was needed to observe an obstruction triggering `SWITCH_LINK`.
- **Confusing Terminology:** `ISAC`, `gNB`, `B5`/`B4`/`B3`, `EKF+CI`, `Covariance Intersection`, `Sionna RT`, `Jain Fairness`, `EXEC vs HELD`, `inter_uav_separation_below_threshold`, `Coasting`.
- **Technical Inconsistencies Observed:**
  1. **Unexplained -10.9 dB predicted drop:** `Current Est SNR 29.42 dB` → `Predicted 1s SNR 18.48 dB` (`-10.9 dB`) with `Blockage Risk 0.0%`, `Degradation Risk 1.1%`, and `"Direct geometric LoS is currently clear."` (~11 dB Sionna-vs-beamforming domain offset is only explained on `#/research`).
  2. **Stale `Recorded Reason` in 7-Act Demo:** Across all 7 acts, `"Recorded Reason:"` remained frozen on `"UAV_01: Retained gNB_primary B05..."` even when the table showed `CHANGE_BEAM` (Act 1) or `SWITCH_LINK` to `gNB_backup B4` (Acts 5–6).
  3. **Act 7 tick mismatch:** Act 7 narrative describes outage at `ticks 17–20` and recovery at `ticks 21–24`, yet clicking Act 7 jumps to `Tick 16 / 24 · t = 4.00s`.
  4. **Unexplained `inter_uav_separation_below_threshold`** flag on every UAV in Ticks #4–#6.
- **Actual Interface Problems:** Right-edge clipping of `Approved` and `Gate / Exec` in `Fleet Allocation Table` at `1280×800`; overlapping `UAV_01..04` map labels; `Metrics & B/A` wraps to 2 lines; missing `<h1>`.
- **Supporting Evidence:** `AI Predict` values, `Optimize` table (`APPROVEDEXEC` vs stale `Recorded Reason`), Act 7 tick readout (`Tick 16 / 24`).
- **Suggested Improvement:** Bind `Recorded Reason` to the active 7-Act tick, land Act 7 at/after tick 17 (or indicate Play), surface the ~11 dB offset inline on `#/uav`, fix table overflow, and declutter map labels.
- **Confidence:** `HIGH`

#### TASK 3 — INDOOR INTELLIGENCE (`#/indoor`)
- **Task ID:** `TASK_3`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Simulates 5 GHz OFDM Wi-Fi (30 subcarriers, 20 MHz) across 5 rooms (`SMART_OFFICE [TRAIN]`, 3 APs). `"WHAT IS CSI? (SIMULATED)"` explains how human movement perturbs CSI amplitude/phase across subcarriers. `Sensing Pipeline Flow` feeds `CSI Variation` to `Movement Detection`, while simulated ranging detections feed the `EKF` tracker (explicitly not pure CSI-only localization). Under `Sudden Blockage`, `indoor_ekf_fresnel_risk_v1` predicts `Obstruction Prob 100.0%` for `DEV_CONF`, evaluating single-bounce specular wall reflections (`AP_SW B3 (REFLECT_S)`) through `DeterministicSafetyGate`.
- **Navigation Mistakes / Friction:** None; clearer than `#/uav`.
- **Confusing Terminology:** `OFDM`, `30 SUBC`, `RMS Delay Spread`, `EKF`, `Fresnel`, `ZERO-GT CONTROL`, `P_obs=0.98`, `REFLECT_S` / `REFLECT_W`.
- **Technical Inconsistencies Observed:**
  1. **Math discrepancy on `DEV_CONF`:** `"Current → Predicted SNR"` read `"49.9 → 37.2 dB"` (a `12.7 dB` drop), while `"Expected Drop"` read `"12.0 dB"`.
  2. **Unexplained `Packet Status: DELAYED`:** Displayed on `DEV_WS1` at `59.1 dB` SNR (`RSSI -32.4 dBm`, `Movement Detected: NO`) and `DEV_CONF` at `48.2 dB` SNR without explanation.
  3. Linear arrow `3. Movement Detection (QUIET) -> 4. EKF Tracking -> 5. Obstruction Risk (100%)` lacks a note explaining stationary blockage.
- **Actual Interface Problems:** `Tracking & Stats` tab wraps to 2 lines at `1280×800`; missing `<h1>`.
- **Supporting Evidence:** `"Current → Predicted SNR 49.9 → 37.2 dB | Expected Drop 12.0 dB"`, `DEV_WS1` `SNR 59.1 dB | Packet Status DELAYED`.
- **Suggested Improvement:** Explain `Packet Status: DELAYED`, reconcile `Expected Drop` with `Current − Predicted SNR`, add inline tooltips for `EKF`/`ZERO-GT CONTROL`, and keep tabs on one line.
- **Confidence:** `HIGH`

#### TASK 4 — RESEARCH EVIDENCE (`#/research`)
- **Task ID:** `TASK_4`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Examined `Phase 9.4 Primary N=4 Policy Comparison (D8_COMBINED_ADVERSE, 30 paired seeds)` and `Phase 20A & 20B`. On `D8`, `STATIC_ALLOCATION` drops to `-30.00 dB` Min SNR with `16.00` outage ticks and `60.00` capacity violations; `GREEDY_ALLOCATION` gets `27.21 dB` Mean SNR only by causing `36.07` capacity violations; `FULL_AETHERSENSE` achieves `26.13 dB` Mean, `15.21 dB` Min, `0.00` outages, `0.03` cap violations, and `0.9933` Fairness (ablations show cooperative fusion and global optimization drive Min SNR gains). On `Phase 20A/20B`, `Abs-RF` collapses under `-82 dBm` interference (`7.81–11.14 dB` MAE, `0.3–4.3%` coverage) while `Delta-Ridge + Causal ACI` restores `90.1–90.8%` coverage. Limitations: simulation-only; `COOPERATIVE_REACTIVE` nearly matches `FULL_AETHERSENSE` on D8; Counterfactual Verifier ablation delta is `0.000`; persistence still beats ML on clean unseen indoor rooms; `N=10` p95 latency hit `258.64 ms`.
- **Navigation Mistakes / Friction:** Active tab styling on `#/research` looked faint/ambiguous in screenshots; `Filter UAV scenario` dropdown sits below the fold.
- **Confusing Terminology:** `Brier`, `ECE`, `ROC-AUC`, `Holm-Bonferroni`, `Cohen's d`, `Wilcoxon p`, `Causal ACI`, `Conformal 90% Cov (UT / UL)`, `SNR_DELTA_1 FIXED`, `PDR`, `RSS Close (MB)`, `Ablations`, `p95`.
- **Technical Inconsistencies Observed:**
  1. **Direct factual contradiction on Indoor outages:** Top `CRITICAL RESEARCH CAVEATS` banner states `"Indoor closed-loop SNR improvements must not be described as outage prevention because all reported indoor policies recorded 0 outages."`, matching the `Indoor Research` tab, **but contradicting `Phase 12–21 Evidence & Runs`**, where `Phase 15` reports `STATIC: 128` outage steps and `Phase 20C` reports `STATIC: 128` and `SENSING_PRIORITY: 2`.
  2. Ablation delta sign convention (`- ABL_NO_ML_PREDICTION`: `Δ Mean SNR -0.102`, `Δ Min SNR -0.484`) is unexplained in prose.
  3. `Stored Runs P16: 0` gives API-only `POST /api/research/experiments` guidance.
- **Actual Interface Problems:** Faint active tab styling; scenario filter below fold.
- **Supporting Evidence:** Top caveat quote vs `Phase 15 STATIC: 128`, `Phase 20C STATIC: 128 / SENSING_PRIORITY: 2`; `D8` table metrics; `Stored Runs P16: 0`.
- **Suggested Improvement:** Clarify the top outage caveat to distinguish *baseline* indoor benchmark (`0` outages) from *adverse-regime* `Phase 15`/`20C` benchmarks (`128` outages for `STATIC`), add tooltips for stats metrics, and sharpen active tab contrast.
- **Confidence:** `HIGH`

#### TASK 5 — TRUST AND LIMITATIONS
- **Task ID:** `TASK_5`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Unmistakably software-simulated only (not tested on real hardware), clearly reinforced by persistent banners, footers, `Real Hardware: FALSE`, `#/research` caveats, and `#/about`. Key limitations: zero physical hardware validation; indoor tracking uses auxiliary simulated ranging detections (`not pure device-free CSI-only localization`); 2D-only indoor ray tracing; uncalibrated ~11 dB live UAV regressor offset; and Absolute-SNR RF collapse under interference (addressed in Phase 20).
- **Confusing Terminology:** `Sionna RT`, `SDRs`, `802.11n/ac/ax research NICs`, `SIM_ISAC_ARRAY + CSI`, `domain_calibration.py`.
- **Ambiguities:** `"Live Multi-UAV"`, `"WS LIVE"`, and `"LIVE SNAPSHOT"` refer to live *simulation* streams, which could momentarily blur with field telemetry without noticing the adjacent `"SIMULATION MODE"` badge.
- **Supporting Evidence:** `#/about` `"Future Physical Validation Roadmap NOT YET COMPLETED"`; `"Real Hardware: FALSE"`; `"Pure device-free CSI-only localization is not claimed."`
- **Suggested Improvement:** Relabel `"Live Multi-UAV"` / `"WS LIVE"` to `"Live Sim (Multi-UAV)"` / `"WS SIM"` and fix the `#/research` outage caveat wording.
- **Confidence:** `HIGH`

---

### 4. Positive Findings
1. Exceptional scientific honesty, domain separation, and disclosure of negative/null results.
2. Clear `#/how-it-works` architecture walkthrough and `#/indoor` `"WHAT IS CSI?"` card + live 30-subcarrier plots.
3. Concrete cause-and-effect visibility via `DeterministicSafetyGate`, `CounterfactualVerifier`, `LLM in Control Loop: FALSE`, and specular wall reflections (`REFLECT_S`).
4. Zero HTTP or console errors across all routes.

### 5. Negative Findings
1. Contradictory `#/uav` 7-Act Demo data: stale `Recorded Reason` across all 7 acts; Act 7 lands on `Tick 16` before `ticks 17–24`.
2. Unexplained `-10.9 dB` SNR prediction drop on `#/uav` (`0.0%` blockage risk; ~11 dB offset hidden in `#/research`).
3. Contradictory Indoor outage caveat (`"0 outages"` banner vs `Phase 15`/`20C` `128` outage steps).
4. `1280×800` clipping/layout issues (`Fleet Allocation Table`, overlapping UAV labels, tab wrapping on `#/uav` and `#/indoor`, missing `<h1>` on `#/uav` and `#/indoor`).
5. Unexplained `#/indoor` quirks (`Packet Status: DELAYED` at `59.1 dB` SNR; `Expected Drop 12.0 dB` vs `49.9 − 37.2 = 12.7 dB`).
6. Heavy jargon and missing top-level version number.

---

### 6. Post-Test Questionnaire
1. **What do you think AetherSense actually does?** Simulates urban 28 GHz UAV links and indoor 5 GHz Wi-Fi rooms to evaluate proactive sensing → ML prediction → capacity/fairness optimization → deterministic safety gating before blockages cause outages.
2. **Which section was easiest to understand?** `#/indoor` and `#/how-it-works`.
3. **Which section was most confusing?** `#/uav` (`Live Multi-UAV` inspector) and specialist stats on `#/research`.
4. **Could you distinguish UAV Intelligence from Indoor Intelligence?** **Yes, very clearly.**
5. **Were the AI predictions and network decisions understandable?** **Partially** — control decisions were clear, but `-10.9 dB` UAV prediction drop and `12.0` vs `12.7 dB` indoor drop caused confusion.
6. **Did you understand what the research metrics meant?** **Partially** — standard SNR/outage/throughput/F1 metrics yes; `Brier`, `ECE`, `ACI`, `Holm p`, `Cohen's d`, `Jain Fairness` formula not explained.
7. **Was it clear which capabilities were simulated rather than physically validated?** **Yes, unmistakably clear.**
8. **What would you improve first?** Surface the ~11 dB Phase 8.6 offset inside `#/uav`, fix stale `Recorded Reason` and Act 7 tick landing in the 7-Act Demo, and stop `Fleet Allocation Table` from clipping at `1280×800`.

---

### 7. System Usability Scale (SUS — AI-Simulated)
> *AI-simulated questionnaire output — NOT a human SUS measurement.*

| # | Item | Rating (1–5) | Contribution |
|---|---|---:|---:|
| 1 | I think that I would like to use this system frequently. | 3 | 2 |
| 2 | I found the system unnecessarily complex. | 3 | 2 |
| 3 | I thought the system was easy to use. | 3 | 2 |
| 4 | I think that I would need the support of a technical person to be able to use this system. | 4 | 1 |
| 5 | I found the various functions in this system were well integrated. | 4 | 3 |
| 6 | I thought there was too much inconsistency in this system. | 3 | 2 |
| 7 | I would imagine that most people would learn to use this system very quickly. | 3 | 2 |
| 8 | I found the system very cumbersome to use. | 2 | 3 |
| 9 | I felt very confident using the system. | 3 | 2 |
| 10 | I needed to learn a lot of things before I could get going with this system. | 4 | 1 |

**Total SUS Score:** `(11 + 9) × 2.5 = 50.0 / 100`

---

### 8. Testing Limitations
- Tested only at `1280×800` desktop viewport.
- Read-only scope (`Stored Runs P16` remained `0`); did not test `Live Twin Session`, `Recorded Replay`, held-out rooms, or interference toggles.
- No external docs or source code accessed.
- Wall-clock task timings not measurable (`NOT_MEASURABLE`).

---

## Section 5 — Blind Evaluator 03: UAV & Wireless Technology Enthusiast
*Source file:* PHASE_19_AI_AGENT_03_UAV_WIRELESS_ENTHUSIAST.md (164 lines, 15,816 bytes)

## PHASE 19 — AI Agent 03 Blind Usability Evaluation Report

> **EVALUATION TYPE: AI-SIMULATED BLIND USABILITY AUDIT — NOT A HUMAN PARTICIPANT STUDY**
>
> Findings in this report are generated by an isolated AI-based browser evaluator simulating a first-time visitor profile. They must NOT be entered into real human participant records (`PHASE_19_PARTICIPANT_LOG.csv`, `PHASE_19_TASK_RESULTS.csv`) and do NOT satisfy the external human participant acceptance requirement.

---

### 1. Metadata & Testing Conditions
- **Agent ID:** `AI_AGENT_03`
- **Assigned Profile:** UAV and Wireless Technology Enthusiast (familiar with drones, wireless communication, and networking concepts; zero prior knowledge of AetherSense)
- **Target URL:** `http://127.0.0.1:8000/`
- **Execution Mode:** Fresh, isolated browser subagent session executed sequentially after Agent 02 with zero shared context.
  - **Subagent ID:** `c4704386-44ab-4dd6-ad91-989c171227a7`
  - **Host-Verified Origin:** `http://127.0.0.1:8000` (blocked origins: `none`)
  - **Host-Verified Screenshot:** `browser_evidence/c4704386-44ab-4dd6-ad91-989c171227a7/final_step_43.png`
- **Methodological Transparency Note:** Agent 03's prompt parenthetically listed the 4 `#/uav` mode labels (`Live Multi-UAV`, `Live Twin Session`, `Recorded Replay`, `Phase 9.4 7-Act Demo`) to encourage inspecting all UAV modes; no instructions on what they do or where information lives were given. (Agents 04 and 05 received zero mode names.)
- **Viewport Tested:** `1280×800`
- **Release / Version Visibly Displayed:** **No top-level platform release/version string** in header, homepage, or footer. Sub-view identifiers observed: `phase21_dataset_manifest_v1`, commit `0e7a4d75`, `random_forest v1.0.0` (`Recorded Replay`), `indoor_ekf_fresnel_risk_v1`, and phase tags (`Phase 8.6`, `9.2`, `9.3`, `9.3.3`, `9.4`, `12–21`).
- **HTTP / Console / Functional Errors:**
  - Initial load returned HTTP 200; no 404/500 pages or console errors observed.
  - **Functional/state issues observed without error banners:**
    - `#/uav` → `Live Twin Session`: clicking `Load Interactive Geometric Twin` left `SESSION: NOT_CREATED`, all inspector fields as `—`, and `0 events`.
    - `#/uav` → `Recorded Replay`: `Start Replay`, `Reset`, and `Sionna RT Trajectories` combobox were all `disabled`.
    - `#/uav` → `Live Multi-UAV` (`D6_GNB_OUTAGE`, Tick #5): `UAV_01` and `UAV_04` logged `04 · PREDICTIVE_INFERENCE_COMPLETED | REJECTED | Prediction marked invalid/unavailable`.

---

### 2. Route & Navigation Check

| Route | Exact Visible Nav Label | URL Reached | Load Status | Navigation Issues |
|---|---|---|---|---|
| `#/` | `Home` / `AetherSense Home` | `http://127.0.0.1:8000/#/` | Loaded (HTTP 200) | None. |
| `#/uav` | `Intelligence Systems` → `UAV Intelligence` / `Explore UAV Intelligence` | `http://127.0.0.1:8000/#/uav` | Loaded (`BACKEND CONNECTED · WS LIVE`) | Missing `<main>` ARIA landmark; `Live Twin Session` & `Recorded Replay` controls partially non-functional/disabled. |
| `#/indoor` | `Intelligence Systems` → `Indoor Intelligence` / `Explore Indoor Intelligence` | `http://127.0.0.1:8000/#/indoor` | Loaded | Minor `1280×800` left-sidebar clipping. |
| `#/research` | `Research & Validation` / `View Research & Validation` / `UAV Research Artifacts` / `Indoor Research Results` | `http://127.0.0.1:8000/#/research` | Loaded | Inconsistent button naming across sub-pages. |
| `#/how-it-works` *(extra)* | `How It Works` | `http://127.0.0.1:8000/#/how-it-works` | Loaded | None. |
| `#/about` *(extra)* | `About AetherSense` | `http://127.0.0.1:8000/#/about` | Loaded | None. |

---

### 3. Individual Task Results

#### TASK 1 — UNDERSTAND THE CONCEPT (`#/`)
- **Task ID:** `TASK_1`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Simulation-only predictive wireless network control research platform combining environment sensing, tracking, 0.25–1.0 s causal ML forecasting, capacity-constrained base station/AP + beam optimization, deterministic safety gating, and counterfactual auditing across two separate domains (28 GHz Munich UAVs and 5 GHz indoor Wi-Fi CSI). Performs digital link/beam selection rather than physical RF bending or real drone flight control.
- **Confusing Terminology:** `CSI`, `gNB_primary`, `gNB_backup`, `Cooperative EKF/CI`, `Phase 8.6`, `Phase 9.3`, `Deterministic SafetyGate control`, `3 train vs. 2 held-out layouts`.
- **Technical Ambiguity:** Homepage UAV diagram caption says `ALTERNATIVE ROUTE SELECTED: gNB_backup` — could imply multi-hop routing rather than base-station handover (`association + beam selection`).
- **Supporting Evidence:** Hero H1, `OPERATING PRINCIPLE`, Experience A/B cards (`NON-LIVE PREVIEW` / `CONCEPT PREVIEW`), `Scientific Separation`, `Simulation Disclosure`.
- **Suggested Improvement:** Replace `Phase 8.6/9.3` tags with descriptive terms and rename `Alternative Route Selected` to `Alternative Base Station Selected`.
- **Confidence:** `HIGH`

#### TASK 2 — UAV INTELLIGENCE (`#/uav`)
- **Task ID:** `TASK_2`
- **Completion Status:** `COMPLETED` *(with partial feature failures in `Live Twin Session` & `Recorded Replay`)*
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Simulated Munich 125-building mesh + dynamic obstacles (`DEMO_DYNAMIC_WALL` / `D3`). Monostatic/bistatic `ISAC` radar + `GNSS/IMU` feed `Cooperative EKF + CI` (`ZERO-GT` / `EVAL_TRUTH_ISOLATED`). Causal `Phase 8.6` predictors estimate `Blockage Risk (1s)`, `Degradation Risk (1s)`, `Outage Prob`, and `Predicted 1s SNR`. `FleetWideOptimizer` handles gNB capacity limits (`2 / 2 UAVs`), `Jain Fairness`, and switching penalties (`4.0 dB gNB / 1.5 dB beam`), gated by `DeterministicSafetyGate`, and verified counterfactually. In `D3` Tick #9–#10, `UAV_02` switched to `gNB_east B3` (`+17.5 dB` gain). In `D6_GNB_OUTAGE`, `gNB_primary` dropped to `0 / 2` and all 4 UAVs rebalanced onto `gNB_backup` (`2 / 2`) and `gNB_east` (`2 / 2`, Fairness `1.000`).
- **Navigation Mistakes / Friction:** Switching presets (`D3` → `D6`) kept stale timeline rows and corrupted the SNR chart x-axis; `Live Twin Session` stayed `NOT_CREATED`; `Recorded Replay` controls were disabled; Act 7 landed at `Tick 16 / 24` before ticks 17–20 outage.
- **Confusing Terminology:** `ISAC`, `gNB`, `EKF + CI`, `FTRK`, `B3`/`B5`/`B10` codebook IDs, `CF Verified / Est. Helped`, `EXEC vs HELD`, `inter_uav_separation_below_threshold`, `LEGACY_REPLAY`, `Eval Ground Truth (Isolated)`.
- **Technical Ambiguity:** Live `AI Predict` (`D3`, Tick #12) showed `28.34 dB → 17.93 dB (-10.4 dB)` with `Direct geometric LoS is currently clear`, `Blockage Risk 0.1%`, `Degradation Risk 1.2%` — unannotated ~11 dB Sionna-vs-16-beam offset hidden on `#/research`.
- **Actual Interface Problems:**
  1. Severe 2D canvas label overlap (`UAV_01..04` / `FTRK`).
  2. `Fleet Allocation Table` clips `Approved` and `Gate / Exec` at `1280×800`.
  3. **Preset-switch state pollution:** Switching `D3` → `D6` left old events (`120 events`) and inverted the SNR chart x-axis (`1.3s` left, `0.5s` right).
  4. Dead/disabled secondary modes (`Live Twin Session` failed to create session; `Recorded Replay` controls disabled).
- **Supporting Evidence:** `D6` Tick #5 `REJECTED | Prediction marked invalid/unavailable`; `D6` `COUNTERFACTUAL_VERIFIED: actual=25.4 dB vs cf=-60.0 dB (gain 85.4 dB)`; `Phase 9.4 7-Act Demo: 26.84 dB / 24.99 dB, Outages / Cap Violations 0 / 0`.
- **Suggested Improvement:** Fix `Live Twin Session` and `Recorded Replay`, clear timeline/charts on preset switch, declutter canvas labels, fix `Optimize` table overflow, and surface ~11 dB offset inline on `AI Predict`.
- **Confidence:** `HIGH`

#### TASK 3 — INDOOR INTELLIGENCE (`#/indoor`)
- **Task ID:** `TASK_3`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** 5 GHz OFDM Wi-Fi (30 subcarriers, 20 MHz), 5 rooms (3 `[TRAIN]`, 2 `[HELD-OUT]`). Moving human perturbs CSI amplitude, phase, RSSI, SNR, and RMS delay spread (`DEV_CONF` clear→obstructed: `RSSI -41.7 → -44.1 dBm`, `RMS Delay Spread 1.8 → 4.5 ns`, `Amp Δ 0.10 → 1.00`, `CSI Variation 0.77`, `Movement Detected YES`). Explicitly relies on simulated ranging detections alongside CSI disturbance (`"Pure device-free CSI-only localization is not claimed"`). Predicts 500 ms ahead via `indoor_ekf_fresnel_risk_v1` (`100.0%` obstruction, `48.0 → 37.2 dB`), evaluating `DIRECT` and single-bounce specular wall reflections (`REFLECT_N/S/W`), gated by `Deterministic SafetyGate` (Tick 13 `REJECTED [cooldown_active]` after a `2.75 s` `UNNECESSARY_SWITCH (-1.8 dB)`).
- **Confusing Terminology:** `ZERO-GT CONTROL`, `30 SUBC`, `ITRK_001 (C)`, `GT`, `P_obs=0.80`, `Clutter`, `Counterfactual: NO_BENEFIT / UNNECESSARY_SWITCH / IMPROVED`.
- **Actual Interface Problems:** Left sidebar clips `Single-Bounce Wall Reflections` at bottom edge of `1280×800`; `Evaluated Candidate Configs` and audit table sit below the fold.
- **Supporting Evidence:** `"Rays never bend arbitrarily — direct + single-bounce specular wall reflections only"`; Tick 13 `SafetyGate REJECTED ([cooldown_active])`.
- **Suggested Improvement:** Compact `#/indoor` sidebar to prevent clipping and surface rejection reason (`cooldown_active`) inside `SafetyGate & Execution`.
- **Confidence:** `HIGH`

#### TASK 4 — RESEARCH EVIDENCE (`#/research`)
- **Task ID:** `TASK_4`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** On `Phase 9.4 D8_COMBINED_ADVERSE` (30 paired seeds), `FULL_AETHERSENSE` (`26.13 dB` Mean, `15.21 dB` Min, `0.00` Outages, `0.03` Cap Violations, `0.9933` Fairness) eliminates outages and violations vs `STATIC` (`16.00` outages, `60.00` violations), `REACTIVE` (`2.00` outages, `36.80` violations), and `GREEDY` (`36.07` violations). However, `COOPERATIVE_REACTIVE` also achieved `0.00` outages and `0.00` violations (`26.02 dB` Mean, `14.81 dB` Min), and `- ABL_NO_ML_PREDICTION` showed `Δ Mean SNR -0.102 dB`, `Δ Min SNR -0.484 dB`, `Δ p95 Latency +82.33 ms`. Also checked Indoor (`38.99%` FNR; `0` baseline outages; `Phase 15` `STATIC: 128` vs `0`) and `Phase 20A/20B` (`Delta-Ridge + Causal ACI`). Limitations: simulation-only, ~11 dB regressor offset, auxiliary ranging, 2D ray tracing, `N=10` `258.64 ms` p95 latency.
- **Confusing Terminology:** `Brier`, `ECE`, `PDR`, `UT / UL`, `Causal ACI`, `Holm p`, `Phase 12–21` labels, `ABL_UNACCELERATED`, `RSS Close (MB)`, `SNR_DELTA_1 FIXED`, ablation delta sign convention.
- **Actual Interface Problems:** Empty `—` columns in `Phase 9.4 Primary N=4 Policy Comparison` (`Worst-UAV (dB)`, `Handovers`) and `Controlled Ablations` (`Δ Worst-UAV (dB)`).
- **Supporting Evidence:** `Primary Episodes P9.4: 1440`, `Ablation Episodes P9.4: 535`, `Fleet Scaling Runs P9.4: 600`, `Stored Runs P16: 0`.
- **Suggested Improvement:** Remove or populate empty `—` columns, clarify ablation delta sign convention, and add metric tooltips.
- **Confidence:** `HIGH`

#### TASK 5 — TRUST AND LIMITATIONS
- **Task ID:** `TASK_5`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Unmistakably software simulation only — zero physical UAV/SDR/Wi-Fi hardware tests. Key limitations: 2D indoor ray tracing, auxiliary ranging detections (CSI-only movement detector has `38.99%` FNR), ~11 dB live UAV SNR offset (`domain_calibration.py` disabled), and `N=10` CPU latency (`258.64 ms` p95 vs `250 ms` target).
- **Suggested Improvement:** Surface the ~11 dB calibration caveat inside `#/uav` `AI Predict`.
- **Confidence:** `HIGH`

---

### 4. Positive Findings
1. Exceptional scientific honesty & anti-hype disclosures (including negative/null results).
2. Clear separation of 28 GHz UAV vs 5 GHz Indoor domains.
3. Strong `#/indoor` visualization (`Sensing Pipeline Flow`, live CSI plots, specular `REFLECT_S`, decision log).
4. Auditable decision pipeline with SafetyGate rejection reasons and counterfactual outcomes.
5. Reproducible `#/research` statistics, ablations, held-out layouts, and commit hashes (`0e7a4d75`).

### 5. Negative Findings
1. Broken/disabled `#/uav` modes: `Live Twin Session` (`SESSION: NOT_CREATED`) and `Recorded Replay` (playback/dropdown disabled).
2. Unexplained ~11 dB SNR prediction drop in live `#/uav` view.
3. 2D UAV canvas label pile-up.
4. `1280×800` clipping on `#/uav` (`Fleet Allocation Table`) and `#/indoor` (`Single-Bounce Wall Reflections`).
5. Preset-switch state pollution on `#/uav` (mixed timeline events + inverted SNR x-axis `1.3s` left, `0.5s` right).
6. Heavy jargon (`ISAC`, `ECE`, `Brier`, `ACI`, `UT/UL`, `Phase 8.6/9.3/9.4`) and empty `—` columns in `#/research`.
7. No top-level platform version string.

---

### 6. Post-Test Questionnaire
1. **What do you think AetherSense actually does?** Software-only wireless intelligence simulator pairing sensing/tracking with causal ML forecasting, capacity-aware AP/gNB + beam optimization, deterministic safety gating, and counterfactual auditing across UAV and Indoor domains.
2. **Which section was easiest to understand?** `#/indoor`, followed by `#/about` and `#/`.
3. **Which section was most confusing?** `#/uav` (broken/disabled modes, overlapping labels, ~11 dB offset).
4. **Could you distinguish UAV Intelligence from Indoor Intelligence?** **Yes, very clearly.**
5. **Were the AI predictions and network decisions understandable?** **Mostly yes on `#/indoor`, partially on `#/uav`.**
6. **Did you understand what the research metrics meant?** **Mostly yes**, except `Brier`, `ECE`, `UT/UL`, `ACI`, and delta signs lacked definitions.
7. **Was it clear which capabilities were simulated rather than physically validated?** **Yes, 100% clear.**
8. **What would you improve first?** Fix `Live Twin Session` and `Recorded Replay`, clear state on preset switches, declutter 2D UAV labels, and surface the ~11 dB offset inline on `#/uav`.

---

### 7. System Usability Scale (SUS — AI-Simulated)
> *AI-simulated questionnaire output — NOT a human SUS measurement. Note: Agent 03's raw narrative accidentally printed `50.0 / 100`; exact Brooke (1986) formula applied to its 10 item ratings yields **`45.0 / 100`**, recorded below.*

| # | Item | Rating (1–5) | Contribution |
|---|---|---:|---:|
| 1 | I think that I would like to use this system frequently. | 3 | 2 |
| 2 | I found the system unnecessarily complex. | 3 | 2 |
| 3 | I thought the system was easy to use. | 3 | 2 |
| 4 | I think that I would need the support of a technical person to be able to use this system. | 4 | 1 |
| 5 | I found the various functions in this system were well integrated. | 3 | 2 |
| 6 | I thought there was too much inconsistency in this system. | 3 | 2 |
| 7 | I would imagine that most people would learn to use this system very quickly. | 2 | 1 |
| 8 | I found the system very cumbersome to use. | 2 | 3 |
| 9 | I felt very confident using the system. | 3 | 2 |
| 10 | I needed to learn a lot of things before I could get going with this system. | 4 | 1 |

**Exact Calculated SUS Score:** `(9 + 9) × 2.5 = 45.0 / 100` *(odd sum − 5 = `9`, 25 − even sum = `9`)*.

---

### 8. Testing Limitations
- Tested at `1280×800`.
- `Live Twin Session` (`Set Waypoint`, `Inject Fault`, `Async Sionna Verify`) could not be exercised because `Load Interactive Geometric Twin` left `SESSION: NOT_CREATED`.
- `Recorded Replay` could not be played because controls were disabled.
- Read-only scope (`POST /api/research/experiments` not called).
- Wall-clock task timings not measurable (`NOT_MEASURABLE`).

---

## Section 6 — Blind Evaluator 04: Software Developer
*Source file:* PHASE_19_AI_AGENT_04_SOFTWARE_DEVELOPER.md (158 lines, 14,916 bytes)

## PHASE 19 — AI Agent 04 Blind Usability Evaluation Report

> **EVALUATION TYPE: AI-SIMULATED BLIND USABILITY AUDIT — NOT A HUMAN PARTICIPANT STUDY**
>
> Findings in this report are generated by an isolated AI-based browser evaluator simulating a first-time visitor profile. They must NOT be entered into real human participant records (`PHASE_19_PARTICIPANT_LOG.csv`, `PHASE_19_TASK_RESULTS.csv`) and do NOT satisfy the external human participant acceptance requirement.

---

### 1. Metadata & Testing Conditions
- **Agent ID:** `AI_AGENT_04`
- **Assigned Profile:** Software Developer (familiar with web applications and software systems; zero knowledge of AetherSense codebase, no source code or dev docs access)
- **Target URL:** `http://127.0.0.1:8000/`
- **Execution Mode:** Fresh, isolated browser subagent session executed sequentially after Agent 03 with zero shared context and zero mode-name hints.
  - **Subagent ID:** `b47a366d-f3f0-43c1-b596-d61884362e61`
  - **Host-Verified Origin:** `http://127.0.0.1:8000` (blocked origins: `none`)
  - **Host-Verified Screenshot:** `browser_evidence/b47a366d-f3f0-43c1-b596-d61884362e61/final_step_53.png`
- **Viewports Tested:** Desktop `1440×900` across all 6 routes; Tablet `768×1024` across `#/`, `#/research`, `#/uav`, and `#/indoor`.
- **Release / Version Visibly Displayed:** **None visibly displayed** as an application version string (`vX.Y.Z`). Internal identifiers seen: `Phase 8.6`, `9.3`, `9.3.3`, `9.4`, `12–21`, `indoor_ekf_fresnel_risk_v1`, `phase21_dataset_manifest_v1`, commit `0e7a4d75`.
- **HTTP / Console / Loading Errors:** All visited routes returned HTTP 200 with zero failed XHR/fetch requests (`failedOrErrorReqs: []`). Status pill consistently showed `BACKEND CONNECTED` (`WS LIVE` on `#/uav`). Minor extra paint frame delay observed after hash transitions.

---

### 2. Route & Navigation Check

| Route | Exact Visible Nav Label | URL Reached | Load Status | Heading Hierarchy & Landmarks | Navigation / Consistency Issues |
|---|---|---|---|---|---|
| `#/` | `Home` / `AETHERSENSE` | `http://127.0.0.1:8000/#/` | OK (200) | `<h1>` → `<h2>` → `<h3>`; `<main>` present | Clean desktop bar; collapses cleanly to hamburger at `768×1024`. |
| `#/uav` | `Intelligence Systems` → `UAV Intelligence` / `Explore UAV Intelligence` | `http://127.0.0.1:8000/#/uav` | OK (200) | **No `<h1>` and no `<main>` landmark** | Dual nested sidebar scrollbars inside outer scroll; `Optimize` table clips; stale `Recorded Reason`. |
| `#/indoor` | `Intelligence Systems` → `Indoor Intelligence` / `Explore Indoor Intelligence` | `http://127.0.0.1:8000/#/indoor` | OK (200) | **No `<h1>`**; `<main>` present | **Broken cross-link context:** `Indoor Research Results` button goes to `#/research` but opens the **`UAV Research`** tab and leaves **`Intelligence Systems`** highlighted in navbar! |
| `#/research` | `Research & Validation` / `View Research & Validation` | `http://127.0.0.1:8000/#/research` | OK (200) | `<h1>` inside `<main>`; 3 tabs | Wraps cleanly at `768×1024`. `Stored Runs P16: 0` with API-only empty state. |
| `#/how-it-works` | `How It Works` | `http://127.0.0.1:8000/#/how-it-works` | OK (200) | Sections A–H (UAV-heavy) | Live snapshot shows `Twin Proposed -> Approved: —` and `Twin Safety Approved: —` beside `Multi-Net Actions Approved: 4 / 4` without explanation. |
| `#/about` | `About AetherSense` | `http://127.0.0.1:8000/#/about` | OK (200) | Clear principles & scope | Minor overlap with `#/` and `#/research` caveats. |

---

### 3. Individual Task Results

#### TASK 1 — UNDERSTAND THE CONCEPT (`#/`)
- **Task ID:** `TASK_1`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Dual-domain, software-simulated wireless network intelligence platform following **Predict → Optimize → Adapt → Verify**: senses urban/indoor changes, predicts upcoming SNR degradation, selects a better base station/AP or beam under deterministic `SafetyGate` rules, and counterfactually verifies outcomes.
- **Navigation Mistakes / Friction:** None on `#/`; all 3 CTAs visible above the fold at `1440×900` and `768×1024`.
- **Confusing Terminology:** `CSI`, `gNB`, `EKF/CI`, `Phase 8.6`, `Phase 9.3`, `indoor_wifi/` (codebase folder name leaked into UI).
- **Suggested Improvement:** Replace internal milestone/directory names (`Phase 8.6`, `Phase 9.3`, `indoor_wifi/`) on `#/` with plain-English capability labels and add tooltips for `gNB`, `CSI`, `EKF/CI`.
- **Confidence:** `HIGH`

#### TASK 2 — UAV INTELLIGENCE (`#/uav`)
- **Task ID:** `TASK_2`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Simulated ISAC + GNSS/IMU feed cooperative EKF+CI fusion (`Phase 9.2` + `9.3.2`) over a 125-building Munich mesh + dynamic obstacles (`DEMO_DYNAMIC_WALL`). `Phase 8.6 Causal ML` forecasts `Blockage Risk (1s)`, `Degradation Risk (1s)`, and `Predicted 1s SNR`. `FleetWideOptimizer` proposes link/beam actions within station capacity (`2 UAVs` on `gNB_primary`) maximizing Jain fairness (`0.999`). `DeterministicSafetyGate` validates hysteresis/confidence/backup viability, and `CounterfactualVerifier` compares post-action SNR against staying put.
- **Navigation Mistakes / Friction:** 4 modes swap the entire sidebar and inspector; `Live Multi-UAV` opens paused at Tick #5 of `D6_GNB_OUTAGE` with `UAV_01`/`UAV_04` already `INVALID`.
- **Confusing Terminology:** `ISAC`, `EKF+CI`, `gNB`, `Jain fairness`, `Metrics & B/A`, `CF Verified / Est. Helped`, `Sionna RT`, `EVAL_TRUTH_ISOLATED`, `radar=false`.
- **UI State Inconsistencies:**
  1. **Stale `Recorded Reason` in `Phase 9.4 7-Act Demo` (`Optimize` tab):** Acts 2–7 keep repeating `"UAV_01: Retained gNB_east B03..."` even when the table switches `UAV_01` to `gNB_backup B4` (`APPROVEDEXEC`).
  2. **Act 5 paradox:** `AI Predict` shows `Confidence / Valid: 74.2% / INVALID` (`fallback/hold safety rules apply`), yet `Optimize` simultaneously commits `UAV_01` `SWITCH_LINK` to `gNB_backup B4` (`APPROVEDEXEC`).
  3. **Persistent `inter_uav_separation_below_threshold`** across Acts 2–7 even when `VALID` and LoS clear.
  4. **Missing ~11 dB offset explanation** inside `#/uav`.
- **Actual Interface Problems:** Horizontal clipping of `Fleet Allocation Table` (`Approved` / `Gate / Exec`, concatenated `APPROVEDEXEC`); overlapping UAV labels on 2D canvas; nested internal sidebar scrollbars; missing `<h1>` and `<main>`.
- **Suggested Improvement:** Fix `Fleet Allocation Table` widths/wrapping, sync `Recorded Reason` with active tick, surface ~11 dB offset inline, add 2D label collision avoidance, and add semantic `<h1>`/`<main>`.
- **Confidence:** `HIGH`

#### TASK 3 — INDOOR INTELLIGENCE (`#/indoor`)
- **Task ID:** `TASK_3`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** 5 GHz Wi-Fi across 30 OFDM subcarriers (`AP_FRONT`, `AP_SIDE`, `AP_BACK` → `LAPTOP_A`, `LAPTOP_B`, `DISPLAY_C` in `CONFERENCE_ROOM`), modeling direct + single-bounce specular wall reflections. Movement disturbs CSI amplitude and unwrapped phase (`Sensing Pipeline Flow`). `Tracking & Stats` explicitly discloses auxiliary simulated ranging detections feed EKF tracking. `indoor_ekf_fresnel_risk_v1` forecasts obstruction probability, evaluates candidate AP/beam configs, gates via `Deterministic SafetyGate`, and logs counterfactuals.
- **Navigation Mistakes / Friction:** Clicking `Indoor Research Results` opens `#/research` on **`UAV Research`** tab and leaves **`Intelligence Systems`** highlighted in top nav!
- **Confusing Terminology:** `30 SUBC`, `RMS Delay Spread`, `Amp / Phase / RSSI Δ`, `ZERO-GT CONTROL`, `HELD-OUT EVALUATION LAYOUT`, `EKF Track + Std`, `ITRK_001 (C)`/`(T)`, `P_obs=1.00`, `REFLECT_S/E/W/N`.
- **UI State Inconsistencies:** At Tick 7 (`1 actor`), EKF reported `2 confirmed` tracks and `LAPTOP_B` executed `SWITCH_AP -> AP_SIDE B3 (DIRECT)` with rationale `utility gain +6.27 dB, P_obs=1.00`, counterfactually scored `UNNECESSARY_SWITCH (-2.7 dB)`. Movement Detection stayed `QUIET` on inspected ticks despite `CSI Variation 0.30`.
- **Actual Interface Problems:** `HUMAN_01 (GT)` overlaps `ITRK_001 (C)` near `DISPLAY_C`; left sidebar wraps/clips `"Single-Bounce Wall Reflections"` at bottom; missing `<h1>`; broken cross-link tab/nav state.
- **Suggested Improvement:** Route `Indoor Research Results` directly to `Indoor Research` tab and update active navbar highlight on hash change; add `(C)/(T)` and detection threshold legend; reduce sidebar scroll clipping.
- **Confidence:** `HIGH`

#### TASK 4 — RESEARCH EVIDENCE (`#/research`)
- **Task ID:** `TASK_4`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Examined `Phase 20A & 20B — Shift-Invariant Delta-SNR & Causal ACI Calibration` (`Phase 12–21 Evidence & Runs`). `Abs-RF` relies 76–94% on raw room signal level and collapses under `-82 dBm` interference (`MAE 7.81 / 9.10 / 11.14 dB`, `0.3% / 2.3% / 4.3%` coverage); `Delta-Ridge` eliminates interference collapse (`1.02 / 1.41 / 1.86 dB` MAE), and `Causal ACI` restores `90.8% / 90.7% / 90.1%` coverage. Limitations: simple persistence beats `Delta-Ridge` on clean unseen rooms (`0.908 / 1.176 / 1.531 dB`); simulation-only 2D ray tracing; `Stored Runs P16: 0` (API-only `POST /api/research/experiments`).
- **Navigation Mistakes / Friction:** Prompt says "Research Evidence & Runs"; nav says `Research & Validation`, with 3rd tab `Phase 12–21 Evidence & Runs`.
- **Confusing Terminology:** `UT / UL`, `ACI`, `ECE`, `Brier`, `p_holm`, `Cohen's d`, `PDR`, `Cap Viol.`, `RSS Close (MB)`, `SNR_DELTA_1 FIXED`, `ABL_UNACCELERATED`.
- **Actual Interface Problems:** No UI button to save a run (`0 RECORDS`, API-only instruction); dense multi-metric cells on `768×1024`.
- **Suggested Improvement:** Add inline legend for `UT/UL`, `ACI`, `ECE` and clarify/enable saving experiment runs via UI or collapse developer API text.
- **Confidence:** `HIGH`

#### TASK 5 — TRUST AND LIMITATIONS
- **Task ID:** `TASK_5`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Exclusively software-simulated (zero physical hardware tests), prominently disclosed on every route. Limitations verified: no physical UAV/SDR/Wi-Fi validation; indoor tracking uses auxiliary ranging detections (not pure CSI-only) + 2D ray tracing only; live UAV Phase 8.6 regressor has ~11 dB uncalibrated offset; greedy/reactive gains stem from gNB capacity violations; `N=10` p95 latency hit `258.64 ms` (+8.6 ms over `250 ms` target).
- **Suggested Improvement:** Surface the ~11 dB uncalibrated offset directly inside `#/uav` `AI Predict`.
- **Confidence:** `HIGH`

---

### 4. Positive Findings
1. Exceptional scientific honesty, provenance tracking, zero-GT isolation, held-out splits, and negative-result disclosure.
2. Clear visual and structural domain separation (blue UAV vs emerald Indoor).
3. Auditable pipeline timelines and counterfactual verification.
4. Rich interactive controls and filters.
5. Solid tablet responsiveness on `#/` and `#/research` at `768×1024`.

### 5. Negative Findings
1. Clipped `Fleet Allocation Table` (`APPROVEDEXEC`) in `#/uav` `Optimize`.
2. Stale `Recorded Reason` text in `#/uav` `Phase 9.4` `Optimize` tab.
3. Broken navigation context from `#/indoor` → `Indoor Research Results` (opens `UAV Research` tab + leaves `Intelligence Systems` highlighted).
4. 2D canvas label collisions on both `#/uav` and `#/indoor`.
5. Unexplained ~11 dB SNR offset inside `#/uav`.
6. Accessibility/landmark gaps (`#/uav` lacks `<h1>` and `<main>`; `#/indoor` lacks `<h1>`) and nested sidebar scrollbars.
7. API-only empty state for `Persisted Experiment Runs` (`0 RECORDS`).
8. Unexplained dashes on `#/how-it-works` live snapshot and internal jargon throughout.

---

### 6. Post-Test Questionnaire
1. **What do you think AetherSense actually does?** Software-simulated research testbed and digital twin for predictive wireless link management using sensing + ML forecasting + capacity-aware AP/gNB/beam selection + deterministic safety gating + counterfactual verification.
2. **Which section was easiest to understand?** `#/` and `#/about` for framing; `Phase 9.4 7-Act Demo` on `#/uav` once discovered.
3. **Which section was most confusing?** `#/uav` (`Live Multi-UAV` + `AI Predict`/`Optimize`) and `#/how-it-works`.
4. **Could you distinguish UAV Intelligence from Indoor Intelligence?** **Yes, very clearly.**
5. **Were the AI predictions and network decisions understandable?** **Partially** — structure is clear, but ~11 dB drop, Act 5 `INVALID` + `SWITCH_LINK`, stale `Recorded Reason`, and `LAPTOP_B` `UNNECESSARY_SWITCH` confused me.
6. **Did you understand what the research metrics meant?** **Mostly yes**, except `UT / UL`, `PDR`, `Cap Violations`, and `Jain Fairness` lacked inline definitions.
7. **Was it clear which capabilities were simulated rather than physically validated?** **Yes, 100% clear.**
8. **What would you improve first?** Fix `#/uav` `Optimize` table clipping and stale `Recorded Reason`, fix `#/indoor` → `Indoor Research Results` routing/nav highlight, and surface the ~11 dB offset inline on `#/uav`.

---

### 7. System Usability Scale (SUS — AI-Simulated)
> *AI-simulated questionnaire output — NOT a human SUS measurement.*

| # | Item | Rating (1–5) | Contribution |
|---|---|---:|---:|
| 1 | I think that I would like to use this system frequently. | 3 | 2 |
| 2 | I found the system unnecessarily complex. | 3 | 2 |
| 3 | I thought the system was easy to use. | 3 | 2 |
| 4 | I think that I would need the support of a technical person to be able to use this system. | 4 | 1 |
| 5 | I found the various functions in this system were well integrated. | 3 | 2 |
| 6 | I thought there was too much inconsistency in this system. | 3 | 2 |
| 7 | I would imagine that most people would learn to use this system very quickly. | 2 | 1 |
| 8 | I found the system very cumbersome to use. | 3 | 2 |
| 9 | I felt very confident using the system. | 3 | 2 |
| 10 | I needed to learn a lot of things before I could get going with this system. | 4 | 1 |

**Total SUS Score:** `(9 + 8) × 2.5 = 42.5 / 100`

---

### 8. Testing Limitations
- Read-only UI inspection only (no source code, no dev tools, no `POST /api/research/experiments`).
- Tested `1440×900` and `768×1024`; narrow phone (`<400px`) not tested.
- Discrete `Step` / `Next` transitions inspected rather than full 24–79 tick real-time playback.
- Did not click `UAV Research Artifacts` on `#/uav` (only `Indoor Research Results` and `View Research & Validation`).
- Wall-clock task timings not measurable (`NOT_MEASURABLE`).

---

## Section 7 — Blind Evaluator 05: Completely General Visitor
*Source file:* PHASE_19_AI_AGENT_05_GENERAL_VISITOR.md (152 lines, 14,183 bytes)

## PHASE 19 — AI Agent 05 Blind Usability Evaluation Report

> **EVALUATION TYPE: AI-SIMULATED BLIND USABILITY AUDIT — NOT A HUMAN PARTICIPANT STUDY**
>
> Findings in this report are generated by an isolated AI-based browser evaluator simulating a first-time visitor profile. They must NOT be entered into real human participant records (`PHASE_19_PARTICIPANT_LOG.csv`, `PHASE_19_TASK_RESULTS.csv`) and do NOT satisfy the external human participant acceptance requirement.

---

### 1. Metadata & Testing Conditions
- **Agent ID:** `AI_AGENT_05`
- **Assigned Profile:** Completely General Visitor (non-technical everyday visitor; no specialist knowledge of UAVs, wireless networking, AI research, or software engineering; zero prior knowledge of AetherSense)
- **Target URL:** `http://127.0.0.1:8000/`
- **Execution Mode:** Fresh, isolated browser subagent session executed sequentially after Agent 04 with zero shared context and zero mode-name hints.
  - **Subagent ID:** `e380a6e8-a0a9-4700-b7bd-845bfbd7c3bd`
  - **Host-Verified Origin:** `http://127.0.0.1:8000` (blocked origins: `none`)
  - **Host-Verified Screenshot:** `browser_evidence/e380a6e8-a0a9-4700-b7bd-845bfbd7c3bd/final_step_39.png`
- **Release / Version Visibly Displayed:** **None visibly displayed** for the web application. Only internal IDs appear (`Phase 8.6`, `Phase 9.4`, `indoor_ekf_fresnel_risk_v1`, `phase21_dataset_manifest_v1`, commit `0e7a4d75`).
- **HTTP / Console / Operational Errors:**
  - Homepage returned HTTP 200; header displayed `BACKEND CONNECTED` (`WS LIVE` on `#/uav`); zero console errors in HUD.
  - Visible in-app operational states: on `#/uav` (`D6_GNB_OUTAGE` Tick #6), `UAV_01` showed `74.2% / INVALID` (`Prediction marked invalid/unavailable`); on `D3_DYNAMIC_OBSTRUCTION` Tick #2, timeline logged `REGRESSED (CONTROLLER_FAILURE): actual=27.6 dB vs cf=29.9 dB (gain -2.3 dB)` and `-2.8 dB`.

---

### 2. Route & Navigation Check

| Route | Exact Visible Nav / Trigger Label(s) | URL Reached | Load Status | Navigation Issues |
|---|---|---|---|---|
| `#/` | `Home` / `AETHERSENSE` | `http://127.0.0.1:8000/#/` | Loaded (HTTP 200) | None. |
| `#/uav` | `Intelligence Systems` → `UAV Intelligence` / `Explore UAV Intelligence` | `http://127.0.0.1:8000/#/uav` | Loaded (`WS LIVE`) | None reaching route. |
| `#/indoor` | `Intelligence Systems` → `Indoor Intelligence` / `Explore Indoor Intelligence` | `http://127.0.0.1:8000/#/indoor` | Loaded | `Indoor Research Results` navigates to `#/research` but opens **`UAV Research`** tab instead of **`Indoor Research`**. |
| `#/research` | `Research & Validation` / `View Research & Validation` / `UAV Research Artifacts` / `Indoor Research Results` | `http://127.0.0.1:8000/#/research` | Loaded | `Indoor Research Results` does not pre-select the Indoor tab. |
| `#/how-it-works` *(extra)* | `How It Works` | `http://127.0.0.1:8000/#/how-it-works` | Loaded | Overlaps in purpose with `About AetherSense`; quickly becomes dense technical reference. |
| `#/about` *(extra)* | `About AetherSense` | `http://127.0.0.1:8000/#/about` | Loaded | Top-bar teal outline highlight remained on `How It Works` while on `#/about`. |

---

### 3. Individual Task Results

#### TASK 1 — UNDERSTAND THE CONCEPT (`#/`)
- **Task ID:** `TASK_1`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Computer simulation platform designed to keep wireless connections (city drones or indoor Wi-Fi) from dropping before something blocks or weakens the signal. Watches simulated surroundings, predicts upcoming signal drops, checks backup connections, switches early, and checks whether switching helped. Runs in software simulations only, not on real hardware.
- **Confusing Terminology:** `28 GHZ URBAN`, `SIMULATED RF`, `5 GHZ WI-FI CSI`, `Multi-gNB communication towers`, `Multi-UAV cooperative EKF/CI`, `Phase 8.6 causal link forecasting`, `Phase 9.3 fleet-wide optimization`, `30-subcarrier OFDM CSI plots`, `Multi-person EKF tracking`, `Deterministic SafetyGate control`, `/api/indoor/*`.
- **Missing Information:** Simple everyday "Why This Matters" example and plain-English glossary for `CSI`, `gNB`, `RF`, `EKF`, `OFDM`.
- **Supporting Evidence:** H1, hero summary, simulation banner, Experience A/B cards, `Scientific Separation`, `Simulation Disclosure`.
- **Suggested Improvement:** Pair/replace internal phase numbers and telecom acronyms on `#/` with everyday explanations and a short "Why This Matters" story.
- **Confidence:** `HIGH`

#### TASK 2 — UAV INTELLIGENCE (`#/uav`)
- **Task ID:** `TASK_2`
- **Completion Status:** `COMPLETED` *(heavy reliance on guided `Phase 9.4 7-Act Demo`; default live view was much harder to interpret)*
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Tracks drones over a 3D Munich building model using simulated radar (`ISAC`) and motion sensors (`GNSS/IMU`). In the 7-Act Demo, a moving obstacle (`DEMO_DYNAMIC_WALL`) crosses a drone's signal path; `Phase 8.6 Causal ML` forecasts 1 second ahead (`30.00 dB → 18.37 dB`, `-11.6 dB` drop); `FleetWideOptimizer` proposes switching from `gNB_primary` to `gNB_backup` within each tower's 2-drone limit; `DeterministicSafetyGate` checks safety before executing `SWITCH_LINK`; and `CounterfactualVerifier` checks whether switching beat staying.
- **Navigation Mistakes / Friction:** Opens paused on `D6_GNB_OUTAGE` Tick #6 with `UAV_01` showing `INVALID` prediction and `MAINTAIN`; only switching to `Phase 9.4 7-Act Demo` made the story clear. Switching to `D3_DYNAMIC_OBSTRUCTION` still showed `-11.2 dB` drop at `0.0%` blockage risk and `REGRESSED (CONTROLLER_FAILURE)`.
- **Confusing Terminology:** `gNB`, `ISAC`, `GNSS/IMU`, `EKF+CI`, `LoS/NLOS`, `SNR (dB)`, `Jain fairness`, `Sionna RT`, `FTRK_0001`, `B3`/`B4`, `hysteresis`, `dwell`, `cooldown`, `inter_uav_separation_below_threshold`, `slot_expanded_hungarian_plus_bounded_swaps`.
- **Actual Interface Problems:**
  - Overlapping map labels (`UAV_01..04`, `FTRK_*`, SNR text).
  - `Metrics & B/A` wraps to a second row.
  - `INTERACTIVE_GEOMETRIC_TWIN` badge clips in `Live Twin Session` sidebar (`INTERACTIVE_GEOMETRIC_T`).
  - Stale `Recorded Reason` text across Acts 4–5 and mixed `D6` + `D3` rows (`58 events`) after preset switch.
- **Suggested Improvement:** Make `Phase 9.4 7-Act Demo` the default/featured entry view, fix map label collisions, clear stale timeline/reason text on mode/preset switch, widen tab bar & badge container, and explain the ~11 dB prediction-scale caveat inline.
- **Confidence:** `HIGH`

#### TASK 3 — INDOOR INTELLIGENCE (`#/indoor`)
- **Task ID:** `TASK_3`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Models Wi-Fi routers and devices in rooms (`AP_FRONT`, `AP_SIDE`, `AP_BACK`; `LAPTOP_A/B`, `DISPLAY_C`). `"WHAT IS CSI?"` explains Channel State Information measures how Wi-Fi changes between transmitter and receiver. Walking across the path disturbs amplitude, phase, and `RSSI`. An `EKF` tracker combines that disturbance with simulated ranging detections to track where the person is and estimate blockage risk so `SafetyGate` can switch routers or wall-reflection paths.
- **Navigation Mistakes / Friction:** First single `Step` in `Sudden Blockage` showed `Movement Detected: NO`, `0.00` CSI variation, and `0%` risk; `Indoor Research Results` opened the UAV tab on `#/research`.
- **Confusing Terminology:** `30 SUBC`, `20 MHz OFDM`, `CSI Unwrapped Phase (rad)`, `RMS Delay Spread`, `Fresnel shadowing`, `ZERO-GT CONTROL`, `HELD-OUT EVALUATION LAYOUT`, `Single-Bounce Specular Wall Reflections`, `SIM_ISAC_ARRAY + CSI`, `P_obs=1.00`, `-82/-78/-72 dBm`.
- **Actual Interface Problems:** `Tracking & Stats` tab wraps onto row 2; tiny dim chart axis labels (`1511`, `1666`, `Subcarrier 1`); left sidebar clips `Single-Bounce Wall...` at `1280×800`; `Indoor Research Results` opens wrong tab.
- **Suggested Improvement:** Expand `"WHAT IS CSI?"` to explain `EKF`, `Ranging Detections`, and `Held-Out Layout`; keep 3 tabs on 1 row; enlarge chart axis text; fix `Indoor Research Results` deep-link.
- **Confidence:** `HIGH`

#### TASK 4 — RESEARCH EVIDENCE (`#/research`)
- **Task ID:** `TASK_4`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** Examined `Phase 15 — Adverse-Regime Indoor Benchmark` (`DOOR + AP FAULT + INTERFERENCE`). Leaving devices on `STATIC` caused `128` outage steps (`Mean SNR 35.71 dB`, `PDR 0.9092`, `106.33 Mbps`). `REACTIVE` had `0` outages (`42.40 dB`), while `FULL_INDOOR_AETHERSENSE` had `0` outages (`51.35 dB`, `PDR 1.0000`, `119.91 Mbps`, `Holm p = 1.53e-5` vs `STATIC` and `REACTIVE`). Limitations: simulation-only; simpler cooperative/greedy policies (`GREEDY_NON_COOP` and `COOPERATIVE_REACTIVE`, `51.39 dB`, `0` outages) essentially tied or slightly exceeded `FULL_INDOOR_AETHERSENSE` (`-0.0358 dB`, `Holm p = 0.1998`); baseline clean indoor benchmark had `0` outages across all policies; 2D-only ray tracing; auxiliary ranging detections; `0` stored runs.
- **Confusing Terminology:** `ROC-AUC`, `Brier`, `ECE`, `MAE`, `RMSE`, `R²`, `PDR`, `P10 SNR`, `Jain Fairness`, `Wilcoxon p`, `Cohen's d`, `Holm-Bonferroni`, `95% CI`, `Conformal 90% Cov (UT / UL)`, `SNR_DELTA_1 FIXED`, `Causal ACI`, `pytest / vitest`.
- **Actual Interface Problems:** Tiny dense 9-column table headers/decimals; API-only `POST /api/research/experiments` empty state (`0 RECORDS`); filters below fold.
- **Suggested Improvement:** Add 1-sentence plain-English takeaway + "higher/lower is better" cues above each benchmark table; soften developer API text.
- **Confidence:** `HIGH`

#### TASK 5 — TRUST AND LIMITATIONS
- **Task ID:** `TASK_5`
- **Completion Status:** `COMPLETED`
- **Actual Time Taken:** `NOT_MEASURABLE`
- **Assistance:** `NONE`
- **In-Own-Words Answer:** **100% clear it is simulation-only, NOT tested on real hardware.** Every page repeats `SIMULATION ONLY`, `HARDWARE NOT CONNECTED`, and `PHYSICAL VALIDATION NOT COMPLETED`. Limitation noticed: no physical room/field validation; Indoor cannot locate people using Wi-Fi CSI alone (uses simulated ranging detections) and uses 2D wall reflections only; UAV carries an ~11 dB regressor scale offset disclosed on `#/research`.
- **Suggested Improvement:** Add a plain-English "What This Means for Real-World Use" note summarizing how simulation differs from real routers/drones.
- **Confidence:** `HIGH`

---

### 4. Positive Findings
1. Exceptional scientific honesty and transparency (including openly warning not to overclaim indoor SNR gains as outage prevention).
2. Clear separation between UAV and Indoor domains.
3. Helpful `Phase 9.4 7-Act Demo` guided narrative on `#/uav`.
4. Plain-English `"WHAT IS CSI? (SIMULATED)"` card + `Sensing Pipeline Flow` on `#/indoor`.
5. Reliable loading with zero crashes.

### 5. Negative Findings
1. Overwhelming technical jargon and internal milestone naming (`Phase 8.6/9.3/9.4`, `slot_expanded_hungarian_plus_bounded_swaps`) with no layperson glossary.
2. Map label overlap on `#/uav`.
3. Stale `Recorded Reason`, mixed `D6`/`D3` timeline rows, and unexplained `REGRESSED (CONTROLLER_FAILURE)` / `INVALID` states.
4. Confusing `-11.6 dB` drop at `0.0%` blockage risk with no inline explanation.
5. Layout & nav glitches: wrapped tabs (`Metrics & B/A`, `Tracking & Stats`), clipped `INTERACTIVE_GEOMETRIC_TWIN` badge (`INTERACTIVE_GEOMETRIC_T`), `Indoor Research Results` opening UAV tab, stale `How It Works` highlight on `#/about`, tiny dim CSI axis labels, API-only `Stored Runs` empty state.

---

### 6. Post-Test Questionnaire
1. **What do you think AetherSense actually does?** Software simulator testing whether AI can predict wireless signal drops early (city drones or indoor Wi-Fi) and safely switch towers/routers ahead of time.
2. **Which section was easiest to understand?** `About AetherSense`, top half of `Home`, `"WHAT IS CSI?"` card, and the `7-Act Demo`.
3. **Which section was most confusing?** `Research & Validation` (`#/research`), bottom half of `How It Works`, and default `Live Multi-UAV`.
4. **Could you distinguish UAV Intelligence from Indoor Intelligence?** **Yes.**
5. **Were the AI predictions and network decisions understandable?** **Only partially** — 7-Act Demo made sense, live mode errors/drops were confusing.
6. **Did you understand what the research metrics meant?** **Mostly no** beyond `0` vs `128` outages and `Mbps`.
7. **Was it clear which capabilities were simulated rather than physically validated?** **Yes — extremely clear.**
8. **What would you improve first?** Add a plain-English glossary, make `7-Act Demo` the default UAV entry view, and fix overlapping map labels and stale reason/timeline text.

---

### 7. System Usability Scale (SUS — AI-Simulated)
> *AI-simulated questionnaire output — NOT a human SUS measurement.*

| # | Item | Rating (1–5) | Contribution |
|---|---|---:|---:|
| 1 | I think that I would like to use this system frequently. | 2 | 1 |
| 2 | I found the system unnecessarily complex. | 4 | 1 |
| 3 | I thought the system was easy to use. | 2 | 1 |
| 4 | I think that I would need the support of a technical person to be able to use this system. | 5 | 0 |
| 5 | I found the various functions in this system were well integrated. | 3 | 2 |
| 6 | I thought there was too much inconsistency in this system. | 3 | 2 |
| 7 | I would imagine that most people would learn to use this system very quickly. | 2 | 1 |
| 8 | I found the system very cumbersome to use. | 4 | 1 |
| 9 | I felt very confident using the system. | 2 | 1 |
| 10 | I needed to learn a lot of things before I could get going with this system. | 5 | 0 |

**Total SUS Score:** `(6 + 4) × 2.5 = 25.0 / 100`

---

### 8. Testing Limitations
- Read-only non-technical exploration (no custom run creation, no fault injection, no full multi-tick runs across all scenarios).
- No source code, backend APIs, or developer docs inspected.
- Wall-clock task timings not measurable (`NOT_MEASURABLE`).

---

## Section 8 — Structured Data: AI Agent Participant Log (CSV)
*Source file:* PHASE_19_AI_AGENT_PARTICIPANT_LOG.csv (6 lines, 2,085 bytes)

`csv
evaluation_type,participant_id,profile,subagent_id,execution_mode,blind_status,release_version_visible,url_tested,host_verified_origin,blocked_origins,viewports_tested,tasks_attempted,tasks_completed,tasks_partial,tasks_failed,tasks_not_executable,sus_q1,sus_q2,sus_q3,sus_q4,sus_q5,sus_q6,sus_q7,sus_q8,sus_q9,sus_q10,sus_score_calculated,counts_toward_human_requirement,notes
AI_SIMULATED_NOT_HUMAN,AI_AGENT_01,Non-Technical College Student,0a009fda-25bd-4eb8-9a81-c52a785ac799,SEQUENTIAL_ISOLATED_BROWSER,BLIND_NO_SOURCE_OR_DOCS,NONE_VISIBLY_DISPLAYED,http://127.0.0.1:8000/,http://127.0.0.1:8000,none,"1280x800 (narrow rendered layout observed); 568x770",5,5,0,0,0,2,4,3,4,4,3,2,3,2,4,37.5,FALSE,"AI-simulated only. Not human evidence."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_02,Engineering Student,428504c8-3d8a-48e8-9921-a5f4ba7da483,SEQUENTIAL_ISOLATED_BROWSER,BLIND_NO_SOURCE_OR_DOCS,NONE_VISIBLY_DISPLAYED,http://127.0.0.1:8000/,http://127.0.0.1:8000,none,"1280x800",5,5,0,0,0,3,3,3,4,4,3,3,2,3,4,50.0,FALSE,"AI-simulated only. Not human evidence."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_03,UAV and Wireless Technology Enthusiast,c4704386-44ab-4dd6-ad91-989c171227a7,SEQUENTIAL_ISOLATED_BROWSER,BLIND_NO_SOURCE_OR_DOCS_MINOR_MODE_NAMES_HINT,NONE_VISIBLY_DISPLAYED,http://127.0.0.1:8000/,http://127.0.0.1:8000,none,"1280x800",5,5,0,0,0,3,3,3,4,3,3,2,2,3,4,45.0,FALSE,"AI-simulated only. Agent prose wrote 50.0; exact Brooke (1986) recalculation is 45.0."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_04,Software Developer,b47a366d-f3f0-43c1-b596-d61884362e61,SEQUENTIAL_ISOLATED_BROWSER,BLIND_NO_SOURCE_OR_DOCS,NONE_VISIBLY_DISPLAYED,http://127.0.0.1:8000/,http://127.0.0.1:8000,none,"1440x900; 768x1024",5,5,0,0,0,3,3,3,4,3,3,2,3,3,4,42.5,FALSE,"AI-simulated only. Not human evidence."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_05,Completely General Visitor,e380a6e8-a0a9-4700-b7bd-845bfbd7c3bd,SEQUENTIAL_ISOLATED_BROWSER,BLIND_NO_SOURCE_OR_DOCS,NONE_VISIBLY_DISPLAYED,http://127.0.0.1:8000/,http://127.0.0.1:8000,none,"1280x800",5,5,0,0,0,2,4,2,5,3,3,2,4,2,5,25.0,FALSE,"AI-simulated only. Not human evidence."
`

---

## Section 9 — Structured Data: AI Agent Task Results (CSV)
*Source file:* PHASE_19_AI_AGENT_TASK_RESULTS.csv (26 lines, 6,301 bytes)

`csv
evaluation_type,participant_id,task_id,completion_status,time_taken,assistance,confidence,key_observation,main_friction_or_defect
AI_SIMULATED_NOT_HUMAN,AI_AGENT_01,TASK_1,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Understood simulation-only proactive wireless concept on #/.","Unexplained jargon (CSI, gNB, EKF/CI, Phase 8.6/9.3, indoor_wifi/); narrow menu wrap."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_01,TASK_2,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Understood UAV sensing/prediction/optimization loop with high confusion on AI Predict.","-10.9 dB SNR drop at 0.0% blockage risk; flattened Jain Fairness chart; overlapping map labels; disabled Step during preset load."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_01,TASK_3,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"WHAT IS CSI? card explained Wi-Fi CSI disturbance well.","Obstruction 100% while Movement QUIET; clipped COUNTERFACTUA header; room label overlap."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_01,TASK_4,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Read D8_COMBINED_ADVERSE & indoor caveats; low statistical comprehension.","Dense jargon (Brier, ECE, Cohen d, Holm p, ACI); API-only 0 stored runs; raw paths exposed."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_01,TASK_5,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Correctly identified simulation-only and auxiliary ranging limitation.","Technical wording of limitations (SDR, NIC, ranging detections)."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_02,TASK_1,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Clear PREDICT->OPTIMIZE->ADAPT->VERIFY loop and domain separation.","Loop order differs between #/ (ADAPT->VERIFY) and #/how-it-works (Verify->Adapt); acronym gaps."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_02,TASK_2,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Traced ISAC+GNSS -> EKF+CI -> Phase 8.6 -> FleetWideOptimizer -> SafetyGate -> CounterfactualVerifier.","Stale Recorded Reason across 7 Acts; Act 7 lands at Tick 16; -10.9 dB offset hidden; clipped Fleet Allocation Table; missing h1."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_02,TASK_3,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Understood CSI + ranging EKF + single-bounce specular reflections.","Expected Drop 12.0 dB vs 49.9->37.2 (12.7 dB); Packet Status DELAYED at 59.1 dB SNR; tab wrap; missing h1."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_02,TASK_4,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Analyzed Phase 9.4 D8 + Phase 20A/20B accurately including limitations.","Top 0-outage caveat contradicts Phase 15/20C (STATIC 128 outages); faint active tab; ablation delta sign."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_02,TASK_5,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Correctly identified simulation-only, auxiliary ranging, 2D RT, ~11 dB offset.","WS LIVE / Live Multi-UAV wording can momentarily imply physical live stream."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_03,TASK_1,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Distinguished digital link/beam selection from physical RF routing.","ALTERNATIVE ROUTE SELECTED wording implies routing vs handover; Phase 8.6/9.3 jargon."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_03,TASK_2,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Verified D3, D6_GNB_OUTAGE rebalancing, and 7-Act Demo.","Live Twin Session stayed NOT_CREATED; Recorded Replay controls disabled; D3->D6 mixed timeline + inverted SNR x-axis; label overlap; table clip."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_03,TASK_3,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Verified CSI shifts, REFLECT_S/N/W, SafetyGate cooldown rejection.","Left sidebar clipped Single-Bounce Wall Reflections at 1280x800; cooldown reason hidden in bottom table."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_03,TASK_4,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Compared FULL_AETHERSENSE vs COOPERATIVE_REACTIVE and Phase 20A/20B.","Empty — columns (Worst-UAV, Handovers); Brier/ECE/ACI/UT-UL unexplained; delta sign ambiguity."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_03,TASK_5,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Identified simulation-only, 38.99% CSI FNR, ~11 dB offset, N=10 258.64ms p95.","~11 dB offset not disclosed inside #/uav."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_04,TASK_1,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Clear dual-domain structure and above-fold CTAs at 1440x900 and 768x1024.","Phase 8.6/9.3 and indoor_wifi/ leaked on #/; unexplained acronyms."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_04,TASK_2,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Mapped full UAV pipeline across Live Multi-UAV and 7-Act Demo.","APPROVEDEXEC clip; stale Recorded Reason; Act 5 INVALID+SWITCH_LINK paradox; missing h1 & main; nested scrollbars."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_04,TASK_3,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Mapped 5-step Indoor pipeline and held-out room layout.","Indoor Research Results opens UAV tab + keeps Intelligence Systems highlighted; missing h1; label overlap; sidebar clip."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_04,TASK_4,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Interpreted Phase 20A/20B Delta-Ridge + Causal ACI vs persistence baseline.","Stored Runs 0 RECORDS API-only workflow; UT/UL/ACI legends missing."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_04,TASK_5,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Identified simulation-only, ranging dependency, 2D RT, ~11 dB offset, N=10 throttling.","~11 dB offset missing inside #/uav; unexplained dashes on #/how-it-works."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_05,TASK_1,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Understood general simulation concept of keeping wireless links from dropping.","Heavy telecom/engineering jargon and no everyday Why This Matters story."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_05,TASK_2,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Understood UAV concept via 7-Act Demo; default Live Multi-UAV confusing.","Opens paused on D6 Tick #6 INVALID; stale Recorded Reason; mixed D6+D3 timeline; overlapping labels; INTERACTIVE_GEOMETRIC_T badge clip."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_05,TASK_3,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"WHAT IS CSI? box made Indoor concept approachable.","Tab wrapping; tiny dim CSI axis labels; sidebar clip; Indoor Research Results opens UAV tab; How It Works highlight stuck on #/about."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_05,TASK_4,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"Read Phase 15 adverse benchmark including close tie with GREEDY/COOP_REACTIVE.","Very hard stats jargon; tiny 9-column tables; no plain-English takeaways; API-only 0 records."
AI_SIMULATED_NOT_HUMAN,AI_AGENT_05,TASK_5,COMPLETED,NOT_MEASURABLE,NONE,HIGH,"100% clear simulation-only and ranging limitation.","Plain-English sim-to-real gap summary missing."
`

---

## Section 10 — Structured Data: AI Agent Findings (JSON)
*Source file:* PHASE_19_AI_AGENT_FINDINGS.json (154 lines, 8,383 bytes)

`json
{
  "evaluation_type": "AI_SIMULATED_BLIND_USABILITY_AUDIT_NOT_HUMAN_PARTICIPANT_STUDY",
  "counts_toward_human_requirement": false,
  "real_human_participants_recorded": 0,
  "overall_status": {
    "ai_usability_audit": "COMPLETED",
    "phase_19_human_usability": "PENDING",
    "overall_research_release": "PARTIAL PASS"
  },
  "testing_environment": {
    "url": "http://127.0.0.1:8000/",
    "release_version_visibly_displayed": null,
    "internal_identifiers_observed": [
      "phase21_dataset_manifest_v1",
      "commit 0e7a4d75",
      "indoor_ekf_fresnel_risk_v1",
      "random_forest v1.0.0"
    ],
    "server_startup_note": "Not initially running; started via run_aethersense.py serve --host 127.0.0.1 --port 8000 serving existing dashboard/dist/index.html.",
    "execution_mode": "5 separate isolated browser subagents executed sequentially with zero shared context"
  },
  "sus_summary_ai_simulated": {
    "note": "AI-simulated Brooke (1986) SUS outputs calculated strictly from raw 1-5 ratings. Not human SUS measurements.",
    "scores": {
      "AI_AGENT_01": 37.5,
      "AI_AGENT_02": 50.0,
      "AI_AGENT_03": 45.0,
      "AI_AGENT_04": 42.5,
      "AI_AGENT_05": 25.0
    },
    "mean": 40.0,
    "min": 25.0,
    "max": 50.0
  },
  "findings": [
    {
      "id": "F-01",
      "severity": "P0",
      "category": "Data Integrity / Scientific Accuracy",
      "title": "Contradictory '0 outages' caveat on #/research vs Phase 15 & 20C benchmarks",
      "agents": ["AI_AGENT_02"],
      "routes": ["#/research"],
      "evidence": "Top CRITICAL RESEARCH CAVEATS banner states 'all reported indoor policies recorded 0 outages', while Phase 15 and Phase 20C tables on Phase 12-21 Evidence & Runs report STATIC: 128 and SENSING_PRIORITY: 2 outage steps."
    },
    {
      "id": "F-02",
      "severity": "P0",
      "category": "Broken Core Functionality",
      "title": "Live Twin Session fails to initialize and Recorded Replay controls are disabled",
      "agents": ["AI_AGENT_03"],
      "routes": ["#/uav"],
      "evidence": "Clicking 'Load Interactive Geometric Twin' left SESSION: NOT_CREATED with all inspector fields '—'; in Recorded Replay, Start Replay, Reset, and trajectory dropdown were disabled."
    },
    {
      "id": "F-03",
      "severity": "P1",
      "category": "Misleading / Unexplained Prediction State",
      "title": "UAV AI Predict shows ~11 dB predicted SNR drop at 0% blockage risk without inline calibration warning",
      "agents": ["AI_AGENT_01", "AI_AGENT_02", "AI_AGENT_03", "AI_AGENT_04", "AI_AGENT_05"],
      "routes": ["#/uav"],
      "evidence": "All 5 agents observed ~28-30 dB -> ~18-19 dB (-10.4 to -11.6 dB) under 'Why Is This Link Expected to Degrade?' despite Blockage Risk 0.0% and clear LoS. Offset (~11 dB Sionna RT vs 16-beam) is disclosed only on #/research."
    },
    {
      "id": "F-04",
      "severity": "P1",
      "category": "State Synchronization Bug",
      "title": "Stale Recorded Reason in Phase 9.4 7-Act Demo Optimize tab & mixed timeline/chart state across preset changes",
      "agents": ["AI_AGENT_02", "AI_AGENT_03", "AI_AGENT_04", "AI_AGENT_05"],
      "routes": ["#/uav"],
      "evidence": "Recorded Reason stayed frozen on earlier Live Multi-UAV 'Retained gNB_...' text during Acts 2-7 even when table showed SWITCH_LINK to gNB_backup B4; switching D3<->D6 mixed timeline rows and inverted SNR chart x-axis (1.3s left, 0.5s right); Act 7 lands at Tick 16 describing ticks 17-24."
    },
    {
      "id": "F-05",
      "severity": "P1",
      "category": "Comprehension / Terminology",
      "title": "Unexplained RF, ML, and statistical jargon & internal Phase labels across all routes",
      "agents": ["AI_AGENT_01", "AI_AGENT_02", "AI_AGENT_03", "AI_AGENT_04", "AI_AGENT_05"],
      "routes": ["#/", "#/uav", "#/indoor", "#/research"],
      "evidence": "Acronyms gNB, CSI (on #/), ISAC, EKF/CI, OFDM, Brier, ECE, Holm p, Cohen d, Conformal 90% Cov (UT/UL), Causal ACI, and internal labels (Phase 8.6/9.3/9.4, indoor_wifi/, domain_calibration.py, POST /api/research/experiments) lack beginner-friendly explanations."
    },
    {
      "id": "F-06",
      "severity": "P1",
      "category": "Broken Cross-Link Navigation",
      "title": "'Indoor Research Results' button on #/indoor opens UAV Research tab and leaves wrong nav item highlighted",
      "agents": ["AI_AGENT_04", "AI_AGENT_05"],
      "routes": ["#/indoor", "#/research", "#/about"],
      "evidence": "Clicking 'Indoor Research Results' navigates to #/research with 'UAV Research' tab active instead of 'Indoor Research' and leaves 'Intelligence Systems' highlighted. Agent 05 also noted active outline staying on 'How It Works' when visiting #/about."
    },
    {
      "id": "F-07",
      "severity": "P1",
      "category": "Data Visualization Defect",
      "title": "Jain Fairness (0-1) and Tick Latency (ms) share a single y-axis, flattening Fairness",
      "agents": ["AI_AGENT_01"],
      "routes": ["#/uav"],
      "evidence": "Metrics & B/A plots Jain Fairness (~0.99) and Tick Latency (up to 144 ms) on the same -1 to 144 y-axis."
    },
    {
      "id": "F-08",
      "severity": "P2",
      "category": "Layout / Clipping / Overflow",
      "title": "Table clipping, badge truncation, and right-panel tab wrapping",
      "agents": ["AI_AGENT_01", "AI_AGENT_02", "AI_AGENT_03", "AI_AGENT_04", "AI_AGENT_05"],
      "routes": ["#/uav", "#/indoor"],
      "evidence": "Fleet Allocation Table clips Approved and Gate/Exec (APPROVEDEXEC concatenated); Indoor audit log clips COUNTERFACTUAL as COUNTERFACTUA; INTERACTIVE_GEOMETRIC_TWIN clips as INTERACTIVE_GEOMETRIC_T; tabs Metrics & B/A and Tracking & Stats wrap to 2 rows."
    },
    {
      "id": "F-09",
      "severity": "P2",
      "category": "Canvas Readability",
      "title": "2D map/room label collisions on #/uav and #/indoor",
      "agents": ["AI_AGENT_01", "AI_AGENT_02", "AI_AGENT_03", "AI_AGENT_04", "AI_AGENT_05"],
      "routes": ["#/uav", "#/indoor"],
      "evidence": "UAV_01..04 and FTRK_* labels pile up in the center of the Munich map; HUMAN_01 (GT), ITRK_001 (C), and DESK_BANK_A overlap on the Indoor floor plan."
    },
    {
      "id": "F-10",
      "severity": "P2",
      "category": "Comprehension / Status Clarity",
      "title": "Apparent contradictions and unexplained status flags in Indoor & UAV inspectors",
      "agents": ["AI_AGENT_01", "AI_AGENT_02", "AI_AGENT_04", "AI_AGENT_05"],
      "routes": ["#/uav", "#/indoor", "#/how-it-works"],
      "evidence": "Indoor: Obstruction Prob 100% while Movement Detection is QUIET (stationary blocker); Expected Drop 12.0 dB vs 49.9->37.2 dB (12.7 dB); Packet Status DELAYED at 59.1 dB SNR. UAV: persistent inter_uav_separation_below_threshold and Act 5 INVALID+SWITCH_LINK. How It Works: loop order Verify->Adapt vs #/ ADAPT->VERIFY; unexplained dashes."
    },
    {
      "id": "F-11",
      "severity": "P2",
      "category": "Accessibility / Semantic HTML",
      "title": "Missing <h1> on #/uav and #/indoor; missing <main> on #/uav",
      "agents": ["AI_AGENT_02", "AI_AGENT_03", "AI_AGENT_04"],
      "routes": ["#/uav", "#/indoor"],
      "evidence": "UAV Workspace lacks both h1 and main landmark; Indoor Workspace lacks h1."
    },
    {
      "id": "F-12",
      "severity": "P2",
      "category": "Empty States / UX",
      "title": "Empty '—' columns and API-only '0 RECORDS' message on #/research",
      "agents": ["AI_AGENT_01", "AI_AGENT_02", "AI_AGENT_03", "AI_AGENT_04", "AI_AGENT_05"],
      "routes": ["#/research"],
      "evidence": "Phase 9.4 Worst-UAV (dB) and Handovers show '—'; Stored Runs shows 0 with 'Use POST /api/research/experiments'."
    },
    {
      "id": "F-13",
      "severity": "P3",
      "category": "Metadata / Trust Polish",
      "title": "No top-level release version displayed; 'Live' wording could briefly blur with field telemetry; inconsistent Research button labels",
      "agents": ["AI_AGENT_01", "AI_AGENT_02", "AI_AGENT_03", "AI_AGENT_04", "AI_AGENT_05"],
      "routes": ["#/", "#/uav", "#/indoor", "#/research"],
      "evidence": "No app version shown in header/footer; 'WS LIVE' / 'Live Multi-UAV' beside 'SIMULATION MODE'; buttons vary across UAV Research Artifacts / Indoor Research Results / Research & Validation; 'ALTERNATIVE ROUTE SELECTED' wording on #/."
    }
  ]
}
`

---
