import { useEffect, useRef, useState } from "react";
import { Bot, Check, Copy, Send, Sparkles, User as UserIcon, X } from "lucide-react";
import { api } from "../api/client";
import type { ProjectContextSnapshot, Proposal } from "../types/models";
import { GUIDANCE_MODULES } from "../types/models";

interface GuidanceChatViewProps {
  projectId: string;
  context: ProjectContextSnapshot | null;
  proposals: Proposal[];
  onRefresh: () => Promise<void>;
  onNotify: (type: "success" | "error", msg: string) => void;
}

interface ChatTurn {
  role: "user" | "assistant";
  moduleName: string;
  provider?: string;
  text: string;
  codeSnippet?: string;
}

const SUGGESTED_PROMPTS = [
  { label: "Help me plan a new software project.", moduleId: 5 },
  { label: "Generate a project development roadmap.", moduleId: 5 },
  { label: "Analyze my project architecture.", moduleId: 4 },
  { label: "Suggest improvements to my codebase.", moduleId: 7 },
  { label: "Help me understand my project progress.", moduleId: 6 },
];

function StructuredMessage({
  text,
  codeSnippet,
}: {
  text: string;
  codeSnippet?: string;
}) {
  const [copied, setCopied] = useState(false);

  function copyCode() {
    if (!codeSnippet) return;
    navigator.clipboard.writeText(codeSnippet);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <div className="stack" style={{ gap: 8 }}>
      {text.split("\n").map((line, i) => {
        if (line.startsWith("### ")) {
          return (
            <div key={i} style={{ fontWeight: 700, fontSize: "0.95rem" }}>
              {line.slice(4)}
            </div>
          );
        }
        if (line.startsWith("- ")) {
          return (
            <div key={i} style={{ paddingLeft: 12 }}>
              • {line.slice(2)}
            </div>
          );
        }
        return line.trim() ? <div key={i}>{line}</div> : null;
      })}

      {codeSnippet && (
        <div className="code-block-wrap">
          <div className="code-block-head">
            <span>staged_proposal.json</span>
            <button type="button" className="btn btn-ghost btn-sm" onClick={copyCode}>
              <Copy size={12} /> {copied ? "Copied" : "Copy"}
            </button>
          </div>
          <pre>
            <code>{codeSnippet}</code>
          </pre>
        </div>
      )}
    </div>
  );
}

export function GuidanceChatView({
  projectId,
  proposals,
  onRefresh,
  onNotify,
}: GuidanceChatViewProps) {
  const [selectedModule, setSelectedModule] = useState<number>(10);
  const [prompt, setPrompt] = useState("");
  const [messages, setMessages] = useState<ChatTurn[]>([
    {
      role: "assistant",
      moduleName: "Context-Aware Agent",
      provider: "ready",
      text:
        "### Connected to Project & GitHub SDLC Context\n" +
        "- Ask anything about your project, tasks, requirements, tests, architecture, or linked GitHub repo.\n" +
        "- Every suggested change is staged as a Proposal—nothing mutates authoritative state without your approval.",
    },
  ]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<
    Array<{
      id: string;
      module_id: number;
      module_name: string;
      provider: string;
      prompt_preview: string;
      latency_ms: number;
      created_at: string;
    }>
  >([]);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  const loadHistory = () => {
    api
      .getGuidanceHistory(projectId)
      .then((res) => setHistory(res.items))
      .catch(() => setHistory([]));
  };

  useEffect(() => {
    setMessages([
      {
        role: "assistant",
        moduleName: "Context-Aware Agent",
        provider: "ready",
        text:
          "### Connected to Project & GitHub SDLC Context\n" +
          "- Ask anything about your project, tasks, requirements, tests, architecture, or linked GitHub repo.\n" +
          "- Every suggested change is staged as a Proposal—nothing mutates authoritative state without your approval.",
      },
    ]);
    setError(null);
    loadHistory();
  }, [projectId]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, busy]);

  const activeModule = GUIDANCE_MODULES.find((m) => m.id === selectedModule)!;
  const pendingProposals = proposals.filter((p) => p.status === "pending");

  function autoResize(el: HTMLTextAreaElement) {
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }

  async function submitPrompt(textToSend: string, modId = selectedModule) {
    if (!textToSend.trim() || busy) return;
    setError(null);
    const mod = GUIDANCE_MODULES.find((m) => m.id === modId)!;
    const userText = textToSend.trim();

    setPrompt("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";

    setMessages((prev) => [
      ...prev,
      { role: "user", moduleName: mod.name, text: userText },
    ]);

    setBusy(true);
    try {
      const res = await api.queryGuidance(projectId, userText, modId, true);
      await onRefresh();
      loadHistory();

      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          moduleName: res.module_name,
          provider: res.provider,
          text: res.answer,
          codeSnippet: res.staged_proposal
            ? JSON.stringify(res.staged_proposal.payload_json, null, 2)
            : undefined,
        },
      ]);

      if (res.staged_proposal) {
        const code = String(
          res.staged_proposal.payload_json.code ?? res.staged_proposal.target_entity_type
        );
        onNotify("success", `Staged ${code} proposal for approval.`);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to query AI Guidance Agent";
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  async function handleReview(proposalId: string, action: "approve" | "reject") {
    setError(null);
    try {
      if (action === "approve") {
        await api.approveProposal(projectId, proposalId, "Approved from AI Assistant");
        onNotify("success", "Proposal approved and logged to Audit Trail.");
      } else {
        await api.rejectProposal(projectId, proposalId, "Rejected from AI Assistant");
        onNotify("success", "Proposal rejected.");
      }
      await onRefresh();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Review failed";
      setError(msg);
      onNotify("error", msg);
    }
  }

  return (
    <div className="chat-shell">
      <div className="card stack">
        <h3 className="card-title">10 Guidance Modules</h3>
        <div className="stack" style={{ gap: 4 }}>
          {GUIDANCE_MODULES.map((m) => (
            <button
              key={m.id}
              type="button"
              className={`nav-btn ${selectedModule === m.id ? "active" : ""}`}
              onClick={() => setSelectedModule(m.id)}
              style={{ padding: "8px 10px" }}
            >
              <span style={{ fontSize: "0.82rem" }}>
                <strong style={{ color: "var(--accent)", marginRight: 6 }}>
                  {String(m.id).padStart(2, "0")}
                </strong>
                {m.name}
              </span>
            </button>
          ))}
        </div>
      </div>

      <div className="stack">
        <div className="card stack">
          <div className="row" style={{ justifyContent: "space-between" }}>
            <div className="row">
              <div className="brand-icon" style={{ width: 30, height: 30 }}>
                <Bot size={16} color="#fff" />
              </div>
              <div>
                <div style={{ fontWeight: 600 }}>{activeModule.name}</div>
                <div className="muted" style={{ fontSize: "0.78rem" }}>
                  {activeModule.desc}
                </div>
              </div>
            </div>
            <span className="badge violet">Context-Grounded Agent</span>
          </div>

          {error && <div className="error-banner">{error}</div>}

          <div className="chat-messages">
            {messages.map((m, idx) => (
              <div key={idx} className={`chat-bubble ${m.role}`}>
                <div className="row" style={{ gap: 6, marginBottom: 6, justifyContent: "space-between" }}>
                  <span className="row" style={{ gap: 6 }}>
                    {m.role === "user" ? (
                      <UserIcon size={13} color="var(--accent)" />
                    ) : (
                      <Sparkles size={13} color="var(--accent-2)" />
                    )}
                    <span className="muted" style={{ fontSize: "0.73rem", fontWeight: 600 }}>
                      {m.role === "user" ? "You" : "A-Z Assistant"} • {m.moduleName}
                    </span>
                  </span>
                  {m.provider && m.provider !== "ready" && (
                    <span className="badge" style={{ fontSize: "0.68rem" }}>
                      {m.provider}
                    </span>
                  )}
                </div>
                <StructuredMessage text={m.text} codeSnippet={m.codeSnippet} />
              </div>
            ))}
            {busy && (
              <div className="chat-bubble assistant">
                <div className="typing-dots" aria-label="Assistant is thinking">
                  <span />
                  <span />
                  <span />
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          <div className="row" style={{ gap: 6 }}>
            {SUGGESTED_PROMPTS.map((sp) => (
              <button
                key={sp.label}
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  setSelectedModule(sp.moduleId);
                  submitPrompt(sp.label, sp.moduleId);
                }}
              >
                {sp.label}
              </button>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              submitPrompt(prompt);
            }}
            className="row"
            style={{ alignItems: "flex-end" }}
          >
            <textarea
              ref={textareaRef}
              className="textarea"
              rows={1}
              style={{ flex: 1, resize: "none" }}
              placeholder={`Message ${activeModule.name}... (Enter to send, Shift+Enter for new line)`}
              value={prompt}
              onChange={(e) => {
                setPrompt(e.target.value);
                autoResize(e.target);
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  submitPrompt(prompt);
                }
              }}
            />
            <button className="btn btn-primary" type="submit" disabled={busy || !prompt.trim()}>
              <Send size={15} /> Send
            </button>
          </form>
        </div>

        <div className="card stack">
          <h3 className="card-title" style={{ margin: 0 }}>
            Pending Proposals ({pendingProposals.length})
          </h3>
          {pendingProposals.length === 0 ? (
            <div className="muted">No pending proposals awaiting review.</div>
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
                    className="btn btn-success btn-sm"
                    onClick={() => handleReview(p.id, "approve")}
                  >
                    <Check size={14} /> Approve
                  </button>
                  <button
                    className="btn btn-danger btn-sm"
                    onClick={() => handleReview(p.id, "reject")}
                  >
                    <X size={14} /> Reject
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
        <div className="card stack">
          <h3 className="card-title" style={{ margin: 0 }}>
            AI Interaction Tracking ({history.length})
          </h3>
          {history.length === 0 ? (
            <div className="muted">No AI guidance queries logged for this project yet.</div>
          ) : (
            history.slice(0, 6).map((h) => (
              <div key={h.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
                <div style={{ minWidth: 0 }}>
                  <div className="row" style={{ gap: 6 }}>
                    <span className="badge violet">{h.provider}</span>
                    <span className="badge">M{h.module_id}</span>
                    <strong style={{ fontSize: "0.84rem" }}>
                      {h.prompt_preview.slice(0, 70)}
                    </strong>
                  </div>
                  <div className="muted" style={{ fontSize: "0.74rem", marginTop: 2 }}>
                    {h.module_name} • {h.latency_ms}ms • {new Date(h.created_at).toLocaleString()}
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
