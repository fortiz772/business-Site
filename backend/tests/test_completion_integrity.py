"""Section 17 'Completion-integrity tests'."""
from __future__ import annotations

import pytest

from app.models.enums import Severity, TaskStatus
from app.services import notification_service, task_service
from app.services.task_service import CompletionBlocked, CompletionEvidence


def _software_task(db_session, user_id):
    task = task_service.create_task(
        db_session, user_id=user_id, agent_id="app_manager_agent", requested_objective="Fix login bug",
        acceptance_criteria=["login succeeds with valid credentials"],
    )
    task_service.transition(db_session, task, TaskStatus.PLANNING, actor="app_manager_agent")
    task_service.transition(db_session, task, TaskStatus.IN_PROGRESS, actor="app_manager_agent")
    return task


def test_code_written_without_tests_is_not_completed(db_session, user_id):
    task = _software_task(db_session, user_id)
    ev = CompletionEvidence(
        acceptance_criteria_results={"login succeeds with valid credentials": True},
        repository="org/repo", branch="fix/login", commit_sha="abc123",
        # no tests_run, no unit_test_result
    )
    with pytest.raises(CompletionBlocked) as exc:
        task_service.complete(db_session, task, ev, actor="app_manager_agent")
    assert any("tests_run" in r for r in exc.value.reasons)
    assert task.status != TaskStatus.COMPLETED.value


def test_failing_test_produces_partial_or_failed(db_session, user_id):
    task = _software_task(db_session, user_id)
    ev = CompletionEvidence(
        acceptance_criteria_results={"login succeeds with valid credentials": True},
        repository="org/repo", tests_run=["unit"], unit_test_result="failed",
        test_results={"unit": "failed"},
    )
    with pytest.raises(CompletionBlocked):
        task_service.complete(db_session, task, ev, actor="app_manager_agent")
    task_service.fail(db_session, task, ev, actor="app_manager_agent")
    assert task.status == TaskStatus.FAILED.value


def test_draft_pull_request_is_not_described_as_merged(db_session, user_id):
    task = _software_task(db_session, user_id)
    ev = CompletionEvidence(
        acceptance_criteria_results={"login succeeds with valid credentials": True},
        repository="org/repo", tests_run=["unit"], unit_test_result="passed",
        pull_request_merged=True, pull_request_url=None,  # claims merged with no PR url
    )
    with pytest.raises(CompletionBlocked) as exc:
        task_service.complete(db_session, task, ev, actor="app_manager_agent")
    assert any("pull_request_merged" in r for r in exc.value.reasons)


def test_queued_deployment_is_not_described_as_deployed(db_session, user_id):
    task = _software_task(db_session, user_id)
    ev = CompletionEvidence(
        acceptance_criteria_results={"login succeeds with valid credentials": True},
        repository="org/repo", tests_run=["unit"], unit_test_result="passed",
        deployment_environment="staging", deployment_id="dep-123",
        provider_confirmed_deployment_status="queued",  # not success
    )
    with pytest.raises(CompletionBlocked) as exc:
        task_service.complete(db_session, task, ev, actor="app_manager_agent")
    assert any("not success" in r for r in exc.value.reasons)


def test_missing_external_receipt_blocks_completed_status(db_session, user_id):
    task = _software_task(db_session, user_id)
    ev = CompletionEvidence(
        acceptance_criteria_results={"login succeeds with valid credentials": True},
        repository="org/repo", tests_run=["unit"], unit_test_result="passed",
        deployment_claimed=True,  # claims a deployment happened
        provider_confirmed_deployment_status=None,  # but no provider confirmation at all
    )
    with pytest.raises(CompletionBlocked) as exc:
        task_service.complete(db_session, task, ev, actor="app_manager_agent")
    assert any("no provider-confirmed deployment status" in r for r in exc.value.reasons)


def test_failed_deployment_produces_a_failure_alert(db_session, user_id, mock_providers):
    task = _software_task(db_session, user_id)
    ev = CompletionEvidence(
        acceptance_criteria_results={"login succeeds with valid credentials": True},
        repository="org/repo", tests_run=["unit"], unit_test_result="passed",
        deployment_environment="staging", deployment_id="dep-999",
        provider_confirmed_deployment_status="failed",
    )
    with pytest.raises(CompletionBlocked):
        task_service.complete(db_session, task, ev, actor="app_manager_agent")
    task_service.fail(db_session, task, ev, actor="app_manager_agent")

    event = notification_service.create_event(
        db_session, user_id=user_id, event_type="TASK_FAILED", severity=Severity.URGENT, agent_id="app_manager_agent",
        task_id=task.id, title="Deployment failed", short_summary="Deployment to staging failed",
        dedupe_key=f"deploy_failed:{task.id}",
    )
    deliveries = notification_service.queue_deliveries(db_session, event)
    notification_service.dispatch_due_deliveries(db_session, providers=mock_providers)
    assert any(d.channel == "IN_APP" for d in deliveries)


def test_agent_cannot_fabricate_completion_evidence_with_acceptance_criteria_not_met(db_session, user_id):
    task = _software_task(db_session, user_id)
    ev = CompletionEvidence(
        acceptance_criteria_results={"login succeeds with valid credentials": False},
        concise_summary="I finished everything!",  # free-form claim of success
        repository="org/repo", tests_run=["unit"], unit_test_result="passed",
    )
    with pytest.raises(CompletionBlocked) as exc:
        task_service.complete(db_session, task, ev, actor="app_manager_agent")
    assert any("acceptance criterion not met" in r for r in exc.value.reasons)


def test_successful_completion_with_full_evidence_succeeds(db_session, user_id):
    task = _software_task(db_session, user_id)
    ev = CompletionEvidence(
        acceptance_criteria_results={"login succeeds with valid credentials": True},
        concise_summary="Fixed the login bug.",
        repository="org/repo", branch="fix/login", commit_sha="abc123",
        pull_request_url="https://github.com/org/repo/pull/1", pull_request_merged=True,
        tests_run=["unit"], unit_test_result="passed", lint_result="passed", type_check_result="passed",
        deployment_environment="staging", deployment_id="dep-1", deployment_claimed=True,
        provider_confirmed_deployment_status="success",
        external_provider_receipts=[{"provider": "deployment_provider", "status": "success"}],
    )
    task_service.complete(db_session, task, ev, actor="app_manager_agent")
    assert task.status == TaskStatus.COMPLETED.value
    assert task.completed_at is not None
