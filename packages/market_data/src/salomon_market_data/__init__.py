"""Shared market data adapters, atomic Parquet publisher, and read-only DuckDB reader."""

from salomon_market_data.bcb import (
    SERIES_CDI_ANNUAL,
    SERIES_IPCA_MONTHLY,
    SERIES_SELIC_TARGET,
    SERIES_TR_MONTHLY,
    BcbClient,
    iter_sgs_windows,
)
from salomon_market_data.brapi import BrapiClient
from salomon_market_data.duckdb_reader import DuckDbMarketBenchmarkReader
from salomon_market_data.fipezap import (
    FipeZapClient,
    load_fipezap_xlsx_file,
    parse_fipezap_xlsx_bytes,
)
from salomon_market_data.mcp_http import MCP_PROTOCOL_VERSION, McpToolSpec, build_mcp_app
from salomon_market_data.parquet_store import (
    DATASET_B3_DISTRIBUTIONS,
    DATASET_B3_OHLCV,
    DATASET_FIPEZAP,
    DATASET_MACRO,
    DATASET_TESOURO,
    ParquetSnapshotPublisher,
)
from salomon_market_data.tesouro import TesouroClient, parse_tesouro_ipca_csv

__all__ = [
    "DATASET_B3_DISTRIBUTIONS",
    "DATASET_B3_OHLCV",
    "DATASET_FIPEZAP",
    "DATASET_MACRO",
    "DATASET_TESOURO",
    "MCP_PROTOCOL_VERSION",
    "SERIES_CDI_ANNUAL",
    "SERIES_IPCA_MONTHLY",
    "SERIES_SELIC_TARGET",
    "SERIES_TR_MONTHLY",
    "BcbClient",
    "BrapiClient",
    "DuckDbMarketBenchmarkReader",
    "FipeZapClient",
    "McpToolSpec",
    "ParquetSnapshotPublisher",
    "TesouroClient",
    "build_mcp_app",
    "iter_sgs_windows",
    "load_fipezap_xlsx_file",
    "parse_fipezap_xlsx_bytes",
    "parse_tesouro_ipca_csv",
]
