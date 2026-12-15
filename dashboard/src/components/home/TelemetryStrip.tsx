import React from "react";
import type { SimulationTelemetry } from "../../simulation/types";

interface TelemetryStripProps {
  telemetry: SimulationTelemetry;
}

export const TelemetryStrip: React.FC<TelemetryStripProps> = ({ telemetry }) => {
  const signalColor =
    telemetry.snrDb >= 14
      ? "#55D9E8"
      : telemetry.snrDb >= 8
        ? "#E8BB70"
        : "#E57D78";

  const confColor =
    telemetry.trackingConfidencePct >= 75
      ? "#71E6AE"
      : telemetry.trackingConfidencePct >= 55
        ? "#E8BB70"
        : "#E57D78";

  const [px, py, pz] = telemetry.munichPositionM ?? telemetry.estimatedPosition;
  const posText = telemetry.munichPositionM
    ? `${px.toFixed(1)}, ${py.toFixed(1)}, ${pz.toFixed(1)}`
    : `${px.toFixed(1)}, ${pz.toFixed(1)}, ${py.toFixed(1)}`;

  return (
    <div
      className="telemetry-strip glass-panel"
      role="status"
      aria-live="off"
      aria-label="Simulated telemetry measurements"
    >
      <span
        className={`telemetry-badge ${
          telemetry.sourceLabel === "BACKEND SIMULATED" ? "backend" : ""
        }`}
        title="Software demonstration values generated from simulated geometry"
      >
        <span
          style={{
            width: 5,
            height: 5,
            borderRadius: "50%",
            background:
              telemetry.sourceLabel === "BACKEND SIMULATED" ? "#71E6AE" : "#E8BB70",
          }}
        />
        {telemetry.sourceLabel}
      </span>

      <div className="telemetry-item">
        <span className="telemetry-label">Signal Strength</span>
        <span className="telemetry-value" style={{ color: signalColor }}>
          {telemetry.signalStrengthDbm.toFixed(1)} dBm ({telemetry.snrDb.toFixed(1)} dB)
        </span>
      </div>

      <div className="telemetry-item">
        <span className="telemetry-label">Active Paths</span>
        <span
          className="telemetry-value"
          title="Direct · Reflected · Blocked"
        >
          {telemetry.directPathCount} DIR · {telemetry.reflectedPathCount} REF ·{" "}
          {telemetry.obstructedPathCount} BLK
        </span>
      </div>

      <div className="telemetry-item">
        <span className="telemetry-label">Est. Position (m)</span>
        <span className="telemetry-value">
          {posText}
        </span>
      </div>

      <div className="telemetry-item">
        <span className="telemetry-label">Est. Velocity</span>
        <span className="telemetry-value">
          {telemetry.estimatedVelocityMps.toFixed(2)} m/s
        </span>
      </div>

      <div className="telemetry-item">
        <span className="telemetry-label">Track Confidence</span>
        <span className="telemetry-value" style={{ color: confColor }}>
          {telemetry.trackingConfidencePct}% (
          {telemetry.positionErrorM != null ? `±${telemetry.positionErrorM.toFixed(1)}m` : "±N/A"})
        </span>
      </div>

      <div className="telemetry-item">
        <span className="telemetry-label">Active Sensors</span>
        <span className="telemetry-value" style={{ color: telemetry.activeSensors > 1 ? "#71E6AE" : "#F1F2EF" }}>
          {telemetry.activeSensors} {telemetry.activeSensors > 1 ? "RX · FUSED" : "RX · SINGLE"}
        </span>
      </div>
    </div>
  );
};
