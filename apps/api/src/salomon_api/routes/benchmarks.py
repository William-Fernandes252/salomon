"""Read-only market benchmark routes backed by Parquet/DuckDB with live fallback."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from salomon_core.benchmarks import (
    B3QuoteSnapshot,
    FipeZapSnapshot,
    MacroBenchmarkSnapshot,
    PropertySegment,
    TesouroIpcaCurveSnapshot,
)
from salomon_core.ports import MarketBenchmarkReader


def create_benchmarks_router(*, reader: MarketBenchmarkReader) -> APIRouter:
    """Builds the read-only `/api/v1/benchmarks` router."""
    router = APIRouter(prefix="/api/v1/benchmarks", tags=["benchmarks"])

    @router.get("/macro", response_model=MacroBenchmarkSnapshot)
    async def get_macro_benchmark() -> MacroBenchmarkSnapshot:
        return await reader.get_macro_snapshot()

    @router.get("/tesouro-ipca", response_model=TesouroIpcaCurveSnapshot)
    async def get_tesouro_ipca_curve() -> TesouroIpcaCurveSnapshot:
        return await reader.get_tesouro_ipca_curve()

    @router.get("/fipezap", response_model=FipeZapSnapshot)
    async def get_fipezap_benchmarks(
        city: Annotated[str | None, Query()] = None,
        segment: Annotated[PropertySegment | None, Query()] = None,
    ) -> FipeZapSnapshot:
        return await reader.list_fipezap_benchmarks(city=city, segment=segment)

    @router.get("/fii-quotes/{ticker}", response_model=B3QuoteSnapshot)
    async def get_fii_quote(ticker: str) -> B3QuoteSnapshot:
        quote = await reader.get_b3_quote(ticker)
        if quote is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No B3 quote available for ticker '{ticker.strip().upper()}'.",
            )
        return quote

    return router
