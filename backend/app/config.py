"""Application configuration.

All secrets are read from environment variables / a secrets manager at
deploy time. Nothing here or anywhere else in the codebase may contain a
real credential, phone number, or email address — see SECURITY.md.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="ACC_", extra="ignore")

    environment: Literal["local", "test", "hosted"] = "local"

    database_url: str = "sqlite:///./data/acc.db"

    # Signing key for short-lived approval/notification links. Must be set via
    # env/secret store in hosted mode; a dev-only default is used locally.
    link_signing_secret: str = Field(default="dev-only-insecure-signing-secret")
    link_default_ttl_seconds: int = 15 * 60

    # Notification provider selection. Mock is the only provider active unless
    # explicitly configured with real credentials via env vars.
    notification_provider: Literal["mock", "live"] = "mock"

    gmail_enabled: bool = False
    gmail_sender_address_env_var: str = "ACC_GMAIL_SENDER_ADDRESS"
    gmail_credentials_json_env_var: str = "ACC_GMAIL_CREDENTIALS_JSON"

    twilio_enabled: bool = False
    twilio_account_sid_env_var: str = "ACC_TWILIO_ACCOUNT_SID"
    twilio_auth_token_env_var: str = "ACC_TWILIO_AUTH_TOKEN"
    twilio_from_number_env_var: str = "ACC_TWILIO_FROM_NUMBER"

    dashboard_base_url: str = "http://localhost:3000"

    # Default policy (Section 5 of the addendum). All overridable per-user in
    # NotificationSettings; these are only the factory defaults.
    default_quiet_hours_start: str = "21:00"
    default_quiet_hours_end: str = "08:00"
    default_sms_daily_limit: int = 5
    default_email_daily_limit: int = 50

    max_model_budget_usd_per_day: float = 20.0
    max_model_budget_usd_per_agent_per_day: float = 8.0
    max_scheduled_runs_per_day: int = 200
    max_concurrent_app_dev_jobs: int = 2


@lru_cache
def get_settings() -> Settings:
    return Settings()
