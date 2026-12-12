import { useState } from "react";
import { Plus } from "lucide-react";
import { api } from "../api/client";
import type { ProjectContextSnapshot, Task } from "../types/models";

interface TaskTimelineViewProps {
  projectId: string;
  context: ProjectContextSnapshot | null;
  onRefresh: () => Promise<void>;
}

const COLUMNS: Array<{ key: Task["status"]; label: string }> = [
  { key: "todo", label: "To Do" },
  { key: "in_progress", label: "In Progress" },
  { key: "blocked", label: "Blocked" },
  { key: "done", label: "Done" },
];

export function TaskTimelineView({ projectId, context, onRefresh }: TaskTimelineViewProps) {
  const [code, setCode] = useState("TSK-001");
  const [title, setTitle] = useState("");
  const [hours, setHours] = useState(4);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const tasks = context?.tasks ?? [];

  async function handleProposeTask(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      const prop = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "task",
        operation: "create",
        payload_json: {
          code,
          title,
          estimated_hours: hours,
        },
        rationale: "Created from Task & Timeline View",
      });
      await api.approveProposal(projectId, prop.id, "Self-approved task creation");
      setTitle("");
      setCode(`TSK-${String(tasks.length + 2).padStart(3, "0")}`);
      setMessage("Task proposed, approved, and logged to Audit Trail.");
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add task");
    }
  }

  async function handleStatusProposal(task: Task, newStatus: Task["status"]) {
    setError(null);
    setMessage(null);
    try {
      const prop = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "task",
        target_entity_id: task.id,
        operation: "status_change",
        payload_json: { status: newStatus },
        rationale: `Move ${task.code} to ${newStatus}`,
      });
      await api.approveProposal(projectId, prop.id, "Status change approved");
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Status update failed");
    }
  }

  return (
    <div className="stack">
      <div className="card stack">
        <h3 className="card-title">Add Task (Proposal + Audit Logged)</h3>
        {error && <div className="error-banner">{error}</div>}
        {message && <div className="badge approved">{message}</div>}
        <form onSubmit={handleProposeTask} className="row">
          <input
            className="input"
            style={{ width: 120 }}
            value={code}
            onChange={(e) => setCode(e.target.value)}
            required
          />
          <input
            className="input"
            style={{ flex: 1, minWidth: 220 }}
            placeholder="Task title (e.g. Implement DAG cycle detector)"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            required
          />
          <input
            className="input"
            style={{ width: 100 }}
            type="number"
            min={0.5}
            step={0.5}
            value={hours}
            onChange={(e) => setHours(Number(e.target.value))}
          />
          <button className="btn btn-primary" type="submit">
            <Plus size={15} /> Add Task
          </button>
        </form>
      </div>

      <div className="kanban">
        {COLUMNS.map((col) => {
          const items = tasks.filter((t) => t.status === col.key);
          return (
            <div key={col.key} className="kanban-col">
              <div className="row" style={{ justifyContent: "space-between" }}>
                <strong>{col.label}</strong>
                <span className="badge">{items.length}</span>
              </div>
              {items.length === 0 ? (
                <div className="muted">No tasks</div>
              ) : (
                items.map((t) => (
                  <div key={t.id} className="kanban-item stack" style={{ gap: 6 }}>
                    <div className="row" style={{ justifyContent: "space-between" }}>
                      <span className="badge">{t.code}</span>
                      <span className="muted">{t.estimated_hours}h</span>
                    </div>
                    <div style={{ fontWeight: 600, fontSize: "0.9rem" }}>{t.title}</div>
                    <select
                      className="select"
                      value={t.status}
                      onChange={(e) =>
                        handleStatusProposal(t, e.target.value as Task["status"])
                      }
                    >
                      {COLUMNS.map((c) => (
                        <option key={c.key} value={c.key}>
                          {c.label}
                        </option>
                      ))}
                    </select>
                  </div>
                ))
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
