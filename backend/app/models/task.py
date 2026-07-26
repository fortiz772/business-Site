from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.enums import AgentId, TaskStatus


def _uuid() -> str:
    return str(uuid.uuid4())


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String, index=True)
    name: Mapped[str] = mapped_column(String)
    repository: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    tasks: Mapped[list["Task"]] = relationship(back_populates="project")


class Task(Base):
    """The single deterministic source of truth for task/project status.

    No agent may write TaskStatus.COMPLETED directly — that only happens via
    TaskService.complete(), which runs the acceptance-criteria/evidence
    checks in app/services/task_service.py. See Section 2 of the V2 addendum.
    """

    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    idempotency_key: Mapped[str] = mapped_column(String, unique=True, index=True)
    trace_id: Mapped[str] = mapped_column(String, index=True, default=_uuid)

    user_id: Mapped[str] = mapped_column(String, index=True)
    agent_id: Mapped[str] = mapped_column(String)  # AgentId value
    project_id: Mapped[Optional[str]] = mapped_column(ForeignKey("projects.id"), nullable=True)

    requested_objective: Mapped[str] = mapped_column(String)
    acceptance_criteria: Mapped[list[str]] = mapped_column(JSON, default=list)

    status: Mapped[str] = mapped_column(String, default=TaskStatus.QUEUED.value)
    concise_summary: Mapped[str] = mapped_column(String, default="")

    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    tools_used: Mapped[list[str]] = mapped_column(JSON, default=list)
    files_or_records_changed: Mapped[list[str]] = mapped_column(JSON, default=list)
    tests_run: Mapped[list[str]] = mapped_column(JSON, default=list)
    test_results: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    approval_records: Mapped[list[str]] = mapped_column(JSON, default=list)  # approval IDs
    external_provider_receipts: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    errors_or_warnings: Mapped[list[str]] = mapped_column(JSON, default=list)
    remaining_work: Mapped[list[str]] = mapped_column(JSON, default=list)

    # Software-project completion evidence (Section 2)
    repository: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    branch: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    commit_sha: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    pull_request_url: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    changed_file_summary: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    lint_result: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    type_check_result: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    unit_test_result: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    integration_test_result: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    security_check_result: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    deployment_environment: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    deployment_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    provider_confirmed_deployment_status: Mapped[Optional[str]] = mapped_column(String, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    project: Mapped[Optional["Project"]] = relationship(back_populates="tasks")

    @property
    def dashboard_url(self) -> str:
        from app.config import get_settings

        return f"{get_settings().dashboard_base_url}/projects/{self.project_id or 'none'}/tasks/{self.id}"
