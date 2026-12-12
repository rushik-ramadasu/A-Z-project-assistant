import { useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  GitBranch,
  Kanban,
  LayoutDashboard,
  LogOut,
  MessageSquare,
  Plus,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { api, getStoredToken, setStoredToken } from "./api/client";
import { DashboardView } from "./components/DashboardView";
import { GuidanceChatView } from "./components/GuidanceChatView";
import { LandingPage } from "./components/LandingPage";
import { LearningResearchView } from "./components/LearningResearchView";
import { ProposalsAuditView } from "./components/ProposalsAuditView";
import { SDLCTrackerView } from "./components/SDLCTrackerView";
import { TaskTimelineView } from "./components/TaskTimelineView";
import type {
  AuditEvent,
  Project,
  ProjectContextSnapshot,
  Proposal,
  User,
} from "./types/models";

type TabKey = "dashboard" | "guidance" | "tasks" | "research" | "sdlc" | "governance";

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [booting, setBooting] = useState(true);
  const [projects, setProjects] = useState<Project[]>([]);
  const [activeProjectId, setActiveProjectId] = useState<string>("");
  const [tab, setTab] = useState<TabKey>("dashboard");

  const [context, setContext] = useState<ProjectContextSnapshot | null>(null);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [showNewProject, setShowNewProject] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newDomain, setNewDomain] = useState("software");
  const [newDesc, setNewDesc] = useState("");

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setBooting(false);
      return;
    }
    api
      .me()
      .then((u) => setUser(u))
      .catch(() => setStoredToken(null))
      .finally(() => setBooting(false));
  }, []);

  const loadProjects = useCallback(async () => {
    if (!user) return;
    try {
      const list = await api.listProjects();
      setProjects(list);
      if (list.length > 0 && !list.some((p) => p.id === activeProjectId)) {
        setActiveProjectId(list[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load projects");
    }
  }, [user, activeProjectId]);

  useEffect(() => {
    loadProjects();
  }, [loadProjects]);

  const refreshProjectData = useCallback(async () => {
    if (!activeProjectId) return;
    setError(null);
    try {
      const [ctx, props, audits] = await Promise.all([
        api.getContext(activeProjectId),
        api.listProposals(activeProjectId),
        api.listAuditEvents(activeProjectId),
      ]);
      setContext(ctx);
      setProposals(props);
      setAuditEvents(audits);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load project data");
    }
  }, [activeProjectId]);

  useEffect(() => {
    refreshProjectData();
  }, [refreshProjectData]);

  async function handleCreateProject(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const created = await api.createProject({
        title: newTitle,
        domain: newDomain,
        description: newDesc,
      });
      setNewTitle("");
      setNewDesc("");
      setShowNewProject(false);
      setProjects((prev) => [created, ...prev]);
      setActiveProjectId(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create project");
    }
  }

  function handleLogout() {
    setStoredToken(null);
    setUser(null);
    setProjects([]);
    setActiveProjectId("");
  }

  if (booting) {
    return (
      <div className="auth-wrap">
        <div className="muted">Loading A-Z Project Assistant...</div>
      </div>
    );
  }

  if (!user) {
    return <LandingPage onAuthenticated={setUser} />;
  }

  const activeProject = projects.find((p) => p.id === activeProjectId) ?? null;
  const pendingCount = proposals.filter((p) => p.status === "pending").length;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <ShieldCheck size={22} color="#818cf8" />
          <div>
            <div>A-Z Assistant</div>
            <div className="brand-sub">{user.full_name}</div>
          </div>
        </div>

        <nav className="nav-list">
          <button
            className={`nav-btn ${tab === "dashboard" ? "active" : ""}`}
            onClick={() => setTab("dashboard")}
          >
            <span className="nav-btn-left">
              <LayoutDashboard size={16} /> Dashboard
            </span>
          </button>
          <button
            className={`nav-btn ${tab === "guidance" ? "active" : ""}`}
            onClick={() => setTab("guidance")}
          >
            <span className="nav-btn-left">
              <MessageSquare size={16} /> Guidance &amp; Chat
            </span>
          </button>
          <button
            className={`nav-btn ${tab === "tasks" ? "active" : ""}`}
            onClick={() => setTab("tasks")}
          >
            <span className="nav-btn-left">
              <Kanban size={16} /> Task &amp; Timeline
            </span>
          </button>
          <button
            className={`nav-btn ${tab === "research" ? "active" : ""}`}
            onClick={() => setTab("research")}
          >
            <span className="nav-btn-left">
              <BookOpen size={16} /> Learning &amp; Research
            </span>
          </button>
          <button
            className={`nav-btn ${tab === "sdlc" ? "active" : ""}`}
            onClick={() => setTab("sdlc")}
          >
            <span className="nav-btn-left">
              <GitBranch size={16} /> GitHub SDLC
            </span>
          </button>
          <button
            className={`nav-btn ${tab === "governance" ? "active" : ""}`}
            onClick={() => setTab("governance")}
          >
            <span className="nav-btn-left">
              <ShieldCheck size={16} /> Proposals &amp; Audit
            </span>
            {pendingCount > 0 && <span className="badge pending">{pendingCount}</span>}
          </button>
        </nav>

        <div style={{ marginTop: "auto" }}>
          <button className="btn" style={{ width: "100%" }} onClick={handleLogout}>
            <LogOut size={15} /> Sign Out
          </button>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="row">
            <select
              className="select"
              style={{ width: 260 }}
              value={activeProjectId}
              onChange={(e) => setActiveProjectId(e.target.value)}
              disabled={projects.length === 0}
            >
              {projects.length === 0 ? (
                <option value="">No projects yet</option>
              ) : (
                projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.title}
                  </option>
                ))
              )}
            </select>
            <button
              className="btn btn-primary"
              onClick={() => setShowNewProject((v) => !v)}
            >
              <Plus size={15} /> New Project
            </button>
            {activeProject && (
              <button className="btn" onClick={refreshProjectData}>
                <RefreshCw size={15} /> Refresh
              </button>
            )}
          </div>
          <div className="muted">Backend: FastAPI + SQLAlchemy • Human-in-the-Loop</div>
        </header>

        {error && <div className="error-banner">{error}</div>}

        {(showNewProject || projects.length === 0) && (
          <form onSubmit={handleCreateProject} className="card stack">
            <h3 className="card-title">Create New Software Project</h3>
            <div className="row">
              <input
                className="input"
                style={{ flex: 2, minWidth: 220 }}
                placeholder="Project title (e.g. A-Z Project Assistant)"
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                required
              />
              <input
                className="input"
                style={{ flex: 1, minWidth: 140 }}
                placeholder="Domain (e.g. AI / Web)"
                value={newDomain}
                onChange={(e) => setNewDomain(e.target.value)}
                required
              />
            </div>
            <textarea
              className="textarea"
              rows={2}
              placeholder="Short project description & goals..."
              value={newDesc}
              onChange={(e) => setNewDesc(e.target.value)}
            />
            <div className="row">
              <button className="btn btn-primary" type="submit">
                Create Project
              </button>
              {projects.length > 0 && (
                <button
                  className="btn"
                  type="button"
                  onClick={() => setShowNewProject(false)}
                >
                  Cancel
                </button>
              )}
            </div>
          </form>
        )}

        {activeProject && (
          <>
            {tab === "dashboard" && (
              <DashboardView
                project={activeProject}
                context={context}
                proposals={proposals}
                auditEvents={auditEvents}
                onNavigate={setTab}
              />
            )}
            {tab === "guidance" && (
              <GuidanceChatView
                projectId={activeProject.id}
                context={context}
                proposals={proposals}
                onRefresh={refreshProjectData}
              />
            )}
            {tab === "tasks" && (
              <TaskTimelineView
                projectId={activeProject.id}
                context={context}
                onRefresh={refreshProjectData}
              />
            )}
            {tab === "research" && (
              <LearningResearchView
                projectId={activeProject.id}
                context={context}
                onRefresh={refreshProjectData}
              />
            )}
            {tab === "sdlc" && (
              <SDLCTrackerView project={activeProject} context={context} />
            )}
            {tab === "governance" && (
              <ProposalsAuditView
                projectId={activeProject.id}
                proposals={proposals}
                auditEvents={auditEvents}
                onRefresh={refreshProjectData}
              />
            )}
          </>
        )}
      </main>
    </div>
  );
}
