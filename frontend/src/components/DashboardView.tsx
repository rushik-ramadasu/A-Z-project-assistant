import { useEffect, useState } from "react";
import {
  Activity,
  Bot,
  CheckCircle2,
  Compass,
  Download,
  FolderKanban,
  GitBranch,
  Kanban,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { api } from "../api/client";
import type {
  AuditEvent,
  GitHubSDLCStatus,
  PlanningSummary,
  Project,
  ProjectContextSnapshot,
  Proposal,
} from "../types/models";

interface DashboardViewProps {
  project: Project;
  projects: Project[];
  context: ProjectContextSnapshot | null;
  proposals: Proposal[];
  auditEvents: AuditEvent[];
  onNavigate: (
    tab: "blueprint" | "projects" | "guidance" | "tasks" | "proposals" | "research" | "sdlc" | "audit"
  ) => void;
}

function getGreeting(): string {
  const hr = new Date().getHours();
  if (hr < 12) return "Good morning, Welcome back!";
  if (hr < 17) return "Good afternoon, Welcome back!";
  return "Good evening, Welcome back!";
}

export function DashboardView({
  project,
  projects,
  context,
  proposals,
  auditEvents,
  onNavigate,
}: DashboardViewProps) {
  const [planning, setPlanning] = useState<PlanningSummary | null>(null);
  const [sdlc, setSdlc] = useState<GitHubSDLCStatus | null>(null);
  const [summaryError, setSummaryError] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

  async function handleExportReadme() {
    setExporting(true);
    try {
      const res = await api.exportProjectReadme(project.id);
      const blob = new Blob([res.content], { type: "text/markdown;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = res.filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setSummaryError(err instanceof Error ? err.message : "Failed to export README");
    } finally {
      setExporting(false);
    }
  }

  useEffect(() => {
    let active = true;
    setSummaryError(null);
    Promise.all([
      api.getPlanningSummary(project.id),
      api.getGitHubSDLC(project.id),
    ])
      .then(([p, g]) => {
        if (!active) return;
        setPlanning(p);
        setSdlc(g);
      })
      .catch((err) => {
        if (!active) return;
        setSummaryError(err instanceof Error ? err.message : "Could not load dashboard metrics.");
      });
    return () => {
      active = false;
    };
  }, [project.id, context, proposals.length]);

  const tasks = context?.tasks ?? [];
  const doneTasks = tasks.filter((t) => t.status === "done").length;
  const progressPct =
    planning?.weighted_progress_pct ??
    (tasks.length ? Math.round((doneTasks / tasks.length) * 100) : 0);
  const pendingProposals = proposals.filter((p) => p.status === "pending");
  const reqs = context?.requirements ?? [];
  const validatedReqs = reqs.filter((r) => r.validation_status === "validated").length;
  const activeProjects = projects.filter((p) => p.status === "active").length;
  const repo = sdlc?.repository ?? null;

  const healthLabel =
    tasks.length === 0 && reqs.length === 0
      ? "Initializing"
      : planning?.has_cycle || tasks.some((t) => t.status === "blocked")
      ? "Needs Attention"
      : "Healthy";

  return (
    <div className="stack">
      <div className="card row" style={{ justifyContent: "space-between" }}>
        <div>
          <h2 style={{ margin: "0 0 4px", fontSize: "1.35rem", letterSpacing: "-0.02em" }}>
            {getGreeting()}
          </h2>
          <div className="muted">
            Active workspace: <strong>{project.title}</strong> ({project.domain})
            {project.target_deadline && ` • Deadline ${project.target_deadline}`}
          </div>
        </div>
        <div className="row">
          <button className="btn btn-primary" onClick={() => onNavigate("blueprint")}>
            <Sparkles size={15} /> Idea Blueprint
          </button>
          <button className="btn" onClick={() => onNavigate("guidance")}>
            <Bot size={15} /> AI Assistant
          </button>
          <button className="btn" onClick={() => onNavigate("tasks")}>
            <Kanban size={15} /> Task Board
          </button>
          <button className="btn" onClick={() => onNavigate("proposals")}>
            <ShieldCheck size={15} /> Approvals ({pendingProposals.length})
          </button>
          <button className="btn" onClick={handleExportReadme} disabled={exporting}>
            <Download size={15} /> {exporting ? "Exporting..." : "Export README.md"}
          </button>
        </div>
      </div>

      {summaryError && <div className="error-banner">{summaryError}</div>}

      {tasks.length === 0 && reqs.length === 0 && !repo && (
        <div className="card stack" style={{ borderColor: "var(--accent-border)", background: "var(--accent-soft)" }}>
          <strong style={{ fontSize: "0.96rem" }}>Quick start checklist for {project.title}</strong>
          <div className="row">
            <button className="btn btn-primary btn-sm" onClick={() => onNavigate("blueprint")}>
              <Sparkles size={14} /> 1. Generate Idea Blueprint &amp; 6 UML Diagrams
            </button>
            <button className="btn btn-sm" onClick={() => onNavigate("sdlc")}>
              <GitBranch size={14} /> 2. Link a GitHub Repo
            </button>
            <button className="btn btn-sm" onClick={() => onNavigate("research")}>
              3. Add Requirements &amp; Skills
            </button>
          </div>
        </div>
      )}

      {/* Real Workspace Statistics */}
      <div className="grid-4">
        <button
          type="button"
          className="card card-interactive"
          style={{ textAlign: "left", cursor: "pointer" }}
          onClick={() => onNavigate("projects")}
        >
          <div className="stat-label">Total / Active Projects</div>
          <div className="stat-value">
            {projects.length}{" "}
            <span className="muted" style={{ fontSize: "1rem" }}>
              / {activeProjects}
            </span>
          </div>
          <div className="muted">Accessible workspaces</div>
        </button>
        <button
          type="button"
          className="card card-interactive"
          style={{ textAlign: "left", cursor: "pointer" }}
          onClick={() => onNavigate("tasks")}
        >
          <div className="stat-label">Weighted Progress</div>
          <div className="stat-value">{progressPct}%</div>
          <div className="muted">
            {doneTasks} / {tasks.length} tasks • {planning?.remaining_hours ?? 0}h left
          </div>
        </button>
        <button
          type="button"
          className="card card-interactive"
          style={{ textAlign: "left", cursor: "pointer" }}
          onClick={() => onNavigate("research")}
        >
          <div className="stat-label">Req Test Coverage</div>
          <div className="stat-value">{planning?.req_test_coverage_pct ?? 0}%</div>
          <div className="muted">
            {validatedReqs} / {reqs.length} validated
          </div>
        </button>
        <button
          type="button"
          className="card card-interactive"
          style={{ textAlign: "left", cursor: "pointer" }}
          onClick={() => onNavigate("proposals")}
        >
          <div className="stat-label">Project Health</div>
          <div className="stat-value" style={{ fontSize: "1.3rem", marginTop: 10 }}>
            <span className={`badge ${healthLabel === "Healthy" ? "approved" : "pending"}`}>
              {healthLabel}
            </span>
          </div>
          <div className="muted">
            {planning?.schedule_risk_ratio !== null && planning?.schedule_risk_ratio !== undefined
              ? `Risk ratio: ${planning.schedule_risk_ratio}x`
              : `${pendingProposals.length} pending approvals`}
          </div>
        </button>
      </div>

      {/* Deterministic Next-Step Recommendations + Progress Breakdown */}
      <div className="grid-2">
        <div className="card stack">
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h3 className="card-title" style={{ margin: 0 }}>
              <Compass size={17} color="var(--accent)" /> Recommended Next Tasks (DAG Engine)
            </h3>
            <span className={`badge ${planning?.has_cycle ? "rejected" : "approved"}`}>
              {planning?.has_cycle ? "Cycle Detected" : "DAG Valid"}
            </span>
          </div>
          {!planning || planning.recommended_tasks.length === 0 ? (
            <div className="muted">
              No feasible open tasks yet. Add tasks on the Task Board or import issues from GitHub.
            </div>
          ) : (
            planning.recommended_tasks.slice(0, 4).map((t) => (
              <button
                key={t.id}
                type="button"
                className="kanban-item row"
                style={{
                  width: "100%",
                  textAlign: "left",
                  cursor: "pointer",
                  justifyContent: "space-between",
                  flexWrap: "nowrap",
                  alignItems: "flex-start",
                  gap: 10,
                }}
                onClick={() => onNavigate("tasks")}
              >
                <div style={{ minWidth: 0 }}>
                  <span className="badge" style={{ marginRight: 6 }}>{t.code}</span>
                  <strong>{t.title}</strong>
                  <div className="muted" style={{ fontSize: "0.75rem", marginTop: 2 }}>
                    {t.estimated_hours}h est. • unlocks {t.unlocks_count} task(s)
                  </div>
                </div>
                <span className="badge violet" style={{ flexShrink: 0 }}>Score {t.score}</span>
              </button>
            ))
          )}
        </div>

        <div className="card stack">
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h3 className="card-title" style={{ margin: 0 }}>
              <FolderKanban size={17} color="var(--accent)" /> Context Snapshot
            </h3>
            <span className="badge">{progressPct}%</span>
          </div>
          <div className="progress-track">
            <div className="progress-fill" style={{ width: `${progressPct}%` }} />
          </div>
          <div className="grid-2" style={{ gridTemplateColumns: "1fr 1fr", gap: 10 }}>
            <div className="kanban-item">
              <div className="stat-label">Requirements</div>
              <strong>{reqs.length} accepted</strong>
            </div>
            <div className="kanban-item">
              <div className="stat-label">Architecture Decisions</div>
              <strong>{context?.decisions.length ?? 0} recorded</strong>
            </div>
            <div className="kanban-item">
              <div className="stat-label">Test Cases</div>
              <strong>{context?.test_cases.length ?? 0} linked</strong>
            </div>
            <div className="kanban-item">
              <div className="stat-label">Skills Tracked</div>
              <strong>{context?.skills.length ?? 0} skills</strong>
            </div>
          </div>
          {tasks.length > 0 && (
            <div className="stack" style={{ gap: 6, marginTop: 4 }}>
              <div className="stat-label">Progress by phase</div>
              {Object.entries(
                tasks.reduce<Record<string, { done: number; total: number }>>((acc, t) => {
                  const key = (t.phase || "implementation").toLowerCase();
                  acc[key] = acc[key] || { done: 0, total: 0 };
                  acc[key].total += 1;
                  if (t.status === "done") acc[key].done += 1;
                  return acc;
                }, {})
              )
                .sort(([a], [b]) => {
                  const order: Record<string, number> = {
                    foundation: 0,
                    setup: 0,
                    security: 1,
                    auth: 1,
                    backend: 2,
                    api: 2,
                    frontend: 3,
                    ui: 3,
                    implementation: 3,
                    testing: 4,
                    qa: 4,
                    deployment: 5,
                    docs: 5,
                  };
                  return (order[a] ?? 3) - (order[b] ?? 3) || a.localeCompare(b);
                })
                .map(([phase, stats]) => {
                const p = Math.round((stats.done / stats.total) * 100);
                return (
                  <div key={phase} className="stack" style={{ gap: 3 }}>
                    <div className="row" style={{ justifyContent: "space-between", fontSize: "0.76rem" }}>
                      <span style={{ textTransform: "capitalize" }}>{phase}</span>
                      <span className="muted">{stats.done}/{stats.total}</span>
                    </div>
                    <div className="progress-track" style={{ height: 4 }}>
                      <div className="progress-fill" style={{ width: `${p}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Pending Proposals & Real GitHub SDLC */}
      <div className="grid-2">
        <div className="card stack">
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h3 className="card-title" style={{ margin: 0 }}>
              <CheckCircle2 size={17} color="var(--green)" /> Pending Proposals ({pendingProposals.length})
            </h3>
            <button className="btn btn-sm" onClick={() => onNavigate("proposals")}>
              Review All
            </button>
          </div>
          {pendingProposals.length === 0 ? (
            <div className="muted">
              No pending proposals. Draft proposals via the AI Assistant or GitHub SDLC import.
            </div>
          ) : (
            pendingProposals.slice(0, 4).map((p) => (
              <div key={p.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
                <div>
                  <span className="badge pending">{p.target_entity_type}</span>{" "}
                  <strong>{String(p.payload_json.code ?? p.operation)}</strong>{" "}
                  <span className="muted">{String(p.payload_json.title ?? "")}</span>
                </div>
                <button className="btn btn-sm" onClick={() => onNavigate("proposals")}>
                  Review
                </button>
              </div>
            ))
          )}
        </div>

        <div className="card stack">
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h3 className="card-title" style={{ margin: 0 }}>
              <GitBranch size={17} color="var(--accent-2)" /> GitHub SDLC Tracker
            </h3>
            <button className="btn btn-sm" onClick={() => onNavigate("sdlc")}>
              Open Tracker
            </button>
          </div>
          {repo ? (
            <div className="stack" style={{ gap: 8 }}>
              <div className="row">
                <span className="badge approved">Connected</span>
                <strong>
                  {repo.owner}/{repo.repo_name}
                </strong>
              </div>
              <div className="row">
                <span className="badge">{sdlc?.commits.length ?? 0} commits</span>
                <span className="badge">{sdlc?.pull_requests.length ?? 0} PRs</span>
                <span className="badge">{sdlc?.issues.length ?? 0} issues</span>
                <span className={`badge ${(sdlc?.drift_alerts.length ?? 0) > 0 ? "pending" : "approved"}`}>
                  {sdlc?.drift_alerts.length ?? 0} drift alerts
                </span>
              </div>
            </div>
          ) : (
            <div className="muted">
              No GitHub repository linked yet. Connect one in SDLC Tracker to import issues,
              skills, and track drift automatically.
            </div>
          )}
        </div>
      </div>

      <div className="card stack">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <h3 className="card-title" style={{ margin: 0 }}>
            <Activity size={17} color="var(--amber)" /> Recent Project Activity
          </h3>
          <button className="btn btn-sm" onClick={() => onNavigate("audit")}>
            Audit Logs
          </button>
        </div>
        {auditEvents.length === 0 ? (
          <div className="muted">No audit events recorded yet.</div>
        ) : (
          auditEvents.slice(0, 5).map((ev) => (
            <div key={ev.id} className="row" style={{ justifyContent: "space-between" }}>
              <div>
                <span className="badge">{ev.entity_type}</span> <strong>{ev.action}</strong>
              </div>
              <span className="muted" style={{ fontSize: "0.78rem" }}>
                {new Date(ev.created_at).toLocaleString()}
              </span>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
