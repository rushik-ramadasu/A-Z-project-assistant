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
  const [tcReqId, setTcReqId] = useState("");
  const [tcCode, setTcCode] = useState("TST-001");
  const [tcTitle, setTcTitle] = useState("");
  const [tcStatus, setTcStatus] = useState<"draft" | "passing" | "failing">("draft");
  const [error, setError] = useState<string | null>(null);

  const requirements = context?.requirements ?? [];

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
      setReqCode(`REQ-${String(requirements.length + 2).padStart(3, "0")}`);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add requirement");
    }
  }

  async function validateRequirement(reqId: string) {
    setError(null);
    try {
      const p = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "requirement",
        target_entity_id: reqId,
        operation: "status_change",
        payload_json: { validation_status: "validated" },
        rationale: "Validate requirement against passing test evidence",
      });
      await api.approveProposal(projectId, p.id, "Validated");
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Validation blocked");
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

  async function addTestCase(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const targetReqId = tcReqId || requirements[0]?.id;
    if (!targetReqId) {
      setError("Create a Requirement first before adding a TestCase.");
      return;
    }
    try {
      const p = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "test_case",
        operation: "create",
        payload_json: {
          requirement_id: targetReqId,
          code: tcCode,
          title: tcTitle,
          execution_status: tcStatus,
        },
        rationale: "Added from Learning & Research View",
      });
      await api.approveProposal(projectId, p.id, "Approved");
      setTcTitle("");
      setTcCode(`TST-${String((context?.test_cases.length ?? 0) + 2).padStart(3, "0")}`);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add test case");
    }
  }

  async function updateTestCaseStatus(
    testCaseId: string,
    status: "draft" | "passing" | "failing"
  ) {
    setError(null);
    try {
      const p = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "test_case",
        target_entity_id: testCaseId,
        operation: "status_change",
        payload_json: { execution_status: status },
        rationale: `Update test execution status to ${status}`,
      });
      await api.approveProposal(projectId, p.id, "Test status updated");
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update test case");
    }
  }

  return (
    <div className="stack">
      {error && <div className="error-banner">{error}</div>}
      <div className="grid-2">
        <div className="card stack">
          <h3 className="card-title">Requirements ({requirements.length})</h3>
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
          {requirements.map((r) => (
            <div key={r.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
              <div>
                <span className="badge">{r.code}</span> <strong>{r.title}</strong>
              </div>
              <div className="row">
                <span className={`badge ${r.validation_status === "validated" ? "approved" : "pending"}`}>
                  {r.validation_status}
                </span>
                {r.validation_status !== "validated" && (
                  <button
                    className="btn"
                    style={{ padding: "4px 8px", fontSize: "0.75rem" }}
                    onClick={() => validateRequirement(r.id)}
                  >
                    Mark Validated
                  </button>
                )}
              </div>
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
          <h3 className="card-title">
            Test Cases ({context?.test_cases.length ?? 0}) &amp; Evidence ({context?.evidence.length ?? 0})
          </h3>
          <form onSubmit={addTestCase} className="stack" style={{ gap: 8 }}>
            <div className="row">
              <select
                className="select"
                style={{ flex: 1 }}
                value={tcReqId || requirements[0]?.id || ""}
                onChange={(e) => setTcReqId(e.target.value)}
              >
                {requirements.length === 0 ? (
                  <option value="">No requirements yet</option>
                ) : (
                  requirements.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.code}: {r.title}
                    </option>
                  ))
                )}
              </select>
              <select
                className="select"
                style={{ width: 120 }}
                value={tcStatus}
                onChange={(e) => setTcStatus(e.target.value as "draft" | "passing" | "failing")}
              >
                <option value="draft">draft</option>
                <option value="passing">passing</option>
                <option value="failing">failing</option>
              </select>
            </div>
            <div className="row">
              <input
                className="input"
                style={{ width: 110 }}
                value={tcCode}
                onChange={(e) => setTcCode(e.target.value)}
                required
              />
              <input
                className="input"
                style={{ flex: 1 }}
                placeholder="Test case title"
                value={tcTitle}
                onChange={(e) => setTcTitle(e.target.value)}
                required
              />
              <button className="btn btn-primary" type="submit">
                <Plus size={15} /> Add Test
              </button>
            </div>
          </form>
          {(context?.test_cases ?? []).map((tc) => (
            <div key={tc.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
              <div>
                <span className="badge">{tc.code}</span> {tc.title}
              </div>
              <select
                className="select"
                style={{ width: 110, padding: "4px 8px", fontSize: "0.78rem" }}
                value={tc.execution_status}
                onChange={(e) =>
                  updateTestCaseStatus(
                    tc.id,
                    e.target.value as "draft" | "passing" | "failing"
                  )
                }
              >
                <option value="draft">draft</option>
                <option value="passing">passing</option>
                <option value="failing">failing</option>
              </select>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
