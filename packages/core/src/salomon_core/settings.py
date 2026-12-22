"""Environment-driven runtime settings shared across API, worker, and MCP adapters."""

from decimal import Decimal
from typing import Literal, Self

from pydantic import AliasChoices, BaseModel, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DeploymentMode = Literal["self_hosted", "saas"]
Edition = Literal["mit", "ee"]
AuthMode = Literal["local_single_user", "oidc"]
StorageBackend = Literal["memory", "postgres"]


class ModelPricing(BaseModel):
    """USD prices per 1M tokens for the configured Anthropic model, used for spend estimates."""

    input_usd_per_mtok: Decimal = Field(default=Decimal("2.00"), ge=Decimal("0"))
    output_usd_per_mtok: Decimal = Field(default=Decimal("10.00"), ge=Decimal("0"))
    cache_write_usd_per_mtok: Decimal = Field(default=Decimal("2.50"), ge=Decimal("0"))
    cache_read_usd_per_mtok: Decimal = Field(default=Decimal("0.10"), ge=Decimal("0"))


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
    storage_backend: StorageBackend = "postgres"
    default_workspace_id: str = "00000000-0000-0000-0000-000000000001"
    document_parser: str = "auto"
    max_upload_bytes: int = 25 * 1024 * 1024

    database_url: str = "postgresql+asyncpg://salomon:salomon@localhost:5432/salomon"
    valkey_url: str = "redis://localhost:6379/0"
    s3_endpoint_url: str | None = "http://localhost:9000"
    s3_bucket: str = "salomon-documents"
    s3_region: str = "us-east-1"
    s3_access_key: str = Field(
        default="salomondev",
        validation_alias=AliasChoices(
            "SALOMON_S3_ACCESS_KEY", "RUSTFS_ACCESS_KEY", "AWS_ACCESS_KEY_ID"
        ),
    )
    s3_secret_key: SecretStr = Field(
        default=SecretStr("salomondevsecret"),
        validation_alias=AliasChoices(
            "SALOMON_S3_SECRET_KEY", "RUSTFS_SECRET_KEY", "AWS_SECRET_ACCESS_KEY"
        ),
    )

    anthropic_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("SALOMON_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY"),
    )
    anthropic_model_triage: str = "claude-haiku-5-5"
    anthropic_model_extraction: str = "claude-sonnet-5-5"
    anthropic_model_critic: str = "claude-opus-5-5"
    anthropic_extraction_pricing: ModelPricing = Field(default_factory=ModelPricing)
    anthropic_max_retries: int = Field(default=4, ge=0, le=10)
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    # Market data, Parquet/DuckDB snapshots & external benchmark feeds (ADR-0006 / ADR-0007)
    parquet_local_dir: str = ".salomon-data/public/parquet"
    fipezap_xlsx_url: str = (
        "https://downloads.fipe.org.br/indices/fipezap/fipezap-serieshistoricas.xlsx"
    )
    tesouro_csv_url: str = (
        "https://www.tesourotransparente.gov.br/ckan/dataset/"
        "df56aa42-484a-4a59-8184-7676580c81e3/resource/"
        "796d2059-14e9-44e3-80c9-2d9e30b1408f/download/PrecoTaxaTesouroDireto.csv"
    )
    brapi_api_token: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("SALOMON_BRAPI_API_TOKEN", "BRAPI_API_TOKEN"),
    )
    market_data_cache_ttl_seconds: int = Field(default=900, ge=0, le=86400)
    enable_live_benchmark_fallback: bool = True

    @model_validator(mode="after")
    def _reject_unauthenticated_saas(self) -> Self:
        """Fail closed: a hosted multi-tenant deployment must never run single-user auth."""
        if self.deployment_mode == "saas" and self.auth_mode == "local_single_user":
            msg = "SALOMON_DEPLOYMENT_MODE=saas requires SALOMON_AUTH_MODE=oidc."
            raise ValueError(msg)
        return self
