import { useEffect, useMemo, useState } from "react";
import { BookOpen, ExternalLink, GraduationCap, Pencil, Plus, Search, Trash2, X } from "lucide-react";
import { api } from "../api/client";
import type { ProjectContextSnapshot, Requirement } from "../types/models";
import { nextCode } from "../utils/codes";
import { ConfirmDialog } from "./ConfirmDialog";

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
  const requirements = useMemo(
    () => [...(context?.requirements ?? [])].sort((a, b) => a.code.localeCompare(b.code, undefined, { numeric: true })),
    [context?.requirements]
  );
  const skills = context?.skills ?? [];
  const decisions = useMemo(
    () => [...(context?.decisions ?? [])].sort((a, b) => a.code.localeCompare(b.code, undefined, { numeric: true })),
    [context?.decisions]
  );
  const testCases = useMemo(
    () => [...(context?.test_cases ?? [])].sort((a, b) => a.code.localeCompare(b.code, undefined, { numeric: true })),
    [context?.test_cases]
  );
  const evidenceItems = context?.evidence ?? [];

  const reqCodes = useMemo(() => requirements.map((r) => r.code), [requirements]);
  const tcCodes = useMemo(() => testCases.map((t) => t.code), [testCases]);
  const decCodes = useMemo(() => decisions.map((d) => d.code), [decisions]);
  const reqCodeById = useMemo(() => {
    const map = new Map<string, string>();
    for (const r of requirements) map.set(r.id, r.code);
    return map;
  }, [requirements]);
  const [archiveTarget, setArchiveTarget] = useState<{
    entityType: string;
    entityId: string;
    label: string;
  } | null>(null);
  const [editingReq, setEditingReq] = useState<Requirement | null>(null);
  const [reqEditDesc, setReqEditDesc] = useState("");
  const [reqEditCriteria, setReqEditCriteria] = useState("");
  const [reqEditPriority, setReqEditPriority] = useState<"low" | "medium" | "high" | "critical">("medium");
  const [paperSort, setPaperSort] = useState<"relevance" | "citations">("relevance");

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

  const [paperQuery, setPaperQuery] = useState("");
  const [searchingPapers, setSearchingPapers] = useState(false);
  const [papers, setPapers] = useState<
    Array<{
      title: string;
      authors: string[];
      year: number | null;
      venue: string;
      cited_by_count: number;
      source_url: string;
      citation_text: string;
    }>
  >([]);
  const [roadmap, setRoadmap] = useState<{
    total_gaps: number;
    total_study_hours: number;
    items: Array<{
      skill_id: string;
      name: string;
      current_level: number;
      target_level: number;
      gap: number;
      priority_score: number;
      estimated_study_hours: number;
      recommended_path: string;
      search_query: string;
    }>;
  } | null>(null);

  const skillsKey = skills.map((s) => `${s.id}:${s.current_level}:${s.target_level}`).join("|");

  useEffect(() => {
    api
      .getLearningRoadmap(projectId)
      .then(setRoadmap)
      .catch(() => setRoadmap(null));
  }, [projectId, skillsKey]);

  async function handleSearchPapers(e?: React.FormEvent, customQuery?: string) {
    e?.preventDefault();
    const q = (customQuery ?? paperQuery).trim();
    if (!q) return;
    setPaperQuery(q);
    setSearchingPapers(true);
    setError(null);
    try {
      const res = await api.searchResearchPapers(projectId, q, paperSort);
      setPapers(res.results);
      if (res.results.length === 0) {
        onNotify("error", "No papers found for that query.");
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Research search failed";
      setError(msg);
      onNotify("error", msg);
    } finally {
      setSearchingPapers(false);
    }
  }

  async function handleSavePaper(paper: {
    title: string;
    source_url: string;
    citation_text: string;
  }) {
    try {
      const res = await api.savePaperAsEvidence(projectId, paper);
      onNotify("success", res.message);
      await onRefresh();
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to save paper");
    }
  }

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

  async function handleUpdateSkillLevel(skillId: string, name: string, nextLevel: number) {
    setError(null);
    try {
      const p = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "skill",
        target_entity_id: skillId,
        operation: "update",
        payload_json: { current_level: nextLevel },
        rationale: `Updated proficiency for ${name} to level ${nextLevel}`,
      });
      await api.approveProposal(projectId, p.id, "Skill level updated");
      onNotify("success", `${name} updated to level ${nextLevel}.`);
      await onRefresh();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to update skill";
      setError(msg);
      onNotify("error", msg);
    }
  }

  async function handleSaveReqEdit(e: React.FormEvent) {
    e.preventDefault();
    if (!editingReq) return;
    try {
      const p = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "requirement",
        target_entity_id: editingReq.id,
        operation: "update",
        payload_json: {
          description: reqEditDesc.trim(),
          acceptance_criteria: reqEditCriteria.trim(),
          priority: reqEditPriority,
        },
        rationale: `Updated ${editingReq.code} details`,
      });
      await api.approveProposal(projectId, p.id, "Requirement updated");
      setEditingReq(null);
      onNotify("success", `${editingReq.code} updated.`);
      await onRefresh();
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to update requirement");
    }
  }

  async function handleArchiveEntity() {
    if (!archiveTarget) return;
    setError(null);
    try {
      const p = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: archiveTarget.entityType,
        target_entity_id: archiveTarget.entityId,
        operation: "delete",
        payload_json: {},
        rationale: `Archived ${archiveTarget.label} from Learning & Research`,
      });
      await api.approveProposal(projectId, p.id, "Archived");
      onNotify("success", `${archiveTarget.label} archived (audit event logged).`);
      setArchiveTarget(null);
      await onRefresh();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to archive item";
      setError(msg);
      onNotify("error", msg);
    }
  }

  async function addSkill(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (skillTarget < skillCurrent) {
      const msg = "Target skill level should be greater than or equal to current level.";
      setError(msg);
      onNotify("error", msg);
      return;
    }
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

      {/* Literature Research (OpenAlex Public API) & Learning Roadmap */}
      <div className="grid-2">
        <div className="card stack">
          <h3 className="card-title" style={{ margin: 0 }}>
            <BookOpen size={17} color="var(--accent-2)" /> Literature Research (OpenAlex)
          </h3>
          <form onSubmit={(e) => handleSearchPapers(e)} className="row">
            <div style={{ position: "relative", flex: 1, minWidth: 180 }}>
              <Search
                size={14}
                style={{ position: "absolute", left: 10, top: 11, color: "var(--muted)" }}
              />
              <input
                className="input"
                style={{ paddingLeft: 30 }}
                placeholder="Search papers (e.g. RAG software engineering)"
                value={paperQuery}
                onChange={(e) => setPaperQuery(e.target.value)}
                required
              />
            </div>
            <select
              className="select"
              style={{ width: 132, padding: "6px 8px", fontSize: "0.8rem" }}
              aria-label="Sort papers"
              value={paperSort}
              onChange={(e) => setPaperSort(e.target.value as "relevance" | "citations")}
            >
              <option value="relevance">Most Relevant</option>
              <option value="citations">Most Cited</option>
            </select>
            <button className="btn btn-primary btn-sm" type="submit" disabled={searchingPapers}>
              {searchingPapers ? "Searching..." : "Search"}
            </button>
          </form>
          {papers.length === 0 ? (
            <div className="muted">
              Search real scholarly papers via OpenAlex and save citations directly as Evidence
              proposals.
            </div>
          ) : (
            <div className="stack" style={{ maxHeight: 280, overflowY: "auto", gap: 8 }}>
              {papers.map((paper, idx) => (
                <div key={idx} className="kanban-item stack" style={{ gap: 6 }}>
                  <div style={{ fontWeight: 600, fontSize: "0.86rem" }}>{paper.title}</div>
                  <div className="muted" style={{ fontSize: "0.75rem" }}>
                    {paper.authors.join(", ") || "Unknown"} • {paper.year ?? "n.d."} •{" "}
                    {paper.cited_by_count} citations
                  </div>
                  <div className="row" style={{ justifyContent: "space-between" }}>
                    {paper.source_url ? (
                      <a
                        href={paper.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="btn btn-ghost btn-sm"
                      >
                        Open Paper <ExternalLink size={12} />
                      </a>
                    ) : (
                      <span />
                    )}
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => handleSavePaper(paper)}
                    >
                      Save as Proposal
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card stack">
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h3 className="card-title" style={{ margin: 0 }}>
              <GraduationCap size={18} color="var(--green)" /> Skill-Gap Learning Roadmap
            </h3>
            {roadmap && roadmap.total_gaps > 0 && (
              <span className="badge violet">{roadmap.total_study_hours}h total</span>
            )}
          </div>
          {!roadmap || roadmap.items.length === 0 ? (
            <div className="muted">
              Add skills with a target level higher than current level below to generate a
              prioritized study roadmap.
            </div>
          ) : (
            roadmap.items.map((item) => (
              <div key={item.skill_id} className="kanban-item stack" style={{ gap: 6 }}>
                <div className="row" style={{ justifyContent: "space-between" }}>
                  <strong>{item.name}</strong>
                  <span className="badge pending">
                    Gap {item.gap} • ~{item.estimated_study_hours}h
                  </span>
                </div>
                <div className="muted" style={{ fontSize: "0.78rem" }}>
                  {item.recommended_path}
                </div>
                <button
                  type="button"
                  className="btn btn-sm"
                  style={{ alignSelf: "flex-start" }}
                  onClick={() => handleSearchPapers(undefined, item.search_query)}
                >
                  <Search size={12} /> Find Papers for {item.name}
                </button>
              </div>
            ))
          )}
        </div>
      </div>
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
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    aria-label={`Edit ${r.code}`}
                    onClick={() => {
                      setEditingReq(r);
                      setReqEditDesc(r.description);
                      setReqEditCriteria(r.acceptance_criteria);
                      setReqEditPriority(r.priority as "low" | "medium" | "high" | "critical");
                    }}
                  >
                    <Pencil size={13} />
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    aria-label={`Archive ${r.code}`}
                    onClick={() => setArchiveTarget({ entityType: "requirement", entityId: r.id, label: r.code })}
                  >
                    <Trash2 size={13} color="var(--red)" />
                  </button>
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
                <div className="row" style={{ gap: 8 }}>
                  <label className="muted" style={{ fontSize: "0.78rem", display: "flex", alignItems: "center", gap: 4 }}>
                    Lvl
                    <select
                      className="select"
                      style={{ width: 54, padding: "2px 4px", fontSize: "0.78rem" }}
                      aria-label={`Current level for ${s.name}`}
                      value={s.current_level}
                      onChange={(e) => handleUpdateSkillLevel(s.id, s.name, Number(e.target.value))}
                    >
                      {[1, 2, 3, 4, 5].map((n) => (
                        <option key={n} value={n}>{n}</option>
                      ))}
                    </select>
                    / {s.target_level}
                  </label>
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    aria-label={`Archive skill ${s.name}`}
                    onClick={() => setArchiveTarget({ entityType: "skill", entityId: s.id, label: s.name })}
                  >
                    <Trash2 size={13} color="var(--red)" />
                  </button>
                </div>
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
              <div key={d.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
                <div>
                  <span className="badge">{d.code}</span> <strong>{d.title}</strong>
                  <div className="muted" style={{ marginTop: 4 }}>
                    Chosen: {d.chosen_option || "—"}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  aria-label={`Archive ${d.code}`}
                  onClick={() => setArchiveTarget({ entityType: "decision", entityId: d.id, label: d.code })}
                >
                  <Trash2 size={13} color="var(--red)" />
                </button>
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
                <div className="row" style={{ gap: 6 }}>
                  <span className="badge">{tc.code}</span>
                  {reqCodeById.get(tc.requirement_id) && (
                    <span className="badge violet">{reqCodeById.get(tc.requirement_id)}</span>
                  )}
                  <span>{tc.title}</span>
                </div>
                <div className="row" style={{ gap: 6 }}>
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
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    aria-label={`Archive ${tc.code}`}
                    onClick={() => setArchiveTarget({ entityType: "test_case", entityId: tc.id, label: tc.code })}
                  >
                    <Trash2 size={13} color="var(--red)" />
                  </button>
                </div>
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
              <div className="row" style={{ gap: 6 }}>
                <span className="badge">{ev.trust_level}</span>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  aria-label={`Archive evidence ${ev.title}`}
                  onClick={() => setArchiveTarget({ entityType: "evidence", entityId: ev.id, label: ev.title })}
                >
                  <Trash2 size={13} color="var(--red)" />
                </button>
              </div>
            </div>
          ))
        )}
      </div>

      <ConfirmDialog
        open={Boolean(archiveTarget)}
        title="Archive record?"
        message={
          archiveTarget
            ? `Archive "${archiveTarget.label}"? It will be superseded and recorded in the immutable audit trail.`
            : ""
        }
        confirmLabel="Archive"
        onCancel={() => setArchiveTarget(null)}
        onConfirm={handleArchiveEntity}
      />

      {editingReq && (
        <div className="drawer-backdrop" onClick={() => setEditingReq(null)}>
          <div className="drawer-panel stack" onClick={(e) => e.stopPropagation()}>
            <div className="row" style={{ justifyContent: "space-between" }}>
              <h3 style={{ margin: 0 }}>{editingReq.code} — Edit Requirement</h3>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                aria-label="Close drawer"
                onClick={() => setEditingReq(null)}
              >
                <X size={16} />
              </button>
            </div>
            <form onSubmit={handleSaveReqEdit} className="stack">
              <div>
                <label className="muted">Priority</label>
                <select
                  className="select"
                  value={reqEditPriority}
                  onChange={(e) => setReqEditPriority(e.target.value as typeof reqEditPriority)}
                >
                  <option value="low">low</option>
                  <option value="medium">medium</option>
                  <option value="high">high</option>
                  <option value="critical">critical</option>
                </select>
              </div>
              <div>
                <label className="muted">Description</label>
                <textarea
                  className="textarea"
                  rows={3}
                  value={reqEditDesc}
                  onChange={(e) => setReqEditDesc(e.target.value)}
                />
              </div>
              <div>
                <label className="muted">Acceptance Criteria</label>
                <textarea
                  className="textarea"
                  rows={3}
                  placeholder="Given / When / Then measurable criteria..."
                  value={reqEditCriteria}
                  onChange={(e) => setReqEditCriteria(e.target.value)}
                />
              </div>
              <button type="submit" className="btn btn-primary">
                Save Requirement
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
