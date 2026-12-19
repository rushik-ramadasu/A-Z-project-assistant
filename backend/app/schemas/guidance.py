from typing import Any

from pydantic import BaseModel, Field


class GuidanceQueryRequest(BaseModel):
    prompt: str = Field(min_length=2, max_length=4000)
    module_id: int | None = Field(default=None, ge=1, le=10)
    propose_changes: bool = True


class GuidanceContextSignals(BaseModel):
    requirements_total: int
    requirements_validated: int
    tasks_total: int
    tasks_done: int
    tasks_blocked: int
    task_completion_pct: int
    skills_with_gap: int
    github_repo: str | None
    github_open_issues: int
    github_open_prs: int
    github_failing_ci: int
    open_drift_alerts: int


class StagedProposalSummary(BaseModel):
    id: str
    target_entity_type: str
    operation: str
    payload_json: dict[str, Any]
    rationale: str


class GuidanceQueryResponse(BaseModel):
    module_id: int
    module_name: str
    provider: str  # "gemini" | "openai" | "context_engine"
    answer: str
    signals: GuidanceContextSignals
    staged_proposal: StagedProposalSummary | None = None
