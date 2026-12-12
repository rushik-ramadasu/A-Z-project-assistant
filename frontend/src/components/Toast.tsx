import { CheckCircle2, AlertCircle, X } from "lucide-react";

export interface ToastItem {
  id: string;
  type: "success" | "error";
  message: string;
}

interface ToastListProps {
  toasts: ToastItem[];
  onDismiss: (id: string) => void;
}

export function ToastList({ toasts, onDismiss }: ToastListProps) {
  if (toasts.length === 0) return null;
  return (
    <div className="toast-container" role="status" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} className="toast">
          {t.type === "success" ? (
            <CheckCircle2 size={16} color="var(--green)" />
          ) : (
            <AlertCircle size={16} color="var(--red)" />
          )}
          <span style={{ flex: 1 }}>{t.message}</span>
          <button
            className="btn btn-ghost btn-sm"
            style={{ padding: 2 }}
            onClick={() => onDismiss(t.id)}
            aria-label="Dismiss notification"
          >
            <X size={14} />
          </button>
        </div>
      ))}
    </div>
  );
}
