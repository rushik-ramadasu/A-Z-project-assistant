import { Suspense, lazy, useCallback, useEffect, useRef, useState } from "react";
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
import { ConfirmDialog } from "./components/ConfirmDialog";
import { DashboardView } from "./components/DashboardView";
import { GuidanceChatView } from "./components/GuidanceChatView";
import { LandingPage } from "./components/LandingPage";
import { LearningResearchView } from "./components/LearningResearchView";
import { ProjectsView } from "./components/ProjectsView";
import { ProposalsAuditView } from "./components/ProposalsAuditView";
import { SDLCTrackerView } from "./components/SDLCTrackerView";
import { TaskTimelineView } from "./components/TaskTimelineView";
import { TeamView } from "./components/TeamView";
import { ToastList, type ToastItem } from "./components/Toast";

const IdeaBlueprintView = lazy(() =>
  import("./components/IdeaBlueprintView").then((m) => ({ default: m.IdeaBlueprintView }))
);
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
  const [projectLoading, setProjectLoading] = useState(false);
  const [canEditProject, setCanEditProject] = useState(true);
  const [autoGenerateBlueprintId, setAutoGenerateBlueprintId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const activeProjectIdRef = useRef(activeProjectId);
  activeProjectIdRef.current = activeProjectId;

  const notify = useCallback((type: "success" | "error", message: string) => {
    const id = `${Date.now()}-${Math.random()}`;
    setToasts((prev) => [...prev.slice(-2), { id, type, message }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3600);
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
      if (list.length > 0) {
        setActiveProjectId((prev) => (prev && list.some((p) => p.id === prev) ? prev : list[0].id));
      } else {
        setActiveProjectId("");
        setContext(null);
        setProposals([]);
        setAuditEvents([]);
        setTab("projects");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load projects");
    }
  }, [user]);

  useEffect(() => {
    loadProjects();
  }, [loadProjects]);

  const refreshProjectData = useCallback(async (opts?: { silent?: boolean }) => {
    const projectId = activeProjectIdRef.current;
    if (!projectId) return;
    if (!opts?.silent) setError(null);
    try {
      const [ctx, props, audits, team] = await Promise.all([
        api.getContext(projectId),
        api.listProposals(projectId),
        api.listAuditEvents(projectId),
        api.listMembers(projectId).catch(() => null),
      ]);
      if (activeProjectIdRef.current !== projectId) return;
      setContext(ctx);
      setProposals(props);
      setAuditEvents(audits);
      if (team && user) {
        if (team.is_owner) {
          setCanEditProject(true);
        } else {
          const me = team.members.find((m) => m.user_id === user.id);
          setCanEditProject(Boolean(me?.can_edit));
        }
      }
    } catch (err) {
      if (activeProjectIdRef.current !== projectId) return;
      setError(err instanceof Error ? err.message : "Failed to load project data");
    }
  }, [user]);

  const refreshAuditOnly = useCallback(async () => {
    const projectId = activeProjectIdRef.current;
    if (!projectId) return;
    try {
      const audits = await api.listAuditEvents(projectId);
      if (activeProjectIdRef.current === projectId) {
        setAuditEvents(audits);
      }
    } catch {
      // silent background poll
    }
  }, []);

  useEffect(() => {
    if (!activeProjectId) return;
    setContext(null);
    setProposals([]);
    setAuditEvents([]);
    setProjectLoading(true);
    refreshProjectData().finally(() => {
      if (activeProjectIdRef.current === activeProjectId) {
        setProjectLoading(false);
      }
    });
  }, [activeProjectId, refreshProjectData]);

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

  const navGroups: Array<{
    label: string;
    items: Array<{ key: TabKey; label: string; icon: typeof LayoutDashboard; badge?: number }>;
  }> = [
    {
      label: "Workspace",
      items: [
        { key: "overview", label: "Overview", icon: LayoutDashboard },
        { key: "blueprint", label: "Idea Blueprint", icon: Sparkles },
        { key: "projects", label: "My Projects", icon: FolderKanban },
        { key: "guidance", label: "AI Assistant", icon: MessageSquare },
      ],
    },
    {
      label: "Build & track",
      items: [
        { key: "tasks", label: "Task Board", icon: Kanban },
        { key: "research", label: "Learning & Research", icon: BookOpen },
        { key: "sdlc", label: "SDLC Tracker", icon: GitBranch },
      ],
    },
    {
      label: "Governance",
      items: [
        { key: "proposals", label: "Proposals & Approvals", icon: CheckSquare, badge: pendingCount },
        { key: "team", label: "Team & Permissions", icon: Users },
        { key: "audit", label: "Audit Logs", icon: History },
      ],
    },
  ];
  const navItems = navGroups.flatMap((g) => g.items);

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>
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
          {navGroups.map((group) => (
            <div key={group.label}>
              {!collapsed && <div className="nav-group-label">{group.label}</div>}
              {group.items.map((item) => {
                const Icon = item.icon;
                const isActive = tab === item.key;
                return (
                  <button
                    key={item.key}
                    className={`nav-btn ${isActive ? "active" : ""}`}
                    aria-current={isActive ? "page" : undefined}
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
            </div>
          ))}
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
            onClick={() => {
              setMobileOpen(false);
              setShowLogoutConfirm(true);
            }}
            title={collapsed ? "Sign Out" : undefined}
          >
            <span className="nav-btn-left">
              <LogOut size={17} />
              {!collapsed && <span>Sign Out</span>}
            </span>
          </button>
        </div>
      </aside>

      <main id="main-content" className="main-area">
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
              style={{ width: 240, maxWidth: "60vw" }}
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
              <button className="btn btn-sm" onClick={() => refreshProjectData()} title="Refresh data">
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
            {activeProject && !canEditProject ? (
              <span className="badge pending">Read-only access</span>
            ) : (
              <span className="badge">Proposal-gated governance</span>
            )}
          </div>
        </header>

        {error && (
          <div className="error-banner" role="alert">
            <span>{error}</span>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => setError(null)}
              aria-label="Dismiss error"
            >
              <X size={14} />
            </button>
          </div>
        )}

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
              if (openTab === "blueprint") {
                setAutoGenerateBlueprintId(created.id);
              }
              setTab(openTab ?? "overview");
            }}
            onProjectsChanged={loadProjects}
            onNotify={notify}
          />
        ) : projectLoading && !context ? (
          <div className="card stack" aria-busy="true" aria-label="Loading workspace">
            <div className="skeleton" style={{ width: "36%", height: 24 }} />
            <div className="grid-4">
              <div className="skeleton" style={{ height: 84 }} />
              <div className="skeleton" style={{ height: 84 }} />
              <div className="skeleton" style={{ height: 84 }} />
              <div className="skeleton" style={{ height: 84 }} />
            </div>
          </div>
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
              <Suspense
                fallback={
                  <div className="card stack" aria-busy="true">
                    <div className="skeleton" style={{ width: "42%", height: 24 }} />
                    <div className="skeleton" style={{ height: 140 }} />
                  </div>
                }
              >
                <IdeaBlueprintView
                  project={activeProject}
                  theme={theme}
                  canEdit={canEditProject}
                  autoGenerate={autoGenerateBlueprintId === activeProject.id}
                  onAutoGenerateConsumed={() => setAutoGenerateBlueprintId(null)}
                  onRefreshProject={refreshProjectData}
                  onNavigateProposals={() => setTab("proposals")}
                  onNotify={notify}
                />
              </Suspense>
            )}
            {tab === "guidance" && (
              <GuidanceChatView
                projectId={activeProject.id}
                canEdit={canEditProject}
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
                onRefresh={refreshAuditOnly}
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

      <ConfirmDialog
        open={showLogoutConfirm}
        title="Sign out?"
        message="Do you want to sign out of A-Z Project Assistant?"
        confirmLabel="Sign out"
        onCancel={() => setShowLogoutConfirm(false)}
        onConfirm={() => {
          setShowLogoutConfirm(false);
          handleLogout();
        }}
      />

      <ToastList
        toasts={toasts}
        onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))}
      />
    </div>
  );
}
