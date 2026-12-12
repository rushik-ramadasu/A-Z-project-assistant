import { useState } from "react";
import { Plus } from "lucide-react";
import { api } from "../api/client";
import type { ProjectContextSnapshot } from "../types/models";

interface LearningResearchViewProps {
  projectId: string;
  context: ProjectContextSnapshot | null;
  onRefresh: () => Promise<void>;
}

export function LearningResearchView({
  projectId,
  context,
  onRefresh,
}: LearningResearchViewProps) {
  const [reqCode, setReqCode] = useState("REQ-001");
  const [reqTitle, setReqTitle] = useState("");
  const [skillName, setSkillName] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function addRequirement(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const p = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "requirement",
        operation: "create",
        payload_json: { code: reqCode, title: reqTitle, priority: "high" },
        rationale: "Added from Learning & Research View",
      });
      await api.approveProposal(projectId, p.id, "Approved");
      setReqTitle("");
      setReqCode(`REQ-${String((context?.requirements.length ?? 0) + 2).padStart(3, "0")}`);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add requirement");
    }
  }

  async function addSkill(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const p = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "skill",
        operation: "create",
        payload_json: { name: skillName, current_level: 2, target_level: 4 },
        rationale: "Added from Learning & Research View",
      });
      await api.approveProposal(projectId, p.id, "Approved");
      setSkillName("");
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add skill");
    }
  }

  return (
    <div className="stack">
      {error && <div className="error-banner">{error}</div>}
      <div className="grid-2">
        <div className="card stack">
          <h3 className="card-title">Requirements ({context?.requirements.length ?? 0})</h3>
          <form onSubmit={addRequirement} className="row">
            <input
              className="input"
              style={{ width: 110 }}
              value={reqCode}
              onChange={(e) => setReqCode(e.target.value)}
              required
            />
            <input
              className="input"
              style={{ flex: 1 }}
              placeholder="Requirement title"
              value={reqTitle}
              onChange={(e) => setReqTitle(e.target.value)}
              required
            />
            <button className="btn btn-primary" type="submit">
              <Plus size={15} /> Add
            </button>
          </form>
          {(context?.requirements ?? []).map((r) => (
            <div key={r.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
              <div>
                <span className="badge">{r.code}</span> <strong>{r.title}</strong>
              </div>
              <span className="badge">{r.validation_status}</span>
            </div>
          ))}
        </div>

        <div className="card stack">
          <h3 className="card-title">Skills &amp; Learning Gaps ({context?.skills.length ?? 0})</h3>
          <form onSubmit={addSkill} className="row">
            <input
              className="input"
              style={{ flex: 1 }}
              placeholder="Skill name (e.g. FastAPI, pgvector)"
              value={skillName}
              onChange={(e) => setSkillName(e.target.value)}
              required
            />
            <button className="btn btn-primary" type="submit">
              <Plus size={15} /> Add
            </button>
          </form>
          {(context?.skills ?? []).map((s) => (
            <div key={s.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
              <strong>{s.name}</strong>
              <span className="muted">
                Level {s.current_level} → {s.target_level} (Gap: {Math.max(0, s.target_level - s.current_level)})
              </span>
            </div>
          ))}
        </div>
      </div>

      <div className="grid-2">
        <div className="card stack">
          <h3 className="card-title">Architecture Decisions ({context?.decisions.length ?? 0})</h3>
          {(context?.decisions ?? []).length === 0 ? (
            <div className="muted">No accepted decisions yet. Use Module 4 in Guidance Chat to propose one.</div>
          ) : (
            (context?.decisions ?? []).map((d) => (
              <div key={d.id} className="kanban-item">
                <span className="badge">{d.code}</span> <strong>{d.title}</strong>
                <div className="muted" style={{ marginTop: 4 }}>
                  Chosen: {d.chosen_option || "—"}
                </div>
              </div>
            ))
          )}
        </div>

        <div className="card stack">
          <h3 className="card-title">Test Cases ({context?.test_cases.length ?? 0}) &amp; Evidence ({context?.evidence.length ?? 0})</h3>
          <div className="muted">
            Requirements cannot be marked <code>validated</code> until an accepted <code>TestCase</code> has status <code>passing</code>.
          </div>
          {(context?.test_cases ?? []).map((tc) => (
            <div key={tc.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
              <div>
                <span className="badge">{tc.code}</span> {tc.title}
              </div>
              <span className={`badge ${tc.execution_status}`}>{tc.execution_status}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
