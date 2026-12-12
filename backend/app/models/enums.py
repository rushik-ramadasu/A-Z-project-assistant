from enum import StrEnum


class UserRole(StrEnum):
    STUDENT = "student"
    MENTOR = "mentor"
    ADMIN = "admin"


class ProjectStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class ApprovalState(StrEnum):
    """Lifecycle state separating accepted project truth from drafts/rejected items."""

    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


class PriorityLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ValidationStatus(StrEnum):
    UNTESTED = "untested"
    DRAFT_TESTS = "draft_tests"
    PARTIAL = "partial"
    VALIDATED = "validated"


class TaskStatus(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    DONE = "done"


class DependencyType(StrEnum):
    FINISH_TO_START = "finish_to_start"
    BLOCKS = "blocks"


class ArtifactType(StrEnum):
    DIAGRAM = "diagram"
    SPEC = "spec"
    REPORT = "report"
    CODE_REF = "code_ref"
    OTHER = "other"


class TestExecutionStatus(StrEnum):
    DRAFT = "draft"
    PASSING = "passing"
    FAILING = "failing"
    SKIPPED = "skipped"


class EvidenceSourceType(StrEnum):
    PAPER = "paper"
    DOC = "doc"
    BENCHMARK = "benchmark"
    CI_LOG = "ci_log"
    USER_NOTE = "user_note"


class TrustLevel(StrEnum):
    USER_AUTHORED = "user_authored"
    VERIFIED_CI = "verified_ci"
    EXTERNAL_UNTRUSTED = "external_untrusted"


class ProposerType(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    GITHUB_SYNC = "github_sync"


class ProposalOperation(StrEnum):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    STATUS_CHANGE = "status_change"


class ProposalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


class TargetEntityType(StrEnum):
    REQUIREMENT = "requirement"
    DECISION = "decision"
    TASK = "task"
    DEPENDENCY = "dependency"
    SKILL = "skill"
    ARTIFACT = "artifact"
    TEST_CASE = "test_case"
    EVIDENCE = "evidence"


class ActorType(StrEnum):
    USER = "user"
    SYSTEM = "system"


class PRState(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    MERGED = "merged"


class IssueState(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class CIConclusion(StrEnum):
    SUCCESS = "success"
    FAILURE = "failure"
    CANCELLED = "cancelled"
    NEUTRAL = "neutral"
    PENDING = "pending"


class DriftAlertType(StrEnum):
    UNLINKED_CODE = "unlinked_code"
    DONE_WITHOUT_EVIDENCE = "done_without_evidence"
    STALE_BRANCH = "stale_branch"
    UNTESTED_REQUIREMENT = "untested_requirement"
    CI_FAILURE = "ci_failure"


class DriftSeverity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class DriftAlertStatus(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
