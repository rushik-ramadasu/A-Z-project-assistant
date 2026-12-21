import { useEffect, useMemo, useState } from "react";
import { Lock, RefreshCw, Search, Terminal, X } from "lucide-react";
import type { AuditEvent, Project } from "../types/models";

interface AuditLogsViewProps {
  project: Project;
  auditEvents: AuditEvent[];
  onRefresh: () => Promise<void>;
}

function getLevelMeta(ev: AuditEvent): { label: string; color: string } {
  if (ev.action.includes("rejected") || ev.action.includes("rate_limited")) {
    return { label: "WARN", color: "var(--amber)" };
  }
  if (ev.entity_type === "ai_guidance") {
    return { label: "AI", color: "var(--accent-hover)" };
  }
  if (ev.entity_type === "github_sync" || ev.entity_type === "github_repository") {
    return { label: "SYNC", color: "var(--accent-2)" };
  }
  if (ev.action === "created" || ev.action === "updated" || ev.action === "status_changed") {
    return { label: "OK", color: "var(--green)" };
  }
  return { label: "INFO", color: "var(--muted)" };
}

export function AuditLogsView({ project, auditEvents, onRefresh }: AuditLogsViewProps) {
  const [query, setQuery] = useState("");
  const [entityFilter, setEntityFilter] = useState("all");
  const [live, setLive] = useState(true);
  const [selected, setSelected] = useState<AuditEvent | null>(null);

  useEffect(() => {
    if (!live) return;
    const timer = window.setInterval(() => {
      onRefresh();
    }, 5000);
    return () => window.clearInterval(timer);
  }, [live, onRefresh]);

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
    const q = query.trim().toLowerCase();
    return auditEvents.filter((ev) => {
      const matchesType = entityFilter === "all" || ev.entity_type === entityFilter;
      const matchesQuery =
        !q ||
        ev.action.toLowerCase().includes(q) ||
        ev.entity_type.toLowerCase().includes(q) ||
        ev.entity_id.toLowerCase().includes(q) ||
        JSON.stringify(ev.after_state ?? "").toLowerCase().includes(q);
      return matchesType && matchesQuery;
    });
  }, [auditEvents, entityFilter, query]);

  return (
    <div className="stack">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div>
          <h2 style={{ margin: 0, fontSize: "1.3rem", display: "flex", alignItems: "center", gap: 8 }}>
            <Terminal size={19} color="var(--accent)" /> Deployment &amp; Audit Logs
          </h2>
          <div className="muted">
            Render-style immutable event stream for <strong>{project.title}</strong> (AI queries,
            GitHub syncs, approvals, and state changes).
          </div>
        </div>
        <div className="row">
          <button
            className={`btn btn-sm ${live ? "btn-success" : ""}`}
            onClick={() => setLive((v) => !v)}
          >
            <span
              style={{
                width: 7,
                height: 7,
                borderRadius: "50%",
                background: live ? "var(--green)" : "var(--muted)",
                display: "inline-block",
              }}
            />
            {live ? "Live (5s)" : "Paused"}
          </button>
          <button className="btn btn-sm" onClick={onRefresh}>
            <RefreshCw size={14} /> Refresh
          </button>
          <span className="badge">
            <Lock size={12} /> Immutable
          </span>
        </div>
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
            placeholder="Search logs, actions, entities, or payload..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <select
          className="select"
          style={{ width: 190 }}
          value={entityFilter}
          onChange={(e) => setEntityFilter(e.target.value)}
        >
          <option value="all">All Event Sources</option>
          {entityTypes.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
      </div>

      {/* Render-style Monospace Log Console */}
      <div
        className="card"
        style={{
          padding: 0,
          background: "var(--code-bg)",
          overflow: "hidden",
        }}
      >
        <div
          className="row"
          style={{
            justifyContent: "space-between",
            padding: "10px 16px",
            borderBottom: "1px solid var(--border)",
            fontSize: "0.75rem",
            color: "var(--muted)",
          }}
        >
          <span>
            stream://{project.title.toLowerCase().replace(/\s+/g, "-")}/audit-events
          </span>
          <span>{filtered.length} event(s)</span>
        </div>

        <div
          style={{
            maxHeight: 520,
            overflowY: "auto",
            fontFamily: '"Geist Mono", ui-monospace, monospace',
            fontSize: "0.79rem",
          }}
        >
          {filtered.length === 0 ? (
            <div className="muted" style={{ padding: 28, textAlign: "center" }}>
              No log entries match your filter.
            </div>
          ) : (
            filtered.map((ev) => {
              const lvl = getLevelMeta(ev);
              const ts = new Date(ev.created_at).toLocaleTimeString([], {
                hour12: false,
                hour: "2-digit",
                minute: "2-digit",
                second: "2-digit",
              });
              const summary =
                ev.after_state && typeof ev.after_state === "object"
                  ? String(
                      ev.after_state.repo ??
                        ev.after_state.title ??
                        ev.after_state.code ??
                        ev.after_state.module_name ??
                        ev.entity_id.slice(0, 8)
                    )
                  : ev.entity_id.slice(0, 8);

              return (
                <button
                  key={ev.id}
                  type="button"
                  onClick={() => setSelected(ev)}
                  style={{
                    width: "100%",
                    textAlign: "left",
                    border: "none",
                    borderBottom: "1px solid var(--border)",
                    background: "transparent",
                    padding: "9px 16px",
                    display: "grid",
                    gridTemplateColumns: "82px 58px 135px 1fr",
                    gap: 12,
                    alignItems: "center",
                    cursor: "pointer",
                  }}
                >
                  <span style={{ color: "var(--muted)" }}>{ts}</span>
                  <span style={{ color: lvl.color, fontWeight: 600 }}>[{lvl.label}]</span>
                  <span style={{ color: "var(--text-secondary)" }}>{ev.entity_type}</span>
                  <span style={{ color: "var(--text)", wordBreak: "break-word" }}>
                    <strong>{ev.action}</strong>{" "}
                    <span style={{ color: "var(--muted)" }}>— {summary}</span>
                  </span>
                </button>
              );
            })
          )}
        </div>
      </div>

      {selected && (
        <div className="drawer-backdrop" onClick={() => setSelected(null)}>
          <div className="drawer-panel stack" onClick={(e) => e.stopPropagation()}>
            <div className="row" style={{ justifyContent: "space-between" }}>
              <h3 style={{ margin: 0 }}>Log Event Inspector</h3>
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
              <div className="muted">Actor: {selected.actor_type}</div>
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
