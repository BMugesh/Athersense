import React, { useState } from "react";
import { Camera, Compass, SlidersHorizontal } from "lucide-react";
import type { CameraMode, CameraSettings } from "../../simulation/types";

interface CameraPerspectiveBarProps {
  camera: CameraSettings;
  onSelectMode: (mode: CameraMode) => void;
  onResetCamera: () => void;
  onChangeSensitivity: (val: number) => void;
  onChangeZoomSpeed: (val: number) => void;
}

const CAMERA_MODES: Array<{
  id: CameraMode;
  label: string;
  title: string;
}> = [
  { id: "orbit", label: "Orbit", title: "Rotate around the entire simulation" },
  { id: "first_person", label: "First Person", title: "Explore inside the environment (WASD + look)" },
  { id: "free", label: "Free Camera", title: "Fly and look around freely without a fixed target" },
  { id: "top", label: "Top View", title: "Observe the complete environment from above" },
  { id: "side", label: "Side View", title: "Lateral profile across Munich rooftops and elevation paths" },
  { id: "follow", label: "Follow Drone", title: "Follow the active or selected drone while orbiting" },
  { id: "gnb_follow", label: "gNB View", title: "Inspect the link corridor from the selected gNB tower" },
];

export const CameraPerspectiveBar: React.FC<CameraPerspectiveBarProps> = ({
  camera,
  onSelectMode,
  onResetCamera,
  onChangeSensitivity,
  onChangeZoomSpeed,
}) => {
  const [settingsOpen, setSettingsOpen] = useState(false);

  return (
    <div style={{ position: "relative", display: "flex", justifyContent: "center", maxWidth: "100%" }}>
      {settingsOpen && (
        <div
          className="cam-settings-popover glass-panel"
          role="dialog"
          aria-label="Camera sensitivity settings"
        >
          <div className="cam-setting-row">
            <div className="cam-setting-head">
              <span>Move Sensitivity</span>
              <span className="mono">{camera.moveSensitivity.toFixed(1)}×</span>
            </div>
            <input
              type="range"
              min={0.4}
              max={2.2}
              step={0.1}
              value={camera.moveSensitivity}
              onChange={(e) => onChangeSensitivity(Number(e.target.value))}
              aria-label="Camera movement sensitivity"
            />
          </div>

          <div className="cam-setting-row">
            <div className="cam-setting-head">
              <span>Zoom Speed</span>
              <span className="mono">{camera.zoomSpeed.toFixed(1)}×</span>
            </div>
            <input
              type="range"
              min={0.4}
              max={2.2}
              step={0.1}
              value={camera.zoomSpeed}
              onChange={(e) => onChangeZoomSpeed(Number(e.target.value))}
              aria-label="Camera zoom speed"
            />
          </div>

          <div className="cam-controls-legend mono">
            Left-drag Rotate · Right/Mid-drag Pan · Scroll Zoom · WASD/QE Move · Double-click Focus
          </div>
        </div>
      )}

      <div
        className="pov-bar glass-panel"
        role="group"
        aria-label="3D camera perspective selector"
      >
        <span
          className="mono"
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 5,
            fontSize: 10,
            letterSpacing: "0.1em",
            color: "#929A9B",
            paddingLeft: 4,
            paddingRight: 2,
            textTransform: "uppercase",
          }}
        >
          <Camera size={12} style={{ color: "#55D9E8" }} />
          <span>View</span>
        </span>

        {CAMERA_MODES.map((m) => {
          const active = camera.mode === m.id;
          return (
            <button
              key={m.id}
              type="button"
              className={`pov-btn ${active ? "active" : ""}`}
              onClick={() => onSelectMode(m.id)}
              aria-pressed={active}
              title={`${m.title} (C to cycle)`}
            >
              {m.label}
            </button>
          );
        })}

        <button
          type="button"
          className={`pov-btn ${settingsOpen ? "active" : ""}`}
          onClick={() => setSettingsOpen((o) => !o)}
          aria-expanded={settingsOpen}
          title="Camera sensitivity & controls"
          aria-label="Camera settings"
          style={{ display: "inline-flex", alignItems: "center", gap: 4 }}
        >
          <SlidersHorizontal size={12} />
        </button>

        <button
          type="button"
          className="pov-btn"
          onClick={onResetCamera}
          title="Reset camera to default composition"
          aria-label="Reset camera view"
          style={{ display: "inline-flex", alignItems: "center", gap: 4 }}
        >
          <Compass size={12} />
          <span>Reset</span>
        </button>
      </div>
    </div>
  );
};
