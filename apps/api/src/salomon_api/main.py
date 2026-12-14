"""FastAPI application factory for Salomon API."""

from decimal import Decimal
from typing import Literal

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import salomon_engine_py as engine
from salomon_core.domain import PercentagePoints
from salomon_core.settings import DeploymentMode, Edition, SalomonSettings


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


def create_app(settings: SalomonSettings | None = None) -> FastAPI:
    """Builds the FastAPI application with explicit CORS and versioned routes."""
    runtime_settings = settings or SalomonSettings()

    application = FastAPI(
        title="Salomon API",
        version="0.1.0",
        description="Open-core multi-asset investment research workbench API.",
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

    return application


app = create_app()
