# A-Z Project Assistant

**A Context-Aware AI System for End-to-End Software Project Guidance** with a **GitHub-Backed SDLC Tracker**, **Deterministic Planning Engine**, and **Proposal-Gated Governance**.

- **Live Website:** https://a-z-project-assistant.onrender.com/
- **Repository:** https://github.com/rushik-ramadasu/A-Z-project-assistant

A-Z Project Assistant guides software engineering teams and B.Tech/capstone projects from idea validation through deployment. Unlike stateless chat assistants, it persists a structured, audit-logged **Project Context** (`Requirement`, `Decision`, `Task`, `Dependency`, `Skill`, `Artifact`, `TestCase`, `Evidence`, `Proposal`, `AuditEvent`, plus GitHub SDLC tracking records) with strict **human-in-the-loop** governance.

---

## Core Features

### 1. Linear-Inspired AI SaaS Frontend
- **Landing Page & Auth Modal:** Sticky glass navbar, hero with workspace preview, 6 capability cards, 4-step workflow, tabbed product showcase, interactive 10-module explorer, and footer.
- **Dark & Light Mode:** Midnight charcoal & electric violet theme with **Geist** / **Geist Mono** typography and a native View Transitions **circular ripple reveal** animation.
- **Workspace Views:** Collapsible sidebar with Overview Dashboard, My Projects (create/edit/delete/search/filter/sort), AI Assistant, drag-and-drop Kanban Task Board, Proposals & Approvals (detail drawer + bulk Approve All), Learning & Research (Requirements, Skills, Decisions, Test Cases with status switcher), GitHub SDLC Tracker, and read-only Audit Logs.

### 2. Proposal-Gated Governance & Security
- **No Direct LLM DB Writes:** Every AI and GitHub-sync suggestion is staged as a `Proposal`—nothing overwrites authoritative state until explicitly approved.
- **Business Rule Enforcement:** Backend `ApprovalService` blocks cyclic task dependencies and prevents marking a `Requirement` as `validated` without an accepted `passing` `TestCase`.
- **Immutable Audit Trail:** Every approved/rejected transition writes an append-only `AuditEvent` with before/after JSON snapshots.
- **Email MFA Password Reset:** Forgot password flow with 6-digit SHA-256 hashed OTP (10-min expiry, max 5 attempts, single-use) supporting **Resend HTTPS API** (`RESEND_API_KEY`) and **SMTP** (`SMTP_HOST`).

### 3. AI Guidance Agent (10 Modules)
- Routes requests across all 10 SDLC modules (including **Task Mode** intent detection) grounded in real project context **plus** synced GitHub repo signals (open issues, PRs, failing CI, drift alerts).
- Supports **Gemini** (`GEMINI_API_KEY`) and **OpenAI** (`OPENAI_API_KEY`), with an automatic deterministic **Context Engine** fallback when no LLM key is configured.
- Frames external GitHub strings as untrusted data to guard against prompt injection.

### 4. Deterministic Planning Engine
- Computes Kahn's topological sort & DAG cycle detection, feasible weighted next-step task scoring, weighted progress %, remaining hours, schedule-risk ratio, requirement-to-test coverage %, and skill-gap priority.

### 5. GitHub-Backed SDLC Tracker
- Link any public or private repository (`https://github.com/owner/repo` or `owner/repo`).
- Syncs branches, commits, pull requests, issues, and GitHub Actions CI runs, extracting `TSK-xxx` and `REQ-xxx` references automatically.
- **Import into Project:** Converts open GitHub issues into `Task` proposals, detected languages into `Skill` proposals, and the repository into an `Artifact` proposal (idempotent and human-approved).
- **Rate-Limit Resilience:** Supports server-side `GITHUB_TOKEN` (5,000 req/hr) and automatically falls back to GitHub's public `commits.atom` feed if the unauthenticated 60 req/hr REST limit is hit.
- Computes `SDLCDriftAlert`s (`untested_requirement`, `done_without_evidence`, `unlinked_code`, `ci_failure`).

---

## 10 Guidance Modules

| # | Module | Coverage |
|---|---|---|
| 1 | **Idea & Requirement Analysis** | Idea validation + structured requirements |
| 2 | **Literature Review & Research** | Literature survey, existing work, research gaps |
| 3 | **Learning & Skill Gap** | Skill-gap detection + targeted learning guidance |
| 4 | **Technology & System Design** | Tech trade-offs, architecture decisions (ADRs), UML |
| 5 | **Project Planning & Timeline** | Task breakdown, DAG dependencies, milestones |
| 6 | **Progress & Deadline Manager** | Weighted progress, schedule-risk monitoring |
| 7 | **Development & Debugging** | Implementation & debugging guidance |
| 8 | **Testing & Validation** | Test strategy, test cases, evidence-backed validation |
| 9 | **Documentation & Deployment** | Project docs, Docker, cloud deployment |
| 10 | **Task Mode — Independent** | Cross-module intelligent routing & task execution |

---

## Tech Stack & Monorepo Layout

- **Frontend:** React 19, TypeScript, Vite, Lucide Icons, Geist Typography (`frontend/`)
- **Backend:** Python 3.13, FastAPI, SQLAlchemy 2.0, Pydantic v2, PyJWT, HTTPX (`backend/`)
- **Database:** SQLite (local dev) / PostgreSQL + `pgvector` (production)
- **DevOps:** Multi-stage `Dockerfile`, `render.yaml`, `infra/docker-compose.yml`

```text
a-z-project-assistant/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # auth, projects, context, proposals, audit, github_sdlc, guidance, planning
│   │   ├── core/            # config, database, PBKDF2 + JWT security
│   │   ├── models/          # SQLAlchemy ORM (core context, governance, OTP, GitHub SDLC)
│   │   ├── schemas/         # Pydantic v2 validation schemas
│   │   └── services/        # approval, audit, project, planning_engine, guidance, github_sdlc, email
│   ├── tests/               # 9 pytest integration tests
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   └── src/
│       ├── api/             # Typed REST client
│       ├── components/      # LandingPage, AuthScreen, Dashboard, Projects, GuidanceChat, TaskBoard, LearningResearch, SDLCTracker, ProposalsAudit, AuditLogs, Toast
│       ├── hooks/           # useTheme (View Transitions circular ripple)
│       └── types/           # Shared TypeScript interfaces
├── infra/docker-compose.yml # PostgreSQL (pgvector) + app stack
├── Dockerfile               # Single-container production build (SPA + FastAPI)
└── render.yaml              # Render Blueprint
```

---

## API Endpoints Overview

| Area | Endpoints |
|---|---|
| **Auth & MFA** | `POST /api/v1/auth/register`, `POST /login`, `GET /me`, `POST /forgot-password`, `POST /reset-password` |
| **Projects** | `GET/POST /api/v1/projects`, `GET/PATCH/DELETE /api/v1/projects/{project_id}` |
| **Context & Governance** | `GET /context`, `GET/POST /proposals`, `POST /proposals/{id}/approve`, `POST /proposals/{id}/reject`, `GET /audit-events` |
| **Planning Engine** | `GET /api/v1/projects/{project_id}/planning/summary` |
| **AI Guidance Agent** | `POST /api/v1/projects/{project_id}/guidance/query` |
| **GitHub SDLC Tracker** | `GET /github`, `POST/DELETE /github/link`, `POST /github/sync`, `POST /github/import-context` |
| **Health** | `GET /health` |

---

## Environment Variables

Copy [backend/.env.example](backend/.env.example) to `backend/.env` for local dev (or set these in Render → **Environment**):

| Variable | Purpose | Required |
|---|---|---|
| `DATABASE_URL` | SQLite or PostgreSQL+`pgvector` URL | Yes |
| `JWT_SECRET_KEY` | Signing secret for JWT access tokens | Yes (prod) |
| `ENVIRONMENT` | `development` or `production` | Yes |
| `GITHUB_TOKEN` | GitHub PAT (raises REST API limit from 60 to 5,000 req/hr) | Recommended |
| `GEMINI_API_KEY` | Enables Gemini responses in AI Guidance Agent | Optional |
| `OPENAI_API_KEY` | Enables OpenAI responses in AI Guidance Agent | Optional |
| `RESEND_API_KEY` | Sends MFA OTP emails over HTTPS (recommended for Render) | Optional |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL` | Standard SMTP email delivery for MFA OTP | Optional |

---

## Local Development & Verification

### Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest -v
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
- Swagger UI: `http://127.0.0.1:8000/docs`
- Single-URL App (after frontend build): `http://127.0.0.1:8000/`

### Frontend
```powershell
cd frontend
npm install
npm run build
npm run dev
```
- Dev UI: `http://127.0.0.1:5173/`

---

## Deployment

### Docker Compose (PostgreSQL + `pgvector` + App)
```powershell
docker compose -f infra/docker-compose.yml up --build
```

### Render (Blueprint)
Push to GitHub and select **New + → Blueprint** on [render.com](https://render.com) (`render.yaml` + multi-stage `Dockerfile` serve both the React SPA and FastAPI API from one HTTPS URL).

---

## Stage-II Build Roadmap

- [x] **Increment 1:** Application foundation (JWT auth, MFA OTP reset, Project CRUD, relational schema, Linear-inspired React UI)
- [x] **Increment 2:** Persistent Project Context + `Proposal` / `ApprovalService` / immutable `AuditEvent` workflow
- [x] **Increment 3:** Deterministic Planning Engine (DAG, cycle detection, feasibility, weighted scoring, coverage, risk)
- [x] **Increment 4:** Request Router (10 modules + Task Mode) & context-aware AI Guidance Agent (`Gemini` / `OpenAI` / deterministic fallback)
- [ ] **Increment 5:** Evidence retrieval (chunking, `pgvector`/FAISS indexing, permission-filtered RAG)
- [x] **Increment 6:** GitHub-Backed SDLC Tracker (link, sync, Atom fallback, drift alerts, repo-to-proposal import)
- [ ] **Increment 7:** Evaluation harness & final capstone report
