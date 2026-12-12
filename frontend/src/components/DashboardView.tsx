import { Activity, CheckCircle2, Clock, FileText, GitBranch, Layers } from "lucide-react";
import type { AuditEvent, Project, ProjectContextSnapshot, Proposal } from "../types/models";
import { GUIDANCE_MODULES } from "../types/models";

interface DashboardViewProps {
  project: Project;
  context: ProjectContextSnapshot | null;
  proposals: Proposal[];
  auditEvents: AuditEvent[];
  onNavigate: (tab: "guidance" | "tasks" | "research" | "governance") => void;
}

export function DashboardView({
  project,
  context,
  proposals,
  auditEvents,
  onNavigate,
}: DashboardViewProps) {
  const tasks = context?.tasks ?? [];
  const doneTasks = tasks.filter((t) => t.status === "done").length;
  const progressPct = tasks.length ? Math.round((doneTasks / tasks.length) * 100) : 0;
  const pendingCount = proposals.filter((p) => p.status === "pending").length;
  const reqCount = context?.requirements.length ?? 0;
  const validatedReqs =
    context?.requirements.filter((r) => r.validation_status === "validated").length ?? 0;

  return (
    <div className="stack">
      <div className="grid-4">
        <div className="card">
          <div className="stat-label">Task Progress</div>
          <div className="stat-value">{progressPct}%</div>
          <div className="muted">
            {doneTasks} / {tasks.length} accepted tasks done
          </div>
        </div>
        <div className="card">
          <div className="stat-label">Requirements</div>
          <div className="stat-value">{reqCount}</div>
          <div className="muted">{validatedReqs} validated with passing tests</div>
        </div>
        <div className="card">
          <div className="stat-label">Pending Proposals</div>
          <div className="stat-value">{pendingCount}</div>
          <div className="muted">Awaiting human approval</div>
        </div>
        <div className="card">
          <div className="stat-label">Audit Events</div>
          <div className="stat-value">{auditEvents.length}</div>
          <div className="muted">Immutable state transitions</div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card stack">
          <h3 className="card-title">
            <Layers size={18} color="#818cf8" /> Project Context Summary
          </h3>
          <div className="muted">
            <strong>Domain:</strong> {project.domain} &nbsp;|&nbsp; <strong>Status:</strong>{" "}
            <span className="badge">{project.status}</span>
            {project.target_deadline && (
              <>
                {" "}
                &nbsp;|&nbsp; <strong>Deadline:</strong> {project.target_deadline}
              </>
            )}
          </div>
          <p className="muted" style={{ margin: 0 }}>
            {project.description || "No project description provided yet."}
          </p>
          <div className="row">
            <button className="btn btn-primary" onClick={() => onNavigate("guidance")}>
              Open Guidance &amp; Task Mode
            </button>
            <button className="btn" onClick={() => onNavigate("tasks")}>
              <Clock size={15} /> Task Board
            </button>
            <button className="btn" onClick={() => onNavigate("governance")}>
              <CheckCircle2 size={15} /> Review Proposals ({pendingCount})
            </button>
          </div>
        </div>

        <div className="card stack">
          <h3 className="card-title">
            <GitBranch size={18} color="#38bdf8" /> GitHub-Backed SDLC Status
          </h3>
          <div className="muted">
            Repository linking, commit/PR reference parsing (<code>TSK-xxx</code> /{" "}
            <code>REQ-xxx</code>), CI run ingestion, and drift alerts are modeled in the backend
            schema and will sync automatically in Increment 6.
          </div>
          <div className="row">
            <span className="badge">Schema Ready</span>
            <span className="badge">Proposal-Gated Updates</span>
            <span className="badge">Untrusted Input Guarded</span>
          </div>
        </div>
      </div>

      <div className="card stack">
        <h3 className="card-title">
          <FileText size={18} color="#22c55e" /> 10-Module End-to-End Guidance Architecture
        </h3>
        <div className="grid-4">
          {GUIDANCE_MODULES.map((m) => (
            <div
              key={m.id}
              className="kanban-item"
              style={{ cursor: "pointer" }}
              onClick={() => onNavigate("guidance")}
            >
              <div style={{ fontWeight: 600, fontSize: "0.85rem" }}>
                {m.id}. {m.name}
              </div>
              <div className="muted" style={{ fontSize: "0.78rem", marginTop: 4 }}>
                {m.desc}
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="card stack">
        <h3 className="card-title">
          <Activity size={18} color="#fbbf24" /> Recent Audit Activity
        </h3>
        {auditEvents.length === 0 ? (
          <div className="muted">No audit events yet.</div>
        ) : (
          <div className="stack">
            {auditEvents.slice(0, 5).map((ev) => (
              <div key={ev.id} className="row" style={{ justifyContent: "space-between" }}>
                <div>
                  <span className="badge">{ev.entity_type}</span>{" "}
                  <strong>{ev.action}</strong>{" "}
                  <span className="muted">({ev.entity_id.slice(0, 8)}...)</span>
                </div>
                <span className="muted">{new Date(ev.created_at).toLocaleString()}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
