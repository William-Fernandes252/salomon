"""Streamable HTTP MCP protocol tests for cvm-bcb-mcp."""

from datetime import date
from decimal import Decimal

import httpx

from salomon_core.benchmarks import (
    B3DistributionsSnapshot,
    B3OhlcvSnapshot,
    B3QuoteSnapshot,
    BenchmarkProvenance,
    FipeZapCityBenchmark,
    FipeZapSnapshot,
    MacroBenchmarkSnapshot,
    PropertySegment,
    TesouroIpcaBondQuote,
    TesouroIpcaCurveSnapshot,
)
from salomon_cvm_bcb_mcp.main import create_app


class _StubReader:
    async def get_macro_snapshot(self) -> MacroBenchmarkSnapshot:
        return MacroBenchmarkSnapshot(
            ipca_12m_pct=Decimal("4.50"),
            selic_target_annual_pct=Decimal("12.25"),
            provenance=BenchmarkProvenance(
                source="parquet_snapshot",
                dataset="macro_series_vintage",
                as_of_date=date(2026, 12, 18),
            ),
        )

    async def get_tesouro_ipca_curve(self) -> TesouroIpcaCurveSnapshot:
        return TesouroIpcaCurveSnapshot(
            bonds=[
                TesouroIpcaBondQuote(
                    bond_name="Tesouro IPCA+ 2035",
                    maturity_date=date(2035, 8, 15),
                    years_to_maturity=Decimal("8.66"),
                    buy_real_rate_pct=Decimal("6.80"),
                    reference_date=date(2026, 12, 18),
                )
            ],
            provenance=BenchmarkProvenance(
                source="parquet_snapshot",
                dataset="tesouro_ipca_curve",
                as_of_date=date(2026, 12, 18),
            ),
        )

    async def list_fipezap_benchmarks(
        self, *, city: str | None = None, segment: PropertySegment | None = None
    ) -> FipeZapSnapshot:
        return FipeZapSnapshot(
            items=[
                FipeZapCityBenchmark(
                    city=city or "São Paulo",
                    segment=segment or "residential",
                    month="2026-11",
                    avg_sale_price_m2_brl=Decimal("11200.00"),
                    avg_rent_price_m2_brl=Decimal("56.00"),
                    gross_yield_pct=Decimal("6.00"),
                )
            ],
            provenance=BenchmarkProvenance(
                source="parquet_snapshot",
                dataset="fipezap_city_indices",
                as_of_date=date(2026, 11, 1),
            ),
        )

    async def get_b3_quote(self, ticker: str) -> B3QuoteSnapshot | None:
        return None

    async def get_b3_ohlcv(self, ticker: str, *, limit: int = 252) -> B3OhlcvSnapshot:
        raise NotImplementedError

    async def get_b3_distributions(
        self, ticker: str, *, limit: int = 60
    ) -> B3DistributionsSnapshot:
        raise NotImplementedError


async def test_cvm_bcb_mcp_initialize_list_and_call() -> None:
    app = create_app(reader=_StubReader())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        init_res = await client.post(
            "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"}
        )
        assert init_res.status_code == 200
        assert init_res.json()["result"]["protocolVersion"] == "2026-07-28"

        list_res = await client.post(
            "/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
        )
        names = [t["name"] for t in list_res.json()["result"]["tools"]]
        assert set(names) == {
            "get_bcb_macro_series",
            "get_tesouro_benchmark_curve",
            "get_fipezap_benchmark",
        }

        call_res = await client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "get_tesouro_benchmark_curve", "arguments": {}},
            },
        )
        assert call_res.status_code == 200
        payload = call_res.json()["result"]["structuredContent"]
        assert payload["bonds"][0]["buy_real_rate_pct"] == "6.80"
