import { useEffect, useMemo, useState } from "react";
import { Check, Eye, Search, X } from "lucide-react";
import { api } from "../api/client";
import type { AuditEvent, Proposal } from "../types/models";

interface ProposalsAuditViewProps {
  projectId: string;
  proposals: Proposal[];
  auditEvents: AuditEvent[];
  onRefresh: () => Promise<void>;
  onNotify: (type: "success" | "error", msg: string) => void;
}

export function ProposalsAuditView({
  projectId,
  proposals,
  auditEvents,
  onRefresh,
  onNotify,
}: ProposalsAuditViewProps) {
  const [statusFilter, setStatusFilter] = useState<"all" | "pending" | "approved" | "rejected">("all");
  const [entityFilter, setEntityFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<Proposal | null>(null);
  const [reviewNote, setReviewNote] = useState("");

  useEffect(() => {
    if (!selected) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setSelected(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selected]);

  const entityTypes = useMemo(
    () => Array.from(new Set(proposals.map((p) => p.target_entity_type))),
    [proposals]
  );

  const statusCounts = useMemo(
    () => ({
      all: proposals.length,
      pending: proposals.filter((p) => p.status === "pending").length,
      approved: proposals.filter((p) => p.status === "approved").length,
      rejected: proposals.filter((p) => p.status === "rejected").length,
    }),
    [proposals]
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return proposals.filter((p) => {
      const okStatus = statusFilter === "all" || p.status === statusFilter;
      const okEntity = entityFilter === "all" || p.target_entity_type === entityFilter;
      const okQuery =
        !q ||
        p.target_entity_type.toLowerCase().includes(q) ||
        p.rationale.toLowerCase().includes(q) ||
        JSON.stringify(p.payload_json).toLowerCase().includes(q);
      return okStatus && okEntity && okQuery;
    });
  }, [proposals, statusFilter, entityFilter, query]);

  const pendingProposals = useMemo(
    () => proposals.filter((p) => p.status === "pending"),
    [proposals]
  );

  async function approveAllPending() {
    let ok = 0;
    let blocked = 0;
    for (const p of pendingProposals) {
      try {
        await api.approveProposal(projectId, p.id, "Bulk approved");
        ok += 1;
      } catch {
        blocked += 1;
      }
    }
    await onRefresh();
    if (blocked > 0) {
      onNotify("error", `Approved ${ok}, blocked ${blocked} (review rules/dependencies).`);
    } else {
      onNotify("success", `Approved all ${ok} pending proposal(s).`);
    }
  }

  async function review(id: string, action: "approve" | "reject") {
    try {
      if (action === "approve") {
        await api.approveProposal(projectId, id, reviewNote || "Approved");
        onNotify("success", "Proposal approved and committed.");
      } else {
        await api.rejectProposal(projectId, id, reviewNote || "Rejected");
        onNotify("success", "Proposal rejected.");
      }
      setReviewNote("");
      setSelected(null);
      await onRefresh();
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Review failed");
    }
  }

  return (
    <div className="stack">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div>
          <h2 style={{ margin: 0, fontSize: "1.3rem" }}>Proposals &amp; Approvals</h2>
          <div className="muted">
            Review AI and team proposals before they modify authoritative project records.
          </div>
        </div>
        <div className="row">
          {pendingProposals.length > 1 && (
            <button className="btn btn-success btn-sm" onClick={approveAllPending}>
              <Check size={14} /> Approve All ({pendingProposals.length})
            </button>
          )}
          {(["all", "pending", "approved", "rejected"] as const).map((s) => (
            <button
              key={s}
              className={`btn btn-sm ${statusFilter === s ? "btn-primary" : ""}`}
              onClick={() => setStatusFilter(s)}
            >
              {s.charAt(0).toUpperCase() + s.slice(1)} ({statusCounts[s]})
            </button>
          ))}
        </div>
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
            placeholder="Filter proposals by code, title, entity, or rationale..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <select
          className="select"
          style={{ width: 180 }}
          aria-label="Filter by entity type"
          value={entityFilter}
          onChange={(e) => setEntityFilter(e.target.value)}
        >
          <option value="all">All entity types</option>
          {entityTypes.map((et) => (
            <option key={et} value={et}>
              {et}
            </option>
          ))}
        </select>
      </div>

      {filtered.length === 0 ? (
        <div className="card muted" style={{ textAlign: "center", padding: 32 }}>
          No proposals in this status.
        </div>
      ) : (
        <div className="stack">
          {filtered.map((p) => (
            <div key={p.id} className="card row" style={{ justifyContent: "space-between" }}>
              <div className="stack" style={{ gap: 6 }}>
                <div className="row">
                  <span className={`badge ${p.status}`}>{p.status}</span>
                  <span className="badge">{p.target_entity_type}</span>
                  <span className="badge">{p.operation}</span>
                  <strong>
                    {p.payload_json.code ? `${String(p.payload_json.code)}` : p.operation}
                    {p.payload_json.title ? ` — ${String(p.payload_json.title)}` : ""}
                    {!p.payload_json.code && !p.payload_json.title && p.payload_json.name
                      ? ` — ${String(p.payload_json.name)}`
                      : ""}
                  </strong>
                </div>
                <div className="muted">
                  {p.rationale || "No rationale provided."} • Proposed by{" "}
                  <strong>{p.proposer_type}</strong> on{" "}
                  {new Date(p.created_at).toLocaleString()}
                </div>
              </div>

              <div className="row">
                <button className="btn btn-sm" onClick={() => setSelected(p)}>
                  <Eye size={14} /> Details
                </button>
                {p.status === "pending" && (
                  <>
                    <button className="btn btn-success btn-sm" onClick={() => review(p.id, "approve")}>
                      <Check size={14} /> Approve
                    </button>
                    <button className="btn btn-danger btn-sm" onClick={() => review(p.id, "reject")}>
                      <X size={14} /> Reject
                    </button>
                  </>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {selected && (
        <div className="drawer-backdrop" onClick={() => setSelected(null)}>
          <div className="drawer-panel stack" onClick={(e) => e.stopPropagation()}>
            <div className="row" style={{ justifyContent: "space-between" }}>
              <h3 style={{ margin: 0 }}>Proposal Details</h3>
              <button className="btn btn-ghost btn-sm" onClick={() => setSelected(null)}>
                <X size={16} />
              </button>
            </div>

            <div className="kanban-item stack" style={{ gap: 6 }}>
              <div className="row">
                <span className={`badge ${selected.status}`}>{selected.status}</span>
                <span className="badge">{selected.target_entity_type}</span>
                <span className="badge">{selected.operation}</span>
              </div>
              <div className="muted">Proposer: {selected.proposer_type}</div>
              <div className="muted">
                Created: {new Date(selected.created_at).toLocaleString()}
              </div>
              {selected.rationale && <div>{selected.rationale}</div>}
            </div>

            <div className="stack">
              <strong>Requested Changes (Payload)</strong>
              <pre
                style={{
                  margin: 0,
                  padding: 12,
                  borderRadius: 8,
                  background: "var(--code-bg)",
                  border: "1px solid var(--border)",
                  overflowX: "auto",
                  fontSize: "0.78rem",
                }}
              >
                {JSON.stringify(selected.payload_json, null, 2)}
              </pre>
            </div>

            {selected.status === "pending" && (
              <div className="stack">
                <label className="muted">Review Note (optional)</label>
                <input
                  className="input"
                  placeholder="Add an approval or rejection note..."
                  value={reviewNote}
                  onChange={(e) => setReviewNote(e.target.value)}
                />
                <div className="row">
                  <button className="btn btn-success" onClick={() => review(selected.id, "approve")}>
                    <Check size={15} /> Approve Proposal
                  </button>
                  <button className="btn btn-danger" onClick={() => review(selected.id, "reject")}>
                    <X size={15} /> Reject Proposal
                  </button>
                </div>
              </div>
            )}

            <div className="stack">
              <strong>Related Audit History</strong>
              {auditEvents.filter((e) => e.proposal_id === selected.id).length === 0 ? (
                <div className="muted">No audit events recorded for this proposal yet.</div>
              ) : (
                auditEvents
                  .filter((e) => e.proposal_id === selected.id)
                  .map((ev) => (
                    <div key={ev.id} className="kanban-item">
                      <strong>{ev.action}</strong> •{" "}
                      <span className="muted">{new Date(ev.created_at).toLocaleString()}</span>
                    </div>
                  ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
