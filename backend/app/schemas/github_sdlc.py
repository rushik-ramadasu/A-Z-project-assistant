from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    CIConclusion,
    DriftAlertStatus,
    DriftAlertType,
    DriftSeverity,
    IssueState,
    PRState,
)


class GitHubLinkRequest(BaseModel):
    repo_url: str = Field(
        min_length=3,
        max_length=500,
        description="GitHub repository URL (https://github.com/owner/repo) or owner/repo slug",
    )
    github_token: str | None = Field(
        default=None,
        description="Optional GitHub PAT used for syncing private repositories (not stored)",
    )


class GitHubSyncRequest(BaseModel):
    github_token: str | None = None


class GitHubRepositoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    owner: str
    repo_name: str
    default_branch: str
    html_url: str
    last_synced_at: datetime | None
    sync_status: str
    created_at: datetime


class GitHubBranchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    head_sha: str
    linked_task_code: str | None
    is_stale: bool
    last_commit_at: datetime | None


class GitHubCommitRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    sha: str
    author_login: str
    message: str
    committed_at: datetime
    linked_task_codes: list[str]
    linked_req_codes: list[str]
    files_changed_count: int


class GitHubPullRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    pr_number: int
    title: str
    state: PRState
    head_branch: str
    base_branch: str
    linked_task_codes: list[str]
    linked_req_codes: list[str]
    merged_at: datetime | None
    updated_at: datetime


class GitHubIssueRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    issue_number: int
    title: str
    state: IssueState
    labels: list[str]
    updated_at: datetime


class GitHubCIRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    workflow_name: str
    head_sha: str
    branch: str
    status: str
    conclusion: CIConclusion
    html_url: str
    completed_at: datetime | None


class SDLCDriftAlertRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    alert_type: DriftAlertType
    severity: DriftSeverity
    entity_type: str
    entity_id: str
    summary: str
    details_json: dict[str, Any]
    status: DriftAlertStatus
    created_at: datetime


class GitHubSDLCStatusResponse(BaseModel):
    repository: GitHubRepositoryRead | None
    branches: list[GitHubBranchRead]
    commits: list[GitHubCommitRead]
    pull_requests: list[GitHubPullRequestRead]
    issues: list[GitHubIssueRead]
    ci_runs: list[GitHubCIRunRead]
    drift_alerts: list[SDLCDriftAlertRead]


class GitHubImportContextResponse(BaseModel):
    proposals_created: int
    task_proposals: int
    skill_proposals: int
    artifact_proposals: int
    message: str
