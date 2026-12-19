import { useState } from "react";
import {
  ArrowRight,
  Bot,
  CheckCircle2,
  Compass,
  GitBranch,
  Kanban,
  Layers,
  Lock,
  Menu,
  Moon,
  ShieldCheck,
  Sparkles,
  Sun,
  Terminal,
  X,
} from "lucide-react";
import { GUIDANCE_MODULES } from "../types/models";
import type { ThemeMode } from "../hooks/useTheme";
import { AuthScreen } from "./AuthScreen";
import type { User } from "../types/models";

interface LandingPageProps {
  onAuthenticated: (user: User) => void;
  theme: ThemeMode;
  onToggleTheme: (event?: React.MouseEvent<HTMLElement>) => void;
}

const CAPABILITIES = [
  {
    icon: Bot,
    title: "AI Project Guidance",
    desc: "Structured assistance across all 10 SDLC stages—from requirement validation to deployment.",
    color: "var(--accent)",
  },
  {
    icon: Compass,
    title: "Intelligent Planning",
    desc: "Task breakdowns, dependency graphs, and cycle-checked execution paths built for real delivery.",
    color: "var(--accent-2)",
  },
  {
    icon: CheckCircle2,
    title: "Proposal & Approval Workflows",
    desc: "Every AI suggestion is staged as a Proposal—nothing mutates your project without your approval.",
    color: "var(--green)",
  },
  {
    icon: GitBranch,
    title: "GitHub SDLC Tracking",
    desc: "Links commits, branches, PRs, issues, and CI runs to task and requirement IDs to surface drift.",
    color: "var(--accent-2)",
  },
  {
    icon: Layers,
    title: "Context-Aware Assistance",
    desc: "Persists Requirements, Decisions, Skills, TestCases, and Evidence instead of disposable chat logs.",
    color: "var(--accent)",
  },
  {
    icon: ShieldCheck,
    title: "Project Governance",
    desc: "Immutable AuditEvents and evidence-backed requirement validation keep your workspace trustworthy.",
    color: "var(--amber)",
  },
];

const WORKFLOW_STEPS = [
  {
    num: "01",
    title: "Create Your Project.",
    desc: "Set up your workspace with domain, goals, and target deadline in seconds.",
  },
  {
    num: "02",
    title: "Let AI Understand Your Context.",
    desc: "Capture requirements, architecture decisions, and skill gaps in structured project memory.",
  },
  {
    num: "03",
    title: "Plan and Approve Your Work.",
    desc: "Review AI-drafted proposals, validate dependencies, and commit changes with an audit trail.",
  },
  {
    num: "04",
    title: "Track Development and Progress.",
    desc: "Monitor Kanban execution, test coverage, and GitHub SDLC activity from one workspace.",
  },
];

export function LandingPage({ onAuthenticated, theme, onToggleTheme }: LandingPageProps) {
  const [showAuth, setShowAuth] = useState<"login" | "register" | null>(null);
  const [mobileNav, setMobileNav] = useState(false);
  const [activeMod, setActiveMod] = useState(1);
  const [showcaseTab, setShowcaseTab] = useState<"assistant" | "dashboard" | "proposals" | "github" | "tasks">("assistant");

  const selectedModule = GUIDANCE_MODULES.find((m) => m.id === activeMod)!;

  return (
    <div className="landing-root">
      {/* Sticky Glass Navigation */}
      <div className="landing-nav-wrap">
        <header className="landing-nav">
          <div className="brand">
            <div className="brand-icon">
              <ShieldCheck size={19} color="#fff" />
            </div>
            <div>
              <div>A-Z Project Assistant</div>
              <div className="brand-sub">AI SDLC Workspace</div>
            </div>
          </div>

          <nav className="landing-links" aria-label="Primary navigation">
            <a href="#product">Product</a>
            <a href="#features">Features</a>
            <a href="#how-it-works">How It Works</a>
            <a href="#about">About</a>
          </nav>

          <div className="row">
            <button
              className="btn btn-ghost btn-sm"
              onClick={(e) => onToggleTheme(e)}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
              title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
            >
              {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
            </button>
            <button className="btn btn-ghost" onClick={() => setShowAuth("login")}>
              Sign In
            </button>
            <button className="btn btn-primary" onClick={() => setShowAuth("register")}>
              Get Started <ArrowRight size={15} />
            </button>
            <button
              className="btn btn-ghost mobile-menu-btn"
              onClick={() => setMobileNav((v) => !v)}
              aria-label="Toggle navigation menu"
            >
              {mobileNav ? <X size={18} /> : <Menu size={18} />}
            </button>
          </div>
        </header>

        {mobileNav && (
          <div
            className="stack"
            style={{
              padding: "12px 24px 18px",
              borderTop: "1px solid var(--border)",
            }}
          >
            <a href="#product" onClick={() => setMobileNav(false)}>Product</a>
            <a href="#features" onClick={() => setMobileNav(false)}>Features</a>
            <a href="#how-it-works" onClick={() => setMobileNav(false)}>How It Works</a>
            <a href="#about" onClick={() => setMobileNav(false)}>About</a>
          </div>
        )}
      </div>

      {/* Hero Section */}
      <section id="product" className="hero">
        <div>
          <div className="hero-pill">
            <Sparkles size={13} /> Human-in-the-Loop AI • GitHub SDLC Tracker
          </div>
          <h1 className="hero-title">
            From Idea to Execution. Your Entire Project,{" "}
            <span className="gradient-text">Intelligently Managed.</span>
          </h1>
          <p className="hero-subtitle">
            Meet your AI-powered project companion. Plan smarter, organize better, track
            development, and manage your entire software development lifecycle from one intelligent
            workspace.
          </p>
          <div className="row">
            <button className="btn btn-primary btn-lg" onClick={() => setShowAuth("register")}>
              Get Started <ArrowRight size={16} />
            </button>
            <a href="#features" className="btn btn-lg">
              Explore Features
            </a>
          </div>
        </div>

        {/* Interactive Workspace Preview */}
        <div className="card" style={{ padding: 18 }}>
          <div className="row" style={{ justifyContent: "space-between", marginBottom: 14 }}>
            <div className="row" style={{ gap: 6 }}>
              <span className="badge approved">Workspace Preview</span>
              <span className="badge">Proposal-Gated</span>
            </div>
            <span className="muted" style={{ fontSize: "0.75rem" }}>
              FastAPI • React • PostgreSQL
            </span>
          </div>

          <div className="stack" style={{ gap: 10 }}>
            <div className="kanban-item">
              <div className="row" style={{ justifyContent: "space-between", marginBottom: 6 }}>
                <span className="row" style={{ gap: 6, fontSize: "0.84rem", fontWeight: 600 }}>
                  <Bot size={15} color="var(--accent)" /> AI Project Assistant
                </span>
                <span className="badge violet">Module 04 • Design</span>
              </div>
              <div className="muted" style={{ fontSize: "0.8rem" }}>
                Drafted <code>DEC-003</code> &amp; <code>TSK-012</code> as pending Proposals for
                review.
              </div>
            </div>

            <div className="grid-2" style={{ gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <div className="kanban-item">
                <div className="stat-label">Project Progress</div>
                <div style={{ fontWeight: 700, fontSize: "1.1rem", margin: "4px 0" }}>
                  Milestone Tracking
                </div>
                <div className="progress-track">
                  <div className="progress-fill" style={{ width: "68%" }} />
                </div>
              </div>
              <div className="kanban-item">
                <div className="stat-label">Governance Gate</div>
                <div style={{ fontWeight: 700, fontSize: "1.1rem", margin: "4px 0" }}>
                  Audit-Logged
                </div>
                <div className="muted" style={{ fontSize: "0.75rem" }}>
                  Zero direct LLM DB writes
                </div>
              </div>
            </div>

            <div className="kanban-item row" style={{ justifyContent: "space-between" }}>
              <span className="row" style={{ gap: 8, fontSize: "0.82rem" }}>
                <GitBranch size={15} color="var(--accent-2)" />
                <span>GitHub SDLC Activity</span>
              </span>
              <span className="badge">TSK / REQ Ref Linking</span>
            </div>
          </div>
        </div>
      </section>

      {/* Trusted Capabilities */}
      <section id="features" className="section">
        <div className="section-head">
          <h2>Built for Real Software Engineering</h2>
          <p className="muted">
            Every capability is backed by structured data models, deterministic checks, and human
            approval.
          </p>
        </div>
        <div className="grid-3">
          {CAPABILITIES.map((cap) => {
            const Icon = cap.icon;
            return (
              <div key={cap.title} className="card card-interactive stack">
                <div
                  style={{
                    width: 38,
                    height: 38,
                    borderRadius: 10,
                    background: "var(--surface-2)",
                    border: "1px solid var(--border)",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                  }}
                >
                  <Icon size={19} color={cap.color} />
                </div>
                <h3 style={{ margin: 0, fontSize: "1rem" }}>{cap.title}</h3>
                <p className="muted" style={{ margin: 0 }}>
                  {cap.desc}
                </p>
              </div>
            );
          })}
        </div>
      </section>

      {/* How It Works */}
      <section id="how-it-works" className="section">
        <div className="section-head">
          <h2>How It Works</h2>
          <p className="muted">Four structured steps from initial idea to tracked execution.</p>
        </div>
        <div className="steps-timeline">
          {WORKFLOW_STEPS.map((step) => (
            <div key={step.num} className="card card-interactive stack">
              <span className="badge violet" style={{ alignSelf: "flex-start" }}>
                Step {step.num}
              </span>
              <h3 style={{ margin: 0, fontSize: "1rem" }}>{step.title}</h3>
              <p className="muted" style={{ margin: 0 }}>
                {step.desc}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* Interactive Product Showcase & 10 Modules */}
      <section className="section">
        <div className="section-head">
          <h2>Explore the Workspace &amp; 10 Guidance Modules</h2>
          <p className="muted">
            Inspect the core workspace surfaces and the 10-module lifecycle coverage.
          </p>
        </div>

        <div className="card stack" style={{ marginBottom: 20 }}>
          <div className="row">
            {[
              { id: "assistant", label: "AI Assistant", icon: Bot },
              { id: "dashboard", label: "Project Dashboard", icon: Layers },
              { id: "proposals", label: "Proposal Approval", icon: Lock },
              { id: "github", label: "GitHub Tracking", icon: GitBranch },
              { id: "tasks", label: "Task Management", icon: Kanban },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  className={`btn btn-sm ${showcaseTab === item.id ? "btn-primary" : ""}`}
                  onClick={() => setShowcaseTab(item.id as typeof showcaseTab)}
                >
                  <Icon size={14} /> {item.label}
                </button>
              );
            })}
          </div>

          <div className="kanban-item">
            {showcaseTab === "assistant" && (
              <div className="stack">
                <strong>AI Assistant — 10-Module Guided Proposals</strong>
                <span className="muted">
                  Select a guidance module, send your prompt, and receive structured Requirement,
                  Decision, or Task proposals ready for one-click approval.
                </span>
              </div>
            )}
            {showcaseTab === "dashboard" && (
              <div className="stack">
                <strong>Project Dashboard — Real-Time Workspace Metrics</strong>
                <span className="muted">
                  View live task completion percentages, validated requirements, pending approvals,
                  and recent immutable audit activity across your active project.
                </span>
              </div>
            )}
            {showcaseTab === "proposals" && (
              <div className="stack">
                <strong>Proposal &amp; Approval Gate — Zero Silent Overwrites</strong>
                <span className="muted">
                  Backend validation blocks cyclic task dependencies and prevents marking
                  requirements validated without passing test case evidence.
                </span>
              </div>
            )}
            {showcaseTab === "github" && (
              <div className="stack">
                <strong>GitHub SDLC Tracker — Drift &amp; Coverage Visibility</strong>
                <span className="muted">
                  Maps commits, PRs, branches, and CI runs to <code>TSK-xxx</code> and{" "}
                  <code>REQ-xxx</code> codes while surfacing untested requirements.
                </span>
              </div>
            )}
            {showcaseTab === "tasks" && (
              <div className="stack">
                <strong>Task Board — Proposal-Backed Kanban Execution</strong>
                <span className="muted">
                  Move tasks across To Do, In Progress, Blocked, and Done—every transition is
                  approved and recorded in the audit log.
                </span>
              </div>
            )}
          </div>
        </div>

        <div className="modules-explorer card">
          <div className="modules-grid">
            {GUIDANCE_MODULES.map((m) => (
              <button
                key={m.id}
                type="button"
                className={`module-chip ${activeMod === m.id ? "active" : ""}`}
                onClick={() => setActiveMod(m.id)}
              >
                <span style={{ color: "var(--accent)", fontWeight: 700, fontSize: "0.75rem" }}>
                  {String(m.id).padStart(2, "0")}
                </span>
                <span>{m.name}</span>
              </button>
            ))}
          </div>
          <div className="kanban-item stack" style={{ justifyContent: "center" }}>
            <span className="badge approved" style={{ alignSelf: "flex-start" }}>
              Module {selectedModule.id}
            </span>
            <h3 style={{ margin: 0 }}>{selectedModule.name}</h3>
            <p className="muted" style={{ margin: 0 }}>
              {selectedModule.desc}
            </p>
            <button
              className="btn btn-primary"
              style={{ alignSelf: "flex-start" }}
              onClick={() => setShowAuth("register")}
            >
              Open in Workspace <ArrowRight size={15} />
            </button>
          </div>
        </div>
      </section>

      {/* Final CTA */}
      <section id="about" className="section">
        <div
          className="card stack"
          style={{
            textAlign: "center",
            alignItems: "center",
            padding: "44px 24px",
            background:
              "radial-gradient(circle at 50% 0%, var(--accent-soft), transparent 70%), var(--surface)",
          }}
        >
          <Terminal size={28} color="var(--accent)" />
          <h2 style={{ margin: 0, fontSize: "1.9rem", letterSpacing: "-0.02em" }}>
            Build Better Software. Manage Every Step.
          </h2>
          <p className="muted" style={{ maxWidth: 520, margin: 0 }}>
            Bring your entire software development journey into one intelligent workspace.
          </p>
          <button className="btn btn-primary btn-lg" onClick={() => setShowAuth("register")}>
            Get Started <ArrowRight size={16} />
          </button>
        </div>
      </section>

      {/* Footer */}
      <footer className="landing-footer">
        <div className="stack" style={{ gap: 6 }}>
          <div className="brand">
            <ShieldCheck size={18} color="var(--accent)" />
            <span>A-Z Project Assistant</span>
          </div>
          <p className="muted" style={{ margin: 0 }}>
            Context-aware AI guidance, deterministic SDLC planning, and proposal-gated governance.
          </p>
          <span className="muted" style={{ fontSize: "0.75rem" }}>
            © {new Date().getFullYear()} A-Z Project Assistant.
          </span>
        </div>

        <div className="stack" style={{ gap: 6 }}>
          <strong>Product</strong>
          <a href="#features" className="muted">Features</a>
          <a href="#how-it-works" className="muted">How It Works</a>
          <a href="#product" className="muted">Workspace Preview</a>
        </div>

        <div className="stack" style={{ gap: 6 }}>
          <strong>Resources</strong>
          <a
            href="https://github.com/rushik-ramadasu/A-Z-project-assistant"
            target="_blank"
            rel="noreferrer"
            className="muted"
          >
            GitHub Repository
          </a>
          <a href="/docs" className="muted">API Documentation</a>
        </div>
      </footer>

      {/* Auth Modal */}
      {showAuth && (
        <div className="modal-backdrop" onClick={() => setShowAuth(null)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <AuthScreen
              initialMode={showAuth}
              onClose={() => setShowAuth(null)}
              onAuthenticated={(u) => {
                setShowAuth(null);
                onAuthenticated(u);
              }}
            />
          </div>
        </div>
      )}
    </div>
  );
}
