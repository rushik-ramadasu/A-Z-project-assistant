from datetime import datetime, timedelta, timezone
import re
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

from fastapi import HTTPException, status
import httpx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings

from app.models.context import Artifact, Requirement, Skill, Task, TestCase
from app.models.enums import (
    ActorType,
    ApprovalState,
    ArtifactType,
    CIConclusion,
    DriftAlertStatus,
    DriftAlertType,
    DriftSeverity,
    IssueState,
    PRState,
    ProposalOperation,
    ProposalStatus,
    ProposerType,
    TargetEntityType,
    TaskStatus,
    TestExecutionStatus,
    ValidationStatus,
)
from app.models.governance import Proposal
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

    if "github.com" in raw.lower():
        parsed = urlparse(raw if "://" in raw else f"https://{raw}")
        host = (parsed.hostname or "").lower()
        if host not in ("github.com", "www.github.com"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid GitHub URL. Host must be github.com.",
            )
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
    db.execute(
        delete(SDLCDriftAlert).where(
            SDLCDriftAlert.project_id == project.id,
            SDLCDriftAlert.status == DriftAlertStatus.OPEN,
        )
    )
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
    try:
        resp = httpx.get(url, headers=headers, params=params, timeout=15.0)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not reach GitHub API. Please try again shortly.",
        ) from exc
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
    try:
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 409:
            raise
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"GitHub API returned unexpected status {exc.response.status_code}.",
        ) from exc
    return resp.json()


def _fetch_commits_from_atom(owner: str, repo_name: str) -> list[dict]:
    """Fallback to GitHub's public Atom commit feed when REST API is rate-limited."""
    url = f"https://github.com/{owner}/{repo_name}/commits.atom"
    try:
        resp = httpx.get(url, headers={"User-Agent": "A-Z-Project-Assistant"}, timeout=15.0)
        if resp.status_code != 200:
            return []
        root = ET.fromstring(resp.text)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        items: list[dict] = []
        for entry in root.findall("atom:entry", ns)[:25]:
            entry_id = entry.findtext("atom:id", default="", namespaces=ns)
            sha = entry_id.rsplit("/", 1)[-1] if "/" in entry_id else entry_id
            title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
            updated = entry.findtext("atom:updated", default="", namespaces=ns) or None
            author_name = (
                entry.findtext("atom:author/atom:name", default="", namespaces=ns) or ""
            ).strip()
            if sha:
                items.append(
                    {
                        "sha": sha,
                        "author": {"login": author_name},
                        "commit": {
                            "message": title,
                            "author": {"name": author_name, "date": updated},
                        },
                    }
                )
        return items
    except Exception:
        return []


def sync_repository(
    db: Session,
    project: Project,
    github_token: str | None = None,
    *,
    actor_user_id: str | None = None,
) -> GitHubRepository:
    """Fetch branches, commits, PRs, issues, and CI runs from GitHub REST API and run drift checks.

    Uses the provided PAT or settings.github_token when available. If the unauthenticated
    REST API rate limit (60 req/hr) is hit, falls back cleanly to GitHub's public Atom
    commit feed so the repository stays linked and usable.
    """
    repo = _get_repo_for_project(db, project.id)
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Link a GitHub repository first before syncing.",
        )

    effective_token = (github_token or settings.github_token or "").strip() or None
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "A-Z-Project-Assistant",
    }
    if effective_token:
        headers["Authorization"] = f"Bearer {effective_token}"

    base_url = f"https://api.github.com/repos/{repo.owner}/{repo.repo_name}"
    rate_limited = False

    try:
        repo_meta = _gh_get(base_url, headers)
        assert isinstance(repo_meta, dict)
        repo.default_branch = repo_meta.get("default_branch", "main")
        repo.html_url = repo_meta.get("html_url", repo.html_url)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
            rate_limited = True
        else:
            raise

    branches_raw: list = []
    commits_raw: list = []
    prs_raw: list = []
    issues_raw: list = []
    ci_runs_raw: list[dict] = []

    if not rate_limited:
        try:
            b_data = _gh_get(f"{base_url}/branches", headers, {"per_page": 20})
            if isinstance(b_data, list):
                branches_raw = b_data
        except HTTPException as exc:
            if exc.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
                rate_limited = True
            else:
                raise

    if not rate_limited:
        try:
            c_data = _gh_get(f"{base_url}/commits", headers, {"per_page": 25})
            if isinstance(c_data, list):
                commits_raw = c_data
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 409:  # empty repository
                commits_raw = []
            else:
                raise
        except HTTPException as exc:
            if exc.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
                rate_limited = True
            else:
                raise

    if rate_limited and not commits_raw:
        commits_raw = _fetch_commits_from_atom(repo.owner, repo.repo_name)

    if not rate_limited:
        try:
            p_data = _gh_get(f"{base_url}/pulls", headers, {"state": "all", "per_page": 20})
            if isinstance(p_data, list):
                prs_raw = p_data
        except HTTPException as exc:
            if exc.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
                rate_limited = True

    if not rate_limited:
        try:
            i_data = _gh_get(f"{base_url}/issues", headers, {"state": "all", "per_page": 20})
            if isinstance(i_data, list):
                issues_raw = i_data
        except HTTPException as exc:
            if exc.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
                rate_limited = True

    if not rate_limited:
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
    repo.sync_status = "rate_limited" if rate_limited else "synced"
    db.flush()

    _recompute_drift_alerts(db, project, repo)

    record_audit_event(
        db,
        project_id=project.id,
        actor_user_id=actor_user_id or project.owner_id,
        actor_type=ActorType.SYSTEM,
        entity_type="github_sync",
        entity_id=repo.id,
        action="github_sync_rate_limited" if rate_limited else "github_sync_completed",
        after_state={
            "repo": f"{repo.owner}/{repo.repo_name}",
            "commits": len(commits_raw),
            "prs": len(prs_raw),
            "issues": len(issues_raw),
            "ci_runs": len(ci_runs_raw),
            "sync_status": repo.sync_status,
        },
    )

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
    prs = db.scalars(
        select(GitHubPullRequest).where(GitHubPullRequest.repository_id == repo.id)
    ).all()
    linked_task_codes = {code for c in commits for code in (c.linked_task_codes or [])} | {
        code for pr in prs for code in (pr.linked_task_codes or [])
    }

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


def create_github_repository(
    db: Session,
    project: Project,
    user: User,
    repo_name: str,
    *,
    description: str = "",
    private: bool = False,
    github_token: str | None = None,
) -> GitHubRepository:
    """Create a brand new GitHub repository via the GitHub REST API and link it to the project."""
    effective_token = (github_token or settings.github_token or "").strip() or None
    if not effective_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A GitHub Personal Access Token (with repo creation scope) is required to create a new repository.",
        )

    clean_name = re.sub(r"[^A-Za-z0-9._-]+", "-", repo_name.strip()).strip("-")
    if not clean_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid repository name.",
        )

    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {effective_token}",
        "User-Agent": "A-Z-Project-Assistant",
    }
    try:
        resp = httpx.post(
            "https://api.github.com/user/repos",
            headers=headers,
            json={
                "name": clean_name,
                "description": description or project.description or "",
                "private": private,
                "auto_init": True,
            },
            timeout=20.0,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not reach GitHub API to create repository. Please try again.",
        ) from exc
    if resp.status_code == 401:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid GitHub token.",
        )
    if resp.status_code == 403:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="GitHub token does not have permission to create repositories.",
        )
    if resp.status_code == 422:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Repository '{clean_name}' already exists or name was rejected by GitHub.",
        )
    try:
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"GitHub API returned unexpected status {exc.response.status_code}.",
        ) from exc
    data = resp.json()
    html_url = data.get("html_url", "")
    repo = link_repository(db, project, user, html_url)
    record_audit_event(
        db,
        project_id=project.id,
        actor_user_id=user.id,
        actor_type=ActorType.USER,
        entity_type="github_repository",
        entity_id=repo.id,
        action="github_repo_created",
        after_state={"repo_name": clean_name, "html_url": html_url, "private": private},
    )
    db.commit()
    db.refresh(repo)
    return repo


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


def import_repo_context_proposals(
    db: Session,
    project: Project,
    user: User,
    github_token: str | None = None,
) -> dict:
    """Draft structured Proposals (Tasks, Skills, Artifact) from the linked GitHub repo.

    Preserves human-in-the-loop governance: nothing is committed to authoritative
    context tables until the user approves the staged proposals.
    """
    repo = _get_repo_for_project(db, project.id)
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Link a GitHub repository first before importing context.",
        )

    effective_token = (github_token or settings.github_token or "").strip() or None
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "A-Z-Project-Assistant",
    }
    if effective_token:
        headers["Authorization"] = f"Bearer {effective_token}"
    base_url = f"https://api.github.com/repos/{repo.owner}/{repo.repo_name}"

    existing_tasks = db.scalars(
        select(Task).where(Task.project_id == project.id)
    ).all()
    existing_task_titles = {t.title.strip().lower() for t in existing_tasks}
    existing_task_codes = {t.code.upper() for t in existing_tasks}

    pending_props = db.scalars(
        select(Proposal).where(
            Proposal.project_id == project.id,
            Proposal.status == ProposalStatus.PENDING,
        )
    ).all()
    for p in pending_props:
        if p.target_entity_type == TargetEntityType.TASK:
            t_title = str((p.payload_json or {}).get("title", "")).strip().lower()
            t_code = str((p.payload_json or {}).get("code", "")).upper()
            if t_title:
                existing_task_titles.add(t_title)
            if t_code:
                existing_task_codes.add(t_code)

    existing_skills = {
        s.name.strip().lower()
        for s in db.scalars(select(Skill).where(Skill.project_id == project.id)).all()
    }
    for p in pending_props:
        if p.target_entity_type == TargetEntityType.SKILL:
            s_name = str((p.payload_json or {}).get("name", "")).strip().lower()
            if s_name:
                existing_skills.add(s_name)

    existing_artifacts = {
        a.uri_or_path.strip().lower()
        for a in db.scalars(select(Artifact).where(Artifact.project_id == project.id)).all()
    }
    for p in pending_props:
        if p.target_entity_type == TargetEntityType.ARTIFACT:
            uri = str((p.payload_json or {}).get("uri_or_path", "")).strip().lower()
            if uri:
                existing_artifacts.add(uri)

    task_count = 0
    skill_count = 0
    artifact_count = 0

    # 1. Stage Task proposals from open GitHub issues
    open_issues = db.scalars(
        select(GitHubIssue).where(
            GitHubIssue.repository_id == repo.id,
            GitHubIssue.state == IssueState.OPEN,
        )
    ).all()
    next_num = len(existing_tasks) + 1
    for issue in open_issues:
        clean_title = issue.title.strip()[:200]
        if not clean_title or clean_title.lower() in existing_task_titles:
            continue
        code = f"TSK-{next_num:03d}"
        while code in existing_task_codes:
            next_num += 1
            code = f"TSK-{next_num:03d}"
        existing_task_codes.add(code)
        existing_task_titles.add(clean_title.lower())

        db.add(
            Proposal(
                project_id=project.id,
                created_by_user_id=user.id,
                proposer_type=ProposerType.GITHUB_SYNC,
                target_entity_type=TargetEntityType.TASK,
                operation=ProposalOperation.CREATE,
                payload_json={
                    "code": code,
                    "title": clean_title,
                    "description": f"Imported from GitHub issue #{issue.issue_number} ({repo.owner}/{repo.repo_name}).",
                    "phase": "implementation",
                    "estimated_hours": 3.0,
                },
                rationale=f"Imported from open GitHub Issue #{issue.issue_number} (untrusted external data — review before approving).",
                status=ProposalStatus.PENDING,
            )
        )
        task_count += 1
        next_num += 1

    # 2. Stage Skill proposals from repository languages (best-effort)
    languages: dict[str, int] = {}
    try:
        lang_resp = _gh_get(f"{base_url}/languages", headers)
        if isinstance(lang_resp, dict):
            languages = lang_resp
    except Exception:
        languages = {}

    for lang_name in list(languages.keys())[:5]:
        if lang_name.strip().lower() in existing_skills:
            continue
        existing_skills.add(lang_name.strip().lower())
        db.add(
            Proposal(
                project_id=project.id,
                created_by_user_id=user.id,
                proposer_type=ProposerType.GITHUB_SYNC,
                target_entity_type=TargetEntityType.SKILL,
                operation=ProposalOperation.CREATE,
                payload_json={
                    "name": lang_name[:120],
                    "category": "language",
                    "current_level": 2,
                    "target_level": 4,
                    "learning_priority": 1.0,
                },
                rationale=f"Detected in {repo.owner}/{repo.repo_name} GitHub repository languages.",
                status=ProposalStatus.PENDING,
            )
        )
        skill_count += 1

    # 3. Stage Artifact proposal for the repository itself
    if repo.html_url.strip().lower() not in existing_artifacts:
        db.add(
            Proposal(
                project_id=project.id,
                created_by_user_id=user.id,
                proposer_type=ProposerType.GITHUB_SYNC,
                target_entity_type=TargetEntityType.ARTIFACT,
                operation=ProposalOperation.CREATE,
                payload_json={
                    "title": f"GitHub Repository: {repo.owner}/{repo.repo_name}",
                    "artifact_type": ArtifactType.CODE_REF.value,
                    "uri_or_path": repo.html_url,
                    "summary": (
                        f"Linked repository on branch '{repo.default_branch}'. "
                        f"Detected languages: {', '.join(list(languages.keys())[:5]) or 'unknown'}."
                    ),
                },
                rationale="Repository code reference imported from GitHub SDLC Tracker.",
                status=ProposalStatus.PENDING,
            )
        )
        artifact_count += 1

    total = task_count + skill_count + artifact_count
    if total > 0:
        record_audit_event(
            db,
            project_id=project.id,
            actor_user_id=user.id,
            actor_type=ActorType.USER,
            entity_type="github_repository",
            entity_id=repo.id,
            action="github_context_proposals_created",
            after_state={
                "task_proposals": task_count,
                "skill_proposals": skill_count,
                "artifact_proposals": artifact_count,
            },
        )
        db.commit()

    return {
        "proposals_created": total,
        "task_proposals": task_count,
        "skill_proposals": skill_count,
        "artifact_proposals": artifact_count,
        "message": (
            f"Staged {total} proposal(s) from {repo.owner}/{repo.repo_name} for your review."
            if total > 0
            else "All open issues, languages, and repo reference are already in your project or pending review."
        ),
    }
