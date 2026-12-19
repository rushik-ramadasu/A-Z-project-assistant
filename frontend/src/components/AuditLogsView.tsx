import { useEffect, useMemo, useState } from "react";
import { History, Lock, Search, X } from "lucide-react";
import type { AuditEvent, Project } from "../types/models";

interface AuditLogsViewProps {
  project: Project;
  auditEvents: AuditEvent[];
}

export function AuditLogsView({ project, auditEvents }: AuditLogsViewProps) {
  const [query, setQuery] = useState("");
  const [entityFilter, setEntityFilter] = useState("all");
  const [selected, setSelected] = useState<AuditEvent | null>(null);

  useEffect(() => {
    if (!selected) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setSelected(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selected]);

  const entityTypes = useMemo(
    () => Array.from(new Set(auditEvents.map((e) => e.entity_type))),
    [auditEvents]
  );

  const filtered = useMemo(() => {
    return auditEvents.filter((ev) => {
      const matchesType = entityFilter === "all" || ev.entity_type === entityFilter;
      const matchesQuery =
        ev.action.toLowerCase().includes(query.toLowerCase()) ||
        ev.entity_type.toLowerCase().includes(query.toLowerCase()) ||
        ev.entity_id.toLowerCase().includes(query.toLowerCase());
      return matchesType && matchesQuery;
    });
  }, [auditEvents, entityFilter, query]);

  return (
    <div className="stack">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div>
          <h2 style={{ margin: 0, fontSize: "1.3rem" }}>Audit Logs</h2>
          <div className="muted">
            Immutable record of every approved state transition in <strong>{project.title}</strong>.
          </div>
        </div>
        <span className="badge">
          <Lock size={12} /> Read-Only Integrity Enforced
        </span>
      </div>

      <div className="card row" style={{ padding: 14 }}>
        <div style={{ position: "relative", flex: 1, minWidth: 200 }}>
          <Search
            size={15}
            style={{ position: "absolute", left: 10, top: 11, color: "var(--muted)" }}
          />
          <input
            className="input"
            style={{ paddingLeft: 32 }}
            placeholder="Filter by action, entity type, or entity ID..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <select
          className="select"
          style={{ width: 170 }}
          value={entityFilter}
          onChange={(e) => setEntityFilter(e.target.value)}
        >
          <option value="all">All Entity Types</option>
          {entityTypes.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
      </div>

      <div className="card table-wrap" style={{ padding: 0 }}>
        {filtered.length === 0 ? (
          <div className="stack" style={{ padding: 32, textAlign: "center" }}>
            <History size={24} color="var(--muted)" style={{ margin: "0 auto" }} />
            <div className="muted">No audit events match your filter.</div>
          </div>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Event Type</th>
                <th>Action</th>
                <th>Actor</th>
                <th>Related Project</th>
                <th>Timestamp</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((ev) => (
                <tr key={ev.id}>
                  <td>
                    <span className="badge">{ev.entity_type}</span>
                  </td>
                  <td>
                    <strong>{ev.action}</strong>
                  </td>
                  <td className="muted">{ev.actor_type}</td>
                  <td className="muted">{project.title}</td>
                  <td className="muted">{new Date(ev.created_at).toLocaleString()}</td>
                  <td>
                    <button className="btn btn-sm" onClick={() => setSelected(ev)}>
                      Inspect
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {selected && (
        <div className="drawer-backdrop" onClick={() => setSelected(null)}>
          <div className="drawer-panel stack" onClick={(e) => e.stopPropagation()}>
            <div className="row" style={{ justifyContent: "space-between" }}>
              <h3 style={{ margin: 0 }}>Audit Event Details</h3>
              <button
                className="btn btn-ghost btn-sm"
                onClick={() => setSelected(null)}
                aria-label="Close drawer"
              >
                <X size={16} />
              </button>
            </div>
            <div className="kanban-item stack" style={{ gap: 6 }}>
              <div>
                <span className="badge">{selected.entity_type}</span>{" "}
                <strong>{selected.action}</strong>
              </div>
              <div className="muted">Entity ID: {selected.entity_id}</div>
              <div className="muted">
                Recorded: {new Date(selected.created_at).toLocaleString()}
              </div>
            </div>
            <div className="stack">
              <strong>Before State</strong>
              <pre
                style={{
                  margin: 0,
                  padding: 12,
                  borderRadius: 8,
                  background: "var(--code-bg)",
                  border: "1px solid var(--border)",
                  overflowX: "auto",
                  fontSize: "0.78rem",
                }}
              >
                {selected.before_state
                  ? JSON.stringify(selected.before_state, null, 2)
                  : "None (initial creation)"}
              </pre>
            </div>
            <div className="stack">
              <strong>After State</strong>
              <pre
                style={{
                  margin: 0,
                  padding: 12,
                  borderRadius: 8,
                  background: "var(--code-bg)",
                  border: "1px solid var(--border)",
                  overflowX: "auto",
                  fontSize: "0.78rem",
                }}
              >
                {JSON.stringify(selected.after_state, null, 2)}
              </pre>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
