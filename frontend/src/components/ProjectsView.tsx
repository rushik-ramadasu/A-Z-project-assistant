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
  const [submitting, setSubmitting] = useState(false);

  const [ghUrl, setGhUrl] = useState("");
  const [ghToken, setGhToken] = useState("");
  const [importingGh, setImportingGh] = useState(false);

  const [quickIdea, setQuickIdea] = useState("");
  const [creatingFromIdea, setCreatingFromIdea] = useState(false);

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
    if (!quickIdea.trim()) return;
    setCreatingFromIdea(true);
    try {
      const derivedTitle = quickIdea.trim().split(/[.!?\n]/)[0].slice(0, 60);
      const created = await api.createProject({
        title: derivedTitle.length >= 2 ? derivedTitle : "New Project",
        domain: "software",
        description: quickIdea.trim(),
      });
      setQuickIdea("");
      onProjectCreated(created, "blueprint");
      onNotify("success", "Project created! Click Generate Full Context for all 6 UML diagrams.");
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to start project from idea");
    } finally {
      setCreatingFromIdea(false);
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
    try {
      const created = await api.createProject({
        title,
        domain,
        description,
        target_deadline: deadline || null,
      });
      if (createRepoToo) {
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
          onNotify("success", `Project "${created.title}" & GitHub repo "${slug}" created!`);
        } catch (ghErr) {
          onNotify(
            "error",
            `Project created, but GitHub repo creation failed: ${
              ghErr instanceof Error ? ghErr.message : "unknown error"
            }`
          );
        }
      } else {
        onNotify("success", `Project "${created.title}" created.`);
      }
      onProjectCreated(created);
      setTitle("");
      setDescription("");
      setDeadline("");
      setCreateRepoToo(false);
      setNewRepoName("");
      setNewRepoToken("");
      setShowCreate(false);
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to create project");
    } finally {
      setSubmitting(false);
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

      {/* Equal Side-by-Side: Start from Idea | Import from GitHub */}
      <div className="grid-2">
        <form onSubmit={handleStartFromIdea} className="card stack" style={{ gap: 10 }}>
          <div className="row" style={{ justifyContent: "space-between" }}>
            <strong style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.94rem" }}>
              <Sparkles size={17} color="var(--accent)" /> Start from Your Project Idea
            </strong>
            <span className="badge violet">6 UML Diagrams + Context</span>
          </div>
          <textarea
            className="textarea"
            rows={2}
            placeholder="Describe your idea (e.g. Healthcare appointment & prescription app with doctor/patient roles)..."
            value={quickIdea}
            onChange={(e) => setQuickIdea(e.target.value)}
            required
          />
          <button className="btn btn-primary" type="submit" disabled={creatingFromIdea}>
            <Sparkles size={15} /> {creatingFromIdea ? "Creating..." : "Create & Open Idea Blueprint"}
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
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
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
                <label className="muted">Description</label>
                <textarea
                  className="textarea"
                  rows={3}
                  placeholder="Goals, scope, and deliverables..."
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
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
                  {submitting ? "Creating..." : "Create Project"}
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
