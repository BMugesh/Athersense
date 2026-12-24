# PHASE 19 — AI-Simulated Blind Usability Audit Synthesis Report

> [!IMPORTANT]
> **EVALUATION TYPE: AI-SIMULATED BLIND USABILITY AUDIT — NOT A HUMAN PARTICIPANT STUDY**
>
> All observations, task outcomes, quotes, and System Usability Scale (SUS) scores in this report originate solely from five isolated AI browser evaluator sessions simulating first-time visitor profiles. **Zero real human participants are recorded here.** These findings must **NOT** be copied into `PHASE_19_PARTICIPANT_LOG.csv` or `PHASE_19_TASK_RESULTS.csv`, and they do **NOT** satisfy Phase 19's external human usability requirement.

---

## 1. Executive Summary & Acceptance Status

### Acceptance Verdicts
- **AI USABILITY AUDIT: COMPLETED**
- **PHASE 19 HUMAN USABILITY: PENDING**
- **OVERALL RESEARCH RELEASE: PARTIAL PASS**

### High-Level Synthesis
Five independent, blind AI browser agents—spanning a completely general visitor through a software developer and a UAV/wireless enthusiast—evaluated the live AetherSense web application at `http://127.0.0.1:8000/` with zero access to source code, ML models, or project documentation.

Across all **5 simulated profiles** and **25 task attempts** (`5 tasks × 5 agents`), every task reached `COMPLETED` status (`25 COMPLETED`, `0 PARTIAL`, `0 FAILED`, `0 NOT_EXECUTABLE`), with `NONE` assistance required and `HIGH` evaluator self-reported confidence. However, "completion" frequently reflected evaluator persistence through friction rather than effortless comprehension: all five profiles encountered heavy RF/ML/statistical jargon, unexplained live prediction anomalies, visual clipping/label pile-ups, and state-synchronization glitches.

At the same time, **scientific honesty and simulation-only transparency were unanimously praised** (5/5 agents). Every profile cleanly understood that AetherSense is a software simulation with no physical UAV/SDR/Wi-Fi hardware connected, clearly distinguished the **UAV (28 GHz urban)** domain from the **Indoor (5 GHz Wi-Fi CSI)** domain, and spotted key limitations including the auxiliary simulated ranging dependency for indoor tracking.

### Cross-Check Counts & Task Summary
| Metric | Value | Source Cross-Check |
|---|---:|---|
| Simulated AI Profiles Evaluated | `5` | `PHASE_19_AI_AGENT_PARTICIPANT_LOG.csv` (`5` rows, `counts_toward_human_requirement = FALSE`) |
| Real Human Participants Recorded | `0` | `PHASE_19_AI_AGENT_FINDINGS.json` (`real_human_participants_recorded: 0`) |
| Total Tasks Attempted | `25` | `PHASE_19_AI_AGENT_TASK_RESULTS.csv` (`5` tasks × `5` agents) |
| Tasks `COMPLETED` / `PARTIAL` / `FAILED` / `NOT_EXECUTABLE` | `25 / 0 / 0 / 0` | `PHASE_19_AI_AGENT_PARTICIPANT_LOG.csv` |
| Wall-Clock Task Time | `NOT_MEASURABLE` (25/25) | AI browser step execution cannot substitute for human timing |
| Assistance Required | `NONE` (25/25) | Blind isolated sessions |
| Cataloged Defects (`PHASE_19_AI_AGENT_FINDINGS.json`) | `13` (`2 P0`, `5 P1`, `5 P2`, `1 P3`) | See Section 11 for full register & remediation scope |

### AI-Simulated SUS Summary (Brooke 1986 Formula)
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

### Host-Verified Testing Conditions & Release Version Observation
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

## 2. Individual Profile Summaries

| Agent ID & Profile | Tasks (`T1–T5`) | Easiest / Most Confusing | Key Strengths Noted | Top Pain Points | SUS (Exact) |
|---|---|---|---|---|---:|
| **`AI_AGENT_01`**<br>Non-Technical College Student | `5 / 5 COMPLETED`<br>*(low stats comprehension on T4)* | Easiest: `#/indoor`, `#/`<br>Confusing: `#/research`, `#/uav` technical panels | Clear sim-only banner; `WHAT IS CSI?` box; `Sensing Pipeline Flow`; wall reflection `REFLECT_S`; 7-Act Demo | Heavy RF/ML/stats jargon; `-10.9 dB` drop at `0.0%` blockage risk; flattened `Jain Fairness` chart; `COUNTERFACTUA` clip; map overlaps; `100%` obstruction while `QUIET` | **37.5** |
| **`AI_AGENT_02`**<br>Engineering Student | `5 / 5 COMPLETED` | Easiest: `#/indoor`, `#/how-it-works`<br>Confusing: `#/uav` live inspector, specialist `#/research` stats | Scientific honesty; live 30-subcarrier plots; `DeterministicSafetyGate` & `LLM in Control Loop: FALSE`; zero HTTP/console errors | `#/research` `"0 outages"` caveat vs `Phase 15`/`20C` `128` outages; stale `Recorded Reason` & Act 7 `Tick 16`; `12.0` vs `12.7 dB` indoor drop; `DELAYED` at `59.1 dB`; table clip; missing `<h1>` | **50.0** |
| **`AI_AGENT_03`**<br>UAV & Wireless Enthusiast | `5 / 5 COMPLETED`<br>*(partial feature failures in 2 UAV modes)* | Easiest: `#/indoor`, `#/about`, `#/`<br>Confusing: `#/uav` | Honest anti-hype disclosures; domain separation; `REFLECT_S/N/W` + `cooldown_active` audit log; reproducible hashes (`0e7a4d75`) | `Live Twin Session` stuck `NOT_CREATED`; `Recorded Replay` disabled; `D3`→`D6` mixed timeline & inverted SNR x-axis; empty `—` columns on `#/research`; `~11 dB` offset hidden | **45.0**<br>*(prose: `50.0`)* |
| **`AI_AGENT_04`**<br>Software Developer | `5 / 5 COMPLETED` | Easiest: `#/`, `#/about`, 7-Act Demo once found<br>Confusing: `#/uav` live mode, `#/how-it-works` | Provenance & zero-GT isolation; blue/emerald domain styling; tablet responsiveness (`768×1024`); rich filters | `Indoor Research Results` opens `UAV Research` tab + keeps `Intelligence Systems` highlighted; `APPROVEDEXEC` clip; stale `Recorded Reason`; Act 5 `INVALID`+`SWITCH_LINK`; missing `<h1>`/`<main>` | **42.5** |
| **`AI_AGENT_05`**<br>Completely General Visitor | `5 / 5 COMPLETED`<br>*(heavy reliance on 7-Act Demo for T2)* | Easiest: `#/about`, top `#/`, `WHAT IS CSI?`, 7-Act Demo<br>Confusing: `#/research`, bottom `#/how-it-works`, default `Live Multi-UAV` | Exceptional transparency; domain separation; 7-Act narrative; `"WHAT IS CSI?"` card | Overwhelming jargon (`slot_expanded_hungarian_plus_bounded_swaps`); default `D6 Tick #6 INVALID`; `INTERACTIVE_GEOMETRIC_T` clip; `How It Works` highlight stuck on `#/about`; tiny dim CSI axis labels | **25.0** |

Source reports: [PHASE_19_AI_AGENT_01_NON_TECHNICAL_STUDENT.md](file:///c:/Mugi/Projects/Athersense/PHASE_19_AI_AGENT_01_NON_TECHNICAL_STUDENT.md), [PHASE_19_AI_AGENT_02_ENGINEERING_STUDENT.md](file:///c:/Mugi/Projects/Athersense/PHASE_19_AI_AGENT_02_ENGINEERING_STUDENT.md), [PHASE_19_AI_AGENT_03_UAV_WIRELESS_ENTHUSIAST.md](file:///c:/Mugi/Projects/Athersense/PHASE_19_AI_AGENT_03_UAV_WIRELESS_ENTHUSIAST.md), [PHASE_19_AI_AGENT_04_SOFTWARE_DEVELOPER.md](file:///c:/Mugi/Projects/Athersense/PHASE_19_AI_AGENT_04_SOFTWARE_DEVELOPER.md), [PHASE_19_AI_AGENT_05_GENERAL_VISITOR.md](file:///c:/Mugi/Projects/Athersense/PHASE_19_AI_AGENT_05_GENERAL_VISITOR.md).

---

## 3. Cross-Agent Recurring Problems (2+ Agents)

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

## 4. Single-Profile Unique Findings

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

## 5. Technical Terminology & Acronym Barrier Analysis

| Category | Exact Terms Observed in UI | Who Struggled | Plain-Language Translation Needed |
|---|---|---|---|
| **Wireless / RF Core** | `28 GHZ URBAN`, `5 GHZ WI-FI CSI`, `SIMULATED RF`, `gNB` (`gNB_primary/backup/east`), `OFDM`, `30 SUBC` / `20 MHz OFDM`, `CSI Unwrapped Phase (rad)`, `RMS Delay Spread`, `RSSI -42.1 dBm`, `SNR (dB)`, `transient Fresnel shadowing`, `Co-Channel Interference`, `LoS/NLOS`, `Single-Bounce Specular Wall Reflections`, `B3/B4/B5/B12` | Non-technical (`01, 05`) severely; Eng/Dev (`02, 04`) partly (`CSI`, `gNB`, `Fresnel`, `OFDM`, `RMS Delay Spread`) | Short tooltips/glossary: e.g., `gNB` = 5G base-station tower; `CSI` = fine-grained Wi-Fi wave snapshot; `SNR` = signal strength above noise (higher = clearer); `LoS` = clear straight line; `B3/B4` = directional antenna beam IDs. |
| **Sensing, Tracking & Fusion** | `ISAC`, `GNSS/IMU`, `EKF/CI`, `Covariance Intersection`, `FTRK_0001 (TENTATIVE)/(T)/(C)`, `ITRK_001 (C)`, `GT`, `ZERO-GT CONTROL`, `EVAL_TRUTH_ISOLATED`, `radar=false`, `SIM_ISAC_ARRAY + CSI`, `auxiliary ranging detections`, `Clutter`, `Coasting`, `P_obs` | All 5 profiles (`01–05`) on `ISAC`, `EKF/CI`, `ZERO-GT`, `FTRK`/`ITRK` | Explain `(T)` = Tentative / `(C)` = Confirmed; `ZERO-GT` = system does not peek at hidden true positions; translate `"auxiliary ranging detections"` to `"a separate simulated distance sensor alongside Wi-Fi"` (`01`). |
| **ML, Statistics & Benchmarks** | `F1`, `ROC-AUC`, `Brier`, `ECE`, `MAE`, `RMSE`, `R²`, `P10 SNR`, `Jain Fairness`, `PDR`, `Wilcoxon p`, `Cohen's d`, `Holm-Bonferroni` / `p_holm`, `95% CI`, `Conformal 90% Cov (UT / UL)`, `Causal ACI`, `Abs-RF MAE (Intf)`, `Delta-Ridge MAE (Intf)`, `SNR_DELTA_1 FIXED`, `Zero Leakage`, `Pareto Frontier`, `HistGradientBoosting`, `CalibratedRandomForest`, `TemporalContextMLP`, `ABL_NO_*`, `ABL_UNACCELERATED`, `p50/p95/p99`, `RSS Close (MB)` | Non-technical (`01, 05`) almost total barrier; Technical (`02, 03, 04`) still lacked `UT/UL`, `ACI`, `Brier`, `ECE`, `Holm p`, `Cohen's d`, `PDR`, `Jain Fairness` formula | Add `↑ higher better / ↓ lower better` column cues, 1-sentence plain-English takeaway above every benchmark table, and compact glossary popovers for `Brier`, `ECE`, `ACI`, `UT/UL`, `Holm p`, `Cohen's d`. |
| **Control & Safety Internals** | `CounterfactualVerifier`, `CF Verified / Est. Helped`, `EXEC vs HELD`, `REGRESSED (CONTROLLER_FAILURE)`, `inter_uav_separation_below_threshold`, `hysteresis`, `dwell`, `cooldown`, `slot_expanded_hungarian_plus_bounded_swaps`, `LEGACY_REPLAY`, `Metrics & B/A` | `01, 05` struggled broadly; `02, 03, 04` struggled with `EXEC/HELD`, `inter_uav_separation_below_threshold`, `Metrics & B/A` | Expand `Metrics & B/A` to `Metrics & Before/After`; reword `REGRESSED (CONTROLLER_FAILURE)` to avoid implying a crash; explain `hysteresis`/`cooldown`/`inter_uav_separation_below_threshold`. |
| **Internal Project / Code Leaks** | `Phase 8.6`, `9.2`, `9.3`, `9.3.1–9.3.3`, `9.4`, `12–21`, `indoor_wifi/`, `domain_calibration.py`, `/api/indoor/*`, `POST /api/research/experiments`, `simulation/outputs/...json`, `pytest / vitest`, `SDR`, `Wi-Fi NIC`, `Sionna RT`, `device-free CSI-only localization` | All 5 profiles (`01–05`) | Replace internal phase/path names in visitor-facing headings with descriptive capability names; tuck API/file paths inside collapsible "Developer / Reproducibility Details" drawers. |

---

## 6. UAV Experience (`#/uav`) Usability Issues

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

## 7. Indoor Experience (`#/indoor`) Usability Issues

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

## 8. Research Evidence (`#/research`) Interpretation Problems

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

## 9. Trust, Provenance, and Simulation-Disclosure Evaluation

### What Worked Exceptionally Well (5/5 Agents)
- **100% unambiguous simulation-only disclosure:** Persistent banners (`SIMULATION MODE · SIMULATED RF ENVIRONMENT · SIMULATED CSI · HARDWARE NOT CONNECTED · PHYSICAL VALIDATION NOT COMPLETED`), footers, chart badges, `Real Hardware: FALSE`, `LLM in Control Loop: FALSE (DETERMINISTIC)`, and `#/about` (`Future Physical Validation Roadmap — NOT YET COMPLETED`).
- **Clear domain separation:** Every agent immediately distinguished 28 GHz urban UAV from 5 GHz indoor Wi-Fi CSI.
- **Anti-hype honesty:** Every agent independently noticed and praised disclosure of:
  - Indoor tracking **not** claiming pure device-free CSI-only localization (uses simulated auxiliary ranging detections; CSI-only movement FNR `38.99%`),
  - 2D-only indoor ray tracing,
  - `N=10` p95 latency (`258.64 ms`) slightly exceeding the `250 ms` target,
  - Baseline indoor `0` outages and near-ties with simpler baselines (`COOPERATIVE_REACTIVE` / `GREEDY_NON_COOP`),
  - Provenance hashes/commit IDs (`0e7a4d75`, `phase21_dataset_manifest_v1`).

### Subtle Trust & Provenance Ambiguities
1. **Cross-page caveat contradiction (`02`):** `#/research` `"0 outages"` banner vs `Phase 15`/`20C` `128` outages can undermine trust if a reviewer spots the conflict.
2. **Hidden ~11 dB live UAV offset (`01–05`):** Seeing `-11 dB` predicted drops at `0.0%` blockage risk with no inline disclaimer makes the predictor look broken until reading `#/research`.
3. **`"Live"` labels beside `"HARDWARE NOT CONNECTED"` (`02`):** `WS LIVE`, `Live Multi-UAV`, and `LIVE SNAPSHOT` could momentarily suggest physical telemetry; consider `WS SIM` / `Live Sim (Multi-UAV)`.
4. **Homepage `"ALTERNATIVE ROUTE SELECTED"` (`03`):** Could imply multi-hop network routing rather than base-station handover.
5. **Missing release version string (`01–05`):** No top-level app version (`vX.Y.Z`) makes citing the audited build harder outside internal git/manifest IDs.

---

## 10. Navigation, Semantic Accessibility, and Responsiveness Problems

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

## 11. Prioritized Defect Register & Frontend/UX Remediation Plan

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

### Recommended Remediation Sequence
1. **Immediate (Before Human Testing):** Fix `F-01` (caveat wording contradiction), `F-02` (`Live Twin Session` & `Recorded Replay` init/disabled state), `F-03` (inline ~11 dB `#/uav` disclosure), `F-04` (stale `Recorded Reason`, preset-switch reset, inverted SNR axis, Act 7 tick), `F-06` (`Indoor Research Results` tab/nav routing), and `F-07` (`Jain Fairness` chart scale).
2. **Pre-Release UX Polish:** Resolve `F-08` (clipping/wrapping/breakpoints), `F-09` (2D label collisions + CSI tick legibility), `F-10` (stationary-blockage & status wording + loading cue), `F-11` (`<h1>`/`<main>` landmarks), and `F-12` (empty columns & `0 RECORDS` wording).
3. **Final Onboarding & Release Metadata:** Ship `F-05` (glossary, tooltips, plain-English takeaways, `↑/↓` indicators) and `F-13` (release version footer, `"Live Sim"` clarity, consistent nav labels). Re-run a quick automated/AI smoke check after rebuilding `dashboard/dist`, **then** recruit external human participants for the real Phase 19 study.

---

## 12. Honest Methodology Limitations & Human-Testing Protection Statement

### Methodology Limitations
- **AI Simulation ≠ Human Cognition:** AI browser evaluators systematically read DOM text, cross-check numbers faster than typical first-time visitors, and do not experience genuine human eye-tracking friction, cognitive fatigue, impatience, or real-world spatial intuition.
- **Unmeasurable Human Metrics:** All `25 / 25` task times are `NOT_MEASURABLE`; true task-completion duration, hesitation, abandonment, and help-seeking behavior can only come from human sessions.
- **Minor Prompt Asymmetry:** Agent 03's prompt parenthetically listed the 4 `#/uav` mode labels to encourage checking secondary modes; Agents 01, 02, 04, and 05 had zero mode-name hints. (Notably, that asymmetry is also what uncovered `F-02` in `Live Twin Session` and `Recorded Replay`.)
- **Coverage & Scope Gaps:** Read-only evaluation—none of the 5 agents invoked `POST /api/research/experiments`, stepped every UAV (`9`) × Indoor (`8`) scenario to completion, or executed full 24–79 tick real-time playback. Narrow smartphone viewports (`<400px`) were not tested, and hover-only tooltips (if present) were not systematically probed. Agent 01 experienced unexpected narrow menu rendering while HUD reported `1280×800`, limiting its desktop-width verification.
- **No Source / Model Access:** By strict blind-audit protocol, no frontend/backend source code, ML models, or project documentation were inspected when writing this synthesis. Root causes of `F-02`, `F-04`, and `F-10` must be confirmed by engineers during remediation.

### Human-Testing Protection Statement
> **Zero records from this AI-simulated audit may be merged into real human participant evidence.**
> - `PHASE_19_PARTICIPANT_LOG.csv` and `PHASE_19_TASK_RESULTS.csv` were **NOT** modified and remain reserved exclusively for consented, external human participants.
> - None of the five original AI agent reports (`PHASE_19_AI_AGENT_01_*.md` through `PHASE_19_AI_AGENT_05_*.md`) were modified.
> - All AI records remain strictly isolated in `PHASE_19_AI_AGENT_PARTICIPANT_LOG.csv`, `PHASE_19_AI_AGENT_TASK_RESULTS.csv`, `PHASE_19_AI_AGENT_FINDINGS.json`, and this synthesis report.
> - Final Phase 19 acceptance remains **`PHASE 19 HUMAN USABILITY: PENDING`** and **`OVERALL RESEARCH RELEASE: PARTIAL PASS`** until real external human usability testing is completed.
