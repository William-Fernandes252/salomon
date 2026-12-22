"""Entrypoint for Salomon's unified worker (--once for EventBridge, --loop for Compose cron)."""

from __future__ import annotations

import argparse
import asyncio
import logging
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from salomon_core.benchmarks import (
    FipeZapSnapshot,
    MacroBenchmarkSnapshot,
    MacroSeriesPoint,
    TesouroIpcaCurveSnapshot,
)
from salomon_core.settings import SalomonSettings
from salomon_market_data import (
    BcbClient,
    BrapiClient,
    FipeZapClient,
    ParquetSnapshotPublisher,
    TesouroClient,
    load_fipezap_xlsx_file,
)
from salomon_parsing.registry import create_default_registry

logger = logging.getLogger("salomon.worker")


class _BcbFetcher(Protocol):
    async def fetch_macro_bundle(self) -> tuple[list[MacroSeriesPoint], MacroBenchmarkSnapshot]: ...


class _TesouroFetcher(Protocol):
    async def fetch_ipca_curve(self) -> TesouroIpcaCurveSnapshot: ...


class _FipeZapFetcher(Protocol):
    async def fetch_benchmarks(self) -> FipeZapSnapshot: ...


async def sync_market_data(
    settings: SalomonSettings,
    *,
    fipezap_xlsx: Path | None = None,
    b3_tickers: Sequence[str] = (),
    publisher: ParquetSnapshotPublisher | None = None,
    bcb_client: _BcbFetcher | None = None,
    tesouro_client: _TesouroFetcher | None = None,
    fipezap_client: _FipeZapFetcher | None = None,
    brapi_client: BrapiClient | None = None,
) -> dict[str, str]:
    """Sole writer publishing atomic Parquet snapshots under `public/parquet/` (ADR-0006)."""
    writer = publisher or ParquetSnapshotPublisher(local_dir=settings.parquet_local_dir)
    outcomes: dict[str, str] = {}

    bcb = bcb_client or BcbClient()
    try:
        points, _ = await bcb.fetch_macro_bundle()
        path = await writer.write_macro_series(points)
        outcomes["macro_series_vintage"] = f"ok:{len(points)}:{path.name}"
    except Exception as exc:
        logger.warning("BCB macro ETL skipped: %s", exc)
        outcomes["macro_series_vintage"] = f"error:{exc}"

    tesouro = tesouro_client or TesouroClient(csv_url=settings.tesouro_csv_url)
    try:
        curve = await tesouro.fetch_ipca_curve()
        path = await writer.write_tesouro_curve(curve.bonds)
        outcomes["tesouro_ipca_curve"] = f"ok:{len(curve.bonds)}:{path.name}"
    except Exception as exc:
        logger.warning("Tesouro IPCA+ ETL skipped: %s", exc)
        outcomes["tesouro_ipca_curve"] = f"error:{exc}"

    try:
        if fipezap_xlsx is not None:
            fz_snap = load_fipezap_xlsx_file(fipezap_xlsx)
        else:
            fz_client = fipezap_client or FipeZapClient(xlsx_url=settings.fipezap_xlsx_url)
            fz_snap = await fz_client.fetch_benchmarks()
        path = await writer.write_fipezap_benchmarks(fz_snap.items)
        outcomes["fipezap_city_indices"] = f"ok:{len(fz_snap.items)}:{path.name}"
    except Exception as exc:
        logger.warning("FipeZAP ETL skipped: %s", exc)
        outcomes["fipezap_city_indices"] = f"error:{exc}"

    cleaned_tickers = [t.strip().upper() for t in b3_tickers if t.strip()]
    if cleaned_tickers:
        brapi = brapi_client or BrapiClient(
            api_token=settings.brapi_api_token.get_secret_value()
            if settings.brapi_api_token is not None
            else None,
            valkey_url=settings.valkey_url,
            cache_ttl_seconds=settings.market_data_cache_ttl_seconds,
        )
        all_bars = []
        all_dists = []
        for ticker in cleaned_tickers:
            try:
                _, bars, dists = await brapi.fetch_bundle(ticker)
                all_bars.extend(bars)
                all_dists.extend(dists)
            except Exception as exc:
                logger.warning("Brapi sync skipped for %s: %s", ticker, exc)
        if all_bars or all_dists:
            await writer.write_b3_market_data(bars=all_bars, distributions=all_dists)
            outcomes["market_eod_ohlcv"] = f"ok:{len(all_bars)}bars:{len(all_dists)}dists"
        else:
            outcomes["market_eod_ohlcv"] = "skipped:no_data"

    return outcomes


def run_once(
    settings: SalomonSettings | None = None,
    *,
    do_sync_market_data: bool = False,
    fipezap_xlsx: Path | None = None,
    b3_tickers: Sequence[str] = (),
) -> str:
    """Executes one deterministic worker pass and returns the resolved parser adapter name."""
    runtime_settings = settings or SalomonSettings()
    registry = create_default_registry()
    parser = registry.resolve(runtime_settings.document_parser)

    if do_sync_market_data or fipezap_xlsx is not None or b3_tickers:
        outcomes = asyncio.run(
            sync_market_data(
                runtime_settings,
                fipezap_xlsx=fipezap_xlsx,
                b3_tickers=b3_tickers,
            )
        )
        logger.info("Market data Parquet sync outcomes: %s", outcomes)

    logger.info(
        "Worker tick complete (mode=%s, edition=%s, parser=%s)",
        runtime_settings.deployment_mode,
        runtime_settings.edition,
        parser.parser_name,
    )
    return parser.parser_name


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="salomon-worker")
    parser.add_argument(
        "--loop",
        action="store_true",
        help="Run continuously on an interval (for self-hosted Docker Compose).",
    )
    parser.add_argument(
        "--interval-seconds",
        type=int,
        default=3600,
        help="Sleep duration between ticks when --loop is enabled.",
    )
    parser.add_argument(
        "--sync-market-data",
        action="store_true",
        help="Publish atomic Parquet snapshots for BCB, Tesouro IPCA+, and FipeZAP.",
    )
    parser.add_argument(
        "--fipezap-xlsx",
        type=Path,
        default=None,
        help="Optional local FipeZAP Excel workbook path for offline ingestion.",
    )
    parser.add_argument(
        "--b3-tickers",
        type=str,
        default="",
        help="Optional comma-separated B3 tickers to sync via Brapi (e.g. HGLG11,KNRI11).",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    tickers = [t.strip() for t in args.b3_tickers.split(",") if t.strip()]

    if not args.loop:
        run_once(
            do_sync_market_data=args.sync_market_data,
            fipezap_xlsx=args.fipezap_xlsx,
            b3_tickers=tickers,
        )
        return 0

    while True:
        run_once(
            do_sync_market_data=args.sync_market_data,
            fipezap_xlsx=args.fipezap_xlsx,
            b3_tickers=tickers,
        )
        time.sleep(max(args.interval_seconds, 1))


if __name__ == "__main__":
    raise SystemExit(main())
