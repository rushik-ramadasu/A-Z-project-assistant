import { useState } from "react";
import { ShieldCheck } from "lucide-react";
import { api, setStoredToken } from "../api/client";
import type { User } from "../types/models";

interface AuthScreenProps {
  onAuthenticated: (user: User) => void;
}

export function AuthScreen({ onAuthenticated }: AuthScreenProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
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
    <div className="auth-wrap">
      <div className="card auth-card stack">
        <div className="brand">
          <ShieldCheck size={22} color="#818cf8" />
          <div>
            <div>A-Z Project Assistant</div>
            <div className="brand-sub">Context-Aware SDLC Guidance &amp; Governance</div>
          </div>
        </div>

        <div className="row">
          <button
            type="button"
            className={`btn ${mode === "login" ? "btn-primary" : ""}`}
            onClick={() => setMode("login")}
          >
            Sign In
          </button>
          <button
            type="button"
            className={`btn ${mode === "register" ? "btn-primary" : ""}`}
            onClick={() => setMode("register")}
          >
            Create Account
          </button>
        </div>

        {error && <div className="error-banner">{error}</div>}

        <form onSubmit={handleSubmit} className="stack">
          {mode === "register" && (
            <div>
              <label className="muted">Full Name</label>
              <input
                className="input"
                type="text"
                required
                minLength={2}
                placeholder="e.g. Rushi"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />
            </div>
          )}

          <div>
            <label className="muted">Email</label>
            <input
              className="input"
              type="email"
              required
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>

          <div>
            <label className="muted">Password</label>
            <input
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
            {loading ? "Please wait..." : mode === "login" ? "Sign In" : "Register & Continue"}
          </button>
        </form>
      </div>
    </div>
  );
}
