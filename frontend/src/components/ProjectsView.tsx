import { useEffect, useMemo, useState } from "react";
import { Calendar, FolderKanban, GitBranch, Pencil, Plus, Search, Sparkles, Trash2, X } from "lucide-react";
import { api } from "../api/client";
import type { Project, ProjectContextSnapshot } from "../types/models";
import { ConfirmDialog } from "./ConfirmDialog";

interface ProjectsViewProps {
  projects: Project[];
  activeProjectId: string;
  activeContext: ProjectContextSnapshot | null;
  onSelectProject: (projectId: string) => void;
  onProjectCreated: (project: Project, openTab?: "overview" | "blueprint") => void;
  onProjectsChanged: () => Promise<void>;
  onNotify: (type: "success" | "error", msg: string) => void;
}

const QUICK_IDEAS = [
  {
    label: "Events & QR",
    title: "Campus Events & QR Attendance",
    idea: "Campus Event & Attendance Management System with QR check-in, club roles, student registration, and real-time analytics",
  },
  {
    label: "Healthcare",
    title: "Smart Healthcare Portal",
    idea: "A healthcare appointment and electronic prescription management system with doctor and patient role-based access",
  },
  {
    label: "E-Commerce",
    title: "Marketplace Platform",
    idea: "An e-commerce marketplace with product search, cart, order checkout, and payment integration",
  },
  {
    label: "AI / ML App",
    title: "AI Analytics Assistant",
    idea: "An AI-powered customer subscription intent prediction platform with churn analytics and automated retention alerts",
  },
];

export function ProjectsView({
  projects,
  activeProjectId,
  activeContext,
  onSelectProject,
  onProjectCreated,
  onProjectsChanged,
  onNotify,
}: ProjectsViewProps) {
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [sortBy, setSortBy] = useState<"updated" | "title">("updated");
  const [showCreate, setShowCreate] = useState(false);
  const [editing, setEditing] = useState<Project | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editDomain, setEditDomain] = useState("");
  const [editStatus, setEditStatus] = useState("active");
  const [editDeadline, setEditDeadline] = useState("");
  const [editDesc, setEditDesc] = useState("");

  useEffect(() => {
    if (!showCreate && !editing) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setShowCreate(false);
        setEditing(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [showCreate, editing]);

  const [title, setTitle] = useState("");
  const [domain, setDomain] = useState("software");
  const [description, setDescription] = useState("");
  const [deadline, setDeadline] = useState("");
  const [initBlueprint, setInitBlueprint] = useState(true);
  const [initStageProposals, setInitStageProposals] = useState(true);
  const [initTargetUsers, setInitTargetUsers] = useState("");
  const [initPreferredStack, setInitPreferredStack] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitStep, setSubmitStep] = useState("");

  const [ghUrl, setGhUrl] = useState("");
  const [ghToken, setGhToken] = useState("");
  const [importingGh, setImportingGh] = useState(false);

  const [quickTitle, setQuickTitle] = useState("");
  const [quickIdea, setQuickIdea] = useState("");
  const [quickUsers, setQuickUsers] = useState("");
  const [quickStack, setQuickStack] = useState("");
  const [quickDeadline, setQuickDeadline] = useState("");
  const [quickStageProposals, setQuickStageProposals] = useState(true);
  const [creatingFromIdea, setCreatingFromIdea] = useState(false);
  const [ideaStep, setIdeaStep] = useState("");

  const [createRepoToo, setCreateRepoToo] = useState(false);
  const [newRepoName, setNewRepoName] = useState("");
  const [newRepoPrivate, setNewRepoPrivate] = useState(false);
  const [newRepoToken, setNewRepoToken] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<Project | null>(null);

  const filtered = useMemo(() => {
    return projects
      .filter((p) => {
        const matchesQuery =
          p.title.toLowerCase().includes(query.toLowerCase()) ||
          p.description.toLowerCase().includes(query.toLowerCase()) ||
          p.domain.toLowerCase().includes(query.toLowerCase());
        const matchesStatus = statusFilter === "all" || p.status === statusFilter;
        return matchesQuery && matchesStatus;
      })
      .sort((a, b) =>
        sortBy === "title"
          ? a.title.localeCompare(b.title)
          : new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
      );
  }, [projects, query, statusFilter, sortBy]);

  async function handleStartFromIdea(e: React.FormEvent) {
    e.preventDefault();
    const trimmedIdea = quickIdea.trim();
    if (!trimmedIdea) return;
    setCreatingFromIdea(true);
    setIdeaStep("Creating project...");
    try {
      const derivedTitle =
        quickTitle.trim() || trimmedIdea.split(/[.!?\n]/)[0].slice(0, 60);
      const created = await api.createProject({
        title: derivedTitle.length >= 2 ? derivedTitle : "New Project",
        domain: "software",
        description: trimmedIdea,
        target_deadline: quickDeadline || null,
      });

      let bpReady = false;
      let stagedTotal = 0;
      if (trimmedIdea.length >= 5) {
        setIdeaStep("Generating blueprint & 6 UML diagrams...");
        try {
          const bpRes = await api.generateBlueprint(created.id, {
            idea: trimmedIdea,
            target_users: quickUsers.trim(),
            preferred_stack: quickStack.trim(),
            stage_proposals: quickStageProposals,
          });
          bpReady = Boolean(bpRes.blueprint);
          if (bpRes.staged_counts) {
            stagedTotal = Object.values(bpRes.staged_counts).reduce((a, b) => a + b, 0);
          }
        } catch (bpErr) {
          onNotify(
            "error",
            `Project created, but blueprint initiation failed: ${
              bpErr instanceof Error ? bpErr.message : "unknown error"
            }`
          );
        }
      }

      setQuickTitle("");
      setQuickIdea("");
      setQuickUsers("");
      setQuickStack("");
      setQuickDeadline("");
      onProjectCreated(created, "blueprint");
      if (bpReady) {
        onNotify(
          "success",
          stagedTotal > 0
            ? `Project initiated with Idea Blueprint (6 UML diagrams) and ${stagedTotal} staged proposal(s)!`
            : "Project initiated with Idea Blueprint (6 UML diagrams)!"
        );
      }
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to start project from idea");
    } finally {
      setCreatingFromIdea(false);
      setIdeaStep("");
    }
  }

  async function handleImportFromGitHub(e: React.FormEvent) {
    e.preventDefault();
    if (!ghUrl.trim()) return;
    setImportingGh(true);
    try {
      const created = await api.createProjectFromGitHub(
        ghUrl.trim(),
        ghToken.trim(),
        true
      );
      setGhUrl("");
      setGhToken("");
      onProjectCreated(created);
      onNotify(
        "success",
        `Imported "${created.title}" from GitHub with synced activity and staged proposals.`
      );
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "GitHub import failed");
    } finally {
      setImportingGh(false);
    }
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setSubmitStep("Creating project...");
    try {
      const created = await api.createProject({
        title,
        domain,
        description,
        target_deadline: deadline || null,
      });

      const messages: string[] = [`Project "${created.title}" created`];

      if (createRepoToo) {
        setSubmitStep("Creating GitHub repository...");
        const slug = (newRepoName || title)
          .trim()
          .toLowerCase()
          .replace(/[^a-z0-9._-]+/g, "-")
          .replace(/^-+|-+$/g, "");
        try {
          await api.createGitHubRepoForProject(created.id, {
            repo_name: slug || "new-project",
            description,
            private: newRepoPrivate,
            github_token: newRepoToken.trim(),
          });
          messages.push(`GitHub repo "${slug}" linked`);
        } catch (ghErr) {
          onNotify(
            "error",
            `Project created, but GitHub repo creation failed: ${
              ghErr instanceof Error ? ghErr.message : "unknown error"
            }`
          );
        }
      }

      const blueprintIdea = description.trim() || `${title.trim()} (${domain.trim() || "software"})`;
      let openTab: "overview" | "blueprint" = "overview";
      if (initBlueprint && blueprintIdea.length >= 5) {
        setSubmitStep("Generating Idea Blueprint & 6 UML diagrams...");
        try {
          const bpRes = await api.generateBlueprint(created.id, {
            idea: blueprintIdea,
            target_users: initTargetUsers.trim(),
            preferred_stack: initPreferredStack.trim(),
            stage_proposals: initStageProposals,
          });
          openTab = "blueprint";
          const stagedTotal = bpRes.staged_counts
            ? Object.values(bpRes.staged_counts).reduce((a, b) => a + b, 0)
            : 0;
          messages.push(
            stagedTotal > 0
              ? `blueprint generated (${stagedTotal} proposals staged)`
              : "blueprint generated"
          );
        } catch (bpErr) {
          onNotify(
            "error",
            `Project created, but Idea Blueprint failed: ${
              bpErr instanceof Error ? bpErr.message : "unknown error"
            }`
          );
        }
      }

      onNotify("success", `${messages.join(" • ")}.`);
      onProjectCreated(created, openTab);
      setTitle("");
      setDescription("");
      setDeadline("");
      setInitBlueprint(true);
      setInitStageProposals(true);
      setInitTargetUsers("");
      setInitPreferredStack("");
      setCreateRepoToo(false);
      setNewRepoName("");
      setNewRepoToken("");
      setShowCreate(false);
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to create project");
    } finally {
      setSubmitting(false);
      setSubmitStep("");
    }
  }

  async function handleSaveEdit(e: React.FormEvent) {
    e.preventDefault();
    if (!editing) return;
    setSubmitting(true);
    try {
      await api.updateProject(editing.id, {
        title: editTitle,
        domain: editDomain,
        status: editStatus,
        target_deadline: editDeadline || null,
        description: editDesc,
      });
      await onProjectsChanged();
      onNotify("success", `Project "${editTitle}" updated.`);
      setEditing(null);
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to update project");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete(p: Project) {
    try {
      await api.deleteProject(p.id);
      setDeleteTarget(null);
      await onProjectsChanged();
      onNotify("success", `Project "${p.title}" deleted.`);
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to delete project");
    }
  }

  return (
    <div className="stack">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div>
          <h2 style={{ margin: 0, fontSize: "1.3rem" }}>My Projects</h2>
          <div className="muted">Import directly from a GitHub link or create a blank project.</div>
        </div>
        <button className="btn" onClick={() => setShowCreate(true)}>
          <Plus size={15} /> Blank Project
        </button>
      </div>

      {/* Equal Side-by-Side: Start from Idea (with inline Blueprint config) | Import from GitHub */}
      <div className="grid-2">
        <form onSubmit={handleStartFromIdea} className="card stack" style={{ gap: 10 }}>
          <div className="row" style={{ justifyContent: "space-between" }}>
            <strong style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.94rem" }}>
              <Sparkles size={17} color="var(--accent)" /> Start &amp; Initiate from Idea Blueprint
            </strong>
            <span className="badge violet">6 UML Diagrams + Context</span>
          </div>
          <input
            className="input"
            placeholder="Project title (optional — auto-derived from your idea)"
            value={quickTitle}
            onChange={(e) => setQuickTitle(e.target.value)}
          />
          <textarea
            className="textarea"
            rows={2}
            placeholder="Describe your idea (e.g. Campus Event & Attendance app with QR check-in and club roles)..."
            value={quickIdea}
            onChange={(e) => setQuickIdea(e.target.value)}
            required
          />
          <div className="row" style={{ gap: 8 }}>
            <input
              className="input"
              style={{ flex: 1, minWidth: 140 }}
              placeholder="Target users (optional)"
              value={quickUsers}
              onChange={(e) => setQuickUsers(e.target.value)}
            />
            <input
              className="input"
              style={{ flex: 1, minWidth: 140 }}
              placeholder="Preferred stack (e.g. Next.js + Supabase)"
              value={quickStack}
              onChange={(e) => setQuickStack(e.target.value)}
            />
            <input
              className="input"
              style={{ width: 150 }}
              type="date"
              aria-label="Target deadline"
              title="Target deadline (optional)"
              value={quickDeadline}
              onChange={(e) => setQuickDeadline(e.target.value)}
            />
          </div>
          <div className="row" style={{ justifyContent: "space-between", gap: 8 }}>
            <label className="row muted" style={{ gap: 6, cursor: "pointer", fontSize: "0.8rem" }}>
              <input
                type="checkbox"
                checked={quickStageProposals}
                onChange={(e) => setQuickStageProposals(e.target.checked)}
              />
              Stage requirements, decisions, tasks &amp; skills as proposals
            </label>
          </div>
          <div className="row" style={{ gap: 6 }}>
            <span className="muted" style={{ fontSize: "0.74rem" }}>Quick try:</span>
            {QUICK_IDEAS.map((ex) => (
              <button
                key={ex.label}
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  setQuickTitle(ex.title);
                  setQuickIdea(ex.idea);
                }}
              >
                {ex.label}
              </button>
            ))}
          </div>
          <button className="btn btn-primary" type="submit" disabled={creatingFromIdea}>
            <Sparkles size={15} />{" "}
            {creatingFromIdea ? ideaStep || "Initiating..." : "Create & Generate Idea Blueprint"}
          </button>
        </form>

        <form onSubmit={handleImportFromGitHub} className="card stack" style={{ gap: 10 }}>
          <div className="row" style={{ justifyContent: "space-between" }}>
            <strong style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.94rem" }}>
              <GitBranch size={17} color="var(--accent-2)" /> Import from GitHub Repository
            </strong>
            <span className="badge">1-Click Create + Sync</span>
          </div>
          <input
            className="input"
            placeholder="https://github.com/owner/repo  or  owner/repo"
            value={ghUrl}
            onChange={(e) => setGhUrl(e.target.value)}
            required
          />
          <div className="row">
            <input
              className="input"
              style={{ flex: 1 }}
              type="password"
              placeholder="Optional GitHub PAT"
              value={ghToken}
              onChange={(e) => setGhToken(e.target.value)}
            />
            <button className="btn" type="submit" disabled={importingGh}>
              <GitBranch size={15} /> {importingGh ? "Importing..." : "Import Repo"}
            </button>
          </div>
        </form>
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
            placeholder="Search projects by name, domain, or description..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <select
          className="select"
          style={{ width: 150 }}
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="all">All Statuses</option>
          <option value="active">Active</option>
          <option value="paused">Paused</option>
          <option value="completed">Completed</option>
          <option value="archived">Archived</option>
        </select>
        <select
          className="select"
          style={{ width: 215 }}
          aria-label="Sort projects"
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as "updated" | "title")}
        >
          <option value="updated">Sort: Recently Updated</option>
          <option value="title">Sort: Title (A-Z)</option>
        </select>
      </div>

      {filtered.length === 0 ? (
        <div className="card stack" style={{ textAlign: "center", padding: 36 }}>
          <FolderKanban size={28} color="var(--muted)" style={{ margin: "0 auto" }} />
          <strong>No matching projects found</strong>
          <div className="muted">Try adjusting your filters or create a new project.</div>
        </div>
      ) : (
        <div className="grid-3">
          {filtered.map((p) => {
            const isActive = p.id === activeProjectId;
            const tasks = isActive ? activeContext?.tasks ?? [] : [];
            const done = tasks.filter((t) => t.status === "done").length;
            const pct = isActive && tasks.length > 0 ? Math.round((done / tasks.length) * 100) : null;

            return (
              <div
                key={p.id}
                className="card card-interactive stack"
                style={{
                  borderColor: isActive ? "var(--accent)" : undefined,
                }}
              >
                <div className="row" style={{ justifyContent: "space-between" }}>
                  <span className={`badge ${p.status}`}>{p.status}</span>
                  <span className="badge">{p.domain}</span>
                </div>
                <div>
                  <h3 style={{ margin: "0 0 4px", fontSize: "1.05rem" }}>{p.title}</h3>
                  <p className="muted" style={{ margin: 0, minHeight: 40 }}>
                    {p.description || "No description provided."}
                  </p>
                </div>

                {pct !== null && (
                  <div className="stack" style={{ gap: 4 }}>
                    <div className="row" style={{ justifyContent: "space-between", fontSize: "0.78rem" }}>
                      <span className="muted">Task Completion</span>
                      <strong>{pct}%</strong>
                    </div>
                    <div className="progress-track">
                      <div className="progress-fill" style={{ width: `${pct}%` }} />
                    </div>
                  </div>
                )}

                <div
                  className="row"
                  style={{
                    justifyContent: "space-between",
                    paddingTop: 8,
                    borderTop: "1px solid var(--border)",
                  }}
                >
                  <span className="muted" style={{ fontSize: "0.75rem" }}>
                    <Calendar size={12} style={{ verticalAlign: "middle", marginRight: 4 }} />
                    Updated {new Date(p.updated_at).toLocaleDateString()}
                  </span>
                  <div className="row" style={{ gap: 6 }}>
                    <button
                      className="btn btn-ghost btn-sm"
                      title="Edit project"
                      aria-label={`Edit ${p.title}`}
                      onClick={() => {
                        setEditing(p);
                        setEditTitle(p.title);
                        setEditDomain(p.domain);
                        setEditStatus(p.status);
                        setEditDeadline(p.target_deadline ?? "");
                        setEditDesc(p.description);
                      }}
                    >
                      <Pencil size={13} />
                    </button>
                    <button
                      className="btn btn-ghost btn-sm"
                      title="Delete project"
                      aria-label={`Delete ${p.title}`}
                      onClick={() => setDeleteTarget(p)}
                    >
                      <Trash2 size={13} color="var(--red)" />
                    </button>
                    <button
                      className={`btn btn-sm ${isActive ? "btn-primary" : ""}`}
                      onClick={() => onSelectProject(p.id)}
                    >
                      {isActive ? "Active" : "Open"}
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {showCreate && (
        <div className="modal-backdrop" onClick={() => setShowCreate(false)}>
          <div
            className="modal-content"
            style={{ maxWidth: 540, maxHeight: "90dvh", overflowY: "auto" }}
            onClick={(e) => e.stopPropagation()}
          >
            <form onSubmit={handleCreate} className="card stack">
              <div className="row" style={{ justifyContent: "space-between" }}>
                <h3 className="card-title" style={{ margin: 0 }}>
                  Create New Project
                </h3>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() => setShowCreate(false)}
                >
                  <X size={16} />
                </button>
              </div>
              <div>
                <label className="muted">Project Title</label>
                <input
                  className="input"
                  required
                  minLength={2}
                  placeholder="e.g. A-Z Project Assistant"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </div>
              <div className="row">
                <div style={{ flex: 1 }}>
                  <label className="muted">Domain</label>
                  <input
                    className="input"
                    required
                    placeholder="e.g. AI / SaaS"
                    value={domain}
                    onChange={(e) => setDomain(e.target.value)}
                  />
                </div>
                <div style={{ flex: 1 }}>
                  <label className="muted">Target Deadline (optional)</label>
                  <input
                    className="input"
                    type="date"
                    value={deadline}
                    onChange={(e) => setDeadline(e.target.value)}
                  />
                </div>
              </div>
              <div>
                <label className="muted">Description / Project Idea</label>
                <textarea
                  className="textarea"
                  rows={3}
                  placeholder="Goals, scope, features, and deliverables..."
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </div>
              <div className="kanban-item stack" style={{ gap: 8 }}>
                <label className="row" style={{ gap: 8, cursor: "pointer", fontSize: "0.86rem" }}>
                  <input
                    type="checkbox"
                    checked={initBlueprint}
                    onChange={(e) => setInitBlueprint(e.target.checked)}
                  />
                  <strong>Initialize with Idea Blueprint (6 UML Diagrams)</strong>
                </label>
                {initBlueprint && (
                  <div className="stack" style={{ gap: 8 }}>
                    <div className="row">
                      <input
                        className="input"
                        style={{ flex: 1 }}
                        placeholder="Target users (optional)"
                        value={initTargetUsers}
                        onChange={(e) => setInitTargetUsers(e.target.value)}
                      />
                      <input
                        className="input"
                        style={{ flex: 1 }}
                        placeholder="Preferred stack (e.g. React + FastAPI)"
                        value={initPreferredStack}
                        onChange={(e) => setInitPreferredStack(e.target.value)}
                      />
                    </div>
                    <label className="row muted" style={{ fontSize: "0.8rem", gap: 6, cursor: "pointer" }}>
                      <input
                        type="checkbox"
                        checked={initStageProposals}
                        onChange={(e) => setInitStageProposals(e.target.checked)}
                      />
                      Also stage Requirements, Decisions, Tasks &amp; Skills as pending Proposals
                    </label>
                  </div>
                )}
              </div>
              <div className="kanban-item stack" style={{ gap: 8 }}>
                <label className="row" style={{ gap: 8, cursor: "pointer", fontSize: "0.86rem" }}>
                  <input
                    type="checkbox"
                    checked={createRepoToo}
                    onChange={(e) => setCreateRepoToo(e.target.checked)}
                  />
                  <strong>Also create a new GitHub repository</strong>
                </label>
                {createRepoToo && (
                  <div className="stack" style={{ gap: 8 }}>
                    <div className="row">
                      <input
                        className="input"
                        style={{ flex: 2 }}
                        placeholder="Repo name (defaults to project title)"
                        value={newRepoName}
                        onChange={(e) => setNewRepoName(e.target.value)}
                      />
                      <label className="row muted" style={{ fontSize: "0.8rem", gap: 5 }}>
                        <input
                          type="checkbox"
                          checked={newRepoPrivate}
                          onChange={(e) => setNewRepoPrivate(e.target.checked)}
                        />
                        Private
                      </label>
                    </div>
                    <input
                      className="input"
                      type="password"
                      placeholder="GitHub PAT with repo scope (optional if GITHUB_TOKEN is set on server)"
                      value={newRepoToken}
                      onChange={(e) => setNewRepoToken(e.target.value)}
                    />
                  </div>
                )}
              </div>
              <div className="row" style={{ justifyContent: "flex-end" }}>
                <button type="button" className="btn" onClick={() => setShowCreate(false)}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={submitting}>
                  {submitting ? submitStep || "Creating..." : "Create Project"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
      {editing && (
        <div className="modal-backdrop" onClick={() => setEditing(null)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <form onSubmit={handleSaveEdit} className="card stack">
              <div className="row" style={{ justifyContent: "space-between" }}>
                <h3 className="card-title" style={{ margin: 0 }}>
                  Edit Project
                </h3>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() => setEditing(null)}
                >
                  <X size={16} />
                </button>
              </div>
              <div>
                <label className="muted">Title</label>
                <input
                  className="input"
                  value={editTitle}
                  onChange={(e) => setEditTitle(e.target.value)}
                  required
                />
              </div>
              <div className="row">
                <div style={{ flex: 1 }}>
                  <label className="muted">Domain</label>
                  <input
                    className="input"
                    value={editDomain}
                    onChange={(e) => setEditDomain(e.target.value)}
                    required
                  />
                </div>
                <div style={{ flex: 1 }}>
                  <label className="muted">Status</label>
                  <select
                    className="select"
                    value={editStatus}
                    onChange={(e) => setEditStatus(e.target.value)}
                  >
                    <option value="active">active</option>
                    <option value="paused">paused</option>
                    <option value="completed">completed</option>
                    <option value="archived">archived</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="muted">Target Deadline (optional)</label>
                <input
                  className="input"
                  type="date"
                  value={editDeadline}
                  onChange={(e) => setEditDeadline(e.target.value)}
                />
              </div>
              <div>
                <label className="muted">Description</label>
                <textarea
                  className="textarea"
                  rows={3}
                  value={editDesc}
                  onChange={(e) => setEditDesc(e.target.value)}
                />
              </div>
              <div className="row" style={{ justifyContent: "flex-end" }}>
                <button type="button" className="btn" onClick={() => setEditing(null)}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={submitting}>
                  Save Changes
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete project?"
        message={
          deleteTarget
            ? `Permanently delete "${deleteTarget.title}" and all its tasks, proposals, and audit logs?`
            : ""
        }
        confirmLabel="Delete project"
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => deleteTarget && handleDelete(deleteTarget)}
      />
    </div>
  );
}
