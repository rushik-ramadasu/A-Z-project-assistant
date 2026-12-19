import { useEffect, useMemo, useState } from "react";
import { Plus } from "lucide-react";
import { api } from "../api/client";
import type { ProjectContextSnapshot } from "../types/models";
import { nextCode } from "../utils/codes";

interface LearningResearchViewProps {
  projectId: string;
  context: ProjectContextSnapshot | null;
  onRefresh: () => Promise<void>;
  onNotify: (type: "success" | "error", msg: string) => void;
}

export function LearningResearchView({
  projectId,
  context,
  onRefresh,
  onNotify,
}: LearningResearchViewProps) {
  const requirements = context?.requirements ?? [];
  const skills = context?.skills ?? [];
  const decisions = context?.decisions ?? [];
  const testCases = context?.test_cases ?? [];
  const evidenceItems = context?.evidence ?? [];

  const reqCodes = useMemo(() => requirements.map((r) => r.code), [requirements]);
  const tcCodes = useMemo(() => testCases.map((t) => t.code), [testCases]);
  const decCodes = useMemo(() => decisions.map((d) => d.code), [decisions]);

  const [reqCode, setReqCode] = useState("REQ-001");
  const [reqTitle, setReqTitle] = useState("");
  const [skillName, setSkillName] = useState("");
  const [skillCurrent, setSkillCurrent] = useState(2);
  const [skillTarget, setSkillTarget] = useState(4);
  const [tcReqId, setTcReqId] = useState("");
  const [tcCode, setTcCode] = useState("TST-001");
  const [tcTitle, setTcTitle] = useState("");
  const [tcStatus, setTcStatus] = useState<"draft" | "passing" | "failing">("draft");
  const [decCode, setDecCode] = useState("DEC-001");
  const [decTitle, setDecTitle] = useState("");
  const [decChosen, setDecChosen] = useState("");
  const [evTitle, setEvTitle] = useState("");
  const [evUrl, setEvUrl] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setReqCode(nextCode("REQ", reqCodes));
  }, [projectId, reqCodes]);

  useEffect(() => {
    setTcCode(nextCode("TST", tcCodes));
  }, [projectId, tcCodes]);

  useEffect(() => {
    setDecCode(nextCode("DEC", decCodes));
  }, [projectId, decCodes]);

  async function addRequirement(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const p = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "requirement",
        operation: "create",
        payload_json: {
          code: reqCode.trim().toUpperCase(),
          title: reqTitle.trim(),
          priority: "high",
        },
        rationale: "Added from Learning & Research View",
      });
      await api.approveProposal(projectId, p.id, "Approved");
      setReqTitle("");
      onNotify("success", `Requirement ${reqCode.trim().toUpperCase()} added.`);
      await onRefresh();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to add requirement";
      setError(msg);
      onNotify("error", msg);
    }
  }

  async function validateRequirement(reqId: string, code: string) {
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
      onNotify("success", `${code} marked validated with passing test evidence.`);
      await onRefresh();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Validation blocked";
      setError(msg);
      onNotify("error", msg);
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
        payload_json: {
          name: skillName.trim(),
          current_level: skillCurrent,
          target_level: skillTarget,
        },
        rationale: "Added from Learning & Research View",
      });
      await api.approveProposal(projectId, p.id, "Approved");
      setSkillName("");
      onNotify("success", `Skill "${skillName.trim()}" added.`);
      await onRefresh();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to add skill";
      setError(msg);
      onNotify("error", msg);
    }
  }

  async function addDecision(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const p = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "decision",
        operation: "create",
        payload_json: {
          code: decCode.trim().toUpperCase(),
          title: decTitle.trim(),
          chosen_option: decChosen.trim(),
          context: "Recorded from Learning & Research View",
        },
        rationale: "Architecture decision recorded",
      });
      await api.approveProposal(projectId, p.id, "Approved");
      setDecTitle("");
      setDecChosen("");
      onNotify("success", `Decision ${decCode.trim().toUpperCase()} recorded.`);
      await onRefresh();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to record decision";
      setError(msg);
      onNotify("error", msg);
    }
  }

  async function addEvidence(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const p = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "evidence",
        operation: "create",
        payload_json: {
          title: evTitle.trim(),
          source_url: evUrl.trim(),
          source_type: evUrl.trim() ? "doc" : "user_note",
          trust_level: evUrl.trim() ? "external_untrusted" : "user_authored",
        },
        rationale: "Added from Learning & Research View",
      });
      await api.approveProposal(projectId, p.id, "Approved");
      setEvTitle("");
      setEvUrl("");
      onNotify("success", "Evidence record added.");
      await onRefresh();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to add evidence";
      setError(msg);
      onNotify("error", msg);
    }
  }

  async function addTestCase(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const targetReqId = tcReqId || requirements[0]?.id;
    if (!targetReqId) {
      const msg = "Create a Requirement first before adding a TestCase.";
      setError(msg);
      onNotify("error", msg);
      return;
    }
    try {
      const p = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "test_case",
        operation: "create",
        payload_json: {
          requirement_id: targetReqId,
          code: tcCode.trim().toUpperCase(),
          title: tcTitle.trim(),
          execution_status: tcStatus,
        },
        rationale: "Added from Learning & Research View",
      });
      await api.approveProposal(projectId, p.id, "Approved");
      setTcTitle("");
      onNotify("success", `Test case ${tcCode.trim().toUpperCase()} added.`);
      await onRefresh();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to add test case";
      setError(msg);
      onNotify("error", msg);
    }
  }

  async function updateTestCaseStatus(
    testCaseId: string,
    code: string,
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
      onNotify("success", `${code} updated to ${status}.`);
      await onRefresh();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to update test case";
      setError(msg);
      onNotify("error", msg);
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
              style={{ width: 105 }}
              value={reqCode}
              onChange={(e) => setReqCode(e.target.value)}
              required
              aria-label="Requirement code"
            />
            <input
              className="input"
              style={{ flex: 1, minWidth: 160 }}
              placeholder="Requirement title"
              value={reqTitle}
              onChange={(e) => setReqTitle(e.target.value)}
              required
            />
            <button className="btn btn-primary btn-sm" type="submit">
              <Plus size={14} /> Add
            </button>
          </form>
          {requirements.length === 0 ? (
            <div className="muted">No requirements yet. Add your first functional requirement above.</div>
          ) : (
            requirements.map((r) => (
              <div key={r.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
                <div style={{ minWidth: 0 }}>
                  <span className="badge">{r.code}</span> <strong>{r.title}</strong>
                </div>
                <div className="row">
                  <span className={`badge ${r.validation_status === "validated" ? "approved" : "pending"}`}>
                    {r.validation_status}
                  </span>
                  {r.validation_status !== "validated" && (
                    <button
                      className="btn btn-sm"
                      onClick={() => validateRequirement(r.id, r.code)}
                    >
                      Mark Validated
                    </button>
                  )}
                </div>
              </div>
            ))
          )}
        </div>

        <div className="card stack">
          <h3 className="card-title">Skills &amp; Learning Gaps ({skills.length})</h3>
          <form onSubmit={addSkill} className="stack" style={{ gap: 8 }}>
            <div className="row">
              <input
                className="input"
                style={{ flex: 1, minWidth: 150 }}
                placeholder="Skill name (e.g. FastAPI, pgvector)"
                value={skillName}
                onChange={(e) => setSkillName(e.target.value)}
                required
              />
              <button className="btn btn-primary btn-sm" type="submit">
                <Plus size={14} /> Add
              </button>
            </div>
            <div className="row muted" style={{ fontSize: "0.78rem" }}>
              <label>
                Current:
                <select
                  className="select"
                  style={{ width: 64, marginLeft: 6, padding: "4px 6px" }}
                  value={skillCurrent}
                  onChange={(e) => setSkillCurrent(Number(e.target.value))}
                >
                  {[1, 2, 3, 4, 5].map((n) => (
                    <option key={n} value={n}>{n}</option>
                  ))}
                </select>
              </label>
              <label>
                Target:
                <select
                  className="select"
                  style={{ width: 64, marginLeft: 6, padding: "4px 6px" }}
                  value={skillTarget}
                  onChange={(e) => setSkillTarget(Number(e.target.value))}
                >
                  {[1, 2, 3, 4, 5].map((n) => (
                    <option key={n} value={n}>{n}</option>
                  ))}
                </select>
              </label>
            </div>
          </form>
          {skills.length === 0 ? (
            <div className="muted">No skills tracked yet. Add skills or import languages from GitHub.</div>
          ) : (
            skills.map((s) => (
              <div key={s.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
                <strong>{s.name}</strong>
                <span className="muted">
                  Level {s.current_level} → {s.target_level} (Gap: {Math.max(0, s.target_level - s.current_level)})
                </span>
              </div>
            ))
          )}
        </div>
      </div>

      <div className="grid-2">
        <div className="card stack">
          <h3 className="card-title">Architecture Decisions ({decisions.length})</h3>
          <form onSubmit={addDecision} className="stack" style={{ gap: 8 }}>
            <div className="row">
              <input
                className="input"
                style={{ width: 105 }}
                value={decCode}
                onChange={(e) => setDecCode(e.target.value)}
                required
                aria-label="Decision code"
              />
              <input
                className="input"
                style={{ flex: 1, minWidth: 150 }}
                placeholder="Decision title (e.g. Use PostgreSQL + pgvector)"
                value={decTitle}
                onChange={(e) => setDecTitle(e.target.value)}
                required
              />
            </div>
            <div className="row">
              <input
                className="input"
                style={{ flex: 1 }}
                placeholder="Chosen option (optional)"
                value={decChosen}
                onChange={(e) => setDecChosen(e.target.value)}
              />
              <button className="btn btn-primary btn-sm" type="submit">
                <Plus size={14} /> Record
              </button>
            </div>
          </form>
          {decisions.length === 0 ? (
            <div className="muted">No accepted decisions yet. Record an ADR above or via AI Assistant Module 4.</div>
          ) : (
            decisions.map((d) => (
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
          <h3 className="card-title">Test Cases ({testCases.length})</h3>
          <form onSubmit={addTestCase} className="stack" style={{ gap: 8 }}>
            <div className="row">
              <select
                className="select"
                style={{ flex: 1 }}
                value={tcReqId || requirements[0]?.id || ""}
                onChange={(e) => setTcReqId(e.target.value)}
                aria-label="Linked requirement"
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
                style={{ width: 110 }}
                value={tcStatus}
                onChange={(e) => setTcStatus(e.target.value as "draft" | "passing" | "failing")}
                aria-label="Test execution status"
              >
                <option value="draft">draft</option>
                <option value="passing">passing</option>
                <option value="failing">failing</option>
              </select>
            </div>
            <div className="row">
              <input
                className="input"
                style={{ width: 105 }}
                value={tcCode}
                onChange={(e) => setTcCode(e.target.value)}
                required
                aria-label="Test case code"
              />
              <input
                className="input"
                style={{ flex: 1 }}
                placeholder="Test case title"
                value={tcTitle}
                onChange={(e) => setTcTitle(e.target.value)}
                required
              />
              <button className="btn btn-primary btn-sm" type="submit">
                <Plus size={14} /> Add Test
              </button>
            </div>
          </form>
          {testCases.length === 0 ? (
            <div className="muted">No test cases yet. Link a passing test to validate a requirement.</div>
          ) : (
            testCases.map((tc) => (
              <div key={tc.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
                <div>
                  <span className="badge">{tc.code}</span> {tc.title}
                </div>
                <select
                  className="select"
                  style={{ width: 108, padding: "4px 8px", fontSize: "0.78rem" }}
                  value={tc.execution_status}
                  aria-label={`Execution status for ${tc.code}`}
                  onChange={(e) =>
                    updateTestCaseStatus(
                      tc.id,
                      tc.code,
                      e.target.value as "draft" | "passing" | "failing"
                    )
                  }
                >
                  <option value="draft">draft</option>
                  <option value="passing">passing</option>
                  <option value="failing">failing</option>
                </select>
              </div>
            ))
          )}
        </div>
      </div>

      <div className="card stack">
        <h3 className="card-title">Evidence &amp; Citations ({evidenceItems.length})</h3>
        <form onSubmit={addEvidence} className="row">
          <input
            className="input"
            style={{ flex: 1, minWidth: 180 }}
            placeholder="Paper, doc, or note title"
            value={evTitle}
            onChange={(e) => setEvTitle(e.target.value)}
            required
          />
          <input
            className="input"
            style={{ flex: 1, minWidth: 180 }}
            placeholder="Source URL (optional)"
            value={evUrl}
            onChange={(e) => setEvUrl(e.target.value)}
          />
          <button className="btn btn-primary btn-sm" type="submit">
            <Plus size={14} /> Add Evidence
          </button>
        </form>
        {evidenceItems.length === 0 ? (
          <div className="muted">No evidence records yet. Add papers, docs, or benchmarks above.</div>
        ) : (
          evidenceItems.map((ev) => (
            <div key={ev.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
              <div>
                <strong>{ev.title}</strong>
                {ev.source_url && (
                  <div className="muted" style={{ fontSize: "0.76rem", wordBreak: "break-all" }}>
                    <a href={ev.source_url} target="_blank" rel="noreferrer">
                      {ev.source_url}
                    </a>
                  </div>
                )}
              </div>
              <span className="badge">{ev.trust_level}</span>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
