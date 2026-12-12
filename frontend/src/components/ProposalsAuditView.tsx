import { useState } from "react";
import { Check, History, X } from "lucide-react";
import { api } from "../api/client";
import type { AuditEvent, Proposal } from "../types/models";

interface ProposalsAuditViewProps {
  projectId: string;
  proposals: Proposal[];
  auditEvents: AuditEvent[];
  onRefresh: () => Promise<void>;
}

export function ProposalsAuditView({
  projectId,
  proposals,
  auditEvents,
  onRefresh,
}: ProposalsAuditViewProps) {
  const [error, setError] = useState<string | null>(null);

  async function review(id: string, action: "approve" | "reject") {
    setError(null);
    try {
      if (action === "approve") {
        await api.approveProposal(projectId, id, "Approved in Governance view");
      } else {
        await api.rejectProposal(projectId, id, "Rejected in Governance view");
      }
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    }
  }

  return (
    <div className="grid-2">
      <div className="card stack">
        <h3 className="card-title">All Proposals ({proposals.length})</h3>
        {error && <div className="error-banner">{error}</div>}
        {proposals.length === 0 ? (
          <div className="muted">No proposals submitted yet.</div>
        ) : (
          proposals.map((p) => (
            <div key={p.id} className="kanban-item stack" style={{ gap: 6 }}>
              <div className="row" style={{ justifyContent: "space-between" }}>
                <div className="row">
                  <span className={`badge ${p.status}`}>{p.status}</span>
                  <span className="badge">{p.target_entity_type}</span>
                  <span className="badge">{p.operation}</span>
                </div>
                <span className="muted">{p.proposer_type}</span>
              </div>
              <div style={{ fontSize: "0.85rem" }}>
                {JSON.stringify(p.payload_json)}
              </div>
              {p.rationale && <div className="muted">{p.rationale}</div>}
              {p.status === "pending" && (
                <div className="row">
                  <button className="btn btn-success" onClick={() => review(p.id, "approve")}>
                    <Check size={14} /> Approve
                  </button>
                  <button className="btn btn-danger" onClick={() => review(p.id, "reject")}>
                    <X size={14} /> Reject
                  </button>
                </div>
              )}
            </div>
          ))
        )}
      </div>

      <div className="card stack">
        <h3 className="card-title">
          <History size={18} color="#fbbf24" /> Immutable Audit Log ({auditEvents.length})
        </h3>
        {auditEvents.length === 0 ? (
          <div className="muted">No audit events recorded.</div>
        ) : (
          auditEvents.map((ev) => (
            <div key={ev.id} className="kanban-item stack" style={{ gap: 4 }}>
              <div className="row" style={{ justifyContent: "space-between" }}>
                <div>
                  <span className="badge">{ev.entity_type}</span>{" "}
                  <strong>{ev.action}</strong>
                </div>
                <span className="muted">{new Date(ev.created_at).toLocaleString()}</span>
              </div>
              <div className="muted" style={{ fontSize: "0.75rem" }}>
                Entity: {ev.entity_id}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
