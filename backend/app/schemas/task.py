from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


class TaskResultOut(BaseModel):
    """Every field Section 2 of the addendum requires a task result to carry."""

    task_id: str
    agent_id: str
    project_id: Optional[str]
    requested_objective: str
    acceptance_criteria: list[str]
    status: str
    concise_summary: str
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    evidence: dict[str, Any]
    tools_used: list[str]
    files_or_records_changed: list[str]
    tests_run: list[str]
    test_results: dict[str, Any]
    approval_records: list[str]
    external_provider_receipts: list[dict[str, Any]]
    errors_or_warnings: list[str]
    remaining_work: list[str]
    dashboard_url: str
    trace_id: str
    idempotency_key: str

    repository: Optional[str] = None
    branch: Optional[str] = None
    commit_sha: Optional[str] = None
    pull_request_url: Optional[str] = None
    changed_file_summary: Optional[str] = None
    lint_result: Optional[str] = None
    type_check_result: Optional[str] = None
    unit_test_result: Optional[str] = None
    integration_test_result: Optional[str] = None
    security_check_result: Optional[str] = None
    deployment_environment: Optional[str] = None
    deployment_id: Optional[str] = None
    provider_confirmed_deployment_status: Optional[str] = None

    model_config = {"from_attributes": True}
