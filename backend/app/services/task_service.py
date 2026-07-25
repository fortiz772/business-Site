"""Deterministic task/project status service (Section 2 of the V2 addendum).

The one rule everything here exists to enforce: an agent's natural-language
claim of success is never sufficient. COMPLETED is only reachable through
`complete()`, which runs fixed, code-level checks against evidence the
caller must supply structurally (not as prose) — a boolean per acceptance
criterion, a test-result string, a provider-confirmed deployment status.
There is no path from "the agent said it worked" to COMPLETED.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import ALLOWED_TRANSITIONS, TaskStatus
from app.models.task import Task
from app.services import audit_service

_PASSING_TEST_VALUES = {"passed", "pass", "success", "ok"}
_FAILING_TEST_VALUES = {"failed", "fail", "error"}


class TransitionError(Exception):
    pass


class CompletionBlocked(Exception):
    """Raised when the caller tried to claim COMPLETED without evidence."""

    def __init__(self, reasons: list[str]):
        self.reasons = reasons
        super().__init__("; ".join(reasons))


@dataclass
class CompletionEvidence:
    acceptance_criteria_results: dict[str, bool] = field(default_factory=dict)
    concise_summary: str = ""
    evidence: dict[str, Any] = field(default_factory=dict)
    tools_used: list[str] = field(default_factory=list)
    files_or_records_changed: list[str] = field(default_factory=list)
    tests_run: list[str] = field(default_factory=list)
    test_results: dict[str, str] = field(default_factory=dict)
    approval_records: list[str] = field(default_factory=list)
    external_provider_receipts: list[dict[str, Any]] = field(default_factory=list)
    errors_or_warnings: list[str] = field(default_factory=list)
    remaining_work: list[str] = field(default_factory=list)

    # Software project fields
    repository: Optional[str] = None
    branch: Optional[str] = None
    commit_sha: Optional[str] = None
    pull_request_url: Optional[str] = None
    pull_request_merged: bool = False
    changed_file_summary: Optional[str] = None
    lint_result: Optional[str] = None
    type_check_result: Optional[str] = None
    unit_test_result: Optional[str] = None
    integration_test_result: Optional[str] = None
    security_check_result: Optional[str] = None
    deployment_environment: Optional[str] = None
    deployment_id: Optional[str] = None
    deployment_claimed: bool = False
    provider_confirmed_deployment_status: Optional[str] = None


def create_task(
    db: Session,
    *,
    user_id: str,
    agent_id: str,
    requested_objective: str,
    acceptance_criteria: list[str],
    project_id: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> Task:
    idempotency_key = idempotency_key or str(uuid.uuid4())
    existing = db.execute(
        select(Task).where(Task.idempotency_key == idempotency_key)
    ).scalar_one_or_none()
    if existing:
        return existing

    task = Task(
        user_id=user_id,
        agent_id=agent_id,
        project_id=project_id,
        requested_objective=requested_objective,
        acceptance_criteria=acceptance_criteria,
        idempotency_key=idempotency_key,
        status=TaskStatus.QUEUED.value,
    )
    db.add(task)
    db.flush()
    audit_service.record(
        db,
        user_id=user_id,
        actor=agent_id,
        action="task.create",
        resource_type="task",
        resource_id=task.id,
        detail={"requested_objective": requested_objective},
        trace_id=task.trace_id,
    )
    return task


def transition(db: Session, task: Task, new_status: TaskStatus, *, actor: str, reason: str = "") -> Task:
    current = TaskStatus(task.status)
    if new_status == current:
        return task
    allowed = ALLOWED_TRANSITIONS.get(current, set())
    if new_status not in allowed:
        raise TransitionError(f"cannot move task {task.id} from {current.value} to {new_status.value}")

    task.status = new_status.value
    if new_status == TaskStatus.IN_PROGRESS and task.started_at is None:
        task.started_at = datetime.utcnow()
    if new_status in {TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELED, TaskStatus.PARTIALLY_COMPLETED}:
        task.completed_at = datetime.utcnow()

    db.flush()
    audit_service.record(
        db,
        user_id=task.user_id,
        actor=actor,
        action="task.transition",
        resource_type="task",
        resource_id=task.id,
        detail={"from": current.value, "to": new_status.value, "reason": reason},
        trace_id=task.trace_id,
    )
    return task


def _check_acceptance_criteria(task: Task, ev: CompletionEvidence) -> list[str]:
    reasons = []
    for criterion in task.acceptance_criteria:
        result = ev.acceptance_criteria_results.get(criterion)
        if result is None:
            reasons.append(f"no result recorded for acceptance criterion: {criterion!r}")
        elif result is False:
            reasons.append(f"acceptance criterion not met: {criterion!r}")
    return reasons


def _check_test_evidence(ev: CompletionEvidence) -> list[str]:
    reasons = []
    is_software_task = bool(ev.repository)

    if is_software_task:
        if not ev.tests_run:
            reasons.append("software task has no tests_run recorded")
        if ev.unit_test_result is None:
            reasons.append("unit_test_result missing for software task")
        elif ev.unit_test_result.lower() not in _PASSING_TEST_VALUES:
            reasons.append(f"unit_test_result is {ev.unit_test_result!r}, not passing")

    for name, result in ev.test_results.items():
        if isinstance(result, str) and result.lower() in _FAILING_TEST_VALUES:
            reasons.append(f"test {name!r} reported failing result {result!r}")

    return reasons


def _check_pull_request_claims(ev: CompletionEvidence) -> list[str]:
    reasons = []
    if ev.pull_request_merged and not ev.pull_request_url:
        reasons.append("pull_request_merged claimed without a pull_request_url")
    return reasons


def _check_deployment_claims(ev: CompletionEvidence) -> list[str]:
    """'Do not call code deployed until the deployment provider confirms
    success' — an agent-declared deployment_id is never enough on its own.
    """
    reasons = []
    if ev.deployment_claimed or ev.deployment_environment or ev.deployment_id:
        if not ev.provider_confirmed_deployment_status:
            reasons.append("deployment claimed but no provider-confirmed deployment status")
        elif ev.provider_confirmed_deployment_status.lower() not in {"success", "succeeded", "deployed"}:
            reasons.append(
                f"provider-confirmed deployment status is {ev.provider_confirmed_deployment_status!r}, not success"
            )
    return reasons


def evaluate_completion(task: Task, ev: CompletionEvidence) -> list[str]:
    """Return a list of blocking reasons; empty list means COMPLETED is allowed."""
    reasons: list[str] = []
    reasons += _check_acceptance_criteria(task, ev)
    reasons += _check_test_evidence(ev)
    reasons += _check_pull_request_claims(ev)
    reasons += _check_deployment_claims(ev)
    if ev.errors_or_warnings:
        reasons.append(f"unresolved errors_or_warnings present: {ev.errors_or_warnings}")
    return reasons


def _apply_evidence(task: Task, ev: CompletionEvidence) -> None:
    task.concise_summary = ev.concise_summary or task.concise_summary
    task.evidence = ev.evidence
    task.tools_used = ev.tools_used
    task.files_or_records_changed = ev.files_or_records_changed
    task.tests_run = ev.tests_run
    task.test_results = ev.test_results
    task.approval_records = ev.approval_records
    task.external_provider_receipts = ev.external_provider_receipts
    task.errors_or_warnings = ev.errors_or_warnings
    task.remaining_work = ev.remaining_work
    task.repository = ev.repository
    task.branch = ev.branch
    task.commit_sha = ev.commit_sha
    task.pull_request_url = ev.pull_request_url
    task.changed_file_summary = ev.changed_file_summary
    task.lint_result = ev.lint_result
    task.type_check_result = ev.type_check_result
    task.unit_test_result = ev.unit_test_result
    task.integration_test_result = ev.integration_test_result
    task.security_check_result = ev.security_check_result
    task.deployment_environment = ev.deployment_environment
    task.deployment_id = ev.deployment_id
    task.provider_confirmed_deployment_status = ev.provider_confirmed_deployment_status


def complete(db: Session, task: Task, ev: CompletionEvidence, *, actor: str) -> Task:
    """Attempt to mark a task COMPLETED. Raises CompletionBlocked if the
    deterministic checks fail — callers should catch this and instead call
    `partially_complete()` or `fail()`.
    """
    reasons = evaluate_completion(task, ev)
    _apply_evidence(task, ev)
    if reasons:
        db.flush()
        audit_service.record(
            db,
            user_id=task.user_id,
            actor=actor,
            action="task.complete_blocked",
            resource_type="task",
            resource_id=task.id,
            outcome="DENIED",
            detail={"reasons": reasons},
            trace_id=task.trace_id,
        )
        raise CompletionBlocked(reasons)

    return transition(db, task, TaskStatus.COMPLETED, actor=actor, reason="all completion checks passed")


def partially_complete(db: Session, task: Task, ev: CompletionEvidence, *, actor: str) -> Task:
    _apply_evidence(task, ev)
    return transition(db, task, TaskStatus.PARTIALLY_COMPLETED, actor=actor, reason="partial completion recorded")


def fail(db: Session, task: Task, ev: CompletionEvidence, *, actor: str) -> Task:
    _apply_evidence(task, ev)
    return transition(db, task, TaskStatus.FAILED, actor=actor, reason="task failed")
