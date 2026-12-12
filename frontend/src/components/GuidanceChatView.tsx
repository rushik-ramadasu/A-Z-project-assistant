import { useState } from "react";
import { Bot, Check, Send, X } from "lucide-react";
import { api } from "../api/client";
import type { ProjectContextSnapshot, Proposal } from "../types/models";
import { GUIDANCE_MODULES } from "../types/models";

interface GuidanceChatViewProps {
  projectId: string;
  context: ProjectContextSnapshot | null;
  proposals: Proposal[];
  onRefresh: () => Promise<void>;
}

interface ChatTurn {
  role: "user" | "assistant";
  moduleName: string;
  text: string;
}

export function GuidanceChatView({
  projectId,
  context,
  proposals,
  onRefresh,
}: GuidanceChatViewProps) {
  const [selectedModule, setSelectedModule] = useState<number>(1);
  const [prompt, setPrompt] = useState("");
  const [messages, setMessages] = useState<ChatTurn[]>([
    {
      role: "assistant",
      moduleName: "System",
      text: "Select any of the 10 guidance modules on the left. Every change I suggest is staged as a Proposal—nothing overwrites your project context until you approve it.",
    },
  ]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const activeModule = GUIDANCE_MODULES.find((m) => m.id === selectedModule)!;
  const pendingProposals = proposals.filter((p) => p.status === "pending");

  async function handleSend(e: React.FormEvent) {
    e.preventDefault();
    if (!prompt.trim()) return;
    setError(null);
    const userText = prompt.trim();
    setPrompt("");
    setMessages((prev) => [
      ...prev,
      { role: "user", moduleName: activeModule.name, text: userText },
    ]);

    setBusy(true);
    try {
      // Stage a structured proposal based on the selected module so the human-in-the-loop workflow is live
      const codePrefix =
        selectedModule === 1
          ? "REQ"
          : selectedModule === 4
          ? "DEC"
          : selectedModule === 8
          ? "TST"
          : "TSK";
      const count =
        codePrefix === "REQ"
          ? (context?.requirements.length ?? 0) + 1
          : codePrefix === "DEC"
          ? (context?.decisions.length ?? 0) + 1
          : codePrefix === "TST"
          ? (context?.test_cases.length ?? 0) + 1
          : (context?.tasks.length ?? 0) + 1;
      const code = `${codePrefix}-${String(count).padStart(3, "0")}`;

      if (codePrefix === "REQ") {
        await api.createProposal(projectId, {
          proposer_type: "assistant",
          target_entity_type: "requirement",
          operation: "create",
          payload_json: {
            code,
            title: userText.slice(0, 120),
            description: userText,
            priority: "medium",
          },
          rationale: `Drafted from ${activeModule.name}`,
        });
      } else if (codePrefix === "DEC") {
        await api.createProposal(projectId, {
          proposer_type: "assistant",
          target_entity_type: "decision",
          operation: "create",
          payload_json: {
            code,
            title: userText.slice(0, 120),
            context: userText,
            options_considered: ["Option A", "Option B"],
            chosen_option: "Pending user choice",
            trade_offs: "Review trade-offs before accepting.",
          },
          rationale: `Drafted from ${activeModule.name}`,
        });
      } else if (codePrefix === "TSK") {
        await api.createProposal(projectId, {
          proposer_type: "assistant",
          target_entity_type: "task",
          operation: "create",
          payload_json: {
            code,
            title: userText.slice(0, 120),
            description: userText,
            phase: activeModule.name.toLowerCase(),
            estimated_hours: 3,
          },
          rationale: `Drafted from ${activeModule.name}`,
        });
      }

      await onRefresh();
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          moduleName: activeModule.name,
          text:
            codePrefix === "TST"
              ? `Guidance noted for ${activeModule.name}. Link test cases to a Requirement in Learning & Research -> Test Cases.`
              : `I have staged a structured ${codePrefix} proposal (${code}) for "${userText.slice(0, 80)}". Review and approve it below to commit it to your authoritative project context.`,
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to stage proposal");
    } finally {
      setBusy(false);
    }
  }

  async function handleReview(proposalId: string, action: "approve" | "reject") {
    setError(null);
    try {
      if (action === "approve") {
        await api.approveProposal(projectId, proposalId, "Approved from Guidance Chat");
      } else {
        await api.rejectProposal(projectId, proposalId, "Rejected from Guidance Chat");
      }
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Review failed");
    }
  }

  return (
    <div className="grid-2" style={{ gridTemplateColumns: "280px 1fr" }}>
      <div className="card stack">
        <h3 className="card-title">10 Guidance Modules</h3>
        <div className="stack" style={{ gap: 6 }}>
          {GUIDANCE_MODULES.map((m) => (
            <button
              key={m.id}
              type="button"
              className={`nav-btn ${selectedModule === m.id ? "active" : ""}`}
              onClick={() => setSelectedModule(m.id)}
              style={{ padding: "8px 10px" }}
            >
              <div>
                <div style={{ fontSize: "0.84rem" }}>
                  {m.id}. {m.name}
                </div>
              </div>
            </button>
          ))}
        </div>
      </div>

      <div className="stack">
        <div className="card stack">
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h3 className="card-title" style={{ margin: 0 }}>
              <Bot size={18} color="#818cf8" /> {activeModule.name}
            </h3>
            <span className="badge">Proposal-Gated Mode</span>
          </div>
          <div className="muted">{activeModule.desc}</div>

          {error && <div className="error-banner">{error}</div>}

          <div
            className="stack"
            style={{
              maxHeight: 280,
              overflowY: "auto",
              padding: 12,
              background: "var(--bg)",
              borderRadius: 8,
              border: "1px solid var(--border)",
            }}
          >
            {messages.map((m, idx) => (
              <div
                key={idx}
                style={{
                  alignSelf: m.role === "user" ? "flex-end" : "flex-start",
                  maxWidth: "85%",
                  background: m.role === "user" ? "rgba(99, 102, 241, 0.2)" : "var(--surface)",
                  border: "1px solid var(--border)",
                  borderRadius: 8,
                  padding: "8px 12px",
                }}
              >
                <div className="muted" style={{ fontSize: "0.72rem" }}>
                  {m.role === "user" ? "You" : "Assistant"} • {m.moduleName}
                </div>
                <div style={{ fontSize: "0.9rem" }}>{m.text}</div>
              </div>
            ))}
          </div>

          <form onSubmit={handleSend} className="row">
            <input
              className="input"
              style={{ flex: 1 }}
              placeholder={`Describe your goal for ${activeModule.name}...`}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
            />
            <button className="btn btn-primary" type="submit" disabled={busy}>
              <Send size={15} /> {busy ? "Staging..." : "Propose"}
            </button>
          </form>
        </div>

        <div className="card stack">
          <h3 className="card-title">
            Pending Proposals ({pendingProposals.length})
          </h3>
          {pendingProposals.length === 0 ? (
            <div className="muted">No pending proposals.</div>
          ) : (
            pendingProposals.map((p) => (
              <div key={p.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
                <div>
                  <div className="row">
                    <span className="badge pending">{p.status}</span>
                    <span className="badge">{p.target_entity_type}</span>
                    <strong>{String(p.payload_json.code ?? p.operation)}</strong>
                    <span>{String(p.payload_json.title ?? "")}</span>
                  </div>
                  <div className="muted" style={{ marginTop: 4 }}>
                    {p.rationale}
                  </div>
                </div>
                <div className="row">
                  <button
                    className="btn btn-success"
                    onClick={() => handleReview(p.id, "approve")}
                  >
                    <Check size={14} /> Approve
                  </button>
                  <button
                    className="btn btn-danger"
                    onClick={() => handleReview(p.id, "reject")}
                  >
                    <X size={14} /> Reject
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
