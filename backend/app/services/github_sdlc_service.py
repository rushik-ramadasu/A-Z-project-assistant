from datetime import datetime, timedelta, timezone
import re
from urllib.parse import urlparse

from fastapi import HTTPException, status
import httpx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.context import Requirement, Task, TestCase
from app.models.enums import (
    ActorType,
    ApprovalState,
    CIConclusion,
    DriftAlertStatus,
    DriftAlertType,
    DriftSeverity,
    IssueState,
    PRState,
    TaskStatus,
    TestExecutionStatus,
    ValidationStatus,
)
from app.models.github_sdlc import (
    GitHubBranch,
    GitHubCIRun,
    GitHubCommit,
    GitHubIssue,
    GitHubPullRequest,
    GitHubRepository,
    SDLCDriftAlert,
)
from app.models.project import Project
from app.models.user import User
from app.services.audit_service import record_audit_event

_TASK_CODE_RE = re.compile(r"\bTSK-\d+\b", re.IGNORECASE)
_REQ_CODE_RE = re.compile(r"\bREQ-\d+\b", re.IGNORECASE)


def parse_github_repo(repo_url_or_slug: str) -> tuple[str, str]:
    """Parse 'https://github.com/owner/repo' or 'owner/repo' into (owner, repo)."""
    raw = repo_url_or_slug.strip().rstrip("/")
    if raw.endswith(".git"):
        raw = raw[:-4]

    if "github.com" in raw:
        parsed = urlparse(raw if "://" in raw else f"https://{raw}")
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) < 2:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid GitHub URL. Expected https://github.com/<owner>/<repo>.",
            )
        return parts[0], parts[1]

    parts = [p for p in raw.split("/") if p]
    if len(parts) != 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid repository format. Use https://github.com/<owner>/<repo> or <owner>/<repo>.",
        )
    return parts[0], parts[1]


def _extract_codes(text: str) -> tuple[list[str], list[str]]:
    tasks = sorted({m.upper() for m in _TASK_CODE_RE.findall(text or "")})
    reqs = sorted({m.upper() for m in _REQ_CODE_RE.findall(text or "")})
    return tasks, reqs


def _parse_iso_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _get_repo_for_project(db: Session, project_id: str) -> GitHubRepository | None:
    return db.scalar(
        select(GitHubRepository).where(GitHubRepository.project_id == project_id)
    )


def link_repository(
    db: Session,
    project: Project,
    user: User,
    repo_url: str,
) -> GitHubRepository:
    """Link or update the GitHub repository attached to a project."""
    owner, repo_name = parse_github_repo(repo_url)
    html_url = f"https://github.com/{owner}/{repo_name}"

    repo = _get_repo_for_project(db, project.id)
    if repo is None:
        repo = GitHubRepository(
            project_id=project.id,
            owner=owner,
            repo_name=repo_name,
            html_url=html_url,
        )
        db.add(repo)
        db.flush()
        action = "github_repo_linked"
    else:
        # Clear child records if repo owner/name changed
        if repo.owner != owner or repo.repo_name != repo_name:
            db.execute(delete(GitHubBranch).where(GitHubBranch.repository_id == repo.id))
            db.execute(delete(GitHubCommit).where(GitHubCommit.repository_id == repo.id))
            db.execute(
                delete(GitHubPullRequest).where(GitHubPullRequest.repository_id == repo.id)
            )
            db.execute(delete(GitHubIssue).where(GitHubIssue.repository_id == repo.id))
            db.execute(delete(GitHubCIRun).where(GitHubCIRun.repository_id == repo.id))
        repo.owner = owner
        repo.repo_name = repo_name
        repo.html_url = html_url
        repo.sync_status = "idle"
        action = "github_repo_updated"

    record_audit_event(
        db,
        project_id=project.id,
        actor_user_id=user.id,
        actor_type=ActorType.USER,
        entity_type="github_repository",
        entity_id=repo.id,
        action=action,
        after_state={"owner": owner, "repo_name": repo_name, "html_url": html_url},
    )
    db.commit()
    db.refresh(repo)
    return repo


def unlink_repository(db: Session, project: Project, user: User) -> None:
    repo = _get_repo_for_project(db, project.id)
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No GitHub repository is linked to this project.",
        )
    repo_id = repo.id
    snapshot = {"owner": repo.owner, "repo_name": repo.repo_name}
    db.delete(repo)
    record_audit_event(
        db,
        project_id=project.id,
        actor_user_id=user.id,
        actor_type=ActorType.USER,
        entity_type="github_repository",
        entity_id=repo_id,
        action="github_repo_unlinked",
        before_state=snapshot,
    )
    db.commit()


def _gh_get(url: str, headers: dict[str, str], params: dict | None = None) -> dict | list:
    resp = httpx.get(url, headers=headers, params=params, timeout=15.0)
    if resp.status_code == 404:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="GitHub repository not found or is private (provide a GitHub token if private).",
        )
    if resp.status_code == 401:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid GitHub token.",
        )
    if resp.status_code == 403:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="GitHub API rate limit exceeded. Provide a GitHub token to increase limits.",
        )
    resp.raise_for_status()
    return resp.json()


def sync_repository(
    db: Session,
    project: Project,
    github_token: str | None = None,
) -> GitHubRepository:
    """Fetch branches, commits, PRs, issues, and CI runs from GitHub REST API and run drift checks."""
    repo = _get_repo_for_project(db, project.id)
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Link a GitHub repository first before syncing.",
        )

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "A-Z-Project-Assistant",
    }
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    base_url = f"https://api.github.com/repos/{repo.owner}/{repo.repo_name}"

    repo_meta = _gh_get(base_url, headers)
    assert isinstance(repo_meta, dict)
    repo.default_branch = repo_meta.get("default_branch", "main")
    repo.html_url = repo_meta.get("html_url", repo.html_url)

    branches_raw = _gh_get(f"{base_url}/branches", headers, {"per_page": 20})
    commits_raw = _gh_get(f"{base_url}/commits", headers, {"per_page": 25})
    prs_raw = _gh_get(f"{base_url}/pulls", headers, {"state": "all", "per_page": 20})
    issues_raw = _gh_get(f"{base_url}/issues", headers, {"state": "all", "per_page": 20})

    ci_runs_raw: list[dict] = []
    try:
        ci_payload = _gh_get(f"{base_url}/actions/runs", headers, {"per_page": 15})
        if isinstance(ci_payload, dict):
            ci_runs_raw = ci_payload.get("workflow_runs", []) or []
    except HTTPException:
        ci_runs_raw = []

    # Replace snapshot cleanly inside transaction
    db.execute(delete(GitHubBranch).where(GitHubBranch.repository_id == repo.id))
    db.execute(delete(GitHubCommit).where(GitHubCommit.repository_id == repo.id))
    db.execute(delete(GitHubPullRequest).where(GitHubPullRequest.repository_id == repo.id))
    db.execute(delete(GitHubIssue).where(GitHubIssue.repository_id == repo.id))
    db.execute(delete(GitHubCIRun).where(GitHubCIRun.repository_id == repo.id))

    for b in branches_raw if isinstance(branches_raw, list) else []:
        b_name = b.get("name", "")
        task_codes, _ = _extract_codes(b_name)
        db.add(
            GitHubBranch(
                repository_id=repo.id,
                name=b_name,
                head_sha=(b.get("commit") or {}).get("sha", "")[:64],
                linked_task_code=task_codes[0] if task_codes else None,
                is_stale=False,
            )
        )

    for c in commits_raw if isinstance(commits_raw, list) else []:
        commit_obj = c.get("commit") or {}
        msg = commit_obj.get("message", "")
        task_codes, req_codes = _extract_codes(msg)
        committed_dt = _parse_iso_dt(
            (commit_obj.get("author") or {}).get("date")
        ) or datetime.now(timezone.utc)
        author_login = (c.get("author") or {}).get("login") or (
            commit_obj.get("author") or {}
        ).get("name", "")
        db.add(
            GitHubCommit(
                repository_id=repo.id,
                sha=c.get("sha", "")[:64],
                author_login=author_login[:120],
                message=msg,
                committed_at=committed_dt,
                linked_task_codes=task_codes,
                linked_req_codes=req_codes,
                files_changed_count=0,
            )
        )

    for pr in prs_raw if isinstance(prs_raw, list) else []:
        title = pr.get("title", "")
        head_branch = (pr.get("head") or {}).get("ref", "")
        task_codes, req_codes = _extract_codes(f"{title} {head_branch}")
        merged_at = _parse_iso_dt(pr.get("merged_at"))
        raw_state = pr.get("state", "open")
        pr_state = (
            PRState.MERGED
            if merged_at is not None
            else PRState.CLOSED
            if raw_state == "closed"
            else PRState.OPEN
        )
        db.add(
            GitHubPullRequest(
                repository_id=repo.id,
                pr_number=int(pr.get("number", 0)),
                title=title[:300],
                state=pr_state,
                head_branch=head_branch[:200],
                base_branch=((pr.get("base") or {}).get("ref") or "main")[:200],
                linked_task_codes=task_codes,
                linked_req_codes=req_codes,
                merged_at=merged_at,
                updated_at=_parse_iso_dt(pr.get("updated_at")) or datetime.now(timezone.utc),
            )
        )

    for issue in issues_raw if isinstance(issues_raw, list) else []:
        if "pull_request" in issue:
            continue  # GitHub /issues endpoint includes PRs
        raw_state = issue.get("state", "open")
        labels = [lbl.get("name", "") for lbl in (issue.get("labels") or []) if lbl.get("name")]
        db.add(
            GitHubIssue(
                repository_id=repo.id,
                issue_number=int(issue.get("number", 0)),
                title=(issue.get("title") or "")[:300],
                state=IssueState.CLOSED if raw_state == "closed" else IssueState.OPEN,
                labels=labels,
                updated_at=_parse_iso_dt(issue.get("updated_at")) or datetime.now(timezone.utc),
            )
        )

    for run in ci_runs_raw:
        raw_conc = (run.get("conclusion") or "pending").lower()
        conc_map = {
            "success": CIConclusion.SUCCESS,
            "failure": CIConclusion.FAILURE,
            "cancelled": CIConclusion.CANCELLED,
            "neutral": CIConclusion.NEUTRAL,
        }
        db.add(
            GitHubCIRun(
                repository_id=repo.id,
                run_id=str(run.get("id", "")),
                workflow_name=(run.get("name") or "CI")[:200],
                head_sha=(run.get("head_sha") or "")[:64],
                branch=(run.get("head_branch") or "")[:200],
                status=(run.get("status") or "completed")[:32],
                conclusion=conc_map.get(raw_conc, CIConclusion.PENDING),
                html_url=(run.get("html_url") or "")[:500],
                completed_at=_parse_iso_dt(run.get("updated_at")),
            )
        )

    repo.last_synced_at = datetime.now(timezone.utc)
    repo.sync_status = "synced"
    db.flush()

    _recompute_drift_alerts(db, project, repo)

    db.commit()
    db.refresh(repo)
    return repo


def _recompute_drift_alerts(
    db: Session,
    project: Project,
    repo: GitHubRepository,
) -> None:
    """Recompute open SDLC drift alerts from current repo + project context."""
    db.execute(
        delete(SDLCDriftAlert).where(
            SDLCDriftAlert.project_id == project.id,
            SDLCDriftAlert.status == DriftAlertStatus.OPEN,
        )
    )

    commits = db.scalars(
        select(GitHubCommit).where(GitHubCommit.repository_id == repo.id)
    ).all()
    linked_task_codes = {code for c in commits for code in (c.linked_task_codes or [])}

    # 1. Untested accepted requirements
    reqs = db.scalars(
        select(Requirement).where(
            Requirement.project_id == project.id,
            Requirement.approval_state == ApprovalState.ACCEPTED,
        )
    ).all()
    for r in reqs:
        if r.validation_status != ValidationStatus.VALIDATED:
            db.add(
                SDLCDriftAlert(
                    project_id=project.id,
                    alert_type=DriftAlertType.UNTESTED_REQUIREMENT,
                    severity=DriftSeverity.HIGH,
                    entity_type="requirement",
                    entity_id=r.id,
                    summary=f"{r.code} ({r.title}) is not validated with passing tests.",
                )
            )

    # 2. Tasks marked done without repo/test backing
    tasks = db.scalars(
        select(Task).where(
            Task.project_id == project.id,
            Task.approval_state == ApprovalState.ACCEPTED,
            Task.status == TaskStatus.DONE,
        )
    ).all()
    for t in tasks:
        has_commit = t.code.upper() in linked_task_codes
        has_passing_test = False
        if t.requirement_id:
            has_passing_test = (
                db.scalar(
                    select(TestCase).where(
                        TestCase.requirement_id == t.requirement_id,
                        TestCase.approval_state == ApprovalState.ACCEPTED,
                        TestCase.execution_status == TestExecutionStatus.PASSING,
                    )
                )
                is not None
            )
        if not has_commit and not has_passing_test:
            db.add(
                SDLCDriftAlert(
                    project_id=project.id,
                    alert_type=DriftAlertType.DONE_WITHOUT_EVIDENCE,
                    severity=DriftSeverity.HIGH,
                    entity_type="task",
                    entity_id=t.id,
                    summary=f"Task {t.code} is marked done with no linked GitHub commit or passing test.",
                )
            )

    # 3. Unlinked recent commits
    unlinked = [c for c in commits if not c.linked_task_codes and not c.linked_req_codes]
    if unlinked:
        db.add(
            SDLCDriftAlert(
                project_id=project.id,
                alert_type=DriftAlertType.UNLINKED_CODE,
                severity=DriftSeverity.MEDIUM,
                entity_type="github_repository",
                entity_id=repo.id,
                summary=f"{len(unlinked)} recent commit(s) have no TSK-xxx or REQ-xxx reference.",
            )
        )

    # 4. Failing CI runs
    ci_runs = db.scalars(
        select(GitHubCIRun).where(GitHubCIRun.repository_id == repo.id)
    ).all()
    failing = [r for r in ci_runs if r.conclusion == CIConclusion.FAILURE]
    if failing:
        db.add(
            SDLCDriftAlert(
                project_id=project.id,
                alert_type=DriftAlertType.CI_FAILURE,
                severity=DriftSeverity.HIGH,
                entity_type="github_ci_run",
                entity_id=failing[0].id,
                summary=f"CI workflow '{failing[0].workflow_name}' failed on branch {failing[0].branch}.",
            )
        )


def get_sdlc_status(db: Session, project: Project) -> dict:
    repo = _get_repo_for_project(db, project.id)
    if repo is None:
        return {
            "repository": None,
            "branches": [],
            "commits": [],
            "pull_requests": [],
            "issues": [],
            "ci_runs": [],
            "drift_alerts": [],
        }

    return {
        "repository": repo,
        "branches": list(
            db.scalars(select(GitHubBranch).where(GitHubBranch.repository_id == repo.id)).all()
        ),
        "commits": list(
            db.scalars(
                select(GitHubCommit)
                .where(GitHubCommit.repository_id == repo.id)
                .order_by(GitHubCommit.committed_at.desc())
            ).all()
        ),
        "pull_requests": list(
            db.scalars(
                select(GitHubPullRequest)
                .where(GitHubPullRequest.repository_id == repo.id)
                .order_by(GitHubPullRequest.updated_at.desc())
            ).all()
        ),
        "issues": list(
            db.scalars(
                select(GitHubIssue)
                .where(GitHubIssue.repository_id == repo.id)
                .order_by(GitHubIssue.updated_at.desc())
            ).all()
        ),
        "ci_runs": list(
            db.scalars(
                select(GitHubCIRun).where(GitHubCIRun.repository_id == repo.id)
            ).all()
        ),
        "drift_alerts": list(
            db.scalars(
                select(SDLCDriftAlert)
                .where(SDLCDriftAlert.project_id == project.id)
                .order_by(SDLCDriftAlert.created_at.desc())
            ).all()
        ),
    }
