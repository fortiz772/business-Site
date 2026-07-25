from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.config import get_settings
from app.services import heartbeat_service
from app.services.notification_service import default_providers
from app.worker import WORKER_NAME

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/ready")
def ready(response: Response, db: Session = Depends(get_db)) -> dict:
    checks: dict[str, dict] = {}
    overall_ok = True

    try:
        db.execute(text("SELECT 1"))
        checks["database"] = {"healthy": True}
    except Exception as exc:  # noqa: BLE001
        checks["database"] = {"healthy": False, "detail": str(exc)}
        overall_ok = False

    worker_ok, worker_detail = heartbeat_service.is_healthy(db, worker_name=WORKER_NAME)
    checks["worker"] = {"healthy": worker_ok, "detail": worker_detail}
    checks["scheduler"] = {"healthy": worker_ok, "detail": worker_detail}  # same loop drives both in Phase 1
    overall_ok = overall_ok and worker_ok

    settings = get_settings()
    providers = default_providers()
    provider_checks = {}
    for name, provider in providers.items():
        if name == "in_app":
            provider_checks[name] = {"healthy": True, "detail": "always available"}
            continue
        if settings.notification_provider != "live":
            provider_checks[name] = {"healthy": True, "detail": "mock provider active"}
            continue
        healthy, detail = provider.health_check()
        provider_checks[name] = {"healthy": healthy, "detail": detail}
        overall_ok = overall_ok and healthy
    checks["notification_providers"] = provider_checks

    if not overall_ok:
        response.status_code = 503
    return {"status": "ok" if overall_ok else "degraded", "checks": checks}
