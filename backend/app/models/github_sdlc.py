from datetime import datetime, timezone
from typing import Any
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import (
    CIConclusion,
    DriftAlertStatus,
    DriftAlertType,
    DriftSeverity,
    IssueState,
    PRState,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class GitHubRepository(Base):
    """GitHub repository linked to a project for SDLC tracking."""

    __tablename__ = "github_repositories"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    owner: Mapped[str] = mapped_column(String(120), nullable=False)
    repo_name: Mapped[str] = mapped_column(String(120), nullable=False)
    default_branch: Mapped[str] = mapped_column(String(120), default="main", nullable=False)
    html_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sync_status: Mapped[str] = mapped_column(String(32), default="idle", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="github_repository")
    branches: Mapped[list["GitHubBranch"]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )
    commits: Mapped[list["GitHubCommit"]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )
    pull_requests: Mapped[list["GitHubPullRequest"]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )
    issues: Mapped[list["GitHubIssue"]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )
    ci_runs: Mapped[list["GitHubCIRun"]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )


class GitHubBranch(Base):
    __tablename__ = "github_branches"
    __table_args__ = (
        UniqueConstraint("repository_id", "name", name="uq_github_branches_repo_name"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    repository_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("github_repositories.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    head_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    linked_task_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_commit_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    repository: Mapped["GitHubRepository"] = relationship(back_populates="branches")


class GitHubCommit(Base):
    __tablename__ = "github_commits"
    __table_args__ = (
        UniqueConstraint("repository_id", "sha", name="uq_github_commits_repo_sha"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    repository_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("github_repositories.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    sha: Mapped[str] = mapped_column(String(64), nullable=False)
    author_login: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    committed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    linked_task_codes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    linked_req_codes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    files_changed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    repository: Mapped["GitHubRepository"] = relationship(back_populates="commits")


class GitHubPullRequest(Base):
    __tablename__ = "github_pull_requests"
    __table_args__ = (
        UniqueConstraint("repository_id", "pr_number", name="uq_github_prs_repo_num"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    repository_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("github_repositories.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    pr_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    state: Mapped[PRState] = mapped_column(
        SAEnum(PRState, native_enum=False), default=PRState.OPEN, nullable=False
    )
    head_branch: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    base_branch: Mapped[str] = mapped_column(String(200), default="main", nullable=False)
    linked_task_codes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    linked_req_codes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    merged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    repository: Mapped["GitHubRepository"] = relationship(back_populates="pull_requests")


class GitHubIssue(Base):
    __tablename__ = "github_issues"
    __table_args__ = (
        UniqueConstraint("repository_id", "issue_number", name="uq_github_issues_repo_num"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    repository_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("github_repositories.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    issue_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    state: Mapped[IssueState] = mapped_column(
        SAEnum(IssueState, native_enum=False), default=IssueState.OPEN, nullable=False
    )
    labels: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    linked_task_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    repository: Mapped["GitHubRepository"] = relationship(back_populates="issues")


class GitHubCIRun(Base):
    __tablename__ = "github_ci_runs"
    __table_args__ = (
        UniqueConstraint("repository_id", "run_id", name="uq_github_ci_repo_run"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    repository_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("github_repositories.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    run_id: Mapped[str] = mapped_column(String(64), nullable=False)
    workflow_name: Mapped[str] = mapped_column(String(200), nullable=False)
    head_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    branch: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    conclusion: Mapped[CIConclusion] = mapped_column(
        SAEnum(CIConclusion, native_enum=False), default=CIConclusion.PENDING, nullable=False
    )
    html_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    repository: Mapped["GitHubRepository"] = relationship(back_populates="ci_runs")


class SDLCDriftAlert(Base):
    """Detected mismatch between repo/CI reality and authoritative project context."""

    __tablename__ = "sdlc_drift_alerts"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    alert_type: Mapped[DriftAlertType] = mapped_column(
        SAEnum(DriftAlertType, native_enum=False), nullable=False
    )
    severity: Mapped[DriftSeverity] = mapped_column(
        SAEnum(DriftSeverity, native_enum=False), default=DriftSeverity.MEDIUM, nullable=False
    )
    entity_type: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    entity_id: Mapped[str] = mapped_column(String(36), default="", nullable=False)
    summary: Mapped[str] = mapped_column(String(300), nullable=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[DriftAlertStatus] = mapped_column(
        SAEnum(DriftAlertStatus, native_enum=False),
        default=DriftAlertStatus.OPEN,
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="drift_alerts")
