import { useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  FolderKanban,
  GitBranch,
  History,
  Kanban,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Moon,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Sun,
  Users,
  X,
} from "lucide-react";
import { api, getStoredToken, setStoredToken, setUnauthorizedHandler } from "./api/client";
import { AuditLogsView } from "./components/AuditLogsView";
import { CommandPalette } from "./components/CommandPalette";
import { DashboardView } from "./components/DashboardView";
import { GuidanceChatView } from "./components/GuidanceChatView";
import { IdeaBlueprintView } from "./components/IdeaBlueprintView";
import { LandingPage } from "./components/LandingPage";
import { LearningResearchView } from "./components/LearningResearchView";
import { ProjectsView } from "./components/ProjectsView";
import { ProposalsAuditView } from "./components/ProposalsAuditView";
import { SDLCTrackerView } from "./components/SDLCTrackerView";
import { TaskTimelineView } from "./components/TaskTimelineView";
import { TeamView } from "./components/TeamView";
import { ToastList, type ToastItem } from "./components/Toast";
import { useTheme } from "./hooks/useTheme";
import type {
  AuditEvent,
  Project,
  ProjectContextSnapshot,
  Proposal,
  User,
} from "./types/models";

type TabKey =
  | "overview"
  | "blueprint"
  | "projects"
  | "guidance"
  | "tasks"
  | "proposals"
  | "research"
  | "sdlc"
  | "team"
  | "audit";

export default function App() {
  const { theme, toggleTheme } = useTheme();
  const [user, setUser] = useState<User | null>(null);
  const [booting, setBooting] = useState(true);
  const [projects, setProjects] = useState<Project[]>([]);
  const [activeProjectId, setActiveProjectId] = useState<string>("");
  const [tab, setTab] = useState<TabKey>("overview");

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [showLogoutConfirm, setShowLogoutConfirm] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      } else if (e.key === "Escape") {
        setShowLogoutConfirm(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const [context, setContext] = useState<ProjectContextSnapshot | null>(null);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const notify = useCallback((type: "success" | "error", message: string) => {
    const id = `${Date.now()}-${Math.random()}`;
    setToasts((prev) => [...prev, { id, type, message }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3800);
  }, []);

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
      } else if (list.length === 0) {
        setActiveProjectId("");
        setContext(null);
        setProposals([]);
        setAuditEvents([]);
        setTab("projects");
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

  const handleLogout = useCallback(() => {
    setStoredToken(null);
    setUser(null);
    setProjects([]);
    setActiveProjectId("");
    setContext(null);
    setProposals([]);
    setAuditEvents([]);
    setError(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      handleLogout();
      notify("error", "Your session expired. Please sign in again.");
    });
    return () => setUnauthorizedHandler(null);
  }, [handleLogout, notify]);

  if (booting) {
    return (
      <div
        style={{
          minHeight: "100vh",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        <div className="muted">Loading A-Z Project Assistant...</div>
      </div>
    );
  }

  if (!user) {
    return (
      <LandingPage
        onAuthenticated={setUser}
        theme={theme}
        onToggleTheme={toggleTheme}
      />
    );
  }

  const activeProject = projects.find((p) => p.id === activeProjectId) ?? null;
  const pendingCount = proposals.filter((p) => p.status === "pending").length;

  const navItems: Array<{ key: TabKey; label: string; icon: typeof LayoutDashboard; badge?: number }> = [
    { key: "overview", label: "Overview", icon: LayoutDashboard },
    { key: "blueprint", label: "Idea Blueprint", icon: Sparkles },
    { key: "projects", label: "My Projects", icon: FolderKanban },
    { key: "guidance", label: "AI Assistant", icon: MessageSquare },
    { key: "tasks", label: "Task Board", icon: Kanban },
    { key: "proposals", label: "Proposals & Approvals", icon: CheckSquare, badge: pendingCount },
    { key: "research", label: "Learning & Research", icon: BookOpen },
    { key: "sdlc", label: "SDLC Tracker", icon: GitBranch },
    { key: "team", label: "Team & Permissions", icon: Users },
    { key: "audit", label: "Audit Logs", icon: History },
  ];

  return (
    <div className="app-shell">
      {mobileOpen && (
        <div
          className="drawer-backdrop"
          style={{ justifyContent: "flex-start" }}
          onClick={() => setMobileOpen(false)}
        />
      )}

      <aside
        className={`sidebar ${collapsed ? "collapsed" : ""} ${mobileOpen ? "mobile-open" : ""}`}
        aria-label="Workspace navigation"
      >
        <div className="sidebar-header">
          <div className="brand" style={{ overflow: "hidden" }}>
            <div className="brand-icon">
              <ShieldCheck size={17} />
            </div>
            {!collapsed && (
              <div style={{ whiteSpace: "nowrap" }}>
                <div>A-Z Assistant</div>
                <div className="brand-sub">{user.full_name}</div>
              </div>
            )}
          </div>
          <button
            className="btn btn-ghost btn-sm"
            onClick={() => (mobileOpen ? setMobileOpen(false) : setCollapsed((c) => !c))}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {mobileOpen ? (
              <X size={16} />
            ) : collapsed ? (
              <ChevronRight size={16} />
            ) : (
              <ChevronLeft size={16} />
            )}
          </button>
        </div>

        <nav className="nav-list">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.key}
                className={`nav-btn ${tab === item.key ? "active" : ""}`}
                onClick={() => {
                  setTab(item.key);
                  setError(null);
                  setMobileOpen(false);
                }}
                title={collapsed ? item.label : undefined}
              >
                <span className="nav-btn-left">
                  <Icon size={17} style={{ flexShrink: 0 }} />
                  {!collapsed && <span>{item.label}</span>}
                </span>
                {!collapsed && item.badge !== undefined && item.badge > 0 && (
                  <span className="badge pending">{item.badge}</span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="stack sidebar-footer" style={{ gap: 2, marginTop: "auto" }}>
          <button
            className="nav-btn"
            onClick={(e) => toggleTheme(e)}
            title={collapsed ? `Switch to ${theme === "dark" ? "light" : "dark"} mode` : undefined}
          >
            <span className="nav-btn-left">
              {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
              {!collapsed && <span>{theme === "dark" ? "Light Mode" : "Dark Mode"}</span>}
            </span>
          </button>
          <button
            className="nav-btn"
            onClick={() => setShowLogoutConfirm(true)}
            title={collapsed ? "Sign Out" : undefined}
          >
            <span className="nav-btn-left">
              <LogOut size={17} />
              {!collapsed && <span>Sign Out</span>}
            </span>
          </button>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="row">
            <button
              className="btn btn-ghost mobile-menu-btn"
              onClick={() => setMobileOpen(true)}
              aria-label="Open menu"
            >
              <Menu size={18} />
            </button>
            <select
              className="select"
              style={{ width: 240 }}
              value={activeProjectId}
              onChange={(e) => setActiveProjectId(e.target.value)}
              disabled={projects.length === 0}
              aria-label="Active project"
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
            {activeProject && (
              <button className="btn btn-sm" onClick={refreshProjectData} title="Refresh data">
                <RefreshCw size={14} /> Refresh
              </button>
            )}
          </div>
          <div className="row">
            <button
              className="btn btn-sm"
              onClick={() => setPaletteOpen(true)}
              title="Quick Switcher (Ctrl+K)"
            >
              Quick Jump <span className="badge" style={{ padding: "1px 6px" }}>Ctrl+K</span>
            </button>
            <span className="badge">Proposal-Gated Governance</span>
          </div>
        </header>

        {error && <div className="error-banner">{error}</div>}

        {tab === "projects" || !activeProject ? (
          <ProjectsView
            projects={projects}
            activeProjectId={activeProjectId}
            activeContext={context}
            onSelectProject={(id) => {
              setActiveProjectId(id);
              setTab("overview");
            }}
            onProjectCreated={(created, openTab) => {
              setProjects((prev) => [created, ...prev]);
              setActiveProjectId(created.id);
              setTab(openTab ?? "overview");
            }}
            onProjectsChanged={loadProjects}
            onNotify={notify}
          />
        ) : (
          <>
            {tab === "overview" && (
              <DashboardView
                project={activeProject}
                projects={projects}
                context={context}
                proposals={proposals}
                auditEvents={auditEvents}
                onNavigate={setTab}
              />
            )}
            {tab === "blueprint" && (
              <IdeaBlueprintView
                project={activeProject}
                theme={theme}
                onRefreshProject={refreshProjectData}
                onNavigateProposals={() => setTab("proposals")}
                onNotify={notify}
              />
            )}
            {tab === "guidance" && (
              <GuidanceChatView
                projectId={activeProject.id}
                context={context}
                proposals={proposals}
                onRefresh={refreshProjectData}
                onNotify={notify}
              />
            )}
            {tab === "tasks" && (
              <TaskTimelineView
                projectId={activeProject.id}
                context={context}
                onRefresh={refreshProjectData}
                onNotify={notify}
              />
            )}
            {tab === "proposals" && (
              <ProposalsAuditView
                projectId={activeProject.id}
                proposals={proposals}
                auditEvents={auditEvents}
                onRefresh={refreshProjectData}
                onNotify={notify}
              />
            )}
            {tab === "research" && (
              <LearningResearchView
                projectId={activeProject.id}
                context={context}
                onRefresh={refreshProjectData}
                onNotify={notify}
              />
            )}
            {tab === "sdlc" && (
              <SDLCTrackerView
                project={activeProject}
                context={context}
                onRefreshProject={refreshProjectData}
                onNotify={notify}
              />
            )}
            {tab === "team" && (
              <TeamView project={activeProject} onNotify={notify} />
            )}
            {tab === "audit" && (
              <AuditLogsView
                project={activeProject}
                auditEvents={auditEvents}
                onRefresh={refreshProjectData}
              />
            )}
          </>
        )}
      </main>

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        projects={projects}
        tabs={navItems.map((i) => ({ key: i.key, label: i.label }))}
        onSelectProject={(id) => {
          setActiveProjectId(id);
          setTab("overview");
        }}
        onSelectTab={(key) => {
          setTab(key as TabKey);
          setError(null);
        }}
      />

      {showLogoutConfirm && (
        <div className="modal-backdrop" onClick={() => setShowLogoutConfirm(false)}>
          <div
            className="modal-content card stack"
            style={{ maxWidth: 380, boxShadow: "var(--shadow-lg)" }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="row" style={{ justifyContent: "space-between" }}>
              <h3 className="card-title" style={{ margin: 0 }}>
                Sign Out?
              </h3>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setShowLogoutConfirm(false)}
                aria-label="Close modal"
              >
                <X size={16} />
              </button>
            </div>
            <p className="muted" style={{ margin: 0 }}>
              Do you want to sign out of A-Z Project Assistant?
            </p>
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <button
                type="button"
                className="btn"
                onClick={() => setShowLogoutConfirm(false)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-danger"
                onClick={() => {
                  setShowLogoutConfirm(false);
                  handleLogout();
                }}
              >
                <LogOut size={14} /> Sign Out
              </button>
            </div>
          </div>
        </div>
      )}

      <ToastList
        toasts={toasts}
        onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))}
      />
    </div>
  );
}
