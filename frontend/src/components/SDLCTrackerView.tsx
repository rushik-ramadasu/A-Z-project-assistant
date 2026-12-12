import { AlertTriangle, CheckCircle2, GitBranch, GitCommit, GitPullRequest, ShieldAlert } from "lucide-react";
import type { Project, ProjectContextSnapshot } from "../types/models";

interface SDLCTrackerViewProps {
  project: Project;
  context: ProjectContextSnapshot | null;
}

const DRIFT_RULES = [
  {
    type: "unlinked_code",
    label: "Unlinked Code Changes",
    desc: "Commits or PRs without TSK-xxx or REQ-xxx references.",
    severity: "medium",
  },
  {
    type: "done_without_evidence",
    label: "Done Without Evidence",
    desc: "Tasks marked done with no linked commits, PRs, or passing tests.",
    severity: "high",
  },
  {
    type: "stale_branch",
    label: "Stale / Blocked Branch",
    desc: "Feature branches with no recent commits or open blocked PRs.",
    severity: "low",
  },
  {
    type: "untested_requirement",
    label: "Untested Requirement",
    desc: "Accepted requirements lacking an accepted passing TestCase.",
    severity: "high",
  },
  {
    type: "ci_failure",
    label: "CI / Test Run Failure",
    desc: "Failing GitHub Actions workflow feeding into debugging & testing.",
    severity: "high",
  },
] as const;

export function SDLCTrackerView({ project, context }: SDLCTrackerViewProps) {
  const tasks = context?.tasks ?? [];
  const reqs = context?.requirements ?? [];
  const testCases = context?.test_cases ?? [];

  const untestedReqs = reqs.filter((r) => r.validation_status !== "validated");
  const doneTasks = tasks.filter((t) => t.status === "done");

  return (
    <div className="stack">
      <div className="card stack">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <h3 className="card-title" style={{ margin: 0 }}>
            <GitBranch size={18} color="#38bdf8" /> GitHub-Backed SDLC Tracker — {project.title}
          </h3>
          <span className="badge pending">Increment 6 Sync • Schema Ready</span>
        </div>
        <p className="muted" style={{ margin: 0 }}>
          Tracks repository commits, branches, pull requests, issues, and CI runs—linking them to{" "}
          <code>TSK-xxx</code> and <code>REQ-xxx</code> IDs. Consequential status updates are
          staged as <strong>Proposals</strong> requiring your approval.
        </p>
      </div>

      <div className="grid-4">
        <div className="card">
          <div className="stat-label">Tracked Tasks</div>
          <div className="stat-value">{tasks.length}</div>
          <div className="muted">{doneTasks.length} marked done</div>
        </div>
        <div className="card">
          <div className="stat-label">Untested Requirements</div>
          <div className="stat-value">{untestedReqs.length}</div>
          <div className="muted">Need passing TestCases</div>
        </div>
        <div className="card">
          <div className="stat-label">Accepted Test Cases</div>
          <div className="stat-value">{testCases.length}</div>
          <div className="muted">
            {testCases.filter((tc) => tc.execution_status === "passing").length} passing
          </div>
        </div>
        <div className="card">
          <div className="stat-label">Repo Link</div>
          <div className="stat-value" style={{ fontSize: "1.1rem", marginTop: 12 }}>
            Not Linked
          </div>
          <div className="muted">Webhook/REST sync in Inc 6</div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card stack">
          <h3 className="card-title">
            <ShieldAlert size={18} color="#fbbf24" /> SDLC Drift Detection Rules
          </h3>
          {DRIFT_RULES.map((rule) => (
            <div key={rule.type} className="kanban-item row" style={{ justifyContent: "space-between" }}>
              <div>
                <div style={{ fontWeight: 600, fontSize: "0.9rem" }}>{rule.label}</div>
                <div className="muted" style={{ fontSize: "0.8rem" }}>
                  {rule.desc}
                </div>
              </div>
              <span className={`badge ${rule.severity === "high" ? "rejected" : "pending"}`}>
                {rule.severity}
              </span>
            </div>
          ))}
        </div>

        <div className="card stack">
          <h3 className="card-title">
            <AlertTriangle size={18} color="#f87171" /> Current Context Gaps ({untestedReqs.length})
          </h3>
          {untestedReqs.length === 0 ? (
            <div className="row muted">
              <CheckCircle2 size={16} color="#4ade80" /> All accepted requirements are validated!
            </div>
          ) : (
            untestedReqs.map((r) => (
              <div key={r.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
                <div>
                  <span className="badge">{r.code}</span> <strong>{r.title}</strong>
                </div>
                <span className="badge pending">{r.validation_status}</span>
              </div>
            ))
          )}

          <div className="kanban-item stack" style={{ gap: 6, marginTop: 6 }}>
            <div className="row" style={{ fontWeight: 600, fontSize: "0.85rem" }}>
              <GitCommit size={15} color="#818cf8" />
              <GitPullRequest size={15} color="#38bdf8" />
              Commit &amp; PR Convention
            </div>
            <div className="muted" style={{ fontSize: "0.8rem" }}>
              Include task/requirement codes in commit messages or branch names (e.g.,{" "}
              <code>feat(TSK-001): add DAG cycle check [REQ-002]</code>) so the tracker can
              automatically link code activity to your project context.
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
