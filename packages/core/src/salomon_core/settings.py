"""Environment-driven runtime settings shared across API, worker, and MCP adapters."""

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DeploymentMode = Literal["self_hosted", "saas"]
Edition = Literal["mit", "ee"]
AuthMode = Literal["local_single_user", "oidc"]


class SalomonSettings(BaseSettings):
    """Canonical settings contract for identical SaaS and self-hosted deployments."""

    model_config = SettingsConfigDict(
        env_prefix="SALOMON_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    deployment_mode: DeploymentMode = "self_hosted"
    edition: Edition = "mit"
    auth_mode: AuthMode = "local_single_user"
    default_workspace_id: str = "00000000-0000-0000-0000-000000000001"
    document_parser: str = "docling"

    database_url: str = "postgresql+asyncpg://salomon:salomon@localhost:5432/salomon"
    valkey_url: str = "redis://localhost:6379/0"
    s3_endpoint_url: str | None = "http://localhost:9000"
    s3_bucket: str = "salomon-documents"

    anthropic_model_triage: str = "claude-haiku-5-5"
    anthropic_model_extraction: str = "claude-sonnet-5-5"
    anthropic_model_critic: str = "claude-opus-5-5"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
