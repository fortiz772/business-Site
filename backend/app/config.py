"""Application configuration.

All secrets are read from environment variables / a secrets manager at
deploy time. Nothing here or anywhere else in the codebase may contain a
real credential, phone number, or email address — see SECURITY.md.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal, Optional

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
    # Base URL of this API itself, used to build OAuth redirect URIs that
    # must point back to our own /connections/*/callback endpoints.
    api_base_url: str = "http://localhost:8000"
    # Extra CORS-allowed origins beyond dashboard_base_url, comma-separated
    # (e.g. a Netlify preview URL alongside the production one). Hosted
    # deployments where the frontend and backend live on different domains
    # need this set — see README.md "Deploying".
    extra_cors_origins: str = ""

    @property
    def cors_allowed_origins(self) -> list[str]:
        extra = [origin.strip() for origin in self.extra_cors_origins.split(",") if origin.strip()]
        return [self.dashboard_base_url, *extra]

    # --- Real connection providers (Section: "Make sure I'm able to
    # connect to everything"). Each is disabled until you register your
    # own developer app with the provider and set these env vars — see
    # README.md "Connecting Google" / "Connecting Plaid" / etc. Storing
    # only the *name* of the env var (matching the existing gmail_*/
    # twilio_* fields above) keeps the actual secret out of this object
    # entirely; it's read directly from os.environ at the point of use.
    google_oauth_enabled: bool = False
    google_oauth_client_id_env_var: str = "ACC_GOOGLE_OAUTH_CLIENT_ID"
    google_oauth_client_secret_env_var: str = "ACC_GOOGLE_OAUTH_CLIENT_SECRET"

    plaid_enabled: bool = False
    plaid_env: Literal["sandbox", "production"] = "sandbox"
    plaid_client_id_env_var: str = "ACC_PLAID_CLIENT_ID"
    plaid_secret_env_var: str = "ACC_PLAID_SECRET"

    linkedin_oauth_enabled: bool = False
    linkedin_client_id_env_var: str = "ACC_LINKEDIN_CLIENT_ID"
    linkedin_client_secret_env_var: str = "ACC_LINKEDIN_CLIENT_SECRET"

    freelancer_oauth_enabled: bool = False
    freelancer_client_id_env_var: str = "ACC_FREELANCER_CLIENT_ID"
    freelancer_client_secret_env_var: str = "ACC_FREELANCER_CLIENT_SECRET"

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

    # Model tiering: the Chief of Staff coordinates and reasons across all
    # five specialists at once (cross-domain conflicts, prioritization,
    # combining structured results honestly rather than taking any one
    # claim at face value), so it runs on a strictly more capable model
    # than any individual specialist, which only ever handles one bounded
    # domain at a time. Override with whatever your OpenAI account
    # actually has access to — these are defaults, not guarantees.
    chief_of_staff_model: str = "gpt-5"
    specialist_model: str = "gpt-5-mini"
    # Only applied if set (None = leave the model's own default alone);
    # most useful when chief_of_staff_model is a reasoning-capable model.
    chief_of_staff_reasoning_effort: Optional[Literal["minimal", "low", "medium", "high"]] = "high"
    specialist_reasoning_effort: Optional[Literal["minimal", "low", "medium", "high"]] = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
