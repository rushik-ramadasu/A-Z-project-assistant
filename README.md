# A-Z Project Assistant

**A Context-Aware AI System for End-to-End Software Project Guidance** (with a **GitHub-Backed SDLC Tracker**).

## Monorepo Layout
- `backend/` — FastAPI, SQLAlchemy 2.0, Pydantic v2, deterministic planning engine, approval/audit governance, RAG & GitHub SDLC tracker.
- `frontend/` — React + TypeScript dashboard, guidance chat, proposal review, task board, and SDLC tracker.
- `infra/` — Docker Compose (`postgres` + `pgvector`, backend, frontend).
- `docs/` — Architecture notes, evaluation harness, and project documentation.

## Current Stage: Increments 1 & 2
- Relational schema (core Project Context + GitHub SDLC tracking tables)
- JWT authentication & Project CRUD
- Proposal, Approval, and immutable AuditEvent governance service
- Unit tests (`backend/tests/`)

## Quickstart (Backend)
```bash
cd backend
python -m venv .venv
# Activate venv, then:
pip install -r requirements.txt
uvicorn app.main:app --reload
```
