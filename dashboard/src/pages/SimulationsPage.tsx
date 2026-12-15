import React from "react";
import { ArrowLeft, ArrowRight, Play, Pause, RotateCcw, SkipForward } from "lucide-react";
import { SimulationStage } from "../components/simulation/SimulationStage";
import { CameraPerspectiveBar } from "../components/home/CameraPerspectiveBar";
import { TelemetryStrip } from "../components/home/TelemetryStrip";
import { NetworkStatusPanel } from "../components/home/NetworkStatusPanel";
import type {
  CameraMode,
  ConceptId,
  ParticleTier,
  SavedCameraPose,
  SimulationConfig,
  SimulationState,
} from "../simulation/types";
import { controlSimulation, stepTwinSession } from "../api/backendAdapter";

interface SimulationsPageProps {
  modeChosen: "demo" | "backend" | null;
  simState: SimulationState;
  config: SimulationConfig;
  reducedMotion: boolean;
  backendAvailable: boolean;
  wsConnected: boolean;
  savedCameraPoseRef: React.MutableRefObject<SavedCameraPose | null>;
  onSelectMode: (mode: "demo" | "backend" | null) => void;
  onSelectConcept: (c: ConceptId) => void;
  onResetCamera: () => void;
  onForce2DFallback: () => void;
  onToggleDemoPlay: () => void;
  onResetDemo: () => void;
  onAdvanceDemo: () => void;
  onCycleSpeed: () => void;
  onUpdateConfig: (patch: Partial<SimulationConfig>) => void;
  onRefreshBackend: () => void;
  onFollowTarget: (mode: CameraMode, targetId: string) => void;
}

export const SimulationsPage: React.FC<SimulationsPageProps> = ({
  modeChosen,
  simState,
  config,
  reducedMotion,
  backendAvailable,
  wsConnected,
  savedCameraPoseRef,
  onSelectMode,
  onSelectConcept,
  onResetCamera,
  onForce2DFallback,
  onToggleDemoPlay,
  onResetDemo,
  onAdvanceDemo,
  onCycleSpeed,
  onUpdateConfig,
  onRefreshBackend,
  onFollowTarget,
}) => {
  // Screen 1: Explicit Mode Selection Screen
  if (modeChosen === null) {
    return (
      <main className="page-shell">
        <div className="page-container">
          <header>
            <h1 className="page-title">Choose a Simulation Mode</h1>
            <p className="page-lead">
              AetherSense separates its self-contained educational obstacle demo from its full
              multi-drone, multi-gNB backend simulation so you always know what is being computed
              and where measurements originate.
            </p>
          </header>

          <div className="two-col-grid">
            {/* Mode A: Demo Mode */}
            <section className="info-card" aria-labelledby="mode-a-title">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                <span className="tag-badge tag-observed">MODE A · DEMO MODE</span>
                <span className="mono" style={{ fontSize: 11, color: "var(--signal-cyan)" }}>
                  CLIENT BROWSER SIMULATION
                </span>
              </div>
              <h2 id="mode-a-title">DEMO MODE — CONTROLLED SIMULATION</h2>
              <p>
                Explore a guided wireless network scenario. Observe how a transmitter communicates
                with a receiver, how buildings obstruct wireless propagation, and how an
                alternative connection can help maintain connectivity.
              </p>
              <ul>
                <li>Runs 100% locally in your browser (`requestAnimationFrame` at ~30 FPS).</li>
                <li>Includes 4 fixed obstacle blocks, stationary TX / RX1 / optional RX2, and one continuous UAV trajectory.</li>
                <li>Uses geometric ray-AABB obstruction and analytical SNR rules (no backend AI models).</li>
              </ul>
              <div style={{ marginTop: "auto", paddingTop: 10 }}>
                <button
                  type="button"
                  className="btn-primary"
                  onClick={() => onSelectMode("demo")}
                >
                  <span>Enter Demo Mode</span>
                  <ArrowRight size={15} />
                </button>
              </div>
            </section>

            {/* Mode B: Backend Sync */}
            <section className="info-card" aria-labelledby="mode-b-title">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                <span className="tag-badge tag-verified">MODE B · BACKEND SYNC</span>
                <span
                  className="mono"
                  style={{
                    fontSize: 11,
                    color: backendAvailable ? "var(--sensing-green)" : "var(--obstruction-red)",
                  }}
                >
                  {backendAvailable ? "BACKEND CONNECTED" : "BACKEND DISCONNECTED"}
                </span>
              </div>
              <h2 id="mode-b-title">BACKEND SYNC — LIVE BACKEND SIMULATION</h2>
              <p>
                Explore the simulation state supplied by the AetherSense backend. Multiple drones,
                base stations, wireless links, sensing information, predictions and network
                decisions are synchronized with the backend.
              </p>
              <ul>
                <li>Streams real Python FastAPI state (`/api/snapshot` and `/ws/telemetry`).</li>
                <li>Uses 125 Munich buildings, 3 gNBs (`gNB_primary`, `gNB_backup`, `gNB_east`), and multi-UAV tracking.</li>
                <li>Runs causal 1 s AI prediction, L1–L3 agent hierarchy, safety gate, and counterfactual verification.</li>
              </ul>
              <div style={{ marginTop: "auto", paddingTop: 10 }}>
                <button
                  type="button"
                  className="btn-primary"
                  onClick={() => onSelectMode("backend")}
                >
                  <span>Enter Backend Sync</span>
                  <ArrowRight size={15} />
                </button>
              </div>
            </section>
          </div>

          <section className="info-card">
            <h2>Quick Mode Comparison</h2>
            <div style={{ overflowX: "auto" }}>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Aspect</th>
                    <th>Mode A — Demo Mode</th>
                    <th>Mode B — Backend Sync</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td>Execution Engine</td>
                    <td>Client-side TypeScript (`simulationEngine.ts`)</td>
                    <td>Python FastAPI + DigitalTwinSession + MultiDroneNetworkSession</td>
                  </tr>
                  <tr>
                    <td>Environment &amp; Nodes</td>
                    <td>4 fixed `DEMO_BUILDINGS` blocks; TX, RX1, optional Sensor 2</td>
                    <td>125 Munich buildings; `gNB_primary`, `gNB_backup`, `gNB_east`</td>
                  </tr>
                  <tr>
                    <td>UAV Entities</td>
                    <td>1 UAV following a fixed analytical Lissajous loop</td>
                    <td>3+ synchronized UAVs (`UAV_01..UAV_03`, dynamic spawning)</td>
                  </tr>
                  <tr>
                    <td>AI &amp; Control Decisions</td>
                    <td>Not used (kinematic curve + dual-sensor weighting only)</td>
                    <td>Phase 8.6 ML prediction, L1–L3 agents, Safety Gate, Counterfactual Verifier</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </main>
    );
  }

  const isBackend = modeChosen === "backend";
  const backendRunning = Boolean(simState.simulationControl?.running);

  return (
    <main className="sim-workspace-shell">
      {/* Persistent Mode & Verified Status Banner */}
      <div className="mode-banner">
        <div>
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
            <span className={`tag-badge ${isBackend ? "tag-verified" : "tag-observed"}`}>
              {isBackend ? "BACKEND SYNC — LIVE BACKEND SIMULATION" : "DEMO MODE — CONTROLLED SIMULATION"}
            </span>

            {/* Honest verified state badges */}
            {!isBackend ? (
              <>
                <span className="status-pill tone-demo">
                  <span className="status-dot" />
                  DEMO SIMULATION
                </span>
                {!config.playing && (
                  <span className="status-pill tone-warn">
                    <span className="status-dot" />
                    SIMULATION PAUSED
                  </span>
                )}
              </>
            ) : (
              <>
                <span className={`status-pill ${backendAvailable ? "tone-connected" : "tone-error"}`}>
                  <span className="status-dot" />
                  {backendAvailable ? "BACKEND CONNECTED" : "BACKEND DISCONNECTED"}
                </span>
                <span className={`status-pill ${backendRunning ? "tone-running" : "tone-warn"}`}>
                  <span className="status-dot" />
                  {backendRunning ? "BACKEND SIMULATION RUNNING" : "SIMULATION PAUSED"}
                </span>
                {simState.telemetry.stale && (
                  <span className="status-pill tone-error">
                    <span className="status-dot" />
                    DATA STALE
                  </span>
                )}
              </>
            )}
          </div>

          <p style={{ margin: "6px 0 0", fontSize: 12.5, color: "var(--text-secondary)" }}>
            {isBackend
              ? "Backend synchronized simulation. This is not a connection to deployed 5G/6G infrastructure."
              : "Controlled client-side simulation. Runs locally in your browser without backend AI models."}
          </p>
        </div>

        <button
          type="button"
          className="btn-secondary"
          onClick={() => onSelectMode(null)}
        >
          <ArrowLeft size={14} />
          <span>Switch Mode</span>
        </button>
      </div>

      {/* Main Responsive Grid: Viewport + Controls on Left, Status Panel on Right */}
      <div className="sim-main-grid">
        <div className="sim-left-col">
          {/* 3D / 2D Simulation Stage */}
          <div className="sim-canvas-frame">
            <SimulationStage
              simState={simState}
              config={config}
              focusedMode={true}
              reducedMotion={reducedMotion}
              savedCameraPoseRef={savedCameraPoseRef}
              onSelectConcept={onSelectConcept}
              onResetCamera={onResetCamera}
              onForce2DFallback={onForce2DFallback}
            />
          </div>

          {/* Entity Legend & View Switcher */}
          <div className="entity-legend-bar" aria-label="Simulation entity legend">
            <div className="legend-items">
              <span><strong>gNB</strong> = Base station</span>
              <span><strong>UAV</strong> = Drone</span>
              <span><strong>TX</strong> = Transmitter</span>
              <span><strong>RX</strong> = Receiver</span>
              <span><strong>Signal path</strong> = Wireless connection</span>
              <span><strong>Obstacle</strong> = Building</span>
            </div>
            <div className="view-switch" role="group" aria-label="3D or 2D view">
              <button
                type="button"
                className={config.viewMode === "3d" ? "active" : ""}
                onClick={() => onUpdateConfig({ viewMode: "3d" })}
                aria-pressed={config.viewMode === "3d"}
              >
                3D View
              </button>
              <button
                type="button"
                className={config.viewMode === "2d" ? "active" : ""}
                onClick={() => onUpdateConfig({ viewMode: "2d" })}
                aria-pressed={config.viewMode === "2d"}
              >
                2D Fallback
              </button>
            </div>
          </div>

          {/* Camera Perspective Controls (3D only, strictly independent of simulation state) */}
          {config.viewMode === "3d" && (
            <CameraPerspectiveBar
              camera={config.camera}
              onSelectMode={(mode) =>
                onUpdateConfig({ camera: { ...config.camera, mode } })
              }
              onResetCamera={onResetCamera}
              onChangeSensitivity={(val) =>
                onUpdateConfig({ camera: { ...config.camera, moveSensitivity: val } })
              }
              onChangeZoomSpeed={(val) =>
                onUpdateConfig({ camera: { ...config.camera, zoomSpeed: val } })
              }
            />
          )}

          {/* Mode-Separated Controls Bar */}
          {!isBackend ? (
            <div className="controls-dock" role="toolbar" aria-label="Demo mode simulation controls">
              <button
                type="button"
                className={`ctrl-btn ${config.playing ? "active" : ""}`}
                onClick={onToggleDemoPlay}
                title="Start or pause the local Demo Mode animation"
              >
                {config.playing ? <Pause size={14} /> : <Play size={14} />}
                <span>{config.playing ? "Pause" : "Start"}</span>
              </button>
              <button
                type="button"
                className="ctrl-btn"
                onClick={onResetDemo}
                title="Reset drone back to initial time t=1.2s"
              >
                <RotateCcw size={14} />
                <span>Reset</span>
              </button>
              <button
                type="button"
                className="ctrl-btn"
                onClick={onAdvanceDemo}
                title="Advance the Demo scenario forward by 0.5 seconds"
              >
                <SkipForward size={14} />
                <span>Advance +0.5s</span>
              </button>
              <button
                type="button"
                className="ctrl-btn mono"
                onClick={onCycleSpeed}
                title="Cycle playback speed (0.5x, 1x, 2x)"
              >
                <span>{config.speed}×</span>
              </button>
              <span className="ctrl-divider" />
              <button
                type="button"
                className={`ctrl-btn ${config.showSignalPaths ? "active" : ""}`}
                onClick={() => onUpdateConfig({ showSignalPaths: !config.showSignalPaths })}
                title="Show or hide direct, reflected, and blocked wireless rays"
              >
                Signals
              </button>
              <button
                type="button"
                className={`ctrl-btn ${config.showObstacles ? "active" : ""}`}
                onClick={() => onUpdateConfig({ showObstacles: !config.showObstacles })}
                title="Show or hide the 4 fixed obstacle buildings"
              >
                Obstacles
              </button>
              <button
                type="button"
                className={`ctrl-btn ${config.enableSecondReceiver ? "active-green" : ""}`}
                onClick={() => onUpdateConfig({ enableSecondReceiver: !config.enableSecondReceiver })}
                title="Enable a second receiver to demonstrate dual-sensor fusion"
              >
                2nd Receiver
              </button>
              <button
                type="button"
                className={`ctrl-btn ${config.showTrajectory ? "active" : ""}`}
                onClick={() => onUpdateConfig({ showTrajectory: !config.showTrajectory })}
                title="Show historical and forward drone path"
              >
                Trajectory
              </button>
              <button
                type="button"
                className={`ctrl-btn ${config.camera.mode === "follow" ? "active" : ""}`}
                onClick={() =>
                  onUpdateConfig({
                    viewMode: "3d",
                    camera: {
                      ...config.camera,
                      mode: config.camera.mode === "follow" ? "orbit" : "follow",
                    },
                  })
                }
                title="Lock 3D camera onto the moving drone"
              >
                {config.camera.mode === "follow" ? "Following Drone" : "Follow Drone"}
              </button>
            </div>
          ) : (
            <div className="controls-dock" role="toolbar" aria-label="Backend sync simulation controls">
              <button
                type="button"
                className={`ctrl-btn ${backendRunning ? "active-green" : ""}`}
                onClick={async () => {
                  await controlSimulation(backendRunning ? "stop" : "start");
                  onRefreshBackend();
                }}
                disabled={!backendAvailable}
                title="Start or pause the FastAPI backend simulation loop"
              >
                {backendRunning ? <Pause size={14} /> : <Play size={14} />}
                <span>{backendRunning ? "Pause Backend Sim" : "Start Backend Sim"}</span>
              </button>
              <button
                type="button"
                className="ctrl-btn"
                onClick={async () => {
                  await stepTwinSession(0.25);
                  onRefreshBackend();
                }}
                disabled={!backendAvailable}
                title="Advance DigitalTwinSession deterministically by one 0.25s tick"
              >
                <SkipForward size={14} />
                <span>Step Twin +0.25s</span>
              </button>
              <button
                type="button"
                className="ctrl-btn"
                onClick={onRefreshBackend}
                title="Pull fresh snapshot from /api/snapshot"
              >
                <RotateCcw size={14} />
                <span>Refresh Snapshot</span>
              </button>
              <span className="ctrl-divider" />
              <button
                type="button"
                className={`ctrl-btn ${config.showSignalPaths ? "active" : ""}`}
                onClick={() => onUpdateConfig({ showSignalPaths: !config.showSignalPaths })}
              >
                Signals
              </button>
              <button
                type="button"
                className={`ctrl-btn ${config.showObstacles ? "active" : ""}`}
                onClick={() => onUpdateConfig({ showObstacles: !config.showObstacles })}
              >
                Munich Obstacles
              </button>
              <button
                type="button"
                className={`ctrl-btn ${config.showTrajectory ? "active" : ""}`}
                onClick={() => onUpdateConfig({ showTrajectory: !config.showTrajectory })}
              >
                Trajectories
              </button>
            </div>
          )}

          {/* Live Measured Telemetry Strip */}
          <TelemetryStrip telemetry={simState.telemetry} />
        </div>

        {/* Right Side Panel: Network Status, AI Intelligence, ISAC Sensing, Entity Inspector & Advanced */}
        <aside className="sim-right-col" aria-label="Network status and inspector">
          <NetworkStatusPanel
            simState={simState}
            config={config}
            backendAvailable={backendAvailable}
            wsConnected={wsConnected}
            onRefreshBackend={onRefreshBackend}
            onChangeParticleTier={(tier: ParticleTier) => onUpdateConfig({ particleTier: tier })}
            onFollowTarget={onFollowTarget}
          />
        </aside>
      </div>
    </main>
  );
};
