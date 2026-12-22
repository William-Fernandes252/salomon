"""Streamable HTTP MCP server (2026-07-28) wrapping B3 quotes, OHLCV, and distributions."""

from __future__ import annotations

from typing import Any

import uvicorn
from fastapi import FastAPI

from salomon_core.ports import MarketBenchmarkReader
from salomon_core.settings import SalomonSettings
from salomon_market_data import DuckDbMarketBenchmarkReader, McpToolSpec, build_mcp_app


def create_app(reader: MarketBenchmarkReader | None = None) -> FastAPI:
    """Builds the b3-quotes-mcp Streamable HTTP FastAPI app."""
    settings = SalomonSettings()
    resolved_reader = reader or DuckDbMarketBenchmarkReader(settings=settings)

    async def get_b3_quote(args: dict[str, Any]) -> dict[str, Any]:
        ticker = str(args.get("ticker") or "").strip().upper()
        if not ticker:
            msg = "Parameter 'ticker' is required."
            raise ValueError(msg)
        quote = await resolved_reader.get_b3_quote(ticker)
        if quote is None:
            msg = f"No B3 quote available for ticker '{ticker}'."
            raise LookupError(msg)
        return quote.model_dump(mode="json")

    async def get_b3_ohlcv(args: dict[str, Any]) -> dict[str, Any]:
        ticker = str(args.get("ticker") or "").strip().upper()
        if not ticker:
            msg = "Parameter 'ticker' is required."
            raise ValueError(msg)
        limit = int(args.get("limit") or 252)
        snap = await resolved_reader.get_b3_ohlcv(ticker, limit=max(1, min(limit, 1000)))
        return snap.model_dump(mode="json")

    async def get_b3_distributions(args: dict[str, Any]) -> dict[str, Any]:
        ticker = str(args.get("ticker") or "").strip().upper()
        if not ticker:
            msg = "Parameter 'ticker' is required."
            raise ValueError(msg)
        limit = int(args.get("limit") or 60)
        snap = await resolved_reader.get_b3_distributions(ticker, limit=max(1, min(limit, 500)))
        return snap.model_dump(mode="json")

    tools = [
        McpToolSpec(
            name="get_b3_quote",
            description="Returns B3 quote separating unadjusted price, split-adjusted price, and unverified headline yield.",
            input_schema={
                "type": "object",
                "properties": {"ticker": {"type": "string"}},
                "required": ["ticker"],
                "additionalProperties": False,
            },
            handler=get_b3_quote,
        ),
        McpToolSpec(
            name="get_b3_ohlcv",
            description="Returns historical B3 EOD OHLCV bars keeping unadjusted and split-adjusted closes separate.",
            input_schema={
                "type": "object",
                "properties": {
                    "ticker": {"type": "string"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 1000},
                },
                "required": ["ticker"],
                "additionalProperties": False,
            },
            handler=get_b3_ohlcv,
        ),
        McpToolSpec(
            name="get_b3_distributions",
            description="Returns historical B3 cash dividend, JCP, or FII distribution events.",
            input_schema={
                "type": "object",
                "properties": {
                    "ticker": {"type": "string"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 500},
                },
                "required": ["ticker"],
                "additionalProperties": False,
            },
            handler=get_b3_distributions,
        ),
    ]
    return build_mcp_app(server_name="b3-quotes-mcp", tools=tools)


app = create_app()


def main() -> None:
    uvicorn.run("salomon_b3_quotes_mcp.main:app", host="0.0.0.0", port=8012)  # noqa: S104


if __name__ == "__main__":
    main()
