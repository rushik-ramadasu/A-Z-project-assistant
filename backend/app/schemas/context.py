from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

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


class RequirementPayload(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    title: str = Field(min_length=2, max_length=200)
    description: str = ""
    priority: PriorityLevel = PriorityLevel.MEDIUM
    acceptance_criteria: str = ""
    validation_status: ValidationStatus = ValidationStatus.UNTESTED


class RequirementUpdatePayload(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = None
    priority: PriorityLevel | None = None
    acceptance_criteria: str | None = None
    validation_status: ValidationStatus | None = None


class RequirementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    code: str
    title: str
    description: str
    priority: PriorityLevel
    acceptance_criteria: str
    validation_status: ValidationStatus
    approval_state: ApprovalState
    version: int
    created_at: datetime
    updated_at: datetime


class DecisionPayload(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    title: str = Field(min_length=2, max_length=200)
    context: str = ""
    options_considered: list[str] = Field(default_factory=list)
    chosen_option: str = Field(default="", max_length=200)
    trade_offs: str = ""


class DecisionUpdatePayload(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    context: str | None = None
    options_considered: list[str] | None = None
    chosen_option: str | None = Field(default=None, max_length=200)
    trade_offs: str | None = None
    superseded_by_id: str | None = None


class DecisionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    code: str
    title: str
    context: str
    options_considered: list[str]
    chosen_option: str
    trade_offs: str
    superseded_by_id: str | None
    approval_state: ApprovalState
    created_at: datetime
    updated_at: datetime


class TaskPayload(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    requirement_id: str | None = None
    title: str = Field(min_length=2, max_length=200)
    description: str = ""
    phase: str = Field(default="implementation", max_length=64)
    status: TaskStatus = TaskStatus.TODO
    estimated_hours: float = Field(default=2.0, gt=0)
    actual_hours: float = Field(default=0.0, ge=0)
    priority_weight: float = Field(default=1.0, gt=0)
    due_date: date | None = None


class TaskUpdatePayload(BaseModel):
    requirement_id: str | None = None
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = None
    phase: str | None = Field(default=None, max_length=64)
    status: TaskStatus | None = None
    estimated_hours: float | None = Field(default=None, gt=0)
    actual_hours: float | None = Field(default=None, ge=0)
    priority_weight: float | None = Field(default=None, gt=0)
    due_date: date | None = None


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    requirement_id: str | None
    code: str
    title: str
    description: str
    phase: str
    status: TaskStatus
    estimated_hours: float
    actual_hours: float
    priority_weight: float
    due_date: date | None
    approval_state: ApprovalState
    created_at: datetime
    updated_at: datetime


class DependencyPayload(BaseModel):
    predecessor_task_id: str
    successor_task_id: str
    dependency_type: DependencyType = DependencyType.FINISH_TO_START

    @model_validator(mode="after")
    def validate_not_self_loop(self) -> "DependencyPayload":
        if self.predecessor_task_id == self.successor_task_id:
            raise ValueError("A task cannot depend on itself.")
        return self


class DependencyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    predecessor_task_id: str
    successor_task_id: str
    dependency_type: DependencyType
    approval_state: ApprovalState
    created_at: datetime


class SkillPayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(default="technical", max_length=80)
    current_level: int = Field(default=1, ge=1, le=5)
    target_level: int = Field(default=3, ge=1, le=5)
    learning_priority: float = Field(default=1.0, gt=0)


class SkillUpdatePayload(BaseModel):
    category: str | None = Field(default=None, max_length=80)
    current_level: int | None = Field(default=None, ge=1, le=5)
    target_level: int | None = Field(default=None, ge=1, le=5)
    learning_priority: float | None = Field(default=None, gt=0)


class SkillRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    name: str
    category: str
    current_level: int
    target_level: int
    learning_priority: float
    approval_state: ApprovalState
    created_at: datetime


class ArtifactPayload(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    artifact_type: ArtifactType = ArtifactType.OTHER
    uri_or_path: str = Field(default="", max_length=500)
    summary: str = ""


class ArtifactRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    title: str
    artifact_type: ArtifactType
    uri_or_path: str
    summary: str
    approval_state: ApprovalState
    created_at: datetime


class TestCasePayload(BaseModel):
    requirement_id: str
    code: str = Field(min_length=2, max_length=32)
    title: str = Field(min_length=2, max_length=200)
    steps: str = ""
    expected_result: str = ""
    execution_status: TestExecutionStatus = TestExecutionStatus.DRAFT


class TestCaseUpdatePayload(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    steps: str | None = None
    expected_result: str | None = None
    execution_status: TestExecutionStatus | None = None


class TestCaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    requirement_id: str
    code: str
    title: str
    steps: str
    expected_result: str
    execution_status: TestExecutionStatus
    last_run_at: datetime | None
    approval_state: ApprovalState
    created_at: datetime


class EvidencePayload(BaseModel):
    source_type: EvidenceSourceType = EvidenceSourceType.USER_NOTE
    title: str = Field(min_length=2, max_length=240)
    source_url: str = Field(default="", max_length=500)
    citation_text: str = ""
    content_excerpt: str = ""
    trust_level: TrustLevel = TrustLevel.EXTERNAL_UNTRUSTED


class EvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    source_type: EvidenceSourceType
    title: str
    source_url: str
    citation_text: str
    content_excerpt: str
    trust_level: TrustLevel
    embedding_id: str | None
    approval_state: ApprovalState
    created_at: datetime


class ProjectContextSnapshot(BaseModel):
    """Authoritative (accepted) project context snapshot."""

    project_id: str
    requirements: list[RequirementRead]
    decisions: list[DecisionRead]
    tasks: list[TaskRead]
    dependencies: list[DependencyRead]
    skills: list[SkillRead]
    artifacts: list[ArtifactRead]
    test_cases: list[TestCaseRead]
    evidence: list[EvidenceRead]
