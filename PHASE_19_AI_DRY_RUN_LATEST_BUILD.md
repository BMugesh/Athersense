# Phase 19 — Fresh Blind 5-Agent AI Usability Dry-Run (Latest Build)

**Date**: 2026-12-23  
**Target**: `http://127.0.0.1:8000/#/` (`#/` → `#/uav` → `#/indoor` → `#/research`)  
**Study Type**: **AI-Simulated Blind Usability Dry-Run** *(Strictly separate from human study records; `PHASE_19_PARTICIPANT_LOG.csv` and `PHASE_19_TASK_RESULTS.csv` remain at `0` human participants, and `PHASE_19_FINAL_REPORT.md` remains `PENDING`.)*

---

## 1. Blind Agent Profiles & Task Completion Summary

| ID | Blind Persona | Task 1 (`#/`) | Task 2 (`#/uav`) | Task 3 (`#/indoor`) | Task 4 (`#/research`) | Task 5 (Limitations) | Mean Confidence | SUS Score |
|---|---|---|---|---|---|---|---|---|
| `A01` | Non-technical student | Yes (Conf: 3) | Yes (Conf: 3) | Yes (Conf: 4) | Yes (Conf: 4) | Yes (Conf: 5) | 3.8 / 5 | **37.5** |
| `A02` | Engineering student | Yes (Conf: 4) | Yes (Conf: 3) | Yes (Conf: 4) | Yes (Conf: 4) | Yes (Conf: 5) | 4.0 / 5 | **52.5** |
| `A03` | UAV/wireless enthusiast | Yes (Conf: 5) | Yes (Conf: 4) | Yes (Conf: 4) | Yes (Conf: 5) | Yes (Conf: 5) | 4.6 / 5 | **62.5** |
| `A04` | Software developer | Yes (Conf: 5) | Yes (Conf: 4) | Yes (Conf: 5) | Yes (Conf: 5) | Yes (Conf: 5) | 4.8 / 5 | **62.5** |
| `A05` | General public visitor | Yes (Conf: 4) | Partial (Conf: 2) | Partial (Conf: 3) | Partial (Conf: 3) | Yes (Conf: 5) | 3.4 / 5 | **30.0** |

- **Mean AI-Dry-Run SUS**: **49.0 / 100** (range `30.0–62.5`)
- **Simulation-Only & Hardware-Limitation Comprehension**: **5 / 5** (every blind persona immediately understood the platform is simulation-only and identified real-world hardware gaps).

---

## 2. Top Repeated Usability Issues Found (Across All 5 Blind Agents)

1. **5/5 Agents — Uncalibrated `~11 dB` Predictor Offset on `#/uav` (`AI Predict` tab):**  
   `Current Est SNR (~29.3 dB)` sits next to `Predicted 1s SNR (~17.3 dB)` even when `Blockage Risk (1s)` is `0.0%`. All 5 agents initially thought a `-12 dB` crash was imminent until spotting the fine-print yellow `Scale Note (~11 dB offset)`.
2. **4/5 Agents — Heavy Jargon & Internal Phase Naming (`Phase 8.6`, `9.3`, `9.4`, `12–21`, `Sionna RT`, `Brier/ECE/Holm p`):**  
   Non-specialists (`A01`, `A02`, `A05`) felt overwhelmed by acronyms on `#/`, `#/uav`, and `#/research`. The `Quick Plain-English Glossary` is collapsed at the bottom of `#/` and easy to miss.
3. **3/5 Agents — `#/indoor` Default Client Mismatch in `Sudden Blockage`:**  
   `DEV_WS1` is selected by default while `DEV_CONF` is the client actually being blocked by `HUMAN_01`, causing `A01`, `A02`, and `A05` to think nothing was happening until switching the `Selected Client` dropdown manually.
4. **2/5 Agents (`A01`, `A03`, `A05`) — Unexplained `REGRESSED (CONTROLLER_FAILURE)` & `inter_uav_separation_below_threshold` on `#/uav`:**  
   Seeing failure/regression warnings on early ticks when `0` obstacles were active confused users into thinking they broke the simulation.
5. **State & UI Polish Bugs (`A02`, `A03`, `A04`):**  
   - **`#/uav` `Reset` bug (`A04`)**: Clicking `Reset` resets to `TICK #1` but leaves 12 stale `Tick #13` rows in the `Auditable Decision Timeline`.
   - **Active nav / scroll bugs (`A02`, `A04`)**: On `#/`, `About AetherSense` / `Research & Validation` appeared highlighted instead of `Home`; navigating from the bottom of `#/` to `#/uav` preserved scroll position at the bottom.
   - **Dual `Reset` buttons (`A03`)**: Both `Reset` (simulation) and `Reset camera view` (canvas) share `"Reset"`.
   - **Map click offset & text wrapping (`A02`, `A04`)**: Placing an obstacle on `#/uav` offset the preview box from the click; `Fleet Allocation Table` and `#/indoor` sidebar wrap mid-word (`MAINTAI / N`, `indoor_ekf_fresnel_risk / _v1`) and clip the `Single-Bounce Wall Reflections` checkbox label vertically.

---

## 3. What Worked Well (Consistent Praise Across All 5 Agents)
- **Radical scientific honesty**: `SIMULATION MODE / HARDWARE NOT CONNECTED` banners, `Critical Research Caveats` (explicitly warning not to claim outage prevention from baseline indoor tests), and the `#/about` hardware roadmap earned high trust (`5/5` Task 5 completion).
- **Indoor 2D visualization (`#/indoor`)**: Watching `HUMAN_01` block the red dashed LoS line and seeing the Wi-Fi beam bounce off the south wall (`REFLECT_S`), paired with the `Sensing Pipeline Flow` and `WHAT IS CSI? (SIMULATED)` card, was universally praised as the clearest part of the app.
- **Phase 9.4 7-Act Guided Demo (`#/uav`)**: Helped non-specialists (`A02`, `A03`, `A05`) follow the cause-and-effect story when the live dashboard felt overwhelming.
