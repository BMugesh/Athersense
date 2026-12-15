import React, { useEffect, useState } from "react";
import { ArrowRight, Maximize2, Play, RotateCcw, SkipForward } from "lucide-react";
import type { SimulationConfig, SimulationState } from "../../simulation/types";

interface HeroOverlayProps {
  focusedMode: boolean;
  reducedMotion: boolean;
  simState: SimulationState;
  config: SimulationConfig;
  wsConnected: boolean;
  onExploreSimulation: () => void;
  onStartStorySequence: () => void;
  onUnderstandScience: () => void;
  onRestoreHero: () => void;
}

const STAGE_CAPTIONS = [
  { thresholdS: 1.2, code: "01 · EMERGENCE", text: "Initializing particle digital twin..." },
  { thresholdS: 2.5, code: "02 · ENVIRONMENT", text: "Munich urban geometry & gNB infrastructure online" },
  { thresholdS: 4.0, code: "03 · TRANSMISSION", text: "Active 28 GHz communication link & sensing waves" },
  { thresholdS: 5.5, code: "04 · ANTICIPATION", text: "Evaluating building occlusion & blockage forecast" },
  { thresholdS: 7.0, code: "05 · REDIRECTION", text: "Safety-gated path verification & autonomous handover" },
];

export const HeroOverlay: React.FC<HeroOverlayProps> = ({
  focusedMode,
  reducedMotion,
  simState,
  config,
  wsConnected,
  onExploreSimulation,
  onStartStorySequence,
  onUnderstandScience,
  onRestoreHero,
}) => {
  const [introSec, setIntroSec] = useState<number>(() => (reducedMotion ? 7.5 : 0));
  const [introSkipped, setIntroSkipped] = useState<boolean>(() => reducedMotion);

  const introActive = !focusedMode && !introSkipped && introSec < 7.0;

  useEffect(() => {
    if (reducedMotion) {
      setIntroSkipped(true);
      setIntroSec(7.5);
      return;
    }
    if (focusedMode || introSkipped || introSec >= 7.0) return;

    const start = performance.now() - introSec * 1000;
    let raf = 0;
    const step = (now: number) => {
      const elapsed = (now - start) / 1000;
      setIntroSec(elapsed);
      if (elapsed < 7.0) {
        raf = requestAnimationFrame(step);
      }
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [focusedMode, introSkipped, reducedMotion]);

  if (focusedMode) {
    return (
      <button
        type="button"
        className="focused-chip glass-refract"
        onClick={onRestoreHero}
        aria-label="Show cinematic hero overview"
      >
        <Maximize2 size={13} style={{ color: "#55D9E8" }} />
        <span>AETHERSENSE · Digital Twin</span>
        <span className="mono" style={{ fontSize: 10, color: "#657271" }}>
          OVERVIEW
        </span>
      </button>
    );
  }

  const curtainOpacity = introSkipped
    ? 0
    : introSec < 1.2
      ? 0.92
      : introSec < 2.8
        ? Math.max(0, 0.92 - ((introSec - 1.2) / 1.6) * 0.92)
        : 0;

  const activeStage =
    STAGE_CAPTIONS.find((s) => introSec < s.thresholdS) ??
    STAGE_CAPTIONS[STAGE_CAPTIONS.length - 1];

  const servingGnb = simState.orchestration?.servingGnb ?? "gNB_primary";
  const blockProb = simState.phase86Forecast?.blockageProb;
  const gnbCount = simState.multiNetwork?.available ? simState.multiNetwork.gnbs.length : simState.receivers.filter((r) => r.active).length + 1;
  const uavCount = simState.multiNetwork?.available ? simState.multiNetwork.drones.length : Math.max(1, simState.orchestration?.tracks?.length ?? 1);
  const provLabel = config.dataSource === "backend" ? (wsConnected ? "BACKEND WS LIVE" : "BACKEND SNAPSHOT") : "CLIENT SIMULATED";

  return (
    <>
      {curtainOpacity > 0.01 && (
        <div
          className="intro-curtain"
          style={{ opacity: curtainOpacity }}
          aria-hidden="true"
        />
      )}

      <section className="hero-overlay" aria-labelledby="hero-heading">
        <div className="hero-display-kicker">
          AETHERSENSE · 6G PREDICTIVE DIGITAL TWIN
        </div>

        <div className="hero-eyebrow">
          <span
            className="hero-eyebrow-dot"
            style={{
              background:
                servingGnb === "gNB_backup" ? "var(--sensing-green)" : "var(--signal-cyan)",
            }}
          />
          <span>
            {introActive ? activeStage.code : "SENSE · PREDICT · REDIRECT · VERIFY"}
          </span>
        </div>

        <h1 id="hero-heading" className="hero-title">
          <span className="cinematic-word" style={{ animationDelay: "0.05s" }}>
            THE NETWORK
          </span>
          <br />
          <span
            className="cinematic-word"
            style={{ animationDelay: "0.18s" }}
          >
            THAT{" "}
            <span className="serif-italic" style={{ color: "var(--signal-cyan)" }}>
              THINKS
            </span>
          </span>
          <br />
          <span className="cinematic-word" style={{ animationDelay: "0.32s" }}>
            AHEAD.
          </span>
        </h1>

        <p className="hero-supporting" style={{ maxWidth: 410 }}>
          See how intelligent wireless networks understand their surroundings, predict signal
          obstruction and dynamically redirect communication paths before connectivity is lost.
        </p>

        {/* Live Telemetry Integration Bar (strictly bound to real state) */}
        <div
          className="glass-refract mono"
          style={{
            display: "inline-flex",
            flexWrap: "wrap",
            alignItems: "center",
            gap: 10,
            padding: "8px 12px",
            borderRadius: 12,
            marginBottom: 16,
            fontSize: 10.5,
            color: "#D8E0DF",
          }}
        >
          <span style={{ color: config.dataSource === "backend" ? "#71E6AE" : "#55D9E8" }}>
            {provLabel}
          </span>
          <span style={{ color: "rgba(255,255,255,0.2)" }}>|</span>
          <span>{gnbCount} gNBs · {uavCount} UAVs</span>
          <span style={{ color: "rgba(255,255,255,0.2)" }}>|</span>
          <span>Serving: {servingGnb}</span>
          <span style={{ color: "rgba(255,255,255,0.2)" }}>|</span>
          <span>SNR {simState.telemetry.snrDb.toFixed(1)} dB</span>
          {blockProb != null && (
            <>
              <span style={{ color: "rgba(255,255,255,0.2)" }}>|</span>
              <span style={{ color: blockProb >= 0.45 ? "#E8BB70" : "#71E6AE" }}>
                Risk {(blockProb * 100).toFixed(0)}%
              </span>
            </>
          )}
        </div>

        <div className="hero-actions">
          <button
            type="button"
            className="btn-primary"
            onClick={() => {
              setIntroSkipped(true);
              onExploreSimulation();
            }}
          >
            <span>Enter Digital Twin</span>
            <ArrowRight size={15} />
          </button>

          <button
            type="button"
            className="btn-secondary"
            onClick={() => {
              setIntroSkipped(true);
              onStartStorySequence();
            }}
          >
            <Play size={13} />
            <span>AI Redirection Story</span>
          </button>

          <button
            type="button"
            className="btn-secondary"
            onClick={onUnderstandScience}
          >
            How It Works
          </button>

          {introActive ? (
            <button
              type="button"
              className="ctrl-btn mono"
              style={{ fontSize: 10.5, padding: "6px 10px" }}
              onClick={() => {
                setIntroSkipped(true);
                setIntroSec(7.5);
              }}
            >
              <SkipForward size={12} />
              <span>Skip Intro</span>
            </button>
          ) : (
            !reducedMotion && (
              <button
                type="button"
                className="ctrl-btn mono"
                style={{ fontSize: 10.5, padding: "6px 10px" }}
                onClick={() => {
                  setIntroSkipped(false);
                  setIntroSec(0);
                }}
                title="Replay 7-second cinematic introduction"
              >
                <RotateCcw size={11} />
                <span>Replay Intro</span>
              </button>
            )
          )}
        </div>

        <div className="hero-caption">
          {introActive
            ? `${activeStage.text} (${Math.min(7.0, introSec).toFixed(1)}s / 7.0s)`
            : "Simulation-based predictive digital twin · Munich urban geometry & Sionna RT."}
        </div>
      </section>
    </>
  );
};
