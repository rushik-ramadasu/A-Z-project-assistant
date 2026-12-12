from datetime import date, datetime, timezone
import uuid

from sqlalchemy import (
    Date,
    DateTime,
    Enum as SAEnum,
    Float,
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
    ApprovalState,
    ArtifactType,
    DependencyType,
    EvidenceSourceType,
    PriorityLevel,
    TaskStatus,
    TestExecutionStatus,
    TrustLevel,
    ValidationStatus,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Requirement(Base):
    """Authoritative or proposed functional/non-functional requirement."""

    __tablename__ = "requirements"
    __table_args__ = (
        UniqueConstraint("project_id", "code", name="uq_requirements_project_code"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    priority: Mapped[PriorityLevel] = mapped_column(
        SAEnum(PriorityLevel, native_enum=False), default=PriorityLevel.MEDIUM, nullable=False
    )
    acceptance_criteria: Mapped[str] = mapped_column(Text, default="", nullable=False)
    validation_status: Mapped[ValidationStatus] = mapped_column(
        SAEnum(ValidationStatus, native_enum=False),
        default=ValidationStatus.UNTESTED,
        nullable=False,
    )
    approval_state: Mapped[ApprovalState] = mapped_column(
        SAEnum(ApprovalState, native_enum=False),
        default=ApprovalState.ACCEPTED,
        index=True,
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="requirements")
    test_cases: Mapped[list["TestCase"]] = relationship(
        back_populates="requirement", cascade="all, delete-orphan"
    )


class Decision(Base):
    """Architecture or technology trade-off decision record (ADR)."""

    __tablename__ = "decisions"
    __table_args__ = (
        UniqueConstraint("project_id", "code", name="uq_decisions_project_code"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    context: Mapped[str] = mapped_column(Text, default="", nullable=False)
    options_considered: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    chosen_option: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    trade_offs: Mapped[str] = mapped_column(Text, default="", nullable=False)
    superseded_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("decisions.id", ondelete="SET NULL"), nullable=True
    )
    approval_state: Mapped[ApprovalState] = mapped_column(
        SAEnum(ApprovalState, native_enum=False),
        default=ApprovalState.ACCEPTED,
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="decisions")


class Task(Base):
    """Actionable project task used by planning & SDLC tracking."""

    __tablename__ = "tasks"
    __table_args__ = (
        UniqueConstraint("project_id", "code", name="uq_tasks_project_code"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    requirement_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("requirements.id", ondelete="SET NULL"), nullable=True
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    phase: Mapped[str] = mapped_column(String(64), default="implementation", nullable=False)
    status: Mapped[TaskStatus] = mapped_column(
        SAEnum(TaskStatus, native_enum=False), default=TaskStatus.TODO, nullable=False
    )
    estimated_hours: Mapped[float] = mapped_column(Float, default=2.0, nullable=False)
    actual_hours: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    priority_weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    approval_state: Mapped[ApprovalState] = mapped_column(
        SAEnum(ApprovalState, native_enum=False),
        default=ApprovalState.ACCEPTED,
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="tasks")


class Dependency(Base):
    """Directed dependency edge between two tasks (predecessor -> successor)."""

    __tablename__ = "dependencies"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "predecessor_task_id",
            "successor_task_id",
            name="uq_dependencies_edge",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    predecessor_task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    successor_task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    dependency_type: Mapped[DependencyType] = mapped_column(
        SAEnum(DependencyType, native_enum=False),
        default=DependencyType.FINISH_TO_START,
        nullable=False,
    )
    approval_state: Mapped[ApprovalState] = mapped_column(
        SAEnum(ApprovalState, native_enum=False),
        default=ApprovalState.ACCEPTED,
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="dependencies")


class Skill(Base):
    """Skill inventory and gap tracking for the project."""

    __tablename__ = "skills"
    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_skills_project_name"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="technical", nullable=False)
    current_level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    target_level: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    learning_priority: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    approval_state: Mapped[ApprovalState] = mapped_column(
        SAEnum(ApprovalState, native_enum=False),
        default=ApprovalState.ACCEPTED,
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="skills")


class Artifact(Base):
    """Project deliverable, diagram, specification, or code reference."""

    __tablename__ = "artifacts"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    artifact_type: Mapped[ArtifactType] = mapped_column(
        SAEnum(ArtifactType, native_enum=False), default=ArtifactType.OTHER, nullable=False
    )
    uri_or_path: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    approval_state: Mapped[ApprovalState] = mapped_column(
        SAEnum(ApprovalState, native_enum=False),
        default=ApprovalState.ACCEPTED,
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="artifacts")


class TestCase(Base):
    """Verification test case linked to a requirement."""

    __tablename__ = "test_cases"
    __table_args__ = (
        UniqueConstraint("project_id", "code", name="uq_test_cases_project_code"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    requirement_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("requirements.id", ondelete="CASCADE"), index=True, nullable=False
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    steps: Mapped[str] = mapped_column(Text, default="", nullable=False)
    expected_result: Mapped[str] = mapped_column(Text, default="", nullable=False)
    execution_status: Mapped[TestExecutionStatus] = mapped_column(
        SAEnum(TestExecutionStatus, native_enum=False),
        default=TestExecutionStatus.DRAFT,
        nullable=False,
    )
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approval_state: Mapped[ApprovalState] = mapped_column(
        SAEnum(ApprovalState, native_enum=False),
        default=ApprovalState.ACCEPTED,
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="test_cases")
    requirement: Mapped["Requirement"] = relationship(back_populates="test_cases")


class Evidence(Base):
    """Grounded citation, CI log, benchmark, or reference document."""

    __tablename__ = "evidence"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_type: Mapped[EvidenceSourceType] = mapped_column(
        SAEnum(EvidenceSourceType, native_enum=False),
        default=EvidenceSourceType.USER_NOTE,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    source_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    citation_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    content_excerpt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    trust_level: Mapped[TrustLevel] = mapped_column(
        SAEnum(TrustLevel, native_enum=False),
        default=TrustLevel.EXTERNAL_UNTRUSTED,
        nullable=False,
    )
    embedding_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    approval_state: Mapped[ApprovalState] = mapped_column(
        SAEnum(ApprovalState, native_enum=False),
        default=ApprovalState.ACCEPTED,
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="evidence_items")
