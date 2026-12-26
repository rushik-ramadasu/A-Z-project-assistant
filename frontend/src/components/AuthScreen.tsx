import { useState } from "react";
import { ArrowLeft, Eye, EyeOff, KeyRound, Mail, ShieldCheck, X } from "lucide-react";
import { api, setStoredToken } from "../api/client";
import type { User } from "../types/models";

interface AuthScreenProps {
  initialMode?: "login" | "register";
  onClose?: () => void;
  onAuthenticated: (user: User) => void;
}

type AuthMode = "login" | "register" | "forgot" | "reset";

export function AuthScreen({
  initialMode = "login",
  onClose,
  onAuthenticated,
}: AuthScreenProps) {
  const [mode, setMode] = useState<AuthMode>(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [otp, setOtp] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [info, setInfo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleLoginOrRegister(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setInfo(null);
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

  async function handleSendOtp(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setInfo(null);
    setLoading(true);
    try {
      const res = await api.forgotPassword(email);
      setInfo(
        res.dev_otp
          ? `${res.message} (Dev preview code: ${res.dev_otp})`
          : res.message
      );
      setMode("reset");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send OTP");
    } finally {
      setLoading(false);
    }
  }

  async function handleResetPassword(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setInfo(null);
    setLoading(true);
    try {
      const res = await api.resetPassword(email, otp.trim(), newPassword);
      setInfo(res.message);
      setOtp("");
      setNewPassword("");
      setPassword("");
      setMode("login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reset password");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="card stack" style={{ boxShadow: "var(--shadow-panel)", borderColor: "var(--border-strong)" }}>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div className="brand">
          <div className="brand-icon">
            <ShieldCheck size={17} />
          </div>
          <div>
            <div>A-Z Project Assistant</div>
            <div className="brand-sub">
              {mode === "forgot" || mode === "reset"
                ? "Email MFA Password Recovery"
                : "Sign in to your workspace"}
            </div>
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

      {(mode === "login" || mode === "register") && (
        <div className="row">
          <button
            type="button"
            className={`btn btn-sm ${mode === "login" ? "btn-primary" : ""}`}
            style={{ flex: 1 }}
            onClick={() => {
              setMode("login");
              setError(null);
            }}
          >
            Sign In
          </button>
          <button
            type="button"
            className={`btn btn-sm ${mode === "register" ? "btn-primary" : ""}`}
            style={{ flex: 1 }}
            onClick={() => {
              setMode("register");
              setError(null);
            }}
          >
            Create Account
          </button>
        </div>
      )}

      {error && <div className="error-banner">{error}</div>}
      {info && (
        <div
          className="kanban-item"
          style={{
            borderColor: "var(--green-border)",
            background: "var(--green-soft)",
            color: "var(--green)",
            fontSize: "0.84rem",
          }}
        >
          {info}
        </div>
      )}

      {(mode === "login" || mode === "register") && (
        <form onSubmit={handleLoginOrRegister} className="stack" autoComplete="on">
          {mode === "register" && (
            <div>
              <label htmlFor="auth-name" className="muted">
                Full Name
              </label>
              <input
                id="auth-name"
                name="name"
                autoComplete="name"
                className="input"
                type="text"
                required
                minLength={2}
                placeholder="e.g. John Wick"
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
              name="email"
              autoComplete="email"
              className="input"
              type="email"
              required
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>

          <div>
            <div className="row" style={{ justifyContent: "space-between", marginBottom: 4 }}>
              <label htmlFor="auth-password" className="muted">
                Password
              </label>
              {mode === "login" && (
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  style={{ padding: "2px 4px", fontSize: "0.76rem", color: "var(--accent-hover)" }}
                  onClick={() => {
                    setError(null);
                    setInfo(null);
                    setMode("forgot");
                  }}
                >
                  Forgot password?
                </button>
              )}
            </div>
            <div style={{ position: "relative" }}>
              <input
                id="auth-password"
                name="password"
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                className="input"
                style={{ paddingRight: 40 }}
                type={showPassword ? "text" : "password"}
                required
                minLength={8}
                placeholder="Minimum 8 characters"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                style={{ position: "absolute", right: 4, top: 4, padding: 5 }}
                onClick={() => setShowPassword((v) => !v)}
                aria-label={showPassword ? "Hide password" : "Show password"}
              >
                {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
              </button>
            </div>
          </div>

          <button className="btn btn-primary" type="submit" disabled={loading}>
            {loading
              ? "Please wait..."
              : mode === "login"
              ? "Sign In to Workspace"
              : "Create Account & Continue"}
          </button>
        </form>
      )}

      {mode === "forgot" && (
        <form onSubmit={handleSendOtp} className="stack">
          <div className="muted">
            Enter your registered email address and we will send a 6-digit MFA verification code.
          </div>
          <div>
            <label htmlFor="forgot-email" className="muted">
              Registered Email
            </label>
            <input
              id="forgot-email"
              className="input"
              type="email"
              required
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <button className="btn btn-primary" type="submit" disabled={loading}>
            <Mail size={15} /> {loading ? "Sending OTP..." : "Send 6-Digit OTP"}
          </button>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => {
              setError(null);
              setMode("login");
            }}
          >
            <ArrowLeft size={14} /> Back to Sign In
          </button>
        </form>
      )}

      {mode === "reset" && (
        <form onSubmit={handleResetPassword} className="stack">
          <div>
            <label htmlFor="reset-otp" className="muted">
              6-Digit Email OTP
            </label>
            <input
              id="reset-otp"
              className="input"
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="\d{6}"
              maxLength={6}
              required
              placeholder="123456"
              value={otp}
              onChange={(e) => setOtp(e.target.value.replace(/\D/g, "").slice(0, 6))}
            />
          </div>

          <div>
            <label htmlFor="reset-new-pw" className="muted">
              New Password
            </label>
            <input
              id="reset-new-pw"
              className="input"
              type="password"
              required
              minLength={8}
              placeholder="Minimum 8 characters"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
            />
          </div>

          <button className="btn btn-primary" type="submit" disabled={loading}>
            <KeyRound size={15} /> {loading ? "Verifying & Resetting..." : "Verify OTP & Reset Password"}
          </button>

          <div className="row" style={{ justifyContent: "space-between" }}>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => {
                setError(null);
                setMode("login");
              }}
            >
              <ArrowLeft size={14} /> Back to Sign In
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => setMode("forgot")}
            >
              Resend OTP
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
