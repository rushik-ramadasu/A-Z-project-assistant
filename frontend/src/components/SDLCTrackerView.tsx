import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  GitBranch,
  GitCommit,
  GitPullRequest,
  Link2,
  RefreshCw,
  Search,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import { api } from "../api/client";
import type { GitHubSDLCStatus, Project, ProjectContextSnapshot } from "../types/models";
import { ConfirmDialog } from "./ConfirmDialog";

interface SDLCTrackerViewProps {
  project: Project;
  context: ProjectContextSnapshot | null;
  onRefreshProject: () => Promise<void>;
  onNotify: (type: "success" | "error", msg: string) => void;
}

export function SDLCTrackerView({
  project,
  context,
  onRefreshProject,
  onNotify,
}: SDLCTrackerViewProps) {
  const [sdlc, setSdlc] = useState<GitHubSDLCStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [repoUrl, setRepoUrl] = useState("");
  const [ghToken, setGhToken] = useState("");
  const [activeTab, setActiveTab] = useState<"commits" | "prs" | "issues" | "branches" | "ci">(
    "commits"
  );
  const [activityQuery, setActivityQuery] = useState("");
  const [showUnlinkConfirm, setShowUnlinkConfirm] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadSDLC = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getGitHubSDLC(project.id);
      setSdlc(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load GitHub SDLC data");
    } finally {
      setLoading(false);
    }
  }, [project.id]);

  useEffect(() => {
    setSdlc(null);
    loadSDLC();
  }, [loadSDLC]);

  async function handleLinkRepo(e: React.FormEvent) {
    e.preventDefault();
    if (!repoUrl.trim()) return;
    setSyncing(true);
    setError(null);
    try {
      const data = await api.linkGitHubRepo(project.id, repoUrl.trim(), ghToken.trim());
      setSdlc(data);
      setRepoUrl("");
      onNotify("success", `Linked and synced ${data.repository?.owner}/${data.repository?.repo_name}`);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to link GitHub repository";
      setError(msg);
      onNotify("error", msg);
    } finally {
      setSyncing(false);
    }
  }

  async function handleSync() {
    setSyncing(true);
    setError(null);
    try {
      const data = await api.syncGitHubRepo(project.id, ghToken.trim());
      setSdlc(data);
      onNotify("success", "GitHub repository synced.");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Sync failed";
      setError(msg);
      onNotify("error", msg);
    } finally {
      setSyncing(false);
    }
  }

  async function handleImportContext() {
    setSyncing(true);
    setError(null);
    try {
      const res = await api.importGitHubContext(project.id, ghToken.trim());
      await onRefreshProject();
      onNotify("success", res.message);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to import repo context";
      setError(msg);
      onNotify("error", msg);
    } finally {
      setSyncing(false);
    }
  }

  async function handleUnlink() {
    setSyncing(true);
    setError(null);
    try {
      await api.unlinkGitHubRepo(project.id);
      setShowUnlinkConfirm(false);
      await loadSDLC();
      onNotify("success", "GitHub repository unlinked and open drift alerts cleared.");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to unlink repository";
      setError(msg);
      onNotify("error", msg);
    } finally {
      setSyncing(false);
    }
  }

  const repo = sdlc?.repository ?? null;
  const alerts = sdlc?.drift_alerts ?? [];
  const reqs = context?.requirements ?? [];
  const tasks = context?.tasks ?? [];

  return (
    <div className="stack">
      <div className="card stack">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <div>
            <h2 style={{ margin: "0 0 4px", fontSize: "1.25rem", display: "flex", alignItems: "center", gap: 8 }}>
              <GitBranch size={19} color="var(--accent-2)" /> GitHub-Backed SDLC Tracker
            </h2>
            <div className="muted">
              Connect a GitHub repository to <strong>{project.title}</strong> to track branches,
              commits, PRs, issues, CI runs, and SDLC drift.
            </div>
          </div>
          {repo && (
            <div className="row">
              <button className="btn btn-primary btn-sm" onClick={handleImportContext} disabled={syncing}>
                <Link2 size={14} /> Import into Project
              </button>
              <button className="btn btn-sm" onClick={handleSync} disabled={syncing}>
                <RefreshCw size={14} /> {syncing ? "Syncing..." : "Sync Now"}
              </button>
              <button
                className="btn btn-danger btn-sm"
                onClick={() => setShowUnlinkConfirm(true)}
                disabled={syncing}
              >
                <Trash2 size={14} /> Unlink
              </button>
            </div>
          )}
        </div>

        {error && <div className="error-banner">{error}</div>}

        <form onSubmit={handleLinkRepo} className="row">
          <input
            className="input"
            style={{ flex: 2, minWidth: 240 }}
            placeholder="https://github.com/owner/repo  or  owner/repo"
            value={repoUrl}
            onChange={(e) => setRepoUrl(e.target.value)}
            required
          />
          <input
            className="input"
            style={{ flex: 1, minWidth: 180 }}
            type="password"
            placeholder="Optional GitHub PAT (for private repos)"
            value={ghToken}
            onChange={(e) => setGhToken(e.target.value)}
          />
          <button className="btn btn-primary" type="submit" disabled={syncing}>
            <Link2 size={15} /> {syncing ? "Linking & Syncing..." : repo ? "Switch Repo" : "Add & Sync Repo"}
          </button>
        </form>
        <div className="muted" style={{ fontSize: "0.75rem" }}>
          Public repos sync automatically. For private repos or higher rate limits (5,000 req/hr),{" "}
          <a
            href="https://github.com/settings/tokens"
            target="_blank"
            rel="noreferrer"
            style={{ color: "var(--accent-hover)" }}
          >
            create a read-only GitHub PAT
          </a>{" "}
          or set <code>GITHUB_TOKEN</code> on the server.
        </div>

        {repo && (
          <div className="stack" style={{ gap: 8 }}>
            <div className="kanban-item row" style={{ justifyContent: "space-between" }}>
              <div className="row">
                <span className={`badge ${repo.sync_status === "synced" ? "approved" : "pending"}`}>
                  {repo.sync_status}
                </span>
                <strong>
                  {repo.owner}/{repo.repo_name}
                </strong>
                <span className="badge">default: {repo.default_branch}</span>
                {repo.last_synced_at && (
                  <span className="muted" style={{ fontSize: "0.78rem" }}>
                    Last synced {new Date(repo.last_synced_at).toLocaleString()}
                  </span>
                )}
              </div>
              <a
                href={repo.html_url}
                target="_blank"
                rel="noreferrer"
                className="btn btn-sm"
              >
                Open on GitHub <ExternalLink size={13} />
              </a>
            </div>
            {repo.sync_status === "rate_limited" && (
              <div
                className="kanban-item muted"
                style={{
                  borderColor: "rgba(245, 158, 11, 0.35)",
                  background: "var(--amber-soft)",
                  color: "var(--amber)",
                  fontSize: "0.82rem",
                }}
              >
                GitHub&apos;s unauthenticated REST limit (60 req/hr) was reached, so recent commits
                were synced via the public Atom feed. Paste a GitHub PAT above (or set{" "}
                <code>GITHUB_TOKEN</code> on the server) to sync PRs, issues, branches, and CI runs
                at 5,000 req/hr.
              </div>
            )}
          </div>
        )}
      </div>

      <div className="grid-4">
        <div className="card">
          <div className="stat-label">Commits Synced</div>
          <div className="stat-value">{sdlc?.commits.length ?? 0}</div>
          <div className="muted">{sdlc?.branches.length ?? 0} branches</div>
        </div>
        <div className="card">
          <div className="stat-label">Pull Requests</div>
          <div className="stat-value">{sdlc?.pull_requests.length ?? 0}</div>
          <div className="muted">{sdlc?.issues.length ?? 0} issues tracked</div>
        </div>
        <div className="card">
          <div className="stat-label">CI Runs</div>
          <div className="stat-value">{sdlc?.ci_runs.length ?? 0}</div>
          <div className="muted">GitHub Actions</div>
        </div>
        <div className="card">
          <div className="stat-label">Open Drift Alerts</div>
          <div className="stat-value">{alerts.length}</div>
          <div className="muted">
            {tasks.length} tasks • {reqs.length} requirements
          </div>
        </div>
      </div>

      {/* Drift Alerts */}
      <div className="card stack">
        <h3 className="card-title" style={{ margin: 0 }}>
          <ShieldAlert size={18} color="var(--amber)" /> SDLC Drift Alerts ({alerts.length})
        </h3>
        {loading ? (
          <div className="muted">Loading repository status...</div>
        ) : alerts.length === 0 ? (
          <div className="row muted">
            <CheckCircle2 size={16} color="var(--green)" />
            {repo
              ? "No SDLC drift detected."
              : "Link a GitHub repository above to start tracking commits, PRs, CI runs, and drift."}
          </div>
        ) : (
          alerts.map((a) => (
            <div key={a.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
              <div className="row">
                <AlertTriangle
                  size={16}
                  color={a.severity === "high" ? "var(--red)" : "var(--amber)"}
                />
                <div>
                  <div style={{ fontWeight: 600, fontSize: "0.88rem" }}>{a.summary}</div>
                  <div className="muted" style={{ fontSize: "0.76rem" }}>
                    {a.alert_type} • {a.entity_type}
                  </div>
                </div>
              </div>
              <span className={`badge ${a.severity === "high" ? "rejected" : "pending"}`}>
                {a.severity}
              </span>
            </div>
          ))
        )}
      </div>

      {/* Repo Activity Tabs */}
      {repo && sdlc && (
        <div className="card stack">
          <div className="row" style={{ justifyContent: "space-between" }}>
            <div className="row">
              {[
                { key: "commits", label: `Commits (${sdlc.commits.length})` },
                { key: "prs", label: `Pull Requests (${sdlc.pull_requests.length})` },
                { key: "issues", label: `Issues (${sdlc.issues.length})` },
                { key: "branches", label: `Branches (${sdlc.branches.length})` },
                { key: "ci", label: `CI Runs (${sdlc.ci_runs.length})` },
              ].map((t) => (
                <button
                  key={t.key}
                  className={`btn btn-sm ${activeTab === t.key ? "btn-primary" : ""}`}
                  onClick={() => setActiveTab(t.key as typeof activeTab)}
                >
                  {t.label}
                </button>
              ))}
            </div>
            <div style={{ position: "relative", width: 230, maxWidth: "100%" }}>
              <Search
                size={14}
                style={{ position: "absolute", left: 10, top: 11, color: "var(--muted)" }}
              />
              <input
                className="input"
                style={{ paddingLeft: 32, paddingBlock: 6 }}
                placeholder="Filter activity..."
                value={activityQuery}
                onChange={(e) => setActivityQuery(e.target.value)}
              />
            </div>
          </div>

          {activeTab === "commits" && (
            <div className="stack">
              {sdlc.commits.filter((c) => {
                const q = activityQuery.trim().toLowerCase();
                return !q || c.message.toLowerCase().includes(q) || c.sha.toLowerCase().includes(q) || c.author_login.toLowerCase().includes(q);
              }).length === 0 ? (
                <div className="muted">No matching commits found.</div>
              ) : (
                sdlc.commits
                  .filter((c) => {
                    const q = activityQuery.trim().toLowerCase();
                    return !q || c.message.toLowerCase().includes(q) || c.sha.toLowerCase().includes(q) || c.author_login.toLowerCase().includes(q);
                  })
                  .map((c) => (
                  <div key={c.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
                    <div className="stack" style={{ gap: 4 }}>
                      <div className="row">
                        <GitCommit size={14} color="var(--accent)" />
                        <a
                          href={`${repo.html_url}/commit/${c.sha}`}
                          target="_blank"
                          rel="noreferrer"
                          style={{ textDecoration: "none" }}
                        >
                          <code>{c.sha.slice(0, 7)}</code>
                        </a>
                        <strong>{c.message.split("\n")[0]}</strong>
                      </div>
                      <div className="muted" style={{ fontSize: "0.76rem" }}>
                        {c.author_login} • {new Date(c.committed_at).toLocaleString()}
                      </div>
                    </div>
                    <div className="row">
                      {c.linked_task_codes.map((code) => (
                        <span key={code} className="badge violet">
                          {code}
                        </span>
                      ))}
                      {c.linked_req_codes.map((code) => (
                        <span key={code} className="badge approved">
                          {code}
                        </span>
                      ))}
                    </div>
                  </div>
                ))
              )}
            </div>
          )}

          {activeTab === "prs" && (
            <div className="stack">
              {sdlc.pull_requests.filter((pr) => {
                const q = activityQuery.trim().toLowerCase();
                return !q || pr.title.toLowerCase().includes(q) || String(pr.pr_number).includes(q);
              }).length === 0 ? (
                <div className="muted">No matching pull requests found.</div>
              ) : (
                sdlc.pull_requests
                  .filter((pr) => {
                    const q = activityQuery.trim().toLowerCase();
                    return !q || pr.title.toLowerCase().includes(q) || String(pr.pr_number).includes(q);
                  })
                  .map((pr) => (
                  <div key={pr.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
                    <div className="row">
                      <GitPullRequest size={15} color="var(--accent-2)" />
                      <a href={`${repo.html_url}/pull/${pr.pr_number}`} target="_blank" rel="noreferrer">
                        <strong>#{pr.pr_number}</strong>
                      </a>
                      <span>{pr.title}</span>
                      <span className="muted">
                        ({pr.head_branch} → {pr.base_branch})
                      </span>
                    </div>
                    <span className={`badge ${pr.state === "merged" ? "approved" : pr.state === "open" ? "in_progress" : "rejected"}`}>
                      {pr.state}
                    </span>
                  </div>
                ))
              )}
            </div>
          )}

          {activeTab === "issues" && (
            <div className="stack">
              {sdlc.issues.filter((issue) => {
                const q = activityQuery.trim().toLowerCase();
                return !q || issue.title.toLowerCase().includes(q) || String(issue.issue_number).includes(q);
              }).length === 0 ? (
                <div className="muted">No matching issues found.</div>
              ) : (
                sdlc.issues
                  .filter((issue) => {
                    const q = activityQuery.trim().toLowerCase();
                    return !q || issue.title.toLowerCase().includes(q) || String(issue.issue_number).includes(q);
                  })
                  .map((issue) => (
                  <div key={issue.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
                    <div>
                      <a href={`${repo.html_url}/issues/${issue.issue_number}`} target="_blank" rel="noreferrer">
                        <strong>#{issue.issue_number}</strong>
                      </a>{" "}
                      {issue.title}
                    </div>
                    <span className={`badge ${issue.state === "open" ? "pending" : "approved"}`}>
                      {issue.state}
                    </span>
                  </div>
                ))
              )}
            </div>
          )}

          {activeTab === "branches" && (
            <div className="stack">
              {sdlc.branches.map((b) => (
                <div key={b.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
                  <div className="row">
                    <GitBranch size={14} color="var(--accent)" />
                    <strong>{b.name}</strong>
                    <code>{b.head_sha.slice(0, 7)}</code>
                  </div>
                  {b.linked_task_code && <span className="badge violet">{b.linked_task_code}</span>}
                </div>
              ))}
            </div>
          )}

          {activeTab === "ci" && (
            <div className="stack">
              {sdlc.ci_runs.length === 0 ? (
                <div className="muted">No GitHub Actions workflow runs found.</div>
              ) : (
                sdlc.ci_runs.map((run) => (
                  <div key={run.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
                    <div>
                      {run.html_url ? (
                        <a href={run.html_url} target="_blank" rel="noreferrer">
                          <strong>{run.workflow_name}</strong>
                        </a>
                      ) : (
                        <strong>{run.workflow_name}</strong>
                      )}{" "}
                      <span className="muted">on {run.branch}</span>
                    </div>
                    <span className={`badge ${run.conclusion === "success" ? "approved" : run.conclusion === "failure" ? "rejected" : "pending"}`}>
                      {run.conclusion}
                    </span>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      )}
      <ConfirmDialog
        open={showUnlinkConfirm}
        title="Unlink GitHub repository?"
        message={
          repo
            ? `Unlink ${repo.owner}/${repo.repo_name} from "${project.title}"? Synced commits/PRs/issues and open drift alerts for this repo link will be cleared.`
            : ""
        }
        confirmLabel="Unlink repository"
        busy={syncing}
        onCancel={() => setShowUnlinkConfirm(false)}
        onConfirm={handleUnlink}
      />
    </div>
  );
}
