"""Tests for Salomon's unified batch worker and atomic Parquet ETL."""

from __future__ import annotations

import io
from datetime import date
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook

from salomon_core.benchmarks import (
    BenchmarkProvenance,
    MacroBenchmarkSnapshot,
    MacroSeriesPoint,
    TesouroIpcaBondQuote,
    TesouroIpcaCurveSnapshot,
)
from salomon_core.settings import SalomonSettings
from salomon_market_data import DuckDbMarketBenchmarkReader, ParquetSnapshotPublisher
from salomon_worker.main import main, run_once, sync_market_data


class _StubBcb:
    async def fetch_macro_bundle(self) -> tuple[list[MacroSeriesPoint], MacroBenchmarkSnapshot]:
        pts = [
            MacroSeriesPoint(
                series_id="BCB_SGS_432",
                observation_date=date(2026, 12, 18),
                vintage_date=date(2026, 12, 18),
                series_value=Decimal("12.25"),
            )
        ]
        snap = MacroBenchmarkSnapshot(
            selic_target_annual_pct=Decimal("12.25"),
            provenance=BenchmarkProvenance(source="live_fetch", dataset="macro_series_vintage"),
        )
        return (pts, snap)


class _StubTesouro:
    async def fetch_ipca_curve(self) -> TesouroIpcaCurveSnapshot:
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
            provenance=BenchmarkProvenance(source="live_fetch", dataset="tesouro_ipca_curve"),
        )


def test_worker_run_once_resolves_default_auto_parser() -> None:
    assert run_once() in {"docling", "pdfplumber"}
    assert run_once(SalomonSettings(document_parser="docling")) == "docling"


def test_worker_cli_once_exits_cleanly() -> None:
    assert main([]) == 0


async def test_worker_sync_market_data_publishes_parquet(tmp_path: Path) -> None:
    xlsx_path = tmp_path / "fipezap.xlsx"
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["City", "Month", "Sale", "Rent"])
    ws.append(["São Paulo", "2026-12", 11500, 57.5])
    buf = io.BytesIO()
    wb.save(buf)
    xlsx_path.write_bytes(buf.getvalue())

    out_dir = tmp_path / "parquet"
    settings = SalomonSettings(
        storage_backend="memory",
        parquet_local_dir=str(out_dir),
        enable_live_benchmark_fallback=False,
    )
    outcomes = await sync_market_data(
        settings,
        fipezap_xlsx=xlsx_path,
        publisher=ParquetSnapshotPublisher(local_dir=out_dir),
        bcb_client=_StubBcb(),
        tesouro_client=_StubTesouro(),
    )
    assert outcomes["macro_series_vintage"].startswith("ok:")
    assert outcomes["tesouro_ipca_curve"].startswith("ok:")
    assert outcomes["fipezap_city_indices"].startswith("ok:")

    reader = DuckDbMarketBenchmarkReader(settings=settings)
    fz = await reader.list_fipezap_benchmarks(city="São Paulo")
    assert len(fz.items) == 1
    assert fz.items[0].gross_yield_pct == Decimal("6.00")
