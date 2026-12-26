import { useState } from "react";
import { CheckSquare, Download, Layers, Sparkles } from "lucide-react";
import { api } from "../api/client";
import type { Project } from "../types/models";
import { MermaidDiagram } from "./MermaidDiagram";

interface BlueprintData {
  provider: string;
  title: string;
  domain_label: string;
  summary: string;
  tech_stack: Array<{ layer: string; choice: string; trade_off: string }>;
  requirements: Array<{ code: string; title: string; description: string; priority: string }>;
  decisions: Array<{ code: string; title: string; chosen_option: string; trade_offs: string }>;
  tasks: Array<{ code: string; title: string; phase: string; estimated_hours: number }>;
  skills: Array<{ name: string; current_level: number; target_level: number }>;
  test_cases: Array<{ code: string; req_code: string; title: string }>;
  risks: Array<{ risk: string; mitigation: string }>;
  diagrams: {
    architecture: string;
    class_diagram: string;
    use_case: string;
    er_diagram: string;
    sequence: string;
    lifecycle: string;
  };
}

interface IdeaBlueprintViewProps {
  project: Project;
  theme: "dark" | "light";
  canEdit?: boolean;
  onRefreshProject: () => Promise<void>;
  onNavigateProposals: () => void;
  onNotify: (type: "success" | "error", msg: string) => void;
}

const EXAMPLE_IDEAS = [
  "An AI-powered customer subscription intent prediction platform with churn analytics and automated retention alerts",
  "A healthcare appointment and electronic prescription management system with doctor and patient role-based access",
  "An e-commerce marketplace with product search, cart, order checkout, and payment integration",
  "An EdTech learning platform with courses, progress tracking, quizzes, and skill-gap recommendations",
];

export function IdeaBlueprintView({
  project,
  theme,
  canEdit = true,
  onRefreshProject,
  onNavigateProposals,
  onNotify,
}: IdeaBlueprintViewProps) {
  const [idea, setIdea] = useState(project.description || "");
  const [targetUsers, setTargetUsers] = useState("");
  const [preferredStack, setPreferredStack] = useState("");
  const [generating, setGenerating] = useState(false);
  const [applying, setApplying] = useState(false);
  const [blueprint, setBlueprint] = useState<BlueprintData | null>(null);
  const [activeDiagram, setActiveDiagram] = useState<
    "architecture" | "class_diagram" | "use_case" | "er_diagram" | "sequence" | "lifecycle"
  >("architecture");

  async function handleGenerate(e: React.FormEvent) {
    e.preventDefault();
    if (!idea.trim()) return;
    setGenerating(true);
    try {
      const res = await api.generateBlueprint(project.id, {
        idea: idea.trim(),
        target_users: targetUsers.trim(),
        preferred_stack: preferredStack.trim(),
        stage_proposals: false,
      });
      setBlueprint(res.blueprint as BlueprintData);
      onNotify("success", "Full project blueprint & 6 UML diagrams generated!");
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Blueprint generation failed");
    } finally {
      setGenerating(false);
    }
  }

  async function handleStageAll() {
    if (!blueprint) return;
    setApplying(true);
    try {
      const res = await api.applyBlueprint(project.id, blueprint);
      await onRefreshProject();
      onNotify("success", res.message);
      onNavigateProposals();
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to stage proposals");
    } finally {
      setApplying(false);
    }
  }

  const diagramTabs = [
    { key: "architecture", label: "System Architecture" },
    { key: "class_diagram", label: "UML Class Diagram" },
    { key: "use_case", label: "UML Use Case Diagram" },
    { key: "er_diagram", label: "ER Database Schema" },
    { key: "sequence", label: "UML Sequence Diagram" },
    { key: "lifecycle", label: "SDLC Activity Flow" },
  ] as const;

  function handleDownloadMarkdown() {
    if (!blueprint) return;
    const lines = [
      `# ${project.title} — Project Blueprint`,
      "",
      `**Domain:** ${blueprint.domain_label}  `,
      `**Generated via:** ${blueprint.provider}`,
      "",
      "## Summary",
      blueprint.summary,
      "",
      "## Tech Stack & Trade-offs",
      ...blueprint.tech_stack.map((s) => `- **${s.layer}:** ${s.choice} — ${s.trade_off}`),
      "",
      "## Requirements",
      ...blueprint.requirements.map((r) => `- **${r.code} (${r.priority}):** ${r.title} — ${r.description}`),
      "",
      "## Architecture Decisions",
      ...blueprint.decisions.map((d) => `- **${d.code}:** ${d.title} (Chosen: ${d.chosen_option}) — ${d.trade_offs}`),
      "",
      "## Tasks",
      ...blueprint.tasks.map((t) => `- **${t.code}** (${t.estimated_hours}h, ${t.phase}): ${t.title}`),
      "",
      "## Skills",
      ...blueprint.skills.map((s) => `- ${s.name}: level ${s.current_level} → ${s.target_level}`),
      "",
      "## Suggested Test Cases",
      ...blueprint.test_cases.map((tc) => `- **${tc.code}** (${tc.req_code}): ${tc.title}`),
      "",
      "## Risks & Mitigations",
      ...blueprint.risks.map((r) => `- **${r.risk}** — Mitigation: ${r.mitigation}`),
      "",
      "## UML & Architecture Diagrams (Mermaid)",
      ...diagramTabs.flatMap((d) => [
        "",
        `### ${d.label}`,
        "```mermaid",
        blueprint.diagrams[d.key],
        "```",
      ]),
      "",
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${project.title.toLowerCase().replace(/[^a-z0-9]+/g, "-")}-blueprint.md`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    onNotify("success", "Blueprint exported as Markdown.");
  }

  return (
    <div className="stack">
      <div className="card stack">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <div>
            <h2 style={{ margin: "0 0 4px", fontSize: "1.3rem", display: "flex", alignItems: "center", gap: 8 }}>
              <Sparkles size={19} color="var(--accent)" /> Idea → Full Project Blueprint &amp; Diagrams
            </h2>
            <div className="muted">
              Describe your project idea to generate architecture context, 6 UML &amp; system
              diagrams, requirements, decisions, tasks, skills, test cases, and risks.
            </div>
          </div>
          {blueprint && (
            <div className="row">
              <button type="button" className="btn" onClick={handleDownloadMarkdown}>
                <Download size={15} /> Export .md
              </button>
              <button
                className="btn btn-primary"
                onClick={handleStageAll}
                disabled={applying || !canEdit}
                title={!canEdit ? "Read-only access: ask the project owner for edit permission" : undefined}
              >
                <CheckSquare size={15} /> {applying ? "Staging..." : "Stage All as Proposals"}
              </button>
            </div>
          )}
        </div>

        <form onSubmit={handleGenerate} className="stack">
          <textarea
            className="textarea"
            rows={3}
            required
            minLength={5}
            placeholder="Describe your project idea in 1–3 sentences..."
            value={idea}
            onChange={(e) => setIdea(e.target.value)}
          />
          <div className="row">
            <input
              className="input"
              style={{ flex: 1, minWidth: 180 }}
              placeholder="Target users (optional, e.g. B.Tech students, SMEs)"
              value={targetUsers}
              onChange={(e) => setTargetUsers(e.target.value)}
            />
            <input
              className="input"
              style={{ flex: 1, minWidth: 180 }}
              placeholder="Preferred tech stack (optional, e.g. React + FastAPI)"
              value={preferredStack}
              onChange={(e) => setPreferredStack(e.target.value)}
            />
            <button className="btn btn-primary" type="submit" disabled={generating}>
              <Sparkles size={15} /> {generating ? "Generating Blueprint..." : "Generate Full Context"}
            </button>
          </div>
          <div className="row" style={{ gap: 6 }}>
            <span className="muted" style={{ fontSize: "0.76rem" }}>Try example:</span>
            {EXAMPLE_IDEAS.map((ex, i) => (
              <button
                key={i}
                type="button"
                className="btn btn-sm"
                onClick={() => setIdea(ex)}
              >
                Example {i + 1}
              </button>
            ))}
          </div>
        </form>
      </div>

      {blueprint && (
        <div className="stack">
          {/* Executive Summary */}
          <div className="card stack">
            <div className="row" style={{ justifyContent: "space-between" }}>
              <h3 className="card-title" style={{ margin: 0 }}>
                <Layers size={17} color="var(--accent-2)" /> {blueprint.domain_label}
              </h3>
              <span className="badge violet">{blueprint.provider}</span>
            </div>
            <p className="muted" style={{ margin: 0, color: "var(--text-secondary)" }}>
              {blueprint.summary}
            </p>
          </div>

          {/* 6 Interactive UML & Architecture Diagrams */}
          <div className="stack">
            <div className="row">
              {diagramTabs.map((d) => (
                <button
                  key={d.key}
                  type="button"
                  className={`btn btn-sm ${activeDiagram === d.key ? "btn-primary" : ""}`}
                  onClick={() => setActiveDiagram(d.key)}
                >
                  {d.label}
                </button>
              ))}
            </div>
            <MermaidDiagram
              key={activeDiagram}
              projectId={project.id}
              title={diagramTabs.find((d) => d.key === activeDiagram)!.label}
              code={blueprint.diagrams[activeDiagram]}
              theme={theme}
            />
          </div>

          {/* Tech Stack & Risks */}
          <div className="grid-2">
            <div className="card stack">
              <h3 className="card-title" style={{ margin: 0 }}>Recommended Tech Stack &amp; Trade-offs</h3>
              {blueprint.tech_stack.map((s, i) => (
                <div key={i} className="kanban-item">
                  <div className="row" style={{ justifyContent: "space-between" }}>
                    <span className="badge violet">{s.layer}</span>
                    <strong>{s.choice}</strong>
                  </div>
                  <div className="muted" style={{ fontSize: "0.78rem", marginTop: 4 }}>
                    {s.trade_off}
                  </div>
                </div>
              ))}
            </div>

            <div className="card stack">
              <h3 className="card-title" style={{ margin: 0 }}>Key Risks &amp; Mitigations</h3>
              {blueprint.risks.map((r, i) => (
                <div key={i} className="kanban-item">
                  <strong style={{ color: "var(--amber)" }}>{r.risk}</strong>
                  <div className="muted" style={{ fontSize: "0.78rem", marginTop: 4 }}>
                    Mitigation: {r.mitigation}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Requirements & Architecture Decisions */}
          <div className="grid-2">
            <div className="card stack">
              <h3 className="card-title" style={{ margin: 0 }}>
                Requirements ({blueprint.requirements.length})
              </h3>
              {blueprint.requirements.map((r) => (
                <div key={r.code} className="kanban-item">
                  <div
                    className="row"
                    style={{ justifyContent: "space-between", flexWrap: "nowrap", alignItems: "flex-start", gap: 10 }}
                  >
                    <div className="row" style={{ minWidth: 0, gap: 6 }}>
                      <span className="badge">{r.code}</span>
                      <strong>{r.title}</strong>
                    </div>
                    <span className="badge pending" style={{ flexShrink: 0 }}>{r.priority}</span>
                  </div>
                  <div className="muted" style={{ fontSize: "0.78rem", marginTop: 4 }}>
                    {r.description}
                  </div>
                </div>
              ))}
            </div>

            <div className="card stack">
              <h3 className="card-title" style={{ margin: 0 }}>
                Architecture Decisions ({blueprint.decisions.length})
              </h3>
              {blueprint.decisions.map((d) => (
                <div key={d.code} className="kanban-item">
                  <span className="badge">{d.code}</span> <strong>{d.title}</strong>
                  <div style={{ fontSize: "0.82rem", marginTop: 4 }}>
                    Chosen: <strong>{d.chosen_option}</strong>
                  </div>
                  <div className="muted" style={{ fontSize: "0.78rem", marginTop: 2 }}>
                    {d.trade_offs}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Tasks, Skills & Test Cases */}
          <div className="grid-2">
            <div className="card stack">
              <h3 className="card-title" style={{ margin: 0 }}>
                Task Breakdown ({blueprint.tasks.length})
              </h3>
              {blueprint.tasks.map((t) => (
                <div
                  key={t.code}
                  className="kanban-item row"
                  style={{ justifyContent: "space-between", flexWrap: "nowrap", alignItems: "flex-start", gap: 10 }}
                >
                  <div style={{ minWidth: 0 }}>
                    <span className="badge" style={{ marginRight: 6 }}>{t.code}</span>
                    <strong>{t.title}</strong>
                    <div className="muted" style={{ fontSize: "0.75rem" }}>{t.phase}</div>
                  </div>
                  <span className="badge" style={{ flexShrink: 0 }}>{t.estimated_hours}h</span>
                </div>
              ))}
            </div>

            <div className="card stack">
              <h3 className="card-title" style={{ margin: 0 }}>
                Skills ({blueprint.skills.length}) &amp; Test Cases ({blueprint.test_cases.length})
              </h3>
              <div className="row">
                {blueprint.skills.map((s) => (
                  <span key={s.name} className="badge violet">
                    {s.name} ({s.current_level}→{s.target_level})
                  </span>
                ))}
              </div>
              {blueprint.test_cases.map((tc) => (
                <div key={tc.code} className="kanban-item">
                  <span className="badge approved">{tc.code}</span>{" "}
                  <span className="badge">{tc.req_code}</span>{" "}
                  <span style={{ fontSize: "0.84rem" }}>{tc.title}</span>
                </div>
              ))}
              <div className="muted" style={{ fontSize: "0.74rem" }}>
                Note: Test cases link to Requirement IDs, so approve the staged REQ proposals first
                and then add matching test cases in Learning &amp; Research.
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
