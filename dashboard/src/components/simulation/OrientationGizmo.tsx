import React from "react";
import type { AxisProjection } from "../../simulation/cameraController";

interface OrientationGizmoProps {
  axes: AxisProjection[];
  onResetCamera: () => void;
}

export const OrientationGizmo: React.FC<OrientationGizmoProps> = ({
  axes,
  onResetCamera,
}) => {
  const cx = 26;
  const cy = 26;
  const len = 17;

  return (
    <button
      type="button"
      className="orientation-gizmo glass-panel"
      onClick={onResetCamera}
      title="3D viewing orientation (click to reset camera)"
      aria-label="3D orientation gizmo — click to reset camera"
    >
      <svg width="52" height="52" viewBox="0 0 52 52" aria-hidden="true">
        <circle
          cx={cx}
          cy={cy}
          r="21"
          fill="rgba(8, 11, 13, 0.45)"
          stroke="rgba(200, 225, 230, 0.14)"
          strokeWidth="1"
        />
        {axes.map((ax) => {
          const ex = cx + ax.x * len;
          const ey = cy + ax.y * len;
          const opacity = ax.z >= -0.2 ? 0.95 : 0.45;
          return (
            <g key={ax.label} opacity={opacity}>
              <line
                x1={cx}
                y1={cy}
                x2={ex}
                y2={ey}
                stroke={ax.color}
                strokeWidth={ax.z >= 0 ? 1.8 : 1.1}
                strokeLinecap="round"
              />
              <circle cx={ex} cy={ey} r={ax.z >= 0 ? 2.4 : 1.7} fill={ax.color} />
              <text
                x={cx + ax.x * (len + 6)}
                y={cy + ax.y * (len + 6) + 3}
                textAnchor="middle"
                fill={ax.color}
                fontSize="8.5"
                fontFamily="Geist Mono, monospace"
                fontWeight="600"
              >
                {ax.label}
              </text>
            </g>
          );
        })}
      </svg>
    </button>
  );
};
