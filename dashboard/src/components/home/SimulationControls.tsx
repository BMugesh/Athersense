import React from "react";
import {
  Activity,
  Box,
  GitFork,
  Pause,
  Play,
  Radio,
  RotateCcw,
  Route,
} from "lucide-react";
import type { SimulationConfig, ViewMode } from "../../simulation/types";
import type { BackendHealth } from "../../api/backendAdapter";

interface SimulationControlsProps {
  config: SimulationConfig;
  backendHealth: BackendHealth;
  onTogglePlay: () => void;
  onReset: () => void;
  onCycleSpeed: () => void;
  onToggleSignals: () => void;
  onToggleObstacles: () => void;
  onToggleSecondReceiver: () => void;
  onToggleTrajectory: () => void;
  onChangeView: (mode: ViewMode) => void;
  onToggleDataSource: () => void;
}

export const SimulationControls: React.FC<SimulationControlsProps> = ({
  config,
  backendHealth,
  onTogglePlay,
  onReset,
  onCycleSpeed,
  onToggleSignals,
  onToggleObstacles,
  onToggleSecondReceiver,
  onToggleTrajectory,
  onChangeView,
  onToggleDataSource,
}) => {
  return (
    <div
      className="controls-dock glass-panel"
      role="toolbar"
      aria-label="Simulation controls"
    >
      <button
        type="button"
        className={`ctrl-btn ${config.playing ? "active" : ""}`}
        onClick={onTogglePlay}
        aria-pressed={config.playing}
        title="Play or Pause (Space)"
      >
        {config.playing ? <Pause size={14} /> : <Play size={14} />}
        <span>{config.playing ? "Pause" : "Play"}</span>
      </button>

      <button
        type="button"
        className="ctrl-btn"
        onClick={onReset}
        title="Reset simulation (R)"
      >
        <RotateCcw size={14} />
        <span>Reset</span>
      </button>

      <button
        type="button"
        className="ctrl-btn mono"
        onClick={onCycleSpeed}
        title="Cycle playback speed"
      >
        <span>{config.speed}×</span>
      </button>

      <span className="ctrl-divider" aria-hidden="true" />

      <button
        type="button"
        className={`ctrl-btn ${config.showSignalPaths ? "active" : ""}`}
        onClick={onToggleSignals}
        aria-pressed={config.showSignalPaths}
      >
        <Activity size={14} />
        <span>Signals</span>
      </button>

      <button
        type="button"
        className={`ctrl-btn ${config.showObstacles ? "active" : ""}`}
        onClick={onToggleObstacles}
        aria-pressed={config.showObstacles}
      >
        <Box size={14} />
        <span>Obstacles</span>
      </button>

      <button
        type="button"
        className={`ctrl-btn ${config.enableSecondReceiver ? "active-green" : ""}`}
        onClick={onToggleSecondReceiver}
        aria-pressed={config.enableSecondReceiver}
      >
        <Radio size={14} />
        <span>2nd Receiver</span>
      </button>

      <button
        type="button"
        className={`ctrl-btn ${config.showTrajectory ? "active" : ""}`}
        onClick={onToggleTrajectory}
        aria-pressed={config.showTrajectory}
      >
        <Route size={14} />
        <span>Trajectory</span>
      </button>

      {backendHealth.available && (
        <>
          <span className="ctrl-divider" aria-hidden="true" />
          <button
            type="button"
            className={`ctrl-btn ${config.dataSource === "backend" ? "active-green" : ""}`}
            onClick={onToggleDataSource}
            title="Switch between deterministic demo and connected backend telemetry"
          >
            <GitFork size={14} />
            <span>{config.dataSource === "backend" ? "Backend Sync" : "Demo Mode"}</span>
          </button>
        </>
      )}

      <span className="ctrl-divider" aria-hidden="true" />

      <div className="view-switch" role="group" aria-label="Simulation dimension">
        <button
          type="button"
          className={config.viewMode === "3d" ? "active" : ""}
          onClick={() => onChangeView("3d")}
          aria-pressed={config.viewMode === "3d"}
        >
          3D
        </button>
        <button
          type="button"
          className={config.viewMode === "2d" ? "active" : ""}
          onClick={() => onChangeView("2d")}
          aria-pressed={config.viewMode === "2d"}
        >
          2D
        </button>
      </div>
    </div>
  );
};
