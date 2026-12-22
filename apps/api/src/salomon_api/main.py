"""FastAPI application factory for Salomon API."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Literal

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncEngine

import salomon_engine_py as engine
from salomon_api.auth import create_auth_provider, create_credential_provider
from salomon_api.extraction.anthropic_fii_extractor import AnthropicFIIAuditExtractor
from salomon_api.routes.benchmarks import create_benchmarks_router
from salomon_api.routes.fii_audits import create_fii_router
from salomon_api.routes.real_estate import create_real_estate_router
from salomon_api.services.fii_audit_service import FIIAuditService
from salomon_api.services.real_estate_service import RealEstateUnderwritingService
from salomon_api.storage.db import create_session_factory
from salomon_api.storage.in_memory_fii_repo import (
    InMemoryDocumentStore,
    InMemoryFIIAuditRepository,
)
from salomon_api.storage.in_memory_real_estate_repo import (
    InMemoryRealEstateUnderwritingRepository,
)
from salomon_api.storage.postgres_fii_repo import PostgresFIIAuditRepository
from salomon_api.storage.postgres_real_estate_repo import (
    PostgresRealEstateUnderwritingRepository,
)
from salomon_api.storage.s3_store import ObstoreDocumentStore
from salomon_core.domain import PercentagePoints
from salomon_core.ports import (
    AuthProvider,
    CredentialProvider,
    DocumentStore,
    FIIAuditExtractor,
    FIIAuditRepository,
    MarketBenchmarkReader,
    RealEstateUnderwritingRepository,
)
from salomon_core.settings import DeploymentMode, Edition, SalomonSettings
from salomon_market_data import DuckDbMarketBenchmarkReader


class HealthResponse(BaseModel):
    """Service liveness and runtime topology summary."""

    status: Literal["ok"] = "ok"
    deployment_mode: DeploymentMode
    edition: Edition
    engine_version: str


class NetYieldRequest(BaseModel):
    """Inputs for deterministic after-tax yield calculation in Rust."""

    principal: Decimal = Field(gt=Decimal("0"))
    annual_gross_income: Decimal = Field(ge=Decimal("0"))
    tax_pct: PercentagePoints


class NetYieldResponse(BaseModel):
    """Deterministic yield output backed by rust_decimal and SHA-256 audit hash."""

    gross_yield_pct: Decimal
    net_yield_pct: Decimal
    calculation_hash: str


def _build_default_storage(
    settings: SalomonSettings,
) -> tuple[
    FIIAuditRepository,
    RealEstateUnderwritingRepository,
    DocumentStore,
    AsyncEngine | None,
]:
    if settings.storage_backend == "postgres":
        db_engine, session_factory = create_session_factory(settings.database_url)
        repo: FIIAuditRepository = PostgresFIIAuditRepository(session_factory)
        re_repo: RealEstateUnderwritingRepository = PostgresRealEstateUnderwritingRepository(
            session_factory
        )
        store: DocumentStore = ObstoreDocumentStore(
            bucket=settings.s3_bucket,
            endpoint_url=settings.s3_endpoint_url,
            region=settings.s3_region,
            access_key=settings.s3_access_key,
            secret_key=settings.s3_secret_key.get_secret_value(),
        )
        return (repo, re_repo, store, db_engine)

    return (
        InMemoryFIIAuditRepository(),
        InMemoryRealEstateUnderwritingRepository(),
        InMemoryDocumentStore(),
        None,
    )


def create_app(
    settings: SalomonSettings | None = None,
    *,
    repository: FIIAuditRepository | None = None,
    real_estate_repository: RealEstateUnderwritingRepository | None = None,
    document_store: DocumentStore | None = None,
    benchmark_reader: MarketBenchmarkReader | None = None,
    extractor: FIIAuditExtractor | None = None,
    auth_provider: AuthProvider | None = None,
    credential_provider: CredentialProvider | None = None,
) -> FastAPI:
    """Builds the FastAPI application with explicit CORS, RLS wiring, and versioned routes."""
    runtime_settings = settings or SalomonSettings()

    db_engine_to_dispose: AsyncEngine | None = None
    if repository is None or real_estate_repository is None or document_store is None:
        default_repo, default_re_repo, default_store, db_engine_to_dispose = _build_default_storage(
            runtime_settings
        )
        resolved_repo = repository or default_repo
        resolved_re_repo = real_estate_repository or default_re_repo
        resolved_store = document_store or default_store
    else:
        resolved_repo = repository
        resolved_re_repo = real_estate_repository
        resolved_store = document_store

    resolved_benchmarks: MarketBenchmarkReader = benchmark_reader or DuckDbMarketBenchmarkReader(
        settings=runtime_settings,
        document_store=resolved_store if runtime_settings.storage_backend == "postgres" else None,
    )

    resolved_auth = create_auth_provider(runtime_settings, auth_provider=auth_provider)
    resolved_credentials = credential_provider or create_credential_provider(runtime_settings)

    def build_extractor(api_key: str) -> FIIAuditExtractor:
        return AnthropicFIIAuditExtractor(
            api_key=api_key,
            model_id=runtime_settings.anthropic_model_extraction,
            pricing=runtime_settings.anthropic_extraction_pricing,
            max_retries=runtime_settings.anthropic_max_retries,
        )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        yield
        if db_engine_to_dispose is not None:
            await db_engine_to_dispose.dispose()

    application = FastAPI(
        title="Salomon API",
        version="0.1.0",
        description="Open-core multi-asset investment research workbench API.",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=runtime_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/api/v1/health", response_model=HealthResponse, tags=["system"])
    async def health() -> HealthResponse:
        return HealthResponse(
            deployment_mode=runtime_settings.deployment_mode,
            edition=runtime_settings.edition,
            engine_version=engine.engine_version(),
        )

    @application.post(
        "/api/v1/calculations/net-yield",
        response_model=NetYieldResponse,
        tags=["calculations"],
    )
    async def calculate_net_yield(payload: NetYieldRequest) -> NetYieldResponse:
        try:
            result = engine.compute_net_yield_pct(
                principal=payload.principal,
                annual_gross_income=payload.annual_gross_income,
                tax_pct=payload.tax_pct,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

        return NetYieldResponse(
            gross_yield_pct=result.gross_yield_pct,
            net_yield_pct=result.net_yield_pct,
            calculation_hash=result.calculation_hash,
        )

    fii_service = FIIAuditService(
        settings=runtime_settings,
        repository=resolved_repo,
        document_store=resolved_store,
        extractor=extractor,
        credential_provider=resolved_credentials,
        extractor_factory=build_extractor,
    )
    application.include_router(create_fii_router(service=fii_service, auth_provider=resolved_auth))

    real_estate_service = RealEstateUnderwritingService(
        repository=resolved_re_repo,
        fii_repository=resolved_repo,
    )
    application.include_router(
        create_real_estate_router(service=real_estate_service, auth_provider=resolved_auth)
    )
    application.include_router(create_benchmarks_router(reader=resolved_benchmarks))

    return application


app = create_app()
