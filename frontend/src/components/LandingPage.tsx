import { useState } from "react";
import {
  ArrowRight,
  Bot,
  CheckCircle2,
  Database,
  GitBranch,
  Layers,
  Lock,
  ShieldCheck,
  Sparkles,
  Terminal,
} from "lucide-react";
import { GUIDANCE_MODULES } from "../types/models";
import { AuthScreen } from "./AuthScreen";
import type { User } from "../types/models";

interface LandingPageProps {
  onAuthenticated: (user: User) => void;
}

export function LandingPage({ onAuthenticated }: LandingPageProps) {
  const [showAuth, setShowAuth] = useState(false);
  const [activeMod, setActiveMod] = useState(1);

  const selectedModule = GUIDANCE_MODULES.find((m) => m.id === activeMod)!;

  return (
    <div className="landing-root">
      {/* Top Navbar */}
      <header className="landing-nav">
        <div className="brand">
          <div className="brand-icon">
            <ShieldCheck size={20} color="#fff" />
          </div>
          <div>
            <div style={{ fontSize: "1.05rem" }}>A-Z Project Assistant</div>
            <div className="brand-sub">End-to-End SDLC Guidance &amp; Governance</div>
          </div>
        </div>

        <nav className="landing-links">
          <a href="#features">Features</a>
          <a href="#modules">10 Modules</a>
          <a href="#architecture">Architecture</a>
          <a href="#governance">Safety Gate</a>
        </nav>

        <div className="row">
          <button className="btn" onClick={() => setShowAuth(true)}>
            Sign In
          </button>
          <button className="btn btn-primary" onClick={() => setShowAuth(true)}>
            Launch Workspace <ArrowRight size={15} />
          </button>
        </div>
      </header>

      {/* Hero Section */}
      <section className="hero">
        <div className="hero-content">
          <div className="hero-pill">
            <Sparkles size={14} /> Context-Aware AI • Human-in-the-Loop • GitHub SDLC Tracker
          </div>
          <h1 className="hero-title">
            Build Software Projects from <span className="gradient-text">Idea to Deployment</span>{" "}
            Without Losing Context.
          </h1>
          <p className="hero-subtitle">
            Unlike generic chat assistants that forget your architecture and silently overwrite
            plans, A-Z Project Assistant maintains a structured, audit-logged{" "}
            <strong>Project Context</strong> across all 10 SDLC stages—with deterministic planning
            and GitHub drift detection.
          </p>
          <div className="row" style={{ marginTop: 8 }}>
            <button
              className="btn btn-primary btn-lg"
              onClick={() => setShowAuth(true)}
            >
              Get Started Free <ArrowRight size={17} />
            </button>
            <a href="#modules" className="btn btn-lg">
              Explore 10 Modules
            </a>
          </div>
          <div className="hero-metrics">
            <div>
              <strong>10</strong>
              <span>Guidance Modules</span>
            </div>
            <div>
              <strong>100%</strong>
              <span>Proposal-Gated Writes</span>
            </div>
            <div>
              <strong>DAG</strong>
              <span>Deterministic Planning</span>
            </div>
            <div>
              <strong>GitHub</strong>
              <span>SDLC Drift Tracking</span>
            </div>
          </div>
        </div>

        <div className="hero-preview card">
          <div className="row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
            <span className="badge approved">Live Governance Gate</span>
            <span className="muted">FastAPI + React + PostgreSQL</span>
          </div>
          <div className="stack" style={{ gap: 10 }}>
            <div className="preview-step">
              <Bot size={18} color="#818cf8" />
              <div>
                <div style={{ fontWeight: 600, fontSize: "0.88rem" }}>
                  1. Assistant Drafts Structured Proposal
                </div>
                <div className="muted" style={{ fontSize: "0.78rem" }}>
                  Staged in <code>proposals</code> table — never mutates live state directly.
                </div>
              </div>
            </div>
            <div className="preview-step">
              <Lock size={18} color="#38bdf8" />
              <div>
                <div style={{ fontWeight: 600, fontSize: "0.88rem" }}>
                  2. Deterministic Schema &amp; Rule Validation
                </div>
                <div className="muted" style={{ fontSize: "0.78rem" }}>
                  Blocks cyclic task dependencies and unverified requirement validations.
                </div>
              </div>
            </div>
            <div className="preview-step">
              <CheckCircle2 size={18} color="#4ade80" />
              <div>
                <div style={{ fontWeight: 600, fontSize: "0.88rem" }}>
                  3. Human Approval + Immutable AuditEvent
                </div>
                <div className="muted" style={{ fontSize: "0.78rem" }}>
                  Atomic commit with before/after snapshots for full traceability.
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Core Pillars */}
      <section id="features" className="section">
        <div className="section-head">
          <h2>Why A-Z Project Assistant?</h2>
          <p className="muted">
            Built for B.Tech / engineering teams who need real SDLC rigor, not disposable chat logs.
          </p>
        </div>
        <div className="grid-3">
          <div className="card stack">
            <Database size={24} color="#818cf8" />
            <h3 style={{ margin: 0 }}>Structured Project Context</h3>
            <p className="muted" style={{ margin: 0 }}>
              Persists <code>Requirements</code>, <code>Decisions</code>, <code>Tasks</code>,{" "}
              <code>Dependencies</code>, <code>Skills</code>, <code>TestCases</code>, and{" "}
              <code>Evidence</code> separately from unapproved drafts.
            </p>
          </div>
          <div className="card stack">
            <GitBranch size={24} color="#38bdf8" />
            <h3 style={{ margin: 0 }}>GitHub-Backed SDLC Tracker</h3>
            <p className="muted" style={{ margin: 0 }}>
              Links commits, branches, PRs, issues, and CI runs to <code>TSK-xxx</code> and{" "}
              <code>REQ-xxx</code> IDs—surfacing stale branches, untested requirements, and drift.
            </p>
          </div>
          <div className="card stack">
            <Terminal size={24} color="#4ade80" />
            <h3 style={{ margin: 0 }}>Deterministic Planning Engine</h3>
            <p className="muted" style={{ margin: 0 }}>
              Computes DAG cycle detection, feasibility filtering, weighted next-step task
              scoring, learning-gap priority, and schedule-risk ratios without LLM guesswork.
            </p>
          </div>
        </div>
      </section>

      {/* 10 Modules Interactive Explorer */}
      <section id="modules" className="section">
        <div className="section-head">
          <h2>10 End-to-End Guidance Modules</h2>
          <p className="muted">
            Click any module to inspect how the assistant guides each phase of your software lifecycle.
          </p>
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
                <span className="module-num">{String(m.id).padStart(2, "0")}</span>
                <span>{m.name}</span>
              </button>
            ))}
          </div>
          <div className="module-detail">
            <span className="badge approved">Module {selectedModule.id}</span>
            <h3 style={{ margin: "10px 0 6px" }}>{selectedModule.name}</h3>
            <p className="muted" style={{ margin: "0 0 16px" }}>
              {selectedModule.desc}
            </p>
            <button className="btn btn-primary" onClick={() => setShowAuth(true)}>
              Try Module {selectedModule.id} in Workspace <ArrowRight size={15} />
            </button>
          </div>
        </div>
      </section>

      {/* Architecture & Safety */}
      <section id="architecture" className="section">
        <div id="governance" className="grid-2">
          <div className="card stack">
            <h3 className="card-title">
              <Layers size={18} color="#818cf8" /> Layered System Architecture
            </h3>
            <ul className="arch-list">
              <li>
                <strong>Presentation Layer:</strong> React + TypeScript Dashboard, Guidance Chat,
                Task &amp; Timeline Kanban, Learning &amp; Research, and Governance Audit views.
              </li>
              <li>
                <strong>Orchestration &amp; Governance:</strong> FastAPI REST APIs with JWT auth,
                project ownership checks, and proposal-gated atomic commits.
              </li>
              <li>
                <strong>Data &amp; Retrieval:</strong> PostgreSQL + <code>pgvector</code> (with
                SQLite local mode) for structured context and permission-filtered RAG.
              </li>
            </ul>
          </div>
          <div className="card stack">
            <h3 className="card-title">
              <ShieldCheck size={18} color="#4ade80" /> Strict Integrity Boundaries
            </h3>
            <ul className="arch-list">
              <li>
                <strong>Zero Direct LLM DB Writes:</strong> All AI &amp; GitHub sync updates are
                staged as proposals for explicit user approval.
              </li>
              <li>
                <strong>Untrusted Input Guard:</strong> External docs, web pages, and GitHub PRs/diffs
                are treated as untrusted data.
              </li>
              <li>
                <strong>Evidence-Backed Validation:</strong> Requirements cannot be marked{" "}
                <code>validated</code> merely from drafted tests—only passing test evidence counts.
              </li>
            </ul>
          </div>
        </div>
      </section>

      {/* How It Works */}
      <section className="section">
        <div className="section-head">
          <h2>How the End-to-End Workflow Works</h2>
          <p className="muted">
            Every recommendation is grounded in your project context and approved by you.
          </p>
        </div>
        <div className="grid-4">
          <div className="card stack">
            <span className="badge">Step 01</span>
            <strong>Initialize Project</strong>
            <div className="muted">
              Create your workspace with domain, deadline, and initial goals.
            </div>
          </div>
          <div className="card stack">
            <span className="badge">Step 02</span>
            <strong>Draft via 10 Modules</strong>
            <div className="muted">
              Use Guidance &amp; Chat or Task Mode to stage Requirements, Decisions, or Tasks.
            </div>
          </div>
          <div className="card stack">
            <span className="badge">Step 03</span>
            <strong>Validate &amp; Approve</strong>
            <div className="muted">
              Backend checks DAG cycles &amp; test rules before committing with an AuditEvent.
            </div>
          </div>
          <div className="card stack">
            <span className="badge">Step 04</span>
            <strong>Track GitHub SDLC</strong>
            <div className="muted">
              Monitor commits, PRs, CI runs, and drift alerts across your project lifecycle.
            </div>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="landing-footer">
        <div>A-Z Project Assistant — Context-Aware SDLC Guidance System</div>
        <div className="muted">Built with React, TypeScript, FastAPI, SQLAlchemy &amp; PostgreSQL</div>
      </footer>

      {/* Auth Modal */}
      {showAuth && (
        <div className="modal-backdrop" onClick={() => setShowAuth(false)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <div style={{ display: "flex", justifyContent: "flex-end", marginBottom: 8 }}>
              <button className="btn" onClick={() => setShowAuth(false)}>
                Close ✕
              </button>
            </div>
            <AuthScreen
              onAuthenticated={(u) => {
                setShowAuth(false);
                onAuthenticated(u);
              }}
            />
          </div>
        </div>
      )}
    </div>
  );
}
