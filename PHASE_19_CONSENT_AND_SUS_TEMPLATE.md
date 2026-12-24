# Phase 19 — Participant Invitation, Consent, Task Script & SUS Template

Use this sheet alongside [PHASE_19_USABILITY_PROTOCOL.md](file:///c:/Mugi/Projects/Athersense/PHASE_19_USABILITY_PROTOCOL.md), [PHASE_19_PARTICIPANT_LOG.csv](file:///c:/Mugi/Projects/Athersense/PHASE_19_PARTICIPANT_LOG.csv), and [PHASE_19_TASK_RESULTS.csv](file:///c:/Mugi/Projects/Athersense/PHASE_19_TASK_RESULTS.csv).

---

## 1. Participant Invitation Script
> Hey! I'm working on a research project called AetherSense, a platform for AI-driven wireless intelligence.
> I'm conducting a short usability study to understand whether people can independently understand and navigate the website.
> I'd like you to explore the website and complete five simple tasks. You don't need any technical expertise, and I'm testing the website—not your knowledge.
> It should take approximately 15–25 minutes. Your honest feedback will help me improve the project.
> Would you be willing to participate?

---

## 2. Informed Consent Form (Read & Record Before Testing)
**AetherSense — Usability Study Consent**

I am participating voluntarily in a usability evaluation of the AetherSense research website.
I understand that:
- The purpose is to evaluate the website's usability and clarity.
- I will be asked to complete five website-navigation and understanding tasks.
- My feedback and task results may be included in an academic or research report.
- My participation is voluntary, and I can stop at any time.
- My responses will be recorded using a participant code rather than my name.
- Any screen or audio recording will only be made with my separate permission.
- I understand that AetherSense is a simulation-based research platform and that this study evaluates its interface, not real-world wireless hardware performance.

- **Participant code**: `__________` (e.g., `P01`–`P05`)
- **Consent**: `Yes / No`
- **Permission for screen recording**: `Yes / No`
- **Date**: `__________`

*(Do not record without explicit permission; written observation alone is sufficient.)*

---

## 3. Standardized Five-Task Moderator Script
Read each task verbatim in order (`Task 1` → `Task 5`). Do not guide clicks, define technical terms unless required, or correct misunderstandings during the session.

1. **Task 1 — Understand AetherSense (Homepage `http://127.0.0.1:8000/#/`)**
   > "Explore the homepage. In your own words, explain what AetherSense does and what problem it is trying to solve."
   - *Observe*: Main purpose, two intelligence domains (UAV & Indoor), why predictive intelligence matters.

2. **Task 2 — Explore UAV Intelligence (`http://127.0.0.1:8000/#/uav`)**
   > "Explore the UAV Intelligence section. Explain what happens when a building or other obstacle affects the wireless connection between a UAV and a ground station. Find out how AetherSense predicts and responds to potential link degradation."
   - *Observe*: Obstruction identification, predicted signal degradation, network response (handover/beam/safety hold vs. physically redirecting radio waves).

3. **Task 3 — Explore Indoor Intelligence (`http://127.0.0.1:8000/#/indoor`)**
   > "Explore Indoor Intelligence. Explain how the platform uses Wi-Fi channel information to detect movement or obstruction and understand changes in the wireless environment."
   - *Observe*: Basic CSI understanding, movement/obstruction info, sensing vs. ordinary Wi-Fi communication.

4. **Task 4 — Understand the Research Evidence (`http://127.0.0.1:8000/#/research`)**
   > "Open Research & Validation. Find a benchmark result and explain what it measures, what the result tells us, and one limitation of the experiment."
   - *Observe*: Finding a benchmark, explaining a metric accurately, identifying a limitation.

5. **Task 5 — Understand the Limitations (Whole website)**
   > "Based on what you explored, explain what AetherSense has actually demonstrated and what still needs to be tested using real-world hardware."
   - *Observe*: Simulation-only understanding, no assumption of physical UAV/RF hardware testing, at least one real-world validation requirement.

---

## 4. Post-Test System Usability Scale (SUS) & Open-Ended Questions
Scale: `1 = Strongly disagree`, `2 = Disagree`, `3 = Neutral`, `4 = Agree`, `5 = Strongly agree`.
Have each participant submit their own responses.

1. I think that I would like to use this system frequently. `[ 1 | 2 | 3 | 4 | 5 ]`
2. I found the system unnecessarily complex. `[ 1 | 2 | 3 | 4 | 5 ]`
3. I thought the system was easy to use. `[ 1 | 2 | 3 | 4 | 5 ]`
4. I think that I would need the support of a technical person to be able to use this system. `[ 1 | 2 | 3 | 4 | 5 ]`
5. I found the various functions in this system were well integrated. `[ 1 | 2 | 3 | 4 | 5 ]`
6. I thought there was too much inconsistency in this system. `[ 1 | 2 | 3 | 4 | 5 ]`
7. I would imagine that most people would learn to use this system very quickly. `[ 1 | 2 | 3 | 4 | 5 ]`
8. I found the system very cumbersome to use. `[ 1 | 2 | 3 | 4 | 5 ]`
9. I felt very confident using the system. `[ 1 | 2 | 3 | 4 | 5 ]`
10. I needed to learn a lot of things before I could get going with this system. `[ 1 | 2 | 3 | 4 | 5 ]`

**SUS Scoring Formula**:
- Odd-numbered items (`1, 3, 5, 7, 9`): `response - 1`
- Even-numbered items (`2, 4, 6, 8, 10`): `5 - response`
- Sum all 10 adjusted values and multiply by `2.5` (range `0–100`).

**Open-Ended Questions**:
1. What did you find most confusing?
2. What did you like most?
3. What would you change first?
