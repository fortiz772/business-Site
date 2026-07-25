from __future__ import annotations

import os

os.environ.setdefault("ACC_ENVIRONMENT", "test")

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models.enums import AgentId, ConnectionStatus
from app.models.connection import ServiceConnection
from app.providers.mock_provider import MockNotificationProvider
from app.providers.in_app_provider import InAppNotificationProvider


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    import app.models  # noqa: F401  register all models on Base

    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    session = Session()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def mock_providers():
    mock = MockNotificationProvider()
    return {"in_app": InAppNotificationProvider(), "email": mock, "sms": mock}


@pytest.fixture()
def user_id() -> str:
    return "test-user-1"


def make_connection(db_session, *, user_id: str, agent_id: str, provider: str, write_enabled: bool = False) -> ServiceConnection:
    conn = ServiceConnection(
        user_id=user_id,
        owner_agent_id=agent_id,
        provider=provider,
        status=ConnectionStatus.CONNECTED.value,
        read_scopes=["read"],
        write_enabled=write_enabled,
        write_scopes=["write"] if write_enabled else [],
    )
    db_session.add(conn)
    db_session.flush()
    return conn
