# A-Z Project Assistant

**A Context-Aware AI System for End-to-End Software Project Guidance** (with a **GitHub-Backed SDLC Tracker**).

A-Z Project Assistant guides software engineering teams and B.Tech/capstone projects from initial idea validation through deployment. Unlike stateless chat assistants, it maintains a structured, audit-logged **Project Context** (`Requirement`, `Decision`, `Task`, `Dependency`, `Skill`, `Artifact`, `TestCase`, `Evidence`, `Proposal`, `AuditEvent`, plus GitHub SDLC tracking records) with strict **human-in-the-loop** governance.

---

## Key Principles & Integrity Boundaries

- **Guidance-First, Human-in-the-Loop:** All AI and GitHub-sync recommendations are staged as `Proposal` records—nothing silently overwrites authoritative project state.
- **No Direct LLM Database Writes:** The backend `ApprovalService` validates Pydantic schemas, project ownership, and domain rules (e.g., blocking cyclic task dependencies and blocking `Requirement` validation without passing `TestCase` evidence) before committing atomically with an immutable `AuditEvent`.
- **Untrusted External Data:** External docs, web pages, and GitHub PRs/issues/diffs are treated as untrusted data.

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
| 10 | **Task Mode — Independent** | Cross-module focused task execution |

---

## Tech Stack & Monorepo Layout

- **Frontend:** React 19, TypeScript, Vite, Lucide Icons (`frontend/`)
- **Backend:** Python 3.13, FastAPI, SQLAlchemy 2.0, Pydantic v2, PyJWT (`backend/`)
- **Database:** SQLite (local dev) / PostgreSQL + `pgvector` (production)
- **DevOps:** Multi-stage `Dockerfile`, `render.yaml`, `infra/docker-compose.yml`

```text
a-z-project-assistant/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # Auth, Projects, Context, Proposals, Audit REST routers
│   │   ├── core/            # Config, SQLAlchemy engine, PBKDF2 + JWT security
│   │   ├── models/          # ORM models (core context, governance, GitHub SDLC)
│   │   ├── schemas/         # Pydantic v2 validation schemas
│   │   └── services/        # ApprovalService, AuditService, ProjectService
│   └── tests/               # Pytest integration & governance tests
├── frontend/
│   └── src/
│       ├── api/             # Typed REST client
│       ├── components/      # LandingPage, Dashboard, GuidanceChat, TaskBoard, LearningResearch, SDLCTracker, ProposalsAudit
│       └── types/           # Shared TypeScript interfaces
├── infra/docker-compose.yml # PostgreSQL (pgvector) + app stack
├── Dockerfile               # Single-container production build (SPA + FastAPI)
└── render.yaml              # One-click Render Blueprint
```

---

## Local Development & Verification

### 1. Backend (FastAPI + Tests)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest -v
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
- API Docs: `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/health`

### 2. Frontend (React + Vite)
```powershell
cd frontend
npm install
npm run build
npm run dev
```
- Dev UI: `http://127.0.0.1:5173/`
- Single-URL Production Mode (after `npm run build`): `http://127.0.0.1:8000/`

---

## Deployment

### Docker Compose (PostgreSQL + `pgvector` + App)
```powershell
docker compose -f infra/docker-compose.yml up --build
```

### Render (Public HTTPS URL)
1. Push this repository to GitHub.
2. On [render.com](https://render.com), choose **New + → Blueprint** and select your repo (`render.yaml` + `Dockerfile` are configured).

---

## Stage-II Incremental Build Roadmap

- [x] **Increment 1:** Application foundation (JWT auth, Project CRUD, relational schema, React UI shell & Landing Page)
- [x] **Increment 2:** Persistent Project Context + `Proposal` / `ApprovalService` / immutable `AuditEvent` workflow
- [ ] **Increment 3:** Deterministic Planning Engine (DAG topological sort, cycle detection, feasibility, weighted scoring)
- [ ] **Increment 4:** Request Router + context-aware guidance flow
- [ ] **Increment 5:** Evidence retrieval (chunking, `pgvector`/FAISS indexing, permission-filtered RAG)
- [ ] **Increment 6:** Remaining guidance modules + live GitHub SDLC Tracker sync & drift alerts
- [ ] **Increment 7:** Evaluation harness & final documentation
