import { useEffect, useState } from "react";
import {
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
  Sun,
  X,
} from "lucide-react";
import { GUIDANCE_MODULES, type User } from "../types/models";
import type { ThemeMode } from "../hooks/useTheme";
import { AuthScreen } from "./AuthScreen";

interface LandingPageProps {
  onAuthenticated: (user: User) => void;
  theme: ThemeMode;
  onToggleTheme: (event?: React.MouseEvent<HTMLElement>) => void;
}

const CAPABILITIES = [
  {
    icon: Bot,
    title: "AI project guidance",
    desc: "Structured assistance across all 10 SDLC stages, from requirement validation to deployment.",
  },
  {
    icon: Compass,
    title: "Deterministic planning",
    desc: "Task breakdowns, dependency graphs, and cycle-checked execution paths built for real delivery.",
  },
  {
    icon: CheckCircle2,
    title: "Proposal and approval gates",
    desc: "Every AI suggestion is staged as a proposal. Nothing mutates your project without your approval.",
  },
  {
    icon: GitBranch,
    title: "GitHub SDLC tracking",
    desc: "Links commits, branches, PRs, issues, and CI runs to task and requirement IDs to surface drift.",
  },
  {
    icon: Layers,
    title: "Structured project memory",
    desc: "Persists requirements, decisions, skills, test cases, and evidence instead of disposable chat logs.",
  },
  {
    icon: ShieldCheck,
    title: "Immutable audit trail",
    desc: "Append-only audit events and evidence-backed validation keep your project record trustworthy.",
  },
];

const WORKFLOW_STEPS = [
  {
    num: "01",
    title: "Create your project",
    desc: "Set up your workspace with domain, goals, and target deadline in seconds.",
  },
  {
    num: "02",
    title: "Capture project context",
    desc: "Record requirements, architecture decisions, and skill gaps in structured memory.",
  },
  {
    num: "03",
    title: "Review and approve proposals",
    desc: "Inspect AI-drafted changes, check dependencies, and commit updates with an audit log.",
  },
  {
    num: "04",
    title: "Track execution and drift",
    desc: "Monitor Kanban progress, test coverage, and GitHub activity from one ledger.",
  },
];

const SHOWCASE_TABS = [
  {
    id: "assistant" as const,
    label: "AI assistant",
    icon: Bot,
    title: "Guided proposals across 10 modules",
    desc: "Select a guidance module, send your prompt, and receive structured requirement, decision, or task proposals ready for review and approval.",
  },
  {
    id: "dashboard" as const,
    label: "Dashboard",
    icon: Layers,
    title: "Real-time workspace metrics",
    desc: "Check task completion percentages, validated requirements, pending approvals, and recent audit activity across your active project.",
  },
  {
    id: "proposals" as const,
    label: "Approvals",
    icon: Lock,
    title: "Proposal gate with zero silent overwrites",
    desc: "Backend validation blocks cyclic task dependencies and prevents marking requirements validated without passing test case evidence.",
  },
  {
    id: "github" as const,
    label: "GitHub tracker",
    icon: GitBranch,
    title: "Repository drift and coverage visibility",
    desc: "Maps commits, PRs, branches, and CI runs to task and requirement codes while surfacing untested requirements and unlinked code.",
  },
  {
    id: "tasks" as const,
    label: "Task board",
    icon: Kanban,
    title: "Proposal-backed Kanban execution",
    desc: "Move tasks across To Do, In Progress, Blocked, and Done. Every transition is approved and recorded in the audit trail.",
  },
];

export function LandingPage({ onAuthenticated, theme, onToggleTheme }: LandingPageProps) {
  const [showAuth, setShowAuth] = useState<"login" | "register" | null>(null);
  const [mobileNav, setMobileNav] = useState(false);
  const [activeMod, setActiveMod] = useState(1);
  const [showcaseTab, setShowcaseTab] = useState<typeof SHOWCASE_TABS[number]["id"]>("assistant");

  useEffect(() => {
    if (!showAuth) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setShowAuth(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [showAuth]);

  const selectedModule = GUIDANCE_MODULES.find((m) => m.id === activeMod)!;
  const activeShowcase = SHOWCASE_TABS.find((t) => t.id === showcaseTab)!;

  return (
    <div className="landing-root">
      {/* Sticky Architectural Navbar */}
      <div className="landing-nav-wrap">
        <header className="landing-nav">
          <div className="brand">
            <div className="brand-icon" aria-hidden="true">
              <ShieldCheck size={17} />
            </div>
            <div>
              <div>A-Z Project Assistant</div>
              <div className="brand-sub">AI SDLC workspace</div>
            </div>
          </div>

          <nav className="landing-links" aria-label="Primary navigation">
            <a href="#product">Product</a>
            <a href="#features">Features</a>
            <a href="#how-it-works">Process</a>
            <a href="#modules">Modules</a>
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
              Sign in
            </button>
            <button className="btn btn-primary" onClick={() => setShowAuth("register")}>
              Start a project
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
            <a href="#how-it-works" onClick={() => setMobileNav(false)}>Process</a>
            <a href="#modules" onClick={() => setMobileNav(false)}>Modules</a>
          </div>
        )}
      </div>

      {/* Drafting-Grid Hero Band */}
      <div className="hero-band">
        <section id="product" className="hero">
          <div>
            <div className="hero-tag">
              <ShieldCheck size={14} /> Proposal-gated AI and GitHub SDLC tracking
            </div>
            <h1 className="hero-title">
              From idea to shipped code. Every decision in one ledger.
            </h1>
            <p className="hero-subtitle">
              Plan requirements, validate dependencies, review AI-drafted proposals, and track
              GitHub activity across your entire software development lifecycle.
            </p>
            <div className="row">
              <button className="btn btn-primary btn-lg" onClick={() => setShowAuth("register")}>
                Start a project
              </button>
              <a href="#features" className="btn btn-lg">
                Explore features
              </a>
            </div>
          </div>

          {/* Architectural Blueprint Sheet Preview */}
          <div className="blueprint-sheet" aria-label="Workspace preview">
            <div className="blueprint-sheet-bar">
              <span>Workspace blueprint</span>
              <span style={{ fontFamily: "IBM Plex Mono, monospace", fontSize: "0.75rem" }}>
                REV 2.0
              </span>
            </div>

            <div className="blueprint-row">
              <div className="row" style={{ justifyContent: "space-between", marginBottom: 6 }}>
                <span className="row" style={{ gap: 6, fontSize: "0.86rem", fontWeight: 600 }}>
                  <Bot size={15} color="var(--accent)" /> AI project assistant
                </span>
                <span className="badge violet">Module 04: Design</span>
              </div>
              <div className="muted" style={{ fontSize: "0.83rem" }}>
                Drafted <code>DEC-003</code> and <code>TSK-012</code> as pending proposals for
                human review.
              </div>
            </div>

            <div className="blueprint-split">
              <div>
                <div className="stat-label">Weighted progress</div>
                <div style={{ fontFamily: "Space Grotesk, sans-serif", fontWeight: 700, fontSize: "1.45rem", margin: "4px 0 8px", fontVariantNumeric: "tabular-nums" }}>
                  68%
                </div>
                <div className="progress-track">
                  <div className="progress-fill" style={{ width: "68%" }} />
                </div>
              </div>
              <div>
                <div className="stat-label">Governance gate</div>
                <div style={{ fontFamily: "Space Grotesk, sans-serif", fontWeight: 700, fontSize: "1.15rem", margin: "6px 0 4px" }}>
                  Audit-logged
                </div>
                <div className="muted" style={{ fontSize: "0.8rem" }}>
                  No direct LLM writes to your database
                </div>
              </div>
            </div>

            <div className="blueprint-row row" style={{ justifyContent: "space-between" }}>
              <span className="row" style={{ gap: 8, fontSize: "0.84rem", fontWeight: 500 }}>
                <GitBranch size={15} color="var(--accent-2)" />
                <span>GitHub SDLC sync</span>
              </span>
              <span className="badge approved">TSK and REQ linked</span>
            </div>
          </div>
        </section>
      </div>

      {/* Joined Swiss Capabilities Matrix */}
      <section id="features" className="section">
        <div className="section-head">
          <h2>Built for real software engineering</h2>
          <p className="muted">
            Every capability is backed by structured data models, deterministic checks, and human
            approval before state changes.
          </p>
        </div>
        <div className="matrix-grid">
          {CAPABILITIES.map((cap) => {
            const Icon = cap.icon;
            return (
              <div key={cap.title} className="matrix-cell">
                <div className="matrix-icon">
                  <Icon size={17} />
                </div>
                <h3 style={{ margin: 0, fontSize: "1.02rem" }}>{cap.title}</h3>
                <p className="muted" style={{ margin: 0 }}>
                  {cap.desc}
                </p>
              </div>
            );
          })}
        </div>
      </section>

      {/* Horizontal Ruled Workflow Track */}
      <section id="how-it-works" className="section section-ruled">
        <div className="section-head">
          <h2>How it works</h2>
          <p className="muted">Four sequential steps from initial idea to tracked execution.</p>
        </div>
        <div className="steps-timeline">
          {WORKFLOW_STEPS.map((step) => (
            <div key={step.num} className="step-cell">
              <span className="step-num">Step {step.num}</span>
              <h3 style={{ margin: 0, fontSize: "1rem" }}>{step.title}</h3>
              <p className="muted" style={{ margin: 0 }}>
                {step.desc}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* Interactive Product Showcase & 10 Modules */}
      <section id="modules" className="section section-ruled">
        <div className="section-head">
          <h2>Explore the workspace and 10 guidance modules</h2>
          <p className="muted">
            Inspect each core surface and the full lifecycle module coverage.
          </p>
        </div>

        <div className="tab-strip" role="tablist" aria-label="Workspace views">
          {SHOWCASE_TABS.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                role="tab"
                aria-selected={showcaseTab === item.id}
                className={`tab-strip-btn ${showcaseTab === item.id ? "active" : ""}`}
                onClick={() => setShowcaseTab(item.id)}
              >
                <Icon size={14} /> {item.label}
              </button>
            );
          })}
        </div>
        <div className="tab-panel" role="tabpanel">
          <strong style={{ display: "block", marginBottom: 6, fontSize: "1rem" }}>
            {activeShowcase.title}
          </strong>
          <span className="muted">{activeShowcase.desc}</span>
        </div>

        <div className="modules-explorer">
          <div className="modules-grid">
            {GUIDANCE_MODULES.map((m) => (
              <button
                key={m.id}
                type="button"
                className={`module-chip ${activeMod === m.id ? "active" : ""}`}
                onClick={() => setActiveMod(m.id)}
              >
                <span className="module-chip-num">
                  {String(m.id).padStart(2, "0")}
                </span>
                <span>{m.name}</span>
              </button>
            ))}
          </div>
          <div className="module-detail">
            <span className="badge violet" style={{ alignSelf: "flex-start" }}>
              Module {selectedModule.id}
            </span>
            <h3 style={{ margin: 0, fontSize: "1.3rem" }}>{selectedModule.name}</h3>
            <p className="muted" style={{ margin: 0 }}>
              {selectedModule.desc}
            </p>
            <div>
              <button
                className="btn btn-primary"
                onClick={() => setShowAuth("register")}
              >
                Open in workspace
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Solid Cobalt Closing Band */}
      <section className="section" style={{ paddingTop: 0 }}>
        <div className="cta-band">
          <div>
            <h2>Manage every step of your build.</h2>
            <p>
              Bring requirements, planning, AI guidance, and GitHub tracking into one auditable
              workspace.
            </p>
          </div>
          <button className="btn btn-inverse btn-lg" onClick={() => setShowAuth("register")}>
            Start a project
          </button>
        </div>
      </section>

      {/* Footer */}
      <div className="landing-footer-wrap">
        <footer className="landing-footer">
          <div className="stack" style={{ gap: 8 }}>
            <div className="brand">
              <div className="brand-icon" aria-hidden="true">
                <ShieldCheck size={16} />
              </div>
              <span>A-Z Project Assistant</span>
            </div>
            <p className="muted" style={{ margin: 0, maxWidth: "40ch" }}>
              Context-aware AI guidance, deterministic SDLC planning, and proposal-gated governance.
            </p>
            <span className="muted" style={{ fontSize: "0.78rem" }}>
              © {new Date().getFullYear()} A-Z Project Assistant.
            </span>
          </div>

          <div className="stack" style={{ gap: 8 }}>
            <strong>Product</strong>
            <a href="#features" className="muted">Features</a>
            <a href="#how-it-works" className="muted">Process</a>
            <a href="#modules" className="muted">Modules</a>
          </div>

          <div className="stack" style={{ gap: 8 }}>
            <strong>Resources</strong>
            <a
              href="https://github.com/rushik-ramadasu/A-Z-project-assistant"
              target="_blank"
              rel="noreferrer"
              className="muted"
            >
              GitHub repository
            </a>
            <a href="/docs" className="muted">API documentation</a>
          </div>
        </footer>
      </div>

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
