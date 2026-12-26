import base64
from collections import OrderedDict
import json
import re
from threading import Lock
from typing import Any

from fastapi import HTTPException, status
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.context import Artifact, Decision, Requirement, Skill, Task
from app.models.enums import (
    ActorType,
    ArtifactType,
    ProposalOperation,
    ProposalStatus,
    ProposerType,
    TargetEntityType,
)
from app.models.governance import Proposal
from app.models.project import Project
from app.models.user import User
from app.services.audit_service import record_audit_event


def _sanitize_label(text: str, max_len: int = 44) -> str:
    """Make text safe for Mermaid quoted labels."""
    clean = re.sub(r'["`<>\\{}\[\]\n\r]+', " ", text or "").strip()
    clean = re.sub(r"\s+", " ", clean)
    return (clean[:max_len] + "...") if len(clean) > max_len else clean


def _has_any_keyword(text: str, keywords: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(k)}\b", text) for k in keywords)


def _detect_domain(idea: str) -> dict[str, Any]:
    lowered = idea.lower()
    if _has_any_keyword(lowered, ("ecommerce", "e-commerce", "shop", "store", "marketplace", "cart", "checkout")):
        return {
            "key": "ecommerce",
            "label": "E-Commerce Platform",
            "entities": ("User", "Product", "CartItem", "Order", "Payment"),
            "backend": "FastAPI (Python) or Node/Express",
            "frontend": "React + TypeScript + Vite",
            "database": "PostgreSQL (ACID orders & inventory)",
            "extra_service": "Payment Gateway + Redis Cache",
            "skills": [("React & TypeScript", 2, 4), ("FastAPI REST Design", 2, 4), ("PostgreSQL Transactions", 1, 4), ("Payment Security", 1, 3)],
            "domain_req": "Product catalog, shopping cart, and checkout order flow",
            "seq_action": "Add item to cart & checkout",
            "seq_service": "Order & Payment Service",
        }
    if _has_any_keyword(lowered, ("health", "hospital", "doctor", "patient", "clinic", "medical", "appointment", "prescription")):
        return {
            "key": "healthcare",
            "label": "Healthcare Management System",
            "entities": ("Patient", "Doctor", "Appointment", "Prescription", "AuditLog"),
            "backend": "FastAPI (Python) with strict RBAC",
            "frontend": "React + TypeScript (accessible UI)",
            "database": "PostgreSQL (encrypted PII & audit logs)",
            "extra_service": "Email/SMS Reminder Worker + RBAC",
            "skills": [("FastAPI RBAC Security", 2, 4), ("PostgreSQL Schema Design", 2, 4), ("Privacy & Compliance", 1, 3), ("React Forms & A11y", 2, 4)],
            "domain_req": "Appointment booking, patient records, and role-gated access",
            "seq_action": "Book doctor appointment",
            "seq_service": "Appointment & EHR Service",
        }
    if _has_any_keyword(lowered, ("finance", "fintech", "expense", "budget", "bank", "invoice", "wallet", "stock")):
        return {
            "key": "fintech",
            "label": "FinTech / Expense Analytics App",
            "entities": ("User", "Account", "Transaction", "Budget", "Alert"),
            "backend": "FastAPI (Python) with Decimal precision",
            "frontend": "React + TypeScript (charts & reports)",
            "database": "PostgreSQL (double-entry ledger)",
            "extra_service": "CSV/PDF Exporter + Alert Scheduler",
            "skills": [("PostgreSQL Ledger Design", 1, 4), ("FastAPI Security", 2, 4), ("Data Visualization", 2, 4), ("Automated Testing", 2, 4)],
            "domain_req": "Account tracking, categorized transactions, and budget alerts",
            "seq_action": "Record transaction & check budget",
            "seq_service": "Ledger & Budget Service",
        }
    if _has_any_keyword(lowered, ("food", "delivery", "restaurant", "courier", "logistics", "tracking", "driver")):
        return {
            "key": "delivery",
            "label": "Delivery & Logistics Platform",
            "entities": ("Customer", "Vendor", "Order", "Courier", "Shipment"),
            "backend": "FastAPI + WebSockets",
            "frontend": "React + TypeScript (live tracking UI)",
            "database": "PostgreSQL + PostGIS",
            "extra_service": "Maps/Routing API + Push Notifications",
            "skills": [("REST & WebSockets", 2, 4), ("PostgreSQL Geospatial", 1, 3), ("Order State Machines", 2, 4), ("React Real-Time UI", 2, 4)],
            "domain_req": "Order dispatch, courier assignment, and live delivery status",
            "seq_action": "Place order & track courier",
            "seq_service": "Dispatch & Tracking Service",
        }
    if _has_any_keyword(lowered, ("ai", "ml", "rag", "chatbot", "llm", "assistant", "prediction", "predict", "nlp", "recommendation", "intent", "churn")):
        return {
            "key": "ai_ml",
            "label": "AI / ML Powered Application",
            "entities": ("User", "Dataset", "ModelRun", "Prediction", "Feedback"),
            "backend": "Python + FastAPI (async inference API)",
            "frontend": "React + TypeScript (interactive dashboard)",
            "database": "PostgreSQL + pgvector (records & embeddings)",
            "extra_service": "LLM / ML Inference Pipeline",
            "skills": [("Python & FastAPI", 2, 4), ("ML / Prompt Engineering", 2, 4), ("Vector Retrieval (pgvector)", 1, 4), ("Model Evaluation Metrics", 1, 3)],
            "domain_req": "AI/ML inference endpoint with input validation and feedback logging",
            "seq_action": "Submit data for prediction",
            "seq_service": "ML / AI Inference Service",
        }
    if _has_any_keyword(lowered, ("chat", "social", "message", "messaging", "community", "forum", "feed", "channel")):
        return {
            "key": "social",
            "label": "Social / Real-Time Messaging App",
            "entities": ("User", "Conversation", "Message", "Reaction", "Notification"),
            "backend": "FastAPI + WebSockets",
            "frontend": "React + TypeScript (real-time UI)",
            "database": "PostgreSQL + Redis Pub/Sub",
            "extra_service": "Media Storage + Moderation Queue",
            "skills": [("WebSockets & Async IO", 1, 4), ("React State Management", 2, 4), ("PostgreSQL Indexing", 2, 4), ("Auth & Rate Limiting", 1, 3)],
            "domain_req": "Real-time messaging, thread history, and notification delivery",
            "seq_action": "Send message to channel",
            "seq_service": "WebSocket Messaging Service",
        }
    if _has_any_keyword(lowered, ("edu", "edtech", "lms", "course", "student", "quiz", "exam", "learning")):
        return {
            "key": "edtech",
            "label": "EdTech / Learning Platform",
            "entities": ("User", "Course", "Lesson", "Quiz", "Progress"),
            "backend": "FastAPI (Python)",
            "frontend": "React + TypeScript",
            "database": "PostgreSQL",
            "extra_service": "Content Storage + Analytics Engine",
            "skills": [("React Component Design", 2, 4), ("FastAPI CRUD & Auth", 2, 4), ("SQL Analytics Queries", 1, 3), ("Automated Testing", 1, 3)],
            "domain_req": "Course enrollment, lesson progress tracking, and quiz evaluation",
            "seq_action": "Submit quiz & update progress",
            "seq_service": "Course & Grading Service",
        }
    return {
        "key": "saas",
        "label": "Full-Stack Software Platform",
        "entities": ("User", "Workspace", "Item", "Activity", "AuditEvent"),
        "backend": "FastAPI (Python) + SQLAlchemy 2.0",
        "frontend": "React + TypeScript + Vite",
        "database": "PostgreSQL (with Alembic migrations)",
        "extra_service": "GitHub Actions CI + Docker",
        "skills": [("React & TypeScript", 2, 4), ("FastAPI & Pydantic", 2, 4), ("PostgreSQL & Alembic", 1, 4), ("Docker & Deployment", 1, 3)],
        "domain_req": "Core workspace workflows with search, filtering, and CRUD",
        "seq_action": "Create & update workspace item",
        "seq_service": "Core Domain Service",
    }


def _build_diagrams(project_title: str, domain: dict[str, Any], short_idea: str) -> dict[str, str]:
    safe_title = _sanitize_label(domain["label"], 32)
    e1, e2, e3, e4, e5 = domain["entities"]
    extra = _sanitize_label(domain["extra_service"], 36)
    seq_svc = _sanitize_label(domain.get("seq_service", "Domain Service"), 28)
    seq_action = _sanitize_label(domain.get("seq_action", "Execute core workflow"), 34)

    architecture = "\n".join(
        [
            "flowchart LR",
            '    U["User / Client"] --> FE["Frontend: React + TS"]',
            '    FE --> API["Backend API: FastAPI"]',
            '    API --> AUTH["Auth & RBAC Layer"]',
            f'    API --> SVC["{seq_svc}"]',
            '    SVC --> DB[("PostgreSQL Database")]',
            f'    SVC --> EXT["{extra}"]',
            '    EXT -.-> LOG["Audit & Monitoring"]',
            "    API -.-> LOG",
        ]
    )

    er = "\n".join(
        [
            "erDiagram",
            f"    {e1} ||--o{{ {e2} : owns",
            f"    {e2} ||--o{{ {e3} : contains",
            f"    {e3} ||--o{{ {e4} : generates",
            f"    {e1} ||--o{{ {e5} : triggers",
            f"    {e1} {{",
            "        string id PK",
            "        string email UK",
            "        string role",
            "        datetime created_at",
            "    }",
            f"    {e2} {{",
            "        string id PK",
            "        string title",
            "        string status",
            "    }",
            f"    {e3} {{",
            "        string id PK",
            "        string summary",
            "        datetime updated_at",
            "    }",
        ]
    )

    lifecycle = "\n".join(
        [
            "flowchart TD",
            f'    S(["Idea: {_sanitize_label(short_idea, 36)}"]) --> R["1. Requirements & Scope"]',
            '    R --> D["2. Architecture & DB Design"]',
            '    D --> P["3. Task Breakdown & DAG Plan"]',
            '    P --> I["4. Iterative Implementation"]',
            '    I --> T["5. Automated Testing & QA"]',
            '    T --> G{"All Tests Passing?"}',
            '    G -- "No" --> I',
            '    G -- "Yes" --> DEP["6. Docker Build & Cloud Deploy"]',
            '    DEP --> M["7. Monitoring & Feedback Loop"]',
        ]
    )

    sequence = "\n".join(
        [
            "sequenceDiagram",
            "    actor User",
            "    participant UI as React Frontend",
            "    participant API as FastAPI Backend",
            "    participant DB as PostgreSQL",
            f"    User->>UI: {seq_action}",
            "    UI->>API: HTTPS Request + Bearer JWT",
            f"    API->>API: Validate schema & call {seq_svc}",
            "    API->>DB: Query / Transactional Commit",
            "    DB-->>API: Persisted Record",
            "    API-->>UI: Typed JSON Response",
            "    UI-->>User: Updated UI + Confirmation",
        ]
    )

    class_diagram = "\n".join(
        [
            "classDiagram",
            f"    class {e1} {{",
            "        +String id",
            "        +String email",
            "        +String role",
            "        +login()",
            "    }",
            f"    class {e2} {{",
            "        +String id",
            "        +String title",
            "        +String status",
            "        +updateStatus()",
            "    }",
            f"    class {e3} {{",
            "        +String id",
            "        +String summary",
            "        +validate()",
            "    }",
            f"    class {e4} {{",
            "        +String id",
            "        +DateTime createdAt",
            "        +export()",
            "    }",
            f'    {e1} "1" --> "*" {e2} : manages',
            f'    {e2} "1" --> "*" {e3} : contains',
            f'    {e3} "1" --> "*" {e4} : produces',
        ]
    )

    use_case = "\n".join(
        [
            "flowchart LR",
            '    ActorUser(["Primary User"])',
            '    ActorAdmin(["Owner / Admin"])',
            '    subgraph SYS["' + safe_title + ' Use Cases"]',
            '        UC1(["Register & Sign In"])',
            '        UC2(["' + _sanitize_label(domain["domain_req"], 34) + '"])',
            '        UC3(["Search & Filter Records"])',
            '        UC4(["Review Status & Progress"])',
            '        UC5(["Manage Team Permissions"])',
            '        UC6(["Inspect Audit Logs"])',
            "    end",
            "    ActorUser --> UC1",
            "    ActorUser --> UC2",
            "    ActorUser --> UC3",
            "    ActorUser --> UC4",
            "    ActorAdmin --> UC5",
            "    ActorAdmin --> UC6",
            "    ActorAdmin --> UC4",
        ]
    )

    return {
        "architecture": architecture,
        "class_diagram": class_diagram,
        "use_case": use_case,
        "er_diagram": er,
        "sequence": sequence,
        "lifecycle": lifecycle,
    }


_SVG_CACHE_MAX = 64
_svg_cache: OrderedDict[str, dict[str, str]] = OrderedDict()
_svg_cache_lock = Lock()


def _sanitize_svg(svg: str) -> str:
    """Strip active script tags/embeds and inline event handlers while keeping Mermaid foreignObject labels."""
    cleaned = re.sub(r"<script\b[^>]*>.*?</script>", "", svg, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<(iframe|object|embed|applet)\b[^>]*>.*?</\1>", "", cleaned, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<(iframe|object|embed|applet|link)\b[^>]*/?>", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+on[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"javascript\s*:", "", cleaned, flags=re.IGNORECASE)
    return cleaned


def render_diagram_via_public_api(code: str) -> dict[str, str]:
    """Fetch rendered SVG from public diagram APIs (Kroki.io, then mermaid.ink).

    Caches only successful SVG responses so transient outages do not stick.
    """
    with _svg_cache_lock:
        cached = _svg_cache.get(code)
        if cached is not None:
            _svg_cache.move_to_end(code)
            return cached

    # 1. Kroki.io (POST raw Mermaid text -> SVG)
    try:
        resp = httpx.post(
            "https://kroki.io/mermaid/svg",
            content=code.encode("utf-8"),
            headers={"Content-Type": "text/plain", "User-Agent": "A-Z-Project-Assistant/1.0"},
            timeout=12.0,
        )
        if resp.status_code == 200 and "<svg" in resp.text:
            result = {"svg": _sanitize_svg(resp.text), "source": "kroki.io"}
            with _svg_cache_lock:
                _svg_cache[code] = result
                _svg_cache.move_to_end(code)
                while len(_svg_cache) > _SVG_CACHE_MAX:
                    _svg_cache.popitem(last=False)
            return result
    except Exception:
        pass

    # 2. mermaid.ink (GET base64url encoded Mermaid -> SVG)
    try:
        encoded = base64.urlsafe_b64encode(code.encode("utf-8")).decode("ascii")
        resp = httpx.get(
            f"https://mermaid.ink/svg/{encoded}",
            headers={"User-Agent": "A-Z-Project-Assistant/1.0"},
            timeout=12.0,
        )
        if resp.status_code == 200 and "<svg" in resp.text:
            result = {"svg": _sanitize_svg(resp.text), "source": "mermaid.ink"}
            with _svg_cache_lock:
                _svg_cache[code] = result
                _svg_cache.move_to_end(code)
                while len(_svg_cache) > _SVG_CACHE_MAX:
                    _svg_cache.popitem(last=False)
            return result
    except Exception:
        pass

    return {"svg": "", "source": "fallback_local"}


def _build_deterministic_blueprint(
    project: Project,
    idea: str,
    target_users: str,
    preferred_stack: str,
) -> dict[str, Any]:
    domain = _detect_domain(idea)
    short_idea = idea.strip().splitlines()[0][:120]
    summary = (
        f"{domain['label']} designed for {target_users or 'end users'}. "
        f"Addresses: {short_idea}."
    )

    stack = [
        {"layer": "Frontend", "choice": preferred_stack or domain["frontend"], "trade_off": "Fast iteration, strong typing, responsive SPA; requires build step."},
        {"layer": "Backend API", "choice": domain["backend"], "trade_off": "Clean OpenAPI docs, Pydantic validation, great for modular services."},
        {"layer": "Database", "choice": domain["database"], "trade_off": "ACID consistency and migrations; slightly more setup than SQLite."},
        {"layer": "Integrations & Ops", "choice": domain["extra_service"], "trade_off": "Production readiness with clear separation of external dependencies."},
    ]

    requirements = [
        {"code": "REQ-001", "title": "Authentication & Role-Based Access", "description": "Users can register, sign in with JWT sessions, and access only authorized workspaces.", "priority": "high"},
        {"code": "REQ-002", "title": domain["domain_req"], "description": f"Core workflow implementing: {short_idea}", "priority": "critical"},
        {"code": "REQ-003", "title": "Structured Data Persistence & Validation", "description": "All inputs validated on backend before atomic commits to PostgreSQL.", "priority": "high"},
        {"code": "REQ-004", "title": "Search, Filtering & Status Tracking", "description": "Responsive dashboard with real-time search, filtering, and clear empty/error states.", "priority": "medium"},
        {"code": "REQ-005", "title": "Audit Logging & Observability", "description": "Track critical actions, errors, and deployment health checks.", "priority": "medium"},
    ]

    decisions = [
        {"code": "DEC-001", "title": "Layered REST Architecture", "chosen_option": "React + FastAPI + PostgreSQL", "options_considered": ["Monolithic MVC", "React + FastAPI + PostgreSQL", "Microservices"], "trade_offs": "Balances modularity and maintainability without microservices overhead."},
        {"code": "DEC-002", "title": "Database Migration Strategy", "chosen_option": "PostgreSQL with Alembic migrations", "options_considered": ["Unversioned SQLite", "PostgreSQL with Alembic migrations"], "trade_offs": "Safe repeatable schema evolution across dev and production."},
        {"code": "DEC-003", "title": "Authentication Mechanism", "chosen_option": "JWT Bearer Auth + Hashed Passwords", "options_considered": ["Server Sessions", "JWT Bearer Auth + Hashed Passwords"], "trade_offs": "Stateless API scaling; requires secure secret management and expiry."},
    ]

    tasks = [
        {"code": "TSK-001", "title": "Initialize repository, env config & database schema", "phase": "foundation", "estimated_hours": 3.0},
        {"code": "TSK-002", "title": "Implement authentication, JWT & RBAC guards", "phase": "security", "estimated_hours": 4.0},
        {"code": "TSK-003", "title": f"Build core backend API for {domain['label']}", "phase": "backend", "estimated_hours": 6.0},
        {"code": "TSK-004", "title": "Build responsive frontend shell & main workflows", "phase": "frontend", "estimated_hours": 6.0},
        {"code": "TSK-005", "title": "Integrate search, filtering & error handling", "phase": "frontend", "estimated_hours": 3.0},
        {"code": "TSK-006", "title": "Write automated backend tests & frontend build checks", "phase": "testing", "estimated_hours": 4.0},
        {"code": "TSK-007", "title": "Dockerize app & configure cloud deployment + health checks", "phase": "deployment", "estimated_hours": 3.0},
    ]

    skills = [
        {"name": name, "category": "technical", "current_level": cur, "target_level": tgt}
        for name, cur, tgt in domain["skills"]
    ]

    test_cases = [
        {"code": "TST-001", "req_code": "REQ-001", "title": "Verify register, login, and unauthorized access returns 401/403"},
        {"code": "TST-002", "req_code": "REQ-002", "title": "Verify core end-to-end CRUD workflow persists across reload"},
        {"code": "TST-003", "req_code": "REQ-003", "title": "Verify invalid payloads return 422 and duplicate keys return 409"},
    ]

    risks = [
        {"risk": "Scope creep during implementation", "mitigation": "Freeze MVP requirements (REQ-001..REQ-003) before adding stretch features."},
        {"risk": "Database schema drift between local & prod", "mitigation": "Run Alembic migrations in deployment pipeline and avoid ephemeral SQLite in prod."},
        {"risk": "Untested edge cases / deployment failures", "mitigation": "Run pytest + frontend build in GitHub Actions CI before deploying."},
    ]

    return {
        "provider": "blueprint_engine",
        "title": project.title,
        "domain_label": domain["label"],
        "summary": summary,
        "tech_stack": stack,
        "requirements": requirements,
        "decisions": decisions,
        "tasks": tasks,
        "skills": skills,
        "test_cases": test_cases,
        "risks": risks,
        "diagrams": _build_diagrams(project.title, domain, short_idea),
    }


def _try_llm_blueprint(
    project: Project,
    idea: str,
    target_users: str,
    preferred_stack: str,
    fallback: dict[str, Any],
) -> dict[str, Any] | None:
    prompt = (
        "Generate a concise JSON software project blueprint with keys: "
        "summary (string), domain_label (string), "
        "tech_stack (list of {layer, choice, trade_off}), "
        "requirements (list of {code, title, description, priority}), "
        "decisions (list of {code, title, chosen_option, options_considered, trade_offs}), "
        "tasks (list of {code, title, phase, estimated_hours}), "
        "skills (list of {name, category, current_level, target_level}), "
        "test_cases (list of {code, req_code, title}), "
        "risks (list of {risk, mitigation}). "
        "Return ONLY valid JSON without markdown fences.\n"
        f"Project: {project.title}\nIdea: {idea}\n"
        f"Target Users: {target_users or 'General users'}\n"
        f"Preferred Stack: {preferred_stack or 'Best fit'}"
    )

    raw_text: str | None = None
    provider = ""

    if settings.gemini_api_key:
        try:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{settings.gemini_model}:generateContent"
            )
            resp = httpx.post(
                url,
                params={"key": settings.gemini_api_key},
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=30.0,
            )
            resp.raise_for_status()
            raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            provider = "gemini"
        except Exception:
            raw_text = None

    if raw_text is None and settings.openai_api_key:
        try:
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={
                    "model": settings.openai_model,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=30.0,
            )
            resp.raise_for_status()
            raw_text = resp.json()["choices"][0]["message"]["content"]
            provider = "openai"
        except Exception:
            raw_text = None

    if not raw_text:
        return None

    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE | re.DOTALL)
    try:
        parsed = json.loads(cleaned)
        if not isinstance(parsed, dict) or not parsed.get("requirements"):
            return None
        merged = dict(fallback)
        for key in ("summary", "domain_label", "tech_stack", "requirements", "decisions", "tasks", "skills", "test_cases", "risks"):
            if parsed.get(key):
                merged[key] = parsed[key]
        merged["provider"] = provider
        return merged
    except Exception:
        return None


def generate_project_blueprint(
    project: Project,
    idea: str,
    target_users: str = "",
    preferred_stack: str = "",
) -> dict[str, Any]:
    """Generate a complete project context blueprint including 6 UML & architecture diagrams."""
    fallback = _build_deterministic_blueprint(project, idea, target_users, preferred_stack)
    if settings.gemini_api_key or settings.openai_api_key:
        llm_result = _try_llm_blueprint(project, idea, target_users, preferred_stack, fallback)
        if llm_result is not None:
            return llm_result
    return fallback


def _safe_float(value: Any, default: float = 3.0) -> float:
    try:
        return max(float(value), 0.5)
    except (TypeError, ValueError):
        return default


def _safe_int_level(value: Any, default: int = 2) -> int:
    try:
        return min(max(int(value), 1), 5)
    except (TypeError, ValueError):
        return default


def stage_blueprint_proposals(
    db: Session,
    project: Project,
    user: User,
    blueprint: dict[str, Any],
) -> dict[str, int]:
    """Stage Requirements, Decisions, Tasks, Skills, and Blueprint Artifact as pending Proposals."""
    if not isinstance(blueprint, dict):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Blueprint payload must be a JSON object.",
        )

    existing_req_codes = {r.code.upper() for r in db.scalars(select(Requirement).where(Requirement.project_id == project.id)).all()}
    existing_dec_codes = {d.code.upper() for d in db.scalars(select(Decision).where(Decision.project_id == project.id)).all()}
    existing_task_codes = {t.code.upper() for t in db.scalars(select(Task).where(Task.project_id == project.id)).all()}
    existing_skills = {s.name.strip().lower() for s in db.scalars(select(Skill).where(Skill.project_id == project.id)).all()}
    blueprint_artifact_title = f"Architecture & Context Blueprint — {project.title}"[:200]
    existing_artifact_titles = {
        a.title.strip().lower()
        for a in db.scalars(select(Artifact).where(Artifact.project_id == project.id)).all()
    }

    pending = db.scalars(select(Proposal).where(Proposal.project_id == project.id, Proposal.status == ProposalStatus.PENDING)).all()
    for p in pending:
        code = str((p.payload_json or {}).get("code", "")).upper()
        if p.target_entity_type == TargetEntityType.REQUIREMENT and code:
            existing_req_codes.add(code)
        elif p.target_entity_type == TargetEntityType.DECISION and code:
            existing_dec_codes.add(code)
        elif p.target_entity_type == TargetEntityType.TASK and code:
            existing_task_codes.add(code)
        elif p.target_entity_type == TargetEntityType.SKILL:
            existing_skills.add(str((p.payload_json or {}).get("name", "")).strip().lower())
        elif p.target_entity_type == TargetEntityType.ARTIFACT:
            existing_artifact_titles.add(str((p.payload_json or {}).get("title", "")).strip().lower())

    counts = {"requirements": 0, "decisions": 0, "tasks": 0, "skills": 0, "artifacts": 0}

    reqs_raw = blueprint.get("requirements", [])
    for r in reqs_raw if isinstance(reqs_raw, list) else []:
        if not isinstance(r, dict):
            continue
        code = str(r.get("code", "")).strip().upper()[:32]
        title = str(r.get("title", "")).strip()[:200]
        if len(code) < 2 or len(title) < 2 or code in existing_req_codes:
            continue
        existing_req_codes.add(code)
        db.add(
            Proposal(
                project_id=project.id,
                created_by_user_id=user.id,
                proposer_type=ProposerType.ASSISTANT,
                target_entity_type=TargetEntityType.REQUIREMENT,
                operation=ProposalOperation.CREATE,
                payload_json={
                    "code": code,
                    "title": title,
                    "description": str(r.get("description", "")),
                    "priority": r.get("priority", "medium")
                    if r.get("priority") in ("low", "medium", "high", "critical")
                    else "medium",
                },
                rationale="Generated by Idea Blueprint Engine",
                status=ProposalStatus.PENDING,
            )
        )
        counts["requirements"] += 1

    decs_raw = blueprint.get("decisions", [])
    for d in decs_raw if isinstance(decs_raw, list) else []:
        if not isinstance(d, dict):
            continue
        code = str(d.get("code", "")).strip().upper()[:32]
        title = str(d.get("title", "")).strip()[:200]
        if len(code) < 2 or len(title) < 2 or code in existing_dec_codes:
            continue
        existing_dec_codes.add(code)
        opts = d.get("options_considered", [])
        db.add(
            Proposal(
                project_id=project.id,
                created_by_user_id=user.id,
                proposer_type=ProposerType.ASSISTANT,
                target_entity_type=TargetEntityType.DECISION,
                operation=ProposalOperation.CREATE,
                payload_json={
                    "code": code,
                    "title": title,
                    "chosen_option": str(d.get("chosen_option", ""))[:200],
                    "options_considered": [str(o) for o in opts] if isinstance(opts, list) else [],
                    "trade_offs": str(d.get("trade_offs", "")),
                },
                rationale="Generated by Idea Blueprint Engine",
                status=ProposalStatus.PENDING,
            )
        )
        counts["decisions"] += 1

    tasks_raw = blueprint.get("tasks", [])
    for t in tasks_raw if isinstance(tasks_raw, list) else []:
        if not isinstance(t, dict):
            continue
        code = str(t.get("code", "")).strip().upper()[:32]
        title = str(t.get("title", "")).strip()[:200]
        if len(code) < 2 or len(title) < 2 or code in existing_task_codes:
            continue
        existing_task_codes.add(code)
        db.add(
            Proposal(
                project_id=project.id,
                created_by_user_id=user.id,
                proposer_type=ProposerType.ASSISTANT,
                target_entity_type=TargetEntityType.TASK,
                operation=ProposalOperation.CREATE,
                payload_json={
                    "code": code,
                    "title": title,
                    "phase": str(t.get("phase", "implementation"))[:64],
                    "estimated_hours": _safe_float(t.get("estimated_hours", 3.0)),
                },
                rationale="Generated by Idea Blueprint Engine",
                status=ProposalStatus.PENDING,
            )
        )
        counts["tasks"] += 1

    skills_raw = blueprint.get("skills", [])
    for s in skills_raw if isinstance(skills_raw, list) else []:
        if not isinstance(s, dict):
            continue
        name = str(s.get("name", "")).strip()[:120]
        if not name or name.lower() in existing_skills:
            continue
        existing_skills.add(name.lower())
        db.add(
            Proposal(
                project_id=project.id,
                created_by_user_id=user.id,
                proposer_type=ProposerType.ASSISTANT,
                target_entity_type=TargetEntityType.SKILL,
                operation=ProposalOperation.CREATE,
                payload_json={
                    "name": name,
                    "category": str(s.get("category", "technical"))[:80],
                    "current_level": _safe_int_level(s.get("current_level", 2), 2),
                    "target_level": _safe_int_level(s.get("target_level", 4), 4),
                },
                rationale="Generated by Idea Blueprint Engine",
                status=ProposalStatus.PENDING,
            )
        )
        counts["skills"] += 1

    if blueprint_artifact_title.lower() not in existing_artifact_titles:
        db.add(
            Proposal(
                project_id=project.id,
                created_by_user_id=user.id,
                proposer_type=ProposerType.ASSISTANT,
                target_entity_type=TargetEntityType.ARTIFACT,
                operation=ProposalOperation.CREATE,
                payload_json={
                    "title": blueprint_artifact_title,
                    "artifact_type": ArtifactType.DIAGRAM.value,
                    "uri_or_path": "blueprint://mermaid-diagrams",
                    "summary": str(blueprint.get("summary", ""))[:1000],
                },
                rationale="Full project blueprint & Mermaid diagrams artifact",
                status=ProposalStatus.PENDING,
            )
        )
        counts["artifacts"] = 1

    if sum(counts.values()) > 0:
        record_audit_event(
            db,
            project_id=project.id,
            actor_user_id=user.id,
            actor_type=ActorType.SYSTEM,
            entity_type="blueprint",
            entity_id=project.id,
            action="blueprint_proposals_staged",
            after_state=counts,
        )
        db.commit()
    return counts
