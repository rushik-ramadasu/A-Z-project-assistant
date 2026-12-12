import { useState } from "react";
import { ShieldCheck, X } from "lucide-react";
import { api, setStoredToken } from "../api/client";
import type { User } from "../types/models";

interface AuthScreenProps {
  initialMode?: "login" | "register";
  onClose?: () => void;
  onAuthenticated: (user: User) => void;
}

export function AuthScreen({
  initialMode = "login",
  onClose,
  onAuthenticated,
}: AuthScreenProps) {
  const [mode, setMode] = useState<"login" | "register">(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res =
        mode === "login"
          ? await api.login(email, password)
          : await api.register(email, password, fullName);
      setStoredToken(res.access_token);
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="card stack" style={{ boxShadow: "var(--shadow-lg)" }}>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div className="brand">
          <div className="brand-icon">
            <ShieldCheck size={18} color="#fff" />
          </div>
          <div>
            <div>A-Z Project Assistant</div>
            <div className="brand-sub">Sign in to your workspace</div>
          </div>
        </div>
        {onClose && (
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={onClose}
            aria-label="Close modal"
          >
            <X size={16} />
          </button>
        )}
      </div>

      <div className="row">
        <button
          type="button"
          className={`btn btn-sm ${mode === "login" ? "btn-primary" : ""}`}
          style={{ flex: 1 }}
          onClick={() => setMode("login")}
        >
          Sign In
        </button>
        <button
          type="button"
          className={`btn btn-sm ${mode === "register" ? "btn-primary" : ""}`}
          style={{ flex: 1 }}
          onClick={() => setMode("register")}
        >
          Create Account
        </button>
      </div>

      {error && <div className="error-banner">{error}</div>}

      <form onSubmit={handleSubmit} className="stack">
        {mode === "register" && (
          <div>
            <label htmlFor="auth-name" className="muted">
              Full Name
            </label>
            <input
              id="auth-name"
              className="input"
              type="text"
              required
              minLength={2}
              placeholder="e.g. Rushik Ramadasu"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
            />
          </div>
        )}

        <div>
          <label htmlFor="auth-email" className="muted">
            Email
          </label>
          <input
            id="auth-email"
            className="input"
            type="email"
            required
            placeholder="you@example.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>

        <div>
          <label htmlFor="auth-password" className="muted">
            Password
          </label>
          <input
            id="auth-password"
            className="input"
            type="password"
            required
            minLength={8}
            placeholder="Minimum 8 characters"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>

        <button className="btn btn-primary" type="submit" disabled={loading}>
          {loading
            ? "Please wait..."
            : mode === "login"
            ? "Sign In to Workspace"
            : "Create Account & Continue"}
        </button>
      </form>
    </div>
  );
}
