from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.services import blueprint_service
from app.services.project_service import get_accessible_project, require_project_edit

router = APIRouter(prefix="/projects/{project_id}/blueprint", tags=["blueprint"])


class BlueprintRequest(BaseModel):
    idea: str = Field(min_length=5, max_length=4000)
    target_users: str = ""
    preferred_stack: str = ""
    stage_proposals: bool = False


class BlueprintApplyRequest(BaseModel):
    blueprint: dict


class RenderDiagramRequest(BaseModel):
    code: str = Field(min_length=5, max_length=20000)


@router.post("/render-diagram")
def render_diagram(
    project_id: str,
    payload: RenderDiagramRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """Render a Mermaid/UML diagram via public API (Kroki.io / mermaid.ink)."""
    get_accessible_project(db, project_id, current_user)
    return blueprint_service.render_diagram_via_public_api(payload.code)


@router.get("/latest")
def get_latest_project_blueprint(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """Return the persisted latest Idea Blueprint for this project (auto-upgrading stale schema)."""
    project = get_accessible_project(db, project_id, current_user)
    record = blueprint_service.get_latest_blueprint(db, project_id)
    if record is None:
        return {
            "blueprint": None,
            "idea": "",
            "target_users": "",
            "preferred_stack": "",
            "updated_at": None,
            "refreshed": False,
        }

    refreshed = False
    existing_bp = record.blueprint_json if isinstance(record.blueprint_json, dict) else {}
    if (
        int(existing_bp.get("schema_version") or 1) < blueprint_service.BLUEPRINT_SCHEMA_VERSION
        and existing_bp.get("provider", "blueprint_engine") == "blueprint_engine"
        and len((record.idea or "").strip()) >= 5
    ):
        hints = blueprint_service.collect_blueprint_context_hints(db, project)
        upgraded = blueprint_service.generate_project_blueprint(
            project,
            idea=record.idea,
            target_users=record.target_users or "",
            preferred_stack=record.preferred_stack or "",
            context_hints=hints,
        )
        record = blueprint_service.save_project_blueprint(
            db,
            project,
            idea=record.idea,
            target_users=record.target_users or "",
            preferred_stack=record.preferred_stack or "",
            blueprint=upgraded,
        )
        refreshed = True

    return {
        "blueprint": record.blueprint_json,
        "idea": record.idea,
        "target_users": record.target_users,
        "preferred_stack": record.preferred_stack,
        "updated_at": record.updated_at.isoformat(),
        "refreshed": refreshed,
    }


@router.post("/generate")
def generate_blueprint(
    project_id: str,
    payload: BlueprintRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """Generate full project context + 6 UML & architecture Mermaid diagrams from a raw project idea."""
    project = (
        require_project_edit(db, project_id, current_user)
        if payload.stage_proposals
        else get_accessible_project(db, project_id, current_user)
    )
    hints = blueprint_service.collect_blueprint_context_hints(db, project)
    blueprint = blueprint_service.generate_project_blueprint(
        project,
        idea=payload.idea,
        target_users=payload.target_users,
        preferred_stack=payload.preferred_stack,
        context_hints=hints,
    )
    blueprint_service.save_project_blueprint(
        db,
        project,
        idea=payload.idea.strip(),
        target_users=payload.target_users.strip(),
        preferred_stack=payload.preferred_stack.strip(),
        blueprint=blueprint,
    )
    staged_counts = (
        blueprint_service.stage_blueprint_proposals(db, project, current_user, blueprint)
        if payload.stage_proposals
        else None
    )
    return {"blueprint": blueprint, "staged_counts": staged_counts}


@router.post("/stage-tests")
def stage_blueprint_tests(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    payload: BlueprintApplyRequest | None = None,
) -> dict:
    """Stage Blueprint test cases mapped to real accepted REQ-* UUIDs."""
    project = require_project_edit(db, project_id, current_user)
    bp = payload.blueprint if payload else None
    if bp is None:
        latest = blueprint_service.get_latest_blueprint(db, project_id)
        bp = latest.blueprint_json if latest else {}
    return blueprint_service.stage_blueprint_test_cases(db, project, current_user, bp)


@router.post("/link-dependencies")
def link_blueprint_dependencies(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """Stage acyclic sequential SDLC task dependencies (foundation -> security -> backend -> frontend -> testing -> deploy)."""
    project = require_project_edit(db, project_id, current_user)
    return blueprint_service.stage_sequential_dependencies(db, project, current_user)


@router.post("/apply")
def apply_blueprint(
    project_id: str,
    payload: BlueprintApplyRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """Stage all entities from a generated blueprint as pending Proposals."""
    project = require_project_edit(db, project_id, current_user)
    counts = blueprint_service.stage_blueprint_proposals(
        db, project, current_user, payload.blueprint
    )
    total = sum(counts.values())
    return {
        "staged_counts": counts,
        "total_staged": total,
        "message": (
            f"Staged {total} proposal(s) from the blueprint. Review them in Proposals & Approvals."
            if total > 0
            else "All items from this blueprint are already accepted or pending review."
        ),
    }
