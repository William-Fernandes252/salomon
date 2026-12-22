"""Streamable HTTP MCP server (2026-07-28) wrapping BCB, Tesouro IPCA+, and FipeZAP."""

from __future__ import annotations

from typing import Any, Literal

import uvicorn
from fastapi import FastAPI

from salomon_core.ports import MarketBenchmarkReader
from salomon_core.settings import SalomonSettings
from salomon_market_data import DuckDbMarketBenchmarkReader, McpToolSpec, build_mcp_app


def create_app(reader: MarketBenchmarkReader | None = None) -> FastAPI:
    """Builds the cvm-bcb-mcp Streamable HTTP FastAPI app."""
    settings = SalomonSettings()
    resolved_reader = reader or DuckDbMarketBenchmarkReader(settings=settings)

    async def get_bcb_macro_series(_args: dict[str, Any]) -> dict[str, Any]:
        snap = await resolved_reader.get_macro_snapshot()
        return snap.model_dump(mode="json")

    async def get_tesouro_benchmark_curve(_args: dict[str, Any]) -> dict[str, Any]:
        snap = await resolved_reader.get_tesouro_ipca_curve()
        return snap.model_dump(mode="json")

    async def get_fipezap_benchmark(args: dict[str, Any]) -> dict[str, Any]:
        city = str(args["city"]) if args.get("city") else None
        raw_seg = str(args["segment"]).lower() if args.get("segment") else None
        segment: Literal["residential", "commercial"] | None = (
            raw_seg if raw_seg in {"residential", "commercial"} else None
        )
        snap = await resolved_reader.list_fipezap_benchmarks(city=city, segment=segment)
        return snap.model_dump(mode="json")

    tools = [
        McpToolSpec(
            name="get_bcb_macro_series",
            description="Returns latest Brazilian macro indicators (IPCA 12m, Focus IPCA, Selic, CDI, TR) with provenance.",
            input_schema={"type": "object", "properties": {}, "additionalProperties": False},
            handler=get_bcb_macro_series,
        ),
        McpToolSpec(
            name="get_tesouro_benchmark_curve",
            description="Returns the latest Tesouro IPCA+ Principal (NTN-B Principal) maturity curve with real rates.",
            input_schema={"type": "object", "properties": {}, "additionalProperties": False},
            handler=get_tesouro_benchmark_curve,
        ),
        McpToolSpec(
            name="get_fipezap_benchmark",
            description="Queries FipeZAP city average sale price/m2, rent/m2, and gross rental yield benchmarks.",
            input_schema={
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "Optional city name filter."},
                    "segment": {
                        "type": "string",
                        "enum": ["residential", "commercial"],
                        "description": "Optional property segment filter.",
                    },
                },
                "additionalProperties": False,
            },
            handler=get_fipezap_benchmark,
        ),
    ]
    return build_mcp_app(server_name="cvm-bcb-mcp", tools=tools)


app = create_app()


def main() -> None:
    uvicorn.run("salomon_cvm_bcb_mcp.main:app", host="0.0.0.0", port=8011)  # noqa: S104


if __name__ == "__main__":
    main()
