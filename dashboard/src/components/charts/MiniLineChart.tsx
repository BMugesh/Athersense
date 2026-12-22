import { useId } from "react";

export interface ChartSeries {
  id: string;
  label: string;
  color: string;
  dashed?: boolean;
  values: Array<number | null>;
}

interface MiniLineChartProps {
  title: string;
  unit: string;
  xLabels: string[];
  series: ChartSeries[];
  height?: number;
  sourceLabel?: string;
  minY?: number;
  maxY?: number;
}

export function MiniLineChart({
  title,
  unit,
  xLabels,
  series,
  height = 140,
  sourceLabel,
  minY,
  maxY,
}: MiniLineChartProps) {
  const clipId = useId();
  const width = 420;
  const padL = 38;
  const padR = 12;
  const padT = 10;
  const padB = 22;
  const innerW = width - padL - padR;
  const innerH = height - padT - padB;

  const allVals = series
    .flatMap((s) => s.values)
    .filter((v): v is number => v !== null && Number.isFinite(v));

  const yMin =
    minY !== undefined ? minY : allVals.length > 0 ? Math.floor(Math.min(...allVals) - 1) : 0;
  const yMax =
    maxY !== undefined ? maxY : allVals.length > 0 ? Math.ceil(Math.max(...allVals) + 1) : 10;
  const ySpan = Math.max(1e-3, yMax - yMin);

  const count = Math.max(1, xLabels.length);
  const toX = (idx: number) =>
    count <= 1 ? padL + innerW / 2 : padL + (idx / (count - 1)) * innerW;
  const toY = (val: number) => padT + innerH - ((val - yMin) / ySpan) * innerH;

  return (
    <div
      style={{
        background: "var(--bg-panel)",
        border: "1px solid var(--border-subtle)",
        borderRadius: "var(--radius-sm)",
        padding: "10px 12px",
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 6,
          gap: 8,
        }}
      >
        <span className="mono" style={{ fontSize: 11, color: "var(--text-primary)" }}>
          {title} ({unit})
        </span>
        {sourceLabel && (
          <span className="mono" style={{ fontSize: 10, color: "var(--text-muted)" }}>
            {sourceLabel}
          </span>
        )}
      </div>

      {allVals.length === 0 ? (
        <div
          className="mono"
          style={{
            height,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontSize: 11,
            color: "var(--text-muted)",
          }}
        >
          No numeric samples recorded yet
        </div>
      ) : (
        <svg
          viewBox={`0 0 ${width} ${height}`}
          style={{ width: "100%", height: "auto", display: "block" }}
          role="img"
          aria-label={`${title} chart`}
        >
          <defs>
            <clipPath id={clipId}>
              <rect x={padL} y={padT} width={innerW} height={innerH} />
            </clipPath>
          </defs>

          {[0, 0.5, 1].map((frac) => {
            const yVal = yMin + (1 - frac) * ySpan;
            const y = padT + frac * innerH;
            return (
              <g key={frac}>
                <line
                  x1={padL}
                  y1={y}
                  x2={padL + innerW}
                  y2={y}
                  stroke="#1c2635"
                  strokeDasharray="2 3"
                />
                <text
                  x={padL - 5}
                  y={y + 3}
                  textAnchor="end"
                  fill="#64748b"
                  fontSize="9"
                  fontFamily="var(--font-mono)"
                >
                  {yVal.toFixed(0)}
                </text>
              </g>
            );
          })}

          <g clipPath={`url(#${clipId})`}>
            {series.map((s) => {
              let pathD = "";
              s.values.forEach((v, i) => {
                if (v === null || !Number.isFinite(v)) return;
                const cmd = pathD === "" || s.values[i - 1] === null ? "M" : "L";
                pathD += `${cmd}${toX(i).toFixed(1)},${toY(v).toFixed(1)} `;
              });
              return (
                <path
                  key={s.id}
                  d={pathD}
                  fill="none"
                  stroke={s.color}
                  strokeWidth={1.8}
                  strokeDasharray={s.dashed ? "4 3" : undefined}
                />
              );
            })}
          </g>

          <text
            x={padL}
            y={height - 5}
            fill="#64748b"
            fontSize="9"
            fontFamily="var(--font-mono)"
          >
            {xLabels[0] ?? ""}
          </text>
          <text
            x={padL + innerW}
            y={height - 5}
            textAnchor="end"
            fill="#64748b"
            fontSize="9"
            fontFamily="var(--font-mono)"
          >
            {xLabels[xLabels.length - 1] ?? ""}
          </text>
        </svg>
      )}

      <div style={{ display: "flex", flexWrap: "wrap", gap: 12, marginTop: 4 }}>
        {series.map((s) => (
          <span
            key={s.id}
            className="mono"
            style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 10, color: "var(--text-secondary)" }}
          >
            <span
              style={{
                width: 10,
                height: 2,
                background: s.color,
                display: "inline-block",
              }}
            />
            {s.label}
          </span>
        ))}
      </div>
    </div>
  );
}
