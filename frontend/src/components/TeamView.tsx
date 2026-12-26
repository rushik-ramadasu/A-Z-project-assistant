import { useCallback, useEffect, useState } from "react";
import { Shield, Trash2, UserPlus, Users } from "lucide-react";
import { api } from "../api/client";
import type { Project } from "../types/models";
import { ConfirmDialog } from "./ConfirmDialog";

interface TeamViewProps {
  project: Project;
  onNotify: (type: "success" | "error", msg: string) => void;
}

interface MemberRow {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: string;
  can_edit: boolean;
  can_approve: boolean;
  created_at: string;
}

export function TeamView({ project, onNotify }: TeamViewProps) {
  const [owner, setOwner] = useState<{
    email: string;
    full_name: string;
    role: string;
  } | null>(null);
  const [isOwner, setIsOwner] = useState(false);
  const [members, setMembers] = useState<MemberRow[]>([]);
  const [loading, setLoading] = useState(true);

  const [email, setEmail] = useState("");
  const [role, setRole] = useState<"editor" | "viewer">("viewer");
  const [canEdit, setCanEdit] = useState(false);
  const [canApprove, setCanApprove] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [removeTarget, setRemoveTarget] = useState<MemberRow | null>(null);

  const loadTeam = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.listMembers(project.id);
      setOwner(data.owner);
      setIsOwner(data.is_owner);
      setMembers(data.members);
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to load team");
    } finally {
      setLoading(false);
    }
  }, [project.id, onNotify]);

  useEffect(() => {
    loadTeam();
  }, [loadTeam]);

  async function handleInvite(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await api.addMember(project.id, {
        email: email.trim(),
        role,
        can_edit: canEdit,
        can_approve: canApprove,
      });
      setEmail("");
      setRole("viewer");
      setCanEdit(false);
      setCanApprove(false);
      onNotify("success", "Team member added and permissions saved.");
      await loadTeam();
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to add member");
    } finally {
      setSubmitting(false);
    }
  }

  async function togglePermission(
    m: MemberRow,
    patch: { role?: "editor" | "viewer"; can_edit?: boolean; can_approve?: boolean }
  ) {
    try {
      await api.updateMember(project.id, m.id, patch);
      onNotify("success", `Updated permissions for ${m.full_name || m.email}.`);
      await loadTeam();
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to update permissions");
    }
  }

  async function handleRemove(m: MemberRow) {
    try {
      await api.removeMember(project.id, m.id);
      setRemoveTarget(null);
      onNotify("success", `${m.email} removed from team.`);
      await loadTeam();
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to remove member");
    }
  }

  return (
    <div className="stack">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div>
          <h2 style={{ margin: 0, fontSize: "1.3rem", display: "flex", alignItems: "center", gap: 8 }}>
            <Users size={19} color="var(--accent)" /> Team &amp; Permissions
          </h2>
          <div className="muted">
            Manage who can view, make changes, and approve proposals in{" "}
            <strong>{project.title}</strong>.
          </div>
        </div>
        <span className={`badge ${isOwner ? "approved" : "pending"}`}>
          <Shield size={12} /> {isOwner ? "You are the Owner" : "Member View"}
        </span>
      </div>

      {isOwner && (
        <form onSubmit={handleInvite} className="card stack">
          <h3 className="card-title" style={{ margin: 0 }}>
            <UserPlus size={17} color="var(--accent-2)" /> Add Team Member
          </h3>
          <div className="row">
            <input
              className="input"
              style={{ flex: 2, minWidth: 220 }}
              type="email"
              required
              placeholder="Registered teammate email (e.g. teammate@example.com)"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            <select
              className="select"
              style={{ width: 130 }}
              value={role}
              onChange={(e) => {
                const next = e.target.value as "editor" | "viewer";
                setRole(next);
                setCanEdit(next === "editor");
              }}
            >
              <option value="viewer">Viewer</option>
              <option value="editor">Editor</option>
            </select>
            <button className="btn btn-primary" type="submit" disabled={submitting}>
              <UserPlus size={14} /> {submitting ? "Adding..." : "Add Member"}
            </button>
          </div>
          <div className="row muted" style={{ fontSize: "0.82rem", gap: 18 }}>
            <label className="row" style={{ gap: 6, cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={canEdit}
                onChange={(e) => setCanEdit(e.target.checked)}
              />
              Can make changes (propose tasks, link GitHub, import context)
            </label>
            <label className="row" style={{ gap: 6, cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={canApprove}
                onChange={(e) => setCanApprove(e.target.checked)}
              />
              Can approve / reject proposals
            </label>
          </div>
        </form>
      )}

      <div className="card stack">
        <h3 className="card-title" style={{ margin: 0 }}>
          Project Access List ({members.length + 1})
        </h3>

        {owner && (
          <div className="kanban-item row" style={{ justifyContent: "space-between" }}>
            <div>
              <strong>{owner.full_name}</strong>{" "}
              <span className="muted">({owner.email})</span>
            </div>
            <div className="row">
              <span className="badge approved">Owner</span>
              <span className="badge">Full Control</span>
            </div>
          </div>
        )}

        {loading ? (
          <div className="muted">Loading team members...</div>
        ) : members.length === 0 ? (
          <div className="muted">
            No additional team members yet.
            {isOwner ? " Add a registered user by email above to collaborate." : ""}
          </div>
        ) : (
          members.map((m) => (
            <div key={m.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
              <div>
                <strong>{m.full_name}</strong>{" "}
                <span className="muted">({m.email})</span>
                <div className="muted" style={{ fontSize: "0.75rem", marginTop: 2 }}>
                  Added {new Date(m.created_at).toLocaleDateString()}
                </div>
              </div>

              {isOwner ? (
                <div className="row">
                  <select
                    className="select"
                    aria-label={`Role for ${m.full_name || m.email}`}
                    style={{ width: 110, padding: "4px 8px", fontSize: "0.8rem" }}
                    value={m.role}
                    onChange={(e) =>
                      togglePermission(m, {
                        role: e.target.value as "editor" | "viewer",
                        can_edit: e.target.value === "editor",
                      })
                    }
                  >
                    <option value="viewer">viewer</option>
                    <option value="editor">editor</option>
                  </select>
                  <button
                    className={`btn btn-sm ${m.can_edit ? "btn-success" : ""}`}
                    onClick={() =>
                      togglePermission(m, {
                        can_edit: !m.can_edit,
                        role: !m.can_edit ? "editor" : "viewer",
                      })
                    }
                  >
                    {m.can_edit ? "Can Edit" : "Read-Only"}
                  </button>
                  <button
                    className={`btn btn-sm ${m.can_approve ? "btn-success" : ""}`}
                    onClick={() => togglePermission(m, { can_approve: !m.can_approve })}
                  >
                    {m.can_approve ? "Can Approve" : "No Approval"}
                  </button>
                  <button
                    className="btn btn-danger btn-sm"
                    title="Remove member"
                    aria-label={`Remove ${m.email}`}
                    onClick={() => setRemoveTarget(m)}
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              ) : (
                <div className="row">
                  <span className="badge">{m.role}</span>
                  <span className={`badge ${m.can_edit ? "approved" : "pending"}`}>
                    {m.can_edit ? "Can Edit" : "Read-Only"}
                  </span>
                  {m.can_approve && <span className="badge approved">Can Approve</span>}
                </div>
              )}
            </div>
          ))
        )}
      </div>
      <ConfirmDialog
        open={Boolean(removeTarget)}
        title="Remove team member?"
        message={
          removeTarget
            ? `Remove ${removeTarget.email} from "${project.title}"? They will lose access immediately.`
            : ""
        }
        confirmLabel="Remove member"
        onCancel={() => setRemoveTarget(null)}
        onConfirm={() => removeTarget && handleRemove(removeTarget)}
      />
    </div>
  );
}
