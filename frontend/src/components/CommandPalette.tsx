import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowRight, FolderKanban, Search } from "lucide-react";
import type { Project } from "../types/models";

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  projects: Project[];
  tabs: Array<{ key: string; label: string }>;
  onSelectProject: (projectId: string) => void;
  onSelectTab: (tabKey: string) => void;
}

export function CommandPalette({
  open,
  onClose,
  projects,
  tabs,
  onSelectProject,
  onSelectTab,
}: CommandPaletteProps) {
  const [query, setQuery] = useState("");
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    setTimeout(() => inputRef.current?.focus(), 20);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const items = useMemo(() => {
    const q = query.trim().toLowerCase();
    const projItems = projects
      .filter((p) => !q || p.title.toLowerCase().includes(q) || p.domain.toLowerCase().includes(q))
      .map((p) => ({
        id: `p-${p.id}`,
        group: "Projects",
        label: p.title,
        meta: p.domain,
        run: () => {
          onSelectProject(p.id);
          onClose();
        },
      }));
    const tabItems = tabs
      .filter((t) => !q || t.label.toLowerCase().includes(q))
      .map((t) => ({
        id: `t-${t.key}`,
        group: "Navigate",
        label: t.label,
        meta: "View",
        run: () => {
          onSelectTab(t.key);
          onClose();
        },
      }));
    return [...projItems, ...tabItems];
  }, [query, projects, tabs, onSelectProject, onSelectTab, onClose]);

  if (!open) return null;

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div
        className="card stack"
        style={{ width: "100%", maxWidth: 520, padding: 14, boxShadow: "var(--shadow-lg)" }}
        onClick={(e) => e.stopPropagation()}
      >
        <div style={{ position: "relative" }}>
          <Search
            size={15}
            style={{ position: "absolute", left: 11, top: 12, color: "var(--muted)" }}
          />
          <input
            ref={inputRef}
            className="input"
            style={{ paddingLeft: 34 }}
            placeholder="Jump to a project or view... (Esc to close)"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <div className="stack" style={{ maxHeight: 320, overflowY: "auto", gap: 4 }}>
          {items.length === 0 ? (
            <div className="muted" style={{ padding: 16, textAlign: "center" }}>
              No matching projects or views.
            </div>
          ) : (
            items.map((item) => (
              <button
                key={item.id}
                type="button"
                className="nav-btn"
                onClick={item.run}
                style={{ padding: "9px 12px" }}
              >
                <span className="nav-btn-left">
                  {item.group === "Projects" ? (
                    <FolderKanban size={15} color="var(--accent)" />
                  ) : (
                    <ArrowRight size={15} color="var(--muted)" />
                  )}
                  <span>{item.label}</span>
                </span>
                <span className="badge" style={{ fontSize: "0.7rem" }}>
                  {item.group}: {item.meta}
                </span>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
