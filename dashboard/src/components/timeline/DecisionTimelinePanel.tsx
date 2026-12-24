import type { AuditableTimelineEntry } from "../../types/aethersense";

interface DecisionTimelinePanelProps {
  entries: AuditableTimelineEntry[];
  title?: string;
}

const STATUS_BADGE: Record<AuditableTimelineEntry["statusTag"], string> = {
  OBSERVED: "badge-cyan",
  PROPOSED: "badge-blue",
  APPROVED: "badge-emerald",
  EXECUTED: "badge-violet",
  REJECTED: "badge-red",
  VERIFIED: "badge-emerald",
};

export function DecisionTimelinePanel({ entries, title }: DecisionTimelinePanelProps) {
  return (
    <section className="sim-bottom-panel" aria-label="Auditable Decision Timeline">
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 8,
          gap: 10,
        }}
      >
        <span className="mono" style={{ fontSize: 11.5, fontWeight: 600, letterSpacing: "0.06em" }}>
          {title ?? "AUDITABLE INTELLIGENCE PIPELINE TIMELINE (OBSERVATION → FUSION → PREDICTION → OPTIMIZATION → SAFETY → VERIFICATION)"}
        </span>
        <span className="mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>
          {entries.length} event{entries.length === 1 ? "" : "s"}
        </span>
      </div>

      {entries.length === 0 ? (
        <div className="mono" style={{ fontSize: 12, color: "var(--text-muted)", padding: "8px 0" }}>
          No pipeline events recorded yet. Step or start the simulation to inspect the auditable decision sequence.
        </div>
      ) : (
        <div
          className="table-scroll"
          style={{ maxHeight: 195, overflowY: "auto", border: "1px solid var(--border-subtle)", borderRadius: 4 }}
        >
          <table className="eng-table" style={{ fontSize: 11.5 }}>
            <thead>
              <tr>
                <th>Time / Tick</th>
                <th>Stage</th>
                <th>Entity</th>
                <th>Status</th>
                <th>Result</th>
                <th>Subsystem</th>
              </tr>
            </thead>
            <tbody>
              {entries.slice(0, 60).map((e) => (
                <tr key={e.id}>
                  <td className="mono" style={{ whiteSpace: "nowrap" }}>{e.tickOrTime}</td>
                  <td className="mono" style={{ whiteSpace: "nowrap" }}>
                    {String(e.stageOrder).padStart(2, "0")} · {e.eventType}
                  </td>
                  <td className="mono">{e.entityId}</td>
                  <td>
                    <span className={`badge ${STATUS_BADGE[e.statusTag]}`}>{e.statusTag}</span>
                  </td>
                  <td>{e.resultSummary}</td>
                  <td className="mono" style={{ color: "var(--text-muted)", whiteSpace: "nowrap" }}>
                    {e.subsystem}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
