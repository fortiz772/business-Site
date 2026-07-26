from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_id, get_db
from app.models.enums import TaskStatus
from app.models.task import Task
from app.schemas.task import TaskResultOut
from app.services import task_service
from app.services.task_service import CompletionBlocked, CompletionEvidence, TransitionError

router = APIRouter(prefix="/tasks", tags=["tasks"])


class CreateTaskIn(BaseModel):
    agent_id: str
    requested_objective: str
    acceptance_criteria: list[str]
    project_id: Optional[str] = None
    idempotency_key: Optional[str] = None


class TransitionIn(BaseModel):
    new_status: TaskStatus
    reason: str = ""


class EvidenceIn(BaseModel):
    acceptance_criteria_results: dict[str, bool] = {}
    concise_summary: str = ""
    evidence: dict[str, Any] = {}
    tools_used: list[str] = []
    files_or_records_changed: list[str] = []
    tests_run: list[str] = []
    test_results: dict[str, str] = {}
    approval_records: list[str] = []
    external_provider_receipts: list[dict[str, Any]] = []
    errors_or_warnings: list[str] = []
    remaining_work: list[str] = []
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

    def to_evidence(self) -> CompletionEvidence:
        return CompletionEvidence(**self.model_dump())


def _get_task_or_404(db: Session, user_id: str, task_id: str) -> Task:
    task = db.execute(select(Task).where(Task.id == task_id, Task.user_id == user_id)).scalar_one_or_none()
    if task is None:
        raise HTTPException(404, "task_not_found")
    return task


def _serialize_task(task: Task) -> TaskResultOut:
    return TaskResultOut(
        task_id=task.id,
        agent_id=task.agent_id,
        project_id=task.project_id,
        requested_objective=task.requested_objective,
        acceptance_criteria=task.acceptance_criteria,
        status=task.status,
        concise_summary=task.concise_summary,
        started_at=task.started_at,
        completed_at=task.completed_at,
        evidence=task.evidence,
        tools_used=task.tools_used,
        files_or_records_changed=task.files_or_records_changed,
        tests_run=task.tests_run,
        test_results=task.test_results,
        approval_records=task.approval_records,
        external_provider_receipts=task.external_provider_receipts,
        errors_or_warnings=task.errors_or_warnings,
        remaining_work=task.remaining_work,
        dashboard_url=task.dashboard_url,
        trace_id=task.trace_id,
        idempotency_key=task.idempotency_key,
        repository=task.repository,
        branch=task.branch,
        commit_sha=task.commit_sha,
        pull_request_url=task.pull_request_url,
        changed_file_summary=task.changed_file_summary,
        lint_result=task.lint_result,
        type_check_result=task.type_check_result,
        unit_test_result=task.unit_test_result,
        integration_test_result=task.integration_test_result,
        security_check_result=task.security_check_result,
        deployment_environment=task.deployment_environment,
        deployment_id=task.deployment_id,
        provider_confirmed_deployment_status=task.provider_confirmed_deployment_status,
    )


@router.post("", response_model=TaskResultOut)
def create_task(body: CreateTaskIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    task = task_service.create_task(
        db, user_id=user_id, agent_id=body.agent_id, requested_objective=body.requested_objective,
        acceptance_criteria=body.acceptance_criteria, project_id=body.project_id, idempotency_key=body.idempotency_key,
    )
    return _serialize_task(task)


@router.get("", response_model=list[TaskResultOut])
def list_tasks(db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    tasks = db.execute(select(Task).where(Task.user_id == user_id)).scalars().all()
    return [_serialize_task(t) for t in tasks]


@router.get("/{task_id}", response_model=TaskResultOut)
def get_task(task_id: str, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    task = _get_task_or_404(db, user_id, task_id)
    return _serialize_task(task)


@router.post("/{task_id}/transition", response_model=TaskResultOut)
def transition_task(
    task_id: str, body: TransitionIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)
):
    task = _get_task_or_404(db, user_id, task_id)
    try:
        task_service.transition(db, task, body.new_status, actor=task.agent_id, reason=body.reason)
    except TransitionError as exc:
        raise HTTPException(409, str(exc)) from exc
    return _serialize_task(task)


@router.post("/{task_id}/complete")
def complete_task(task_id: str, body: EvidenceIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    task = _get_task_or_404(db, user_id, task_id)
    try:
        task_service.complete(db, task, body.to_evidence(), actor=task.agent_id)
        return {"status": task.status}
    except CompletionBlocked as exc:
        raise HTTPException(409, detail={"error": "completion_blocked", "reasons": exc.reasons}) from exc


@router.post("/{task_id}/partially_complete")
def partially_complete_task(
    task_id: str, body: EvidenceIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)
):
    task = _get_task_or_404(db, user_id, task_id)
    task_service.partially_complete(db, task, body.to_evidence(), actor=task.agent_id)
    return {"status": task.status}


@router.post("/{task_id}/fail")
def fail_task(task_id: str, body: EvidenceIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    task = _get_task_or_404(db, user_id, task_id)
    task_service.fail(db, task, body.to_evidence(), actor=task.agent_id)
    return {"status": task.status}
