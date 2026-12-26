from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
import httpx
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.context import Evidence, Skill
from app.models.enums import (
    ApprovalState,
    EvidenceSourceType,
    ProposalOperation,
    ProposalStatus,
    ProposerType,
    TargetEntityType,
    TrustLevel,
)
from app.models.governance import Proposal
from app.models.user import User
from app.services.project_service import get_accessible_project, require_project_edit

router = APIRouter(prefix="/projects/{project_id}/research", tags=["research"])


class SavePaperRequest(BaseModel):
    title: str = Field(min_length=2, max_length=240)
    source_url: str = Field(default="", max_length=500)
    citation_text: str = ""
    abstract_excerpt: str = ""


@router.get("/search")
def search_research_papers(
    project_id: str,
    q: Annotated[str, Query(min_length=2, max_length=200)],
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    sort: Annotated[str, Query(pattern="^(relevance|citations)$")] = "relevance",
) -> dict:
    """Search real scholarly papers via the OpenAlex public API (no API key needed)."""
    get_accessible_project(db, project_id, current_user)
    params: dict[str, str | int] = {"search": q, "per-page": 8}
    if sort == "citations":
        params["sort"] = "cited_by_count:desc"
    try:
        resp = httpx.get(
            "https://api.openalex.org/works",
            params=params,
            headers={"User-Agent": "A-Z-Project-Assistant/1.0"},
            timeout=15.0,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to reach OpenAlex research API right now.",
        ) from exc

    papers: list[dict] = []
    for work in payload.get("results", []) or []:
        title = (work.get("title") or "").strip()
        if not title:
            continue
        year = work.get("publication_year")
        doi = work.get("doi") or ""
        authors = [
            (a.get("author") or {}).get("display_name", "")
            for a in (work.get("authorships") or [])[:4]
        ]
        authors = [a for a in authors if a]
        venue = (
            ((work.get("primary_location") or {}).get("source") or {}).get("display_name")
            or ""
        )
        cited_by = int(work.get("cited_by_count") or 0)
        citation = f"{', '.join(authors) or 'Unknown'} ({year or 'n.d.'}). {title}. {venue}".strip()
        papers.append(
            {
                "title": title,
                "authors": authors,
                "year": year,
                "venue": venue,
                "cited_by_count": cited_by,
                "source_url": doi or work.get("id") or "",
                "citation_text": citation,
            }
        )

    return {"query": q, "source": "openalex", "results": papers}


@router.post("/save-evidence", status_code=status.HTTP_201_CREATED)
def save_paper_as_evidence_proposal(
    project_id: str,
    payload: SavePaperRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """Stage a scholarly paper as a pending Evidence Proposal (human-in-the-loop)."""
    require_project_edit(db, project_id, current_user)
    clean_title = payload.title.strip()[:240]
    existing_ev = db.scalars(
        select(Evidence).where(Evidence.project_id == project_id)
    ).all()
    if any(e.title.strip().lower() == clean_title.lower() for e in existing_ev):
        return {
            "proposal_id": "",
            "status": "already_exists",
            "message": "This paper is already saved in your project's Evidence records.",
        }
    pending_ev = db.scalars(
        select(Proposal).where(
            Proposal.project_id == project_id,
            Proposal.status == ProposalStatus.PENDING,
            Proposal.target_entity_type == TargetEntityType.EVIDENCE,
        )
    ).all()
    for p in pending_ev:
        if str((p.payload_json or {}).get("title", "")).strip().lower() == clean_title.lower():
            return {
                "proposal_id": p.id,
                "status": "pending",
                "message": "This paper is already staged as a pending Evidence proposal.",
            }
    proposal = Proposal(
        project_id=project_id,
        created_by_user_id=current_user.id,
        proposer_type=ProposerType.ASSISTANT,
        target_entity_type=TargetEntityType.EVIDENCE,
        operation=ProposalOperation.CREATE,
        payload_json={
            "source_type": EvidenceSourceType.PAPER.value,
            "title": clean_title,
            "source_url": payload.source_url[:500],
            "citation_text": payload.citation_text,
            "content_excerpt": payload.abstract_excerpt,
            "trust_level": TrustLevel.EXTERNAL_UNTRUSTED.value,
        },
        rationale="Saved from OpenAlex literature search (review citation before approving).",
        status=ProposalStatus.PENDING,
    )
    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    return {
        "proposal_id": proposal.id,
        "status": proposal.status.value,
        "message": "Paper staged as an Evidence proposal for approval.",
    }


@router.get("/learning-roadmap")
def get_learning_roadmap(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """Build a deterministic, prioritized study roadmap from accepted Skill gaps."""
    get_accessible_project(db, project_id, current_user)
    skills = list(
        db.scalars(
            select(Skill).where(
                Skill.project_id == project_id,
                Skill.approval_state == ApprovalState.ACCEPTED,
            )
        ).all()
    )

    items: list[dict] = []
    for s in skills:
        gap = max(0, s.target_level - s.current_level)
        if gap == 0:
            continue
        priority_score = round(gap * s.learning_priority, 2)
        est_hours = gap * 4
        if gap >= 3:
            stage = "Fundamentals → Build Mini-Project → Integrate"
        elif gap == 2:
            stage = "Core Concepts → Guided Implementation"
        else:
            stage = "Refinement & Best Practices"
        items.append(
            {
                "skill_id": s.id,
                "name": s.name,
                "category": s.category,
                "current_level": s.current_level,
                "target_level": s.target_level,
                "gap": gap,
                "priority_score": priority_score,
                "estimated_study_hours": est_hours,
                "recommended_path": stage,
                "search_query": f"{s.name} software engineering",
            }
        )

    items.sort(key=lambda x: x["priority_score"], reverse=True)
    return {
        "project_id": project_id,
        "total_gaps": len(items),
        "total_study_hours": sum(i["estimated_study_hours"] for i in items),
        "items": items,
    }
