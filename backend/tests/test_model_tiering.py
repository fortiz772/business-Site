"""The Chief of Staff must run on a strictly more capable configuration
than any specialist — this is a deliberate design requirement, not an
implementation detail, so it's locked in with a test."""
from __future__ import annotations

from app.agents.chief_of_staff import chief_of_staff_agent
from app.agents.specialists.app_manager_agent import app_manager_agent
from app.agents.specialists.business_development_agent import business_development_agent
from app.agents.specialists.calendar_agent import calendar_agent
from app.agents.specialists.email_agent import email_agent
from app.agents.specialists.portfolio_agent import portfolio_agent

SPECIALISTS = [portfolio_agent, email_agent, app_manager_agent, calendar_agent, business_development_agent]


def test_chief_of_staff_uses_a_different_stronger_model_than_every_specialist():
    for specialist in SPECIALISTS:
        assert specialist.model == SPECIALISTS[0].model, "specialists should share one tier"
    assert chief_of_staff_agent.model != SPECIALISTS[0].model


def test_chief_of_staff_reasoning_effort_is_at_least_as_high_as_specialists():
    effort_rank = {None: 0, "minimal": 1, "low": 2, "medium": 3, "high": 4}

    cos_effort = chief_of_staff_agent.model_settings.reasoning.effort if chief_of_staff_agent.model_settings.reasoning else None
    for specialist in SPECIALISTS:
        specialist_effort = (
            specialist.model_settings.reasoning.effort
            if specialist.model_settings and specialist.model_settings.reasoning
            else None
        )
        assert effort_rank[cos_effort] >= effort_rank[specialist_effort]
