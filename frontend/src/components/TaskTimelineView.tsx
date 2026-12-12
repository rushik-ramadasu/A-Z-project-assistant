import { useMemo, useState } from "react";
import { Plus, Search, X } from "lucide-react";
import { api } from "../api/client";
import type { ProjectContextSnapshot, Task } from "../types/models";

interface TaskTimelineViewProps {
  projectId: string;
  context: ProjectContextSnapshot | null;
  onRefresh: () => Promise<void>;
  onNotify: (type: "success" | "error", msg: string) => void;
}

const COLUMNS: Array<{ key: Task["status"]; label: string }> = [
  { key: "todo", label: "To Do" },
  { key: "in_progress", label: "In Progress" },
  { key: "blocked", label: "Blocked" },
  { key: "done", label: "Done" },
];

export function TaskTimelineView({
  projectId,
  context,
  onRefresh,
  onNotify,
}: TaskTimelineViewProps) {
  const [code, setCode] = useState("TSK-001");
  const [title, setTitle] = useState("");
  const [hours, setHours] = useState(4);
  const [dueDate, setDueDate] = useState("");
  const [query, setQuery] = useState("");
  const [dragOverCol, setDragOverCol] = useState<Task["status"] | null>(null);
  const [selectedTask, setSelectedTask] = useState<Task | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editHours, setEditHours] = useState(2);

  const tasks = context?.tasks ?? [];

  const filteredTasks = useMemo(() => {
    return tasks.filter(
      (t) =>
        t.title.toLowerCase().includes(query.toLowerCase()) ||
        t.code.toLowerCase().includes(query.toLowerCase()) ||
        t.phase.toLowerCase().includes(query.toLowerCase())
    );
  }, [tasks, query]);

  async function handleProposeTask(e: React.FormEvent) {
    e.preventDefault();
    try {
      const prop = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "task",
        operation: "create",
        payload_json: {
          code,
          title,
          estimated_hours: hours,
          due_date: dueDate || null,
        },
        rationale: "Created from Task Board",
      });
      await api.approveProposal(projectId, prop.id, "Task creation approved");
      setTitle("");
      setDueDate("");
      setCode(`TSK-${String(tasks.length + 2).padStart(3, "0")}`);
      onNotify("success", "Task created and logged to Audit Trail.");
      await onRefresh();
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to add task");
    }
  }

  async function handleStatusChange(task: Task, newStatus: Task["status"]) {
    if (task.status === newStatus) return;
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
      onNotify("success", `${task.code} moved to ${newStatus.replace("_", " ")}.`);
      await onRefresh();
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Status update failed");
    }
  }

  async function handleSaveEdit(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedTask) return;
    try {
      const prop = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "task",
        target_entity_id: selectedTask.id,
        operation: "update",
        payload_json: { title: editTitle, estimated_hours: editHours },
        rationale: `Updated ${selectedTask.code} details`,
      });
      await api.approveProposal(projectId, prop.id, "Task edit approved");
      setSelectedTask(null);
      onNotify("success", `${selectedTask.code} updated.`);
      await onRefresh();
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Update failed");
    }
  }

  return (
    <div className="stack">
      <div className="card stack">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <h3 className="card-title" style={{ margin: 0 }}>
            Kanban Task Board
          </h3>
          <div style={{ position: "relative", width: 260 }}>
            <Search
              size={14}
              style={{ position: "absolute", left: 10, top: 10, color: "var(--muted)" }}
            />
            <input
              className="input"
              style={{ paddingLeft: 30 }}
              placeholder="Search tasks by code or title..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
        </div>

        <form onSubmit={handleProposeTask} className="row">
          <input
            className="input"
            style={{ width: 110 }}
            value={code}
            onChange={(e) => setCode(e.target.value)}
            required
          />
          <input
            className="input"
            style={{ flex: 1, minWidth: 200 }}
            placeholder="New task title..."
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            required
          />
          <input
            className="input"
            style={{ width: 90 }}
            type="number"
            min={0.5}
            step={0.5}
            value={hours}
            onChange={(e) => setHours(Number(e.target.value))}
            title="Estimated hours"
          />
          <input
            className="input"
            style={{ width: 150 }}
            type="date"
            value={dueDate}
            onChange={(e) => setDueDate(e.target.value)}
            title="Due date"
          />
          <button className="btn btn-primary" type="submit">
            <Plus size={15} /> Add Task
          </button>
        </form>
      </div>

      <div className="kanban">
        {COLUMNS.map((col) => {
          const items = filteredTasks.filter((t) => t.status === col.key);
          return (
            <div
              key={col.key}
              className={`kanban-col ${dragOverCol === col.key ? "drag-over" : ""}`}
              onDragOver={(e) => {
                e.preventDefault();
                setDragOverCol(col.key);
              }}
              onDragLeave={() => setDragOverCol(null)}
              onDrop={(e) => {
                e.preventDefault();
                setDragOverCol(null);
                const taskId = e.dataTransfer.getData("text/plain");
                const dragged = tasks.find((t) => t.id === taskId);
                if (dragged) handleStatusChange(dragged, col.key);
              }}
            >
              <div className="row" style={{ justifyContent: "space-between" }}>
                <strong style={{ fontSize: "0.88rem" }}>{col.label}</strong>
                <span className="badge">{items.length}</span>
              </div>

              {items.length === 0 ? (
                <div className="muted" style={{ fontSize: "0.8rem" }}>
                  Drop task here
                </div>
              ) : (
                items.map((t) => (
                  <div
                    key={t.id}
                    className="kanban-item stack"
                    style={{ gap: 8, cursor: "grab" }}
                    draggable
                    onDragStart={(e) => e.dataTransfer.setData("text/plain", t.id)}
                  >
                    <div className="row" style={{ justifyContent: "space-between" }}>
                      <span className="badge">{t.code}</span>
                      <span className="muted" style={{ fontSize: "0.75rem" }}>
                        {t.estimated_hours}h
                      </span>
                    </div>
                    <div
                      style={{ fontWeight: 600, fontSize: "0.88rem", cursor: "pointer" }}
                      onClick={() => {
                        setSelectedTask(t);
                        setEditTitle(t.title);
                        setEditHours(t.estimated_hours);
                      }}
                    >
                      {t.title}
                    </div>
                    {t.due_date && (
                      <div className="muted" style={{ fontSize: "0.74rem" }}>
                        Due: {t.due_date}
                      </div>
                    )}
                    <select
                      className="select"
                      style={{ padding: "5px 8px", fontSize: "0.78rem" }}
                      value={t.status}
                      onChange={(e) =>
                        handleStatusChange(t, e.target.value as Task["status"])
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

      {selectedTask && (
        <div className="drawer-backdrop" onClick={() => setSelectedTask(null)}>
          <div className="drawer-panel stack" onClick={(e) => e.stopPropagation()}>
            <div className="row" style={{ justifyContent: "space-between" }}>
              <h3 style={{ margin: 0 }}>
                {selectedTask.code} — Task Details
              </h3>
              <button className="btn btn-ghost btn-sm" onClick={() => setSelectedTask(null)}>
                <X size={16} />
              </button>
            </div>
            <form onSubmit={handleSaveEdit} className="stack">
              <div>
                <label className="muted">Title</label>
                <input
                  className="input"
                  value={editTitle}
                  onChange={(e) => setEditTitle(e.target.value)}
                  required
                />
              </div>
              <div>
                <label className="muted">Estimated Hours</label>
                <input
                  className="input"
                  type="number"
                  min={0.5}
                  step={0.5}
                  value={editHours}
                  onChange={(e) => setEditHours(Number(e.target.value))}
                  required
                />
              </div>
              <div className="muted">
                Phase: <strong>{selectedTask.phase}</strong> • Status:{" "}
                <span className={`badge ${selectedTask.status}`}>{selectedTask.status}</span>
              </div>
              <button type="submit" className="btn btn-primary">
                Save Changes (Proposal + Audit)
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
