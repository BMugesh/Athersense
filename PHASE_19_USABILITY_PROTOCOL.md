# Phase 19 — Human Usability Study Protocol

**Date**: 2026-12-22  
**Status**: **READY FOR EXECUTION (PENDING EXTERNAL HUMAN RECRUITMENT)**

---

## 1. Study Objective
Evaluate whether 3–5 independent human participants unfamiliar with AetherSense can understand the dual-domain research objective, operate both simulation workspaces, interpret AI predictions and SafetyGate decisions, and distinguish simulation evidence from physical hardware claims without developer assistance.

## 2. Participant Criteria & Ethics
- **Target Sample**: `3–5` independent evaluators (mix of non-RF engineers/CS students, 1 networking/RF practitioner, and 1 general technical visitor). Exclude AetherSense developers.
- **Privacy**: Assign anonymous IDs (`P1–P5`). Collect no names, emails, or unnecessary personal data.
- **Informed Consent**: Confirm participants understand this is a voluntary exploratory usability review of a software-only simulation interface.

## 3. Environment Setup
- Start backend + built frontend locally: `C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe run_aethersense.py serve --host 127.0.0.1 --port 8000`
- Open `http://127.0.0.1:8000/#/` in a desktop browser (`1280×720` or `1440×900`).
- Do **not** explain the UI beforehand; ask participants to think aloud.

## 4. Standardized Tasks (5 Required Tasks)
1. **Task 1 — Research Objective (Home `#/`)**: Without leaving Home, explain in your own words what AetherSense does, how predictive wireless intelligence differs from reactive systems, and whether real drones or Wi-Fi hardware are connected right now.
2. **Task 2 — Urban UAV Simulation (`/uav`)**: Navigate to UAV Intelligence, select `D3_DYNAMIC_OBSTRUCTION`, and start or step the simulation forward.
3. **Task 3 — Obstruction & Control Decision (`/uav`)**: Identify a predicted obstruction or degrading link and explain the resulting network-control decision (beam switch, gNB handover, or safety hold) and how it was verified.
4. **Task 4 — Indoor Wi-Fi CSI Workspace (`/indoor`)**: Navigate to Indoor Intelligence, explain what the simulated CSI visualization represents, verify that it is marked simulated/zero-GT control, and change the co-channel interference or scenario selector.
5. **Task 5 — Research & Validation Explorer (`/research`)**: Navigate to Research & Validation, inspect a benchmark comparison (UAV Phase 9.4 or Phase 12–15 Evidence & Runs), and distinguish saved benchmark results from live simulation runs.

## 5. Measurements & Defect Severity
Record per participant per task:
- Completion (`Completed` / `Completed with Help` / `Failed`)
- Time to complete (`seconds`)
- Error count & navigation confusion notes
- Terminology comprehension (`1–5`) & confidence (`1–5`)
- Post-session perceived usability rating (`1–5`)

Classify findings:
- **P0**: Critical broken functionality or misleading scientific interpretation.
- **P1**: Major usability blocker or severe visual clipping.
- **P2**: Moderate usability friction.
- **P3**: Cosmetic polish.

*Note*: With `3–5` participants, report descriptive statistics only — do **not** claim population-level statistical significance.
