import { useEffect, useMemo, useState } from "react";
import { Copy, GitMerge, Plus, Search, Trash2, X } from "lucide-react";
import { api } from "../api/client";
import type { Dependency, ProjectContextSnapshot, Task } from "../types/models";
import { nextCode } from "../utils/codes";
import { ConfirmDialog } from "./ConfirmDialog";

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
  const tasks = context?.tasks ?? [];
  const dependencies = context?.dependencies ?? [];
  const existingCodes = useMemo(() => tasks.map((t) => t.code), [tasks]);

  const [code, setCode] = useState("TSK-001");
  const [title, setTitle] = useState("");
  const [hours, setHours] = useState(4);
  const [dueDate, setDueDate] = useState("");
  const [query, setQuery] = useState("");
  const [dragOverCol, setDragOverCol] = useState<Task["status"] | null>(null);

  const [selectedTask, setSelectedTask] = useState<Task | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editDesc, setEditDesc] = useState("");
  const [editPhase, setEditPhase] = useState("implementation");
  const [editHours, setEditHours] = useState(2);
  const [editActualHours, setEditActualHours] = useState(0);
  const [editReqId, setEditReqId] = useState("");
  const [editDueDate, setEditDueDate] = useState("");
  const [viewMode, setViewMode] = useState<"board" | "phases">("board");
  const [linkingPhases, setLinkingPhases] = useState(false);

  const [predId, setPredId] = useState("");
  const [succId, setSuccId] = useState("");
  const [archiveTarget, setArchiveTarget] = useState<Task | null>(null);
  const [removeDepTarget, setRemoveDepTarget] = useState<Dependency | null>(null);

  const reqById = useMemo(() => {
    const map = new Map<string, string>();
    for (const r of context?.requirements ?? []) map.set(r.id, r.code);
    return map;
  }, [context?.requirements]);

  const todayIso = new Date().toISOString().slice(0, 10);

  useEffect(() => {
    setCode(nextCode("TSK", existingCodes));
  }, [projectId, existingCodes]);

  useEffect(() => {
    if (!selectedTask) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setSelectedTask(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selectedTask]);

  const filteredTasks = useMemo(() => {
    const q = query.trim().toLowerCase();
    return tasks
      .filter(
        (t) =>
          !q ||
          t.title.toLowerCase().includes(q) ||
          t.code.toLowerCase().includes(q) ||
          t.phase.toLowerCase().includes(q)
      )
      .sort((a, b) => a.code.localeCompare(b.code, undefined, { numeric: true }));
  }, [tasks, query]);

  const taskById = useMemo(() => {
    const map = new Map<string, Task>();
    for (const t of tasks) map.set(t.id, t);
    return map;
  }, [tasks]);

  async function handleProposeTask(e: React.FormEvent) {
    e.preventDefault();
    try {
      const prop = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "task",
        operation: "create",
        payload_json: {
          code: code.trim().toUpperCase(),
          title: title.trim(),
          estimated_hours: hours,
          due_date: dueDate || null,
        },
        rationale: "Created from Task Board",
      });
      await api.approveProposal(projectId, prop.id, "Task creation approved");
      setTitle("");
      setDueDate("");
      onNotify("success", `Task ${code.trim().toUpperCase()} created and logged.`);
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
        payload_json: {
          title: editTitle.trim(),
          description: editDesc.trim(),
          phase: editPhase.trim() || "implementation",
          requirement_id: editReqId || null,
          estimated_hours: editHours,
          actual_hours: Math.max(0, editActualHours),
          due_date: editDueDate || null,
        },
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

  async function handleAutoLinkPhases() {
    setLinkingPhases(true);
    try {
      const res = await api.linkBlueprintDependencies(projectId);
      await onRefresh();
      onNotify(res.staged > 0 ? "success" : "error", res.message);
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Auto-link failed");
    } finally {
      setLinkingPhases(false);
    }
  }

  function openTaskDrawer(t: Task) {
    setSelectedTask(t);
    setEditTitle(t.title);
    setEditDesc(t.description);
    setEditPhase(t.phase);
    setEditHours(t.estimated_hours);
    setEditActualHours(t.actual_hours);
    setEditReqId(t.requirement_id ?? "");
    setEditDueDate(t.due_date ?? "");
  }

  function copyCommitMessage(t: Task) {
    const activeReqId = selectedTask?.id === t.id ? editReqId : t.requirement_id;
    const reqCode = activeReqId ? reqById.get(activeReqId) : undefined;
    const scope = reqCode ? `${t.code} ${reqCode}` : t.code;
    const msg = `feat(${scope}): ${t.title}`;
    navigator.clipboard.writeText(msg);
    onNotify("success", `Copied commit message: ${msg}`);
  }

  async function handleArchiveTask(task: Task) {
    try {
      const prop = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "task",
        target_entity_id: task.id,
        operation: "delete",
        payload_json: {},
        rationale: `Superseded ${task.code} from Task Board`,
      });
      await api.approveProposal(projectId, prop.id, "Task archived");
      setSelectedTask(null);
      setArchiveTarget(null);
      onNotify("success", `${task.code} archived (audit event logged).`);
      await onRefresh();
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to archive task");
    }
  }

  async function handleRemoveDependency(dep: Dependency) {
    try {
      const prop = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "dependency",
        target_entity_id: dep.id,
        operation: "delete",
        payload_json: {},
        rationale: "Removed task dependency from Task Board",
      });
      await api.approveProposal(projectId, prop.id, "Dependency removed");
      setRemoveDepTarget(null);
      onNotify("success", "Dependency removed.");
      await onRefresh();
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to remove dependency");
    }
  }

  async function handleAddDependency(e: React.FormEvent) {
    e.preventDefault();
    const pId = predId || tasks[0]?.id;
    const sId = succId || tasks[1]?.id;
    if (!pId || !sId) {
      onNotify("error", "Create at least two tasks before adding a dependency.");
      return;
    }
    try {
      const prop = await api.createProposal(projectId, {
        proposer_type: "user",
        target_entity_type: "dependency",
        operation: "create",
        payload_json: {
          predecessor_task_id: pId,
          successor_task_id: sId,
        },
        rationale: "Task dependency added from Task Board",
      });
      await api.approveProposal(projectId, prop.id, "Dependency approved");
      onNotify("success", "Dependency added (DAG cycle check passed).");
      await onRefresh();
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Dependency rejected");
    }
  }

  return (
    <div className="stack">
      <div className="card stack">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <div className="row">
            <h3 className="card-title" style={{ margin: 0 }}>
              Kanban Task Board ({tasks.length})
            </h3>
            <span className="muted" style={{ fontSize: "0.78rem" }}>
              {tasks.filter((t) => t.status === "done").length}/{tasks.length} done •{" "}
              {tasks.reduce((s, t) => s + t.actual_hours, 0).toFixed(1)}/
              {tasks.reduce((s, t) => s + t.estimated_hours, 0).toFixed(1)}h logged
            </span>
          </div>
          <div className="row">
            <button
              type="button"
              className={`btn btn-sm ${viewMode === "board" ? "btn-primary" : ""}`}
              onClick={() => setViewMode("board")}
            >
              Board
            </button>
            <button
              type="button"
              className={`btn btn-sm ${viewMode === "phases" ? "btn-primary" : ""}`}
              onClick={() => setViewMode("phases")}
            >
              Phases
            </button>
            <div style={{ position: "relative", width: 220, maxWidth: "100%" }}>
              <Search
                size={14}
                style={{ position: "absolute", left: 10, top: 11, color: "var(--muted)" }}
              />
              <input
                className="input"
                style={{ paddingLeft: 32 }}
                placeholder="Search tasks..."
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
          </div>
        </div>
        {tasks.length > 0 && (
          <div className="progress-track">
            <div
              className="progress-fill"
              style={{
                width: `${Math.round((tasks.filter((t) => t.status === "done").length / tasks.length) * 100)}%`,
              }}
            />
          </div>
        )}

        <form onSubmit={handleProposeTask} className="row">
          <input
            className="input"
            style={{ width: 110 }}
            value={code}
            onChange={(e) => setCode(e.target.value)}
            required
            aria-label="Task code"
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
            aria-label="Estimated hours"
          />
          <input
            className="input"
            style={{ width: 150 }}
            type="date"
            value={dueDate}
            onChange={(e) => setDueDate(e.target.value)}
            title="Due date"
            aria-label="Due date"
          />
          <button className="btn btn-primary" type="submit">
            <Plus size={15} /> Add Task
          </button>
        </form>
      </div>

      {viewMode === "phases" ? (
        <div className="stack">
          {Object.entries(
            filteredTasks.reduce<Record<string, Task[]>>((acc, t) => {
              const p = t.phase || "implementation";
              acc[p] = acc[p] || [];
              acc[p].push(t);
              return acc;
            }, {})
          ).map(([phase, list]) => (
            <div key={phase} className="card stack">
              <div className="row" style={{ justifyContent: "space-between" }}>
                <strong style={{ textTransform: "capitalize" }}>{phase}</strong>
                <span className="badge">
                  {list.filter((t) => t.status === "done").length}/{list.length} done
                </span>
              </div>
              {list.map((t) => (
                <div key={t.id} className="kanban-item row" style={{ justifyContent: "space-between" }}>
                  <div className="row">
                    <span className="badge">{t.code}</span>
                    {t.requirement_id && reqById.get(t.requirement_id) && (
                      <span className="badge violet">{reqById.get(t.requirement_id)}</span>
                    )}
                    <button
                      type="button"
                      className="btn btn-ghost"
                      style={{ padding: 0, border: "none", fontWeight: 600 }}
                      onClick={() => openTaskDrawer(t)}
                    >
                      {t.title}
                    </button>
                  </div>
                  <div className="row">
                    <span className="muted" style={{ fontSize: "0.76rem" }}>
                      {t.actual_hours}/{t.estimated_hours}h
                    </span>
                    <span className={`badge ${t.status}`}>{t.status.replace("_", " ")}</span>
                  </div>
                </div>
              ))}
            </div>
          ))}
        </div>
      ) : (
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
                      <div className="row" style={{ gap: 4 }}>
                        <span className="badge">{t.code}</span>
                        {t.requirement_id && reqById.get(t.requirement_id) && (
                          <span className="badge violet">{reqById.get(t.requirement_id)}</span>
                        )}
                      </div>
                      <span className="muted" style={{ fontSize: "0.75rem" }}>
                        {t.estimated_hours}h
                      </span>
                    </div>
                    <button
                      type="button"
                      className="btn btn-ghost"
                      style={{
                        padding: 0,
                        justifyContent: "flex-start",
                        textAlign: "left",
                        fontWeight: 600,
                        fontSize: "0.88rem",
                        border: "none",
                      }}
                      onClick={() => openTaskDrawer(t)}
                    >
                      {t.title}
                    </button>
                    {t.due_date && (
                      <div className="row" style={{ gap: 6, fontSize: "0.74rem" }}>
                        <span className="muted">Due: {t.due_date}</span>
                        {t.status !== "done" && t.due_date < todayIso && (
                          <span className="badge rejected">Overdue</span>
                        )}
                      </div>
                    )}
                    <select
                      className="select"
                      style={{ padding: "5px 8px", fontSize: "0.78rem" }}
                      value={t.status}
                      aria-label={`Change status for ${t.code}`}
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
      )}

      {/* Task Dependencies (DAG Cycle-Checked) */}
      <div className="card stack">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <h3 className="card-title" style={{ margin: 0 }}>
            <GitMerge size={17} color="var(--accent)" /> Task Dependencies ({dependencies.length})
          </h3>
          {tasks.length >= 2 && (
            <button
              type="button"
              className="btn btn-sm"
              disabled={linkingPhases}
              onClick={handleAutoLinkPhases}
            >
              <GitMerge size={13} /> {linkingPhases ? "Linking..." : "Auto-Link Phases"}
            </button>
          )}
        </div>
        {tasks.length < 2 ? (
          <div className="muted">Add at least two tasks above to link predecessor dependencies.</div>
        ) : (
          <form onSubmit={handleAddDependency} className="row">
            <select
              className="select"
              style={{ flex: 1, minWidth: 180 }}
              value={predId || tasks[0]?.id || ""}
              onChange={(e) => setPredId(e.target.value)}
              aria-label="Predecessor task"
            >
              {tasks.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.code}: {t.title}
                </option>
              ))}
            </select>
            <span className="muted">must finish before</span>
            <select
              className="select"
              style={{ flex: 1, minWidth: 180 }}
              value={succId || tasks[1]?.id || ""}
              onChange={(e) => setSuccId(e.target.value)}
              aria-label="Successor task"
            >
              {tasks.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.code}: {t.title}
                </option>
              ))}
            </select>
            <button className="btn btn-primary btn-sm" type="submit">
              <Plus size={14} /> Link Dependency
            </button>
          </form>
        )}
        {dependencies.length > 0 && (
          <div className="row">
            {dependencies.map((d) => {
              const pred = taskById.get(d.predecessor_task_id);
              const succ = taskById.get(d.successor_task_id);
              return (
                <span key={d.id} className="badge violet" style={{ gap: 6 }}>
                  {pred?.code ?? "?"} → {succ?.code ?? "?"}
                  <button
                    type="button"
                    aria-label={`Remove dependency ${pred?.code ?? ""} to ${succ?.code ?? ""}`}
                    style={{
                      border: "none",
                      background: "transparent",
                      padding: 0,
                      display: "inline-flex",
                      cursor: "pointer",
                      color: "inherit",
                    }}
                    onClick={() => setRemoveDepTarget(d)}
                  >
                    <X size={12} />
                  </button>
                </span>
              );
            })}
          </div>
        )}
      </div>

      {selectedTask && (
        <div className="drawer-backdrop" onClick={() => setSelectedTask(null)}>
          <div className="drawer-panel stack" onClick={(e) => e.stopPropagation()}>
            <div className="row" style={{ justifyContent: "space-between" }}>
              <h3 style={{ margin: 0 }}>
                {selectedTask.code} — Task Details
              </h3>
              <button
                className="btn btn-ghost btn-sm"
                onClick={() => setSelectedTask(null)}
                aria-label="Close drawer"
              >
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
                <label className="muted">Description</label>
                <textarea
                  className="textarea"
                  rows={3}
                  value={editDesc}
                  onChange={(e) => setEditDesc(e.target.value)}
                />
              </div>
              <div className="row">
                <div style={{ flex: 1 }}>
                  <label className="muted">Phase</label>
                  <input
                    className="input"
                    value={editPhase}
                    onChange={(e) => setEditPhase(e.target.value)}
                  />
                </div>
                <div style={{ flex: 1 }}>
                  <label className="muted">Linked Requirement</label>
                  <select
                    className="select"
                    aria-label="Task linked requirement"
                    value={editReqId}
                    onChange={(e) => setEditReqId(e.target.value)}
                  >
                    <option value="">(None)</option>
                    {[...(context?.requirements ?? [])]
                      .sort((a, b) => a.code.localeCompare(b.code, undefined, { numeric: true }))
                      .map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.code}: {r.title}
                        </option>
                      ))}
                  </select>
                </div>
              </div>
              <div className="row">
                <div style={{ flex: 1 }}>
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
                <div style={{ flex: 1 }}>
                  <label className="muted">Actual Hours Logged</label>
                  <input
                    className="input"
                    type="number"
                    min={0}
                    step={0.5}
                    aria-label="Actual hours logged"
                    value={editActualHours}
                    onChange={(e) => setEditActualHours(Number(e.target.value))}
                  />
                </div>
                <div style={{ flex: 1 }}>
                  <label className="muted">Due Date</label>
                  <input
                    className="input"
                    type="date"
                    value={editDueDate}
                    onChange={(e) => setEditDueDate(e.target.value)}
                  />
                </div>
              </div>
              <div className="row" style={{ justifyContent: "space-between" }}>
                <span className="muted">
                  Status: <span className={`badge ${selectedTask.status}`}>{selectedTask.status}</span>
                </span>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => copyCommitMessage(selectedTask)}
                >
                  <Copy size={13} /> Copy Git Commit
                </button>
              </div>
              <div className="row" style={{ justifyContent: "space-between" }}>
                <button
                  type="button"
                  className="btn btn-danger btn-sm"
                  onClick={() => setArchiveTarget(selectedTask)}
                >
                  <Trash2 size={14} /> Archive Task
                </button>
                <button type="submit" className="btn btn-primary">
                  Save Changes
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
      <ConfirmDialog
        open={Boolean(archiveTarget)}
        title="Archive task?"
        message={
          archiveTarget
            ? `Archive/supersede task ${archiveTarget.code} (${archiveTarget.title})? This creates an audit-logged supersede event.`
            : ""
        }
        confirmLabel="Archive task"
        onCancel={() => setArchiveTarget(null)}
        onConfirm={() => archiveTarget && handleArchiveTask(archiveTarget)}
      />

      <ConfirmDialog
        open={Boolean(removeDepTarget)}
        title="Remove dependency?"
        message="Remove this task dependency edge via the proposal and audit workflow?"
        confirmLabel="Remove dependency"
        onCancel={() => setRemoveDepTarget(null)}
        onConfirm={() => removeDepTarget && handleRemoveDependency(removeDepTarget)}
      />
    </div>
  );
}
