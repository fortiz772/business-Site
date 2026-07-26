from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import activity, approvals, chief_of_staff, connections, health, notifications, tasks, today, usage
from app.config import get_settings
from app.db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Personal Agent Command Center API", version="2.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(health.router)
app.include_router(today.router)
app.include_router(tasks.router)
app.include_router(notifications.router)
app.include_router(approvals.router)
app.include_router(connections.router)
app.include_router(usage.router)
app.include_router(activity.router)
app.include_router(chief_of_staff.router)
