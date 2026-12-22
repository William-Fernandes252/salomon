"""Streamable HTTP MCP protocol tests for b3-quotes-mcp."""

from datetime import date
from decimal import Decimal

import httpx

from salomon_b3_quotes_mcp.main import create_app
from salomon_core.benchmarks import (
    B3DistributionEvent,
    B3DistributionsSnapshot,
    B3OhlcvBar,
    B3OhlcvSnapshot,
    B3QuoteSnapshot,
    BenchmarkProvenance,
    FipeZapSnapshot,
    MacroBenchmarkSnapshot,
    PropertySegment,
    TesouroIpcaCurveSnapshot,
)


class _StubReader:
    async def get_macro_snapshot(self) -> MacroBenchmarkSnapshot:
        raise NotImplementedError

    async def get_tesouro_ipca_curve(self) -> TesouroIpcaCurveSnapshot:
        raise NotImplementedError

    async def list_fipezap_benchmarks(
        self, *, city: str | None = None, segment: PropertySegment | None = None
    ) -> FipeZapSnapshot:
        raise NotImplementedError

    async def get_b3_quote(self, ticker: str) -> B3QuoteSnapshot | None:
        return B3QuoteSnapshot(
            ticker=ticker,
            regular_market_price_brl=Decimal("155.00"),
            trailing_monthly_headline_yield_pct=Decimal("0.71"),
            provenance=BenchmarkProvenance(
                source="parquet_snapshot",
                dataset="market_eod_ohlcv",
                as_of_date=date(2026, 12, 18),
            ),
        )

    async def get_b3_ohlcv(self, ticker: str, *, limit: int = 252) -> B3OhlcvSnapshot:
        return B3OhlcvSnapshot(
            ticker=ticker,
            bars=[
                B3OhlcvBar(
                    ticker=ticker,
                    trading_date=date(2026, 12, 18),
                    open_brl=Decimal("154"),
                    high_brl=Decimal("156"),
                    low_brl=Decimal("153"),
                    close_unadjusted_brl=Decimal("155"),
                    close_split_adjusted_brl=Decimal("155"),
                    volume=100000,
                )
            ],
            provenance=BenchmarkProvenance(
                source="parquet_snapshot",
                dataset="market_eod_ohlcv",
                as_of_date=date(2026, 12, 18),
            ),
        )

    async def get_b3_distributions(
        self, ticker: str, *, limit: int = 60
    ) -> B3DistributionsSnapshot:
        return B3DistributionsSnapshot(
            ticker=ticker,
            events=[
                B3DistributionEvent(
                    ticker=ticker,
                    payment_date=date(2026, 12, 15),
                    amount_per_share_brl=Decimal("1.10"),
                )
            ],
            provenance=BenchmarkProvenance(
                source="parquet_snapshot",
                dataset="market_b3_distributions",
                as_of_date=date(2026, 12, 15),
            ),
        )


async def test_b3_quotes_mcp_calls_quote_tool() -> None:
    app = create_app(reader=_StubReader())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        call_res = await client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "get_b3_quote", "arguments": {"ticker": "HGLG11"}},
            },
        )
        assert call_res.status_code == 200
        payload = call_res.json()["result"]["structuredContent"]
        assert payload["yield_label"] == "unverified_headline_yield"
        assert payload["regular_market_price_brl"] == "155.00"
