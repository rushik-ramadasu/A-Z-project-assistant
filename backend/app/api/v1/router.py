from fastapi import APIRouter

from app.api.v1 import (
    audit,
    auth,
    blueprint,
    context,
    github_sdlc,
    guidance,
    planning,
    projects,
    proposals,
    research,
    team,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(projects.router)
api_router.include_router(context.router)
api_router.include_router(proposals.router)
api_router.include_router(audit.router)
api_router.include_router(github_sdlc.router)
api_router.include_router(guidance.router)
api_router.include_router(planning.router)
api_router.include_router(research.router)
api_router.include_router(team.router)
api_router.include_router(blueprint.router)
