"""CORS origins must include the dashboard by default and accept extra
origins for deployments where frontend and backend live on different
domains (e.g. a Netlify frontend + a separately hosted API)."""
from __future__ import annotations

from app.config import Settings


def test_cors_defaults_to_dashboard_base_url_only():
    settings = Settings(dashboard_base_url="https://app.example.test")
    assert settings.cors_allowed_origins == ["https://app.example.test"]


def test_cors_includes_extra_origins():
    settings = Settings(
        dashboard_base_url="https://app.example.test",
        extra_cors_origins="https://preview--app.netlify.app, https://app.netlify.app",
    )
    assert settings.cors_allowed_origins == [
        "https://app.example.test",
        "https://preview--app.netlify.app",
        "https://app.netlify.app",
    ]
