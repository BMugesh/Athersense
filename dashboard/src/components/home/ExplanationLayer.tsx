import React, { useState } from "react";
import { ChevronDown, ChevronLeft, ChevronRight, ChevronUp, Info } from "lucide-react";
import {
  CONCEPT_EXPLANATIONS,
  STORY_STEPS,
} from "../../simulation/concepts";
import type { ConceptId, SimulationConfig, SimulationState, StoryStepId } from "../../simulation/types";

interface ExplanationLayerProps {
  config: SimulationConfig;
  simState?: SimulationState;
  onSelectConcept: (concept: ConceptId) => void;
  onSelectStoryStep: (step: StoryStepId | null) => void;
  onAdvanceStoryTwin?: () => void;
}

const CONCEPT_ORDER: ConceptId[] = [
  "direct",
  "reflected",
  "obstruction",
  "tracking",
  "fusion",
];

export const ExplanationLayer: React.FC<ExplanationLayerProps> = ({
  config,
  simState,
  onSelectConcept,
  onSelectStoryStep,
  onAdvanceStoryTwin,
}) => {
  const [showTech, setShowTech] = useState(false);
  const [mobileExpanded, setMobileExpanded] = useState(true);

  const activeConceptId: ConceptId = config.selectedConcept ?? "direct";
  const activeConcept = CONCEPT_EXPLANATIONS[activeConceptId];
  const activeStory =
    config.storyStep !== null
      ? STORY_STEPS.find((s) => s.step === config.storyStep) ?? null
      : null;

  const stepPrev = () => {
    if (config.storyStep === null) {
      onSelectStoryStep(1);
    } else if (config.storyStep > 1) {
      onSelectStoryStep((config.storyStep - 1) as StoryStepId);
    }
  };

  const stepNext = () => {
    if (config.storyStep === null) {
      onSelectStoryStep(1);
    } else if (config.storyStep < 6) {
      onSelectStoryStep((config.storyStep + 1) as StoryStepId);
    } else {
      onSelectStoryStep(null);
    }
  };

  return (
    <aside className="explanation-dock" aria-label="Live explanation and guided story">
      <div className="explanation-card glass-panel">
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 8,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 7 }}>
            <Info size={14} style={{ color: activeConcept.color }} />
            <span
              className="mono"
              style={{
                fontSize: 10.5,
                letterSpacing: "0.12em",
                color: "#929A9B",
                textTransform: "uppercase",
              }}
            >
              Live Explanation
            </span>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <button
              type="button"
              className="ctrl-btn mono"
              style={{ padding: "3px 8px", fontSize: 10.5 }}
              onClick={() =>
                onSelectStoryStep(config.storyStep === null ? 1 : null)
              }
            >
              {config.storyStep === null ? "Guided Story" : "Exit Story"}
            </button>
            <button
              type="button"
              className="ctrl-btn"
              style={{ padding: 4 }}
              aria-label={mobileExpanded ? "Collapse explanation" : "Expand explanation"}
              onClick={() => setMobileExpanded((p) => !p)}
            >
              {mobileExpanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
            </button>
          </div>
        </div>

        {mobileExpanded && (
          <>
            {/* Concept Selector Pills */}
            <div className="concept-pills" role="tablist" aria-label="Signal phenomena">
              {CONCEPT_ORDER.map((cid) => {
                const c = CONCEPT_EXPLANATIONS[cid];
                const isActive = activeConceptId === cid;
                return (
                  <button
                    key={cid}
                    type="button"
                    role="tab"
                    aria-selected={isActive}
                    className={`concept-pill ${isActive ? "active" : ""}`}
                    style={{ "--pill-accent": c.color } as React.CSSProperties}
                    onClick={() => onSelectConcept(cid)}
                  >
                    <span
                      className="concept-dot"
                      style={{ backgroundColor: c.color }}
                    />
                    <span>{c.title}</span>
                  </button>
                );
              })}
            </div>

            {/* Plain-language primary explanation */}
            <div
              style={{
                padding: "10px 12px",
                borderRadius: 10,
                background: "rgba(8, 11, 13, 0.56)",
                border: `1px solid ${activeConcept.color}38`,
              }}
            >
              <p
                style={{
                  margin: 0,
                  fontSize: 13.2,
                  lineHeight: 1.55,
                  color: "#F1F2EF",
                }}
              >
                {activeConcept.plainLanguage}
              </p>

              <button
                type="button"
                onClick={() => setShowTech((v) => !v)}
                className="mono"
                style={{
                  marginTop: 8,
                  padding: 0,
                  border: "none",
                  background: "transparent",
                  color: "#657273",
                  fontSize: 10.5,
                  cursor: "pointer",
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 4,
                }}
              >
                <span>{showTech ? "Hide technical note" : "Technical note"}</span>
                {showTech ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
              </button>

              {showTech && (
                <p
                  style={{
                    margin: "6px 0 0",
                    fontSize: 12,
                    lineHeight: 1.5,
                    color: "#929A9B",
                  }}
                >
                  {activeConcept.technicalNote}
                </p>
              )}
            </div>

            {/* 6-Step Guided Story Walkthrough */}
            {activeStory && (
              <div
                style={{
                  padding: "10px 12px",
                  borderRadius: 10,
                  background: "rgba(85, 217, 232, 0.06)",
                  border: "1px solid rgba(85, 217, 232, 0.24)",
                  display: "flex",
                  flexDirection: "column",
                  gap: 6,
                }}
              >
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                  }}
                >
                  <span
                    className="mono"
                    style={{
                      fontSize: 10,
                      letterSpacing: "0.12em",
                      color: "#55D9E8",
                    }}
                  >
                    {activeStory.label} OF 6
                  </span>
                  <div style={{ display: "flex", gap: 4 }}>
                    <button
                      type="button"
                      className="ctrl-btn"
                      style={{ padding: "2px 6px" }}
                      onClick={stepPrev}
                      disabled={activeStory.step === 1}
                      aria-label="Previous story step"
                    >
                      <ChevronLeft size={13} />
                    </button>
                    <button
                      type="button"
                      className="ctrl-btn"
                      style={{ padding: "2px 6px" }}
                      onClick={stepNext}
                      aria-label="Next story step"
                    >
                      <ChevronRight size={13} />
                    </button>
                  </div>
                </div>
                <div style={{ fontSize: 13, fontWeight: 500, color: "#F1F2EF" }}>
                  {activeStory.title}
                </div>
                <div style={{ fontSize: 12, color: "#929A9B", lineHeight: 1.45 }}>
                  {activeStory.description}
                </div>
                {simState && (
                  <div
                    className="mono"
                    style={{
                      marginTop: 4,
                      paddingTop: 6,
                      borderTop: "1px solid rgba(255,255,255,0.08)",
                      fontSize: 10,
                      color: "#D8E0DF",
                      display: "grid",
                      gridTemplateColumns: "1fr 1fr",
                      gap: 4,
                    }}
                  >
                    <div>Link: {simState.orchestration?.servingGnb ?? "gNB_primary"} B{simState.orchestration?.servingBeamIdx ?? 0}</div>
                    <div>SNR: {simState.telemetry.snrDb.toFixed(1)} dB</div>
                    <div>Block P: {simState.phase86Forecast ? `${(simState.phase86Forecast.blockageProb * 100).toFixed(0)}%` : "N/A"}</div>
                    <div>Verify: {simState.recoveryDecision?.verification?.outcome_label ?? simState.orchestration?.executionStatus ?? "LIVE"}</div>
                  </div>
                )}
                {onAdvanceStoryTwin && config.dataSource === "backend" && (
                  <button
                    type="button"
                    className="ctrl-btn mono active-green"
                    style={{ marginTop: 4, fontSize: 10, justifyContent: "center" }}
                    onClick={onAdvanceStoryTwin}
                  >
                    Advance Twin +0.25s
                  </button>
                )}
              </div>
            )}
          </>
        )}
      </div>
    </aside>
  );
};
