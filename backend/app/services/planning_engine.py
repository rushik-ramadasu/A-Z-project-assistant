from collections import defaultdict, deque
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.context import Dependency, Requirement, Skill, Task, TestCase
from app.models.enums import (
    ApprovalState,
    TaskStatus,
    TestExecutionStatus,
    ValidationStatus,
)
from app.models.project import Project


def _detect_cycle_and_topo(
    task_ids: list[str],
    edges: list[tuple[str, str]],
) -> tuple[bool, list[str]]:
    """Kahn's algorithm for cycle detection and topological ordering."""
    id_set = set(task_ids)
    adj: dict[str, list[str]] = defaultdict(list)
    indegree: dict[str, int] = {tid: 0 for tid in id_set}

    for pred, succ in edges:
        if pred in id_set and succ in id_set:
            adj[pred].append(succ)
            indegree[succ] += 1

    queue = deque(sorted(tid for tid, deg in indegree.items() if deg == 0))
    order: list[str] = []
    while queue:
        node = queue.popleft()
        order.append(node)
        for nxt in adj.get(node, []):
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)

    has_cycle = len(order) != len(id_set)
    return has_cycle, order


def compute_planning_summary(db: Session, project: Project) -> dict[str, Any]:
    """Compute deterministic DAG, feasibility, scoring, progress, risk, and coverage metrics."""
    tasks = list(
        db.scalars(
            select(Task).where(
                Task.project_id == project.id,
                Task.approval_state == ApprovalState.ACCEPTED,
            )
        ).all()
    )
    deps = list(
        db.scalars(
            select(Dependency).where(
                Dependency.project_id == project.id,
                Dependency.approval_state == ApprovalState.ACCEPTED,
            )
        ).all()
    )
    reqs = list(
        db.scalars(
            select(Requirement).where(
                Requirement.project_id == project.id,
                Requirement.approval_state == ApprovalState.ACCEPTED,
            )
        ).all()
    )
    tests = list(
        db.scalars(
            select(TestCase).where(
                TestCase.project_id == project.id,
                TestCase.approval_state == ApprovalState.ACCEPTED,
            )
        ).all()
    )
    skills = list(
        db.scalars(
            select(Skill).where(
                Skill.project_id == project.id,
                Skill.approval_state == ApprovalState.ACCEPTED,
            )
        ).all()
    )

    task_map = {t.id: t for t in tasks}
    edges = [(d.predecessor_task_id, d.successor_task_id) for d in deps]
    has_cycle, topo_order = _detect_cycle_and_topo(list(task_map.keys()), edges)

    # Predecessors map for feasibility filtering
    preds_by_task: dict[str, list[str]] = defaultdict(list)
    succs_by_task: dict[str, list[str]] = defaultdict(list)
    for pred, succ in edges:
        if pred in task_map and succ in task_map:
            preds_by_task[succ].append(pred)
            succs_by_task[pred].append(succ)

    today = date.today()
    recommended_tasks: list[dict[str, Any]] = []
    for t in tasks:
        if t.status == TaskStatus.DONE:
            continue
        unmet_preds = [
            task_map[pid].code
            for pid in preds_by_task.get(t.id, [])
            if task_map[pid].status != TaskStatus.DONE
        ]
        feasible = len(unmet_preds) == 0 and t.status != TaskStatus.BLOCKED
        if not feasible:
            continue

        # Weighted next-step score
        urgency = 1.0
        if t.due_date is not None:
            days_left = (t.due_date - today).days
            if days_left <= 0:
                urgency = 2.5
            elif days_left <= 7:
                urgency = 1.8
            elif days_left <= 14:
                urgency = 1.3
        unlock_bonus = len(succs_by_task.get(t.id, [])) * 0.5
        in_progress_bonus = 0.75 if t.status == TaskStatus.IN_PROGRESS else 0.0
        score = round(t.priority_weight * urgency + unlock_bonus + in_progress_bonus, 2)

        recommended_tasks.append(
            {
                "id": t.id,
                "code": t.code,
                "title": t.title,
                "status": t.status.value,
                "estimated_hours": t.estimated_hours,
                "score": score,
                "unlocks_count": len(succs_by_task.get(t.id, [])),
            }
        )

    recommended_tasks.sort(key=lambda item: item["score"], reverse=True)

    # Weighted progress (by priority_weight * estimated_hours)
    total_weight = sum(t.priority_weight * max(t.estimated_hours, 0.5) for t in tasks)
    done_weight = sum(
        t.priority_weight * max(t.estimated_hours, 0.5)
        for t in tasks
        if t.status == TaskStatus.DONE
    )
    weighted_progress_pct = (
        round((done_weight / total_weight) * 100, 1) if total_weight > 0 else 0.0
    )

    remaining_hours = sum(
        max(t.estimated_hours - t.actual_hours, 0.0)
        for t in tasks
        if t.status != TaskStatus.DONE
    )
    schedule_risk_ratio: float | None = None
    if project.target_deadline is not None:
        days_remaining = max((project.target_deadline - today).days, 1)
        available_hours = days_remaining * 3.0  # conservative 3h/day student budget
        schedule_risk_ratio = round(remaining_hours / available_hours, 2)

    # Requirement-to-test coverage (only passing accepted tests count)
    reqs_with_passing_test = {
        tc.requirement_id
        for tc in tests
        if tc.execution_status == TestExecutionStatus.PASSING
    }
    validated_or_passing = sum(
        1
        for r in reqs
        if r.validation_status == ValidationStatus.VALIDATED
        or r.id in reqs_with_passing_test
    )
    req_test_coverage_pct = (
        round((validated_or_passing / len(reqs)) * 100, 1) if reqs else 0.0
    )

    # Learning-gap priority
    skill_gaps = [
        {
            "id": s.id,
            "name": s.name,
            "current_level": s.current_level,
            "target_level": s.target_level,
            "gap": s.target_level - s.current_level,
            "priority_score": round(
                (s.target_level - s.current_level) * s.learning_priority, 2
            ),
        }
        for s in skills
        if s.target_level > s.current_level
    ]
    skill_gaps.sort(key=lambda item: item["priority_score"], reverse=True)

    return {
        "project_id": project.id,
        "has_cycle": has_cycle,
        "topological_order_codes": [task_map[tid].code for tid in topo_order],
        "weighted_progress_pct": weighted_progress_pct,
        "remaining_hours": round(remaining_hours, 1),
        "schedule_risk_ratio": schedule_risk_ratio,
        "req_test_coverage_pct": req_test_coverage_pct,
        "recommended_tasks": recommended_tasks[:5],
        "skill_gaps": skill_gaps[:5],
    }
