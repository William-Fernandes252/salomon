"""Offline unit tests for BCB, Tesouro, FipeZAP, Brapi, and Parquet/DuckDB round-trips."""

from __future__ import annotations

import io
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx
from openpyxl import Workbook

from salomon_core.settings import SalomonSettings
from salomon_market_data import (
    BcbClient,
    BrapiClient,
    DuckDbMarketBenchmarkReader,
    ParquetSnapshotPublisher,
    iter_sgs_windows,
    parse_fipezap_xlsx_bytes,
    parse_tesouro_ipca_csv,
)


def test_iter_sgs_windows_splits_over_ten_years() -> None:
    windows = iter_sgs_windows(date(2005, 1, 1), date(2026, 1, 1))
    assert len(windows) == 3
    for start, end in windows:
        assert (end - start).days <= 3600
    assert windows[0][0] == date(2005, 1, 1)
    assert windows[-1][1] == date(2026, 1, 1)


async def test_bcb_client_fetches_paginated_series_and_focus() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "bcdata.sgs.433" in str(request.url):
            return httpx.Response(
                200,
                json=[
                    {"data": "01/11/2026", "valor": "0.35"},
                    {"data": "01/12/2026", "valor": "0.40"},
                ],
            )
        if "bcdata.sgs.432" in str(request.url):
            return httpx.Response(200, json=[{"data": "18/12/2026", "valor": "12.25"}])
        if "bcdata.sgs.4389" in str(request.url):
            return httpx.Response(200, json=[{"data": "18/12/2026", "valor": "12.15"}])
        if "bcdata.sgs.226" in str(request.url):
            return httpx.Response(200, json=[{"data": "01/12/2026", "valor": "0.10"}])
        if "ExpectativasMercadoAnuais" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "value": [
                        {
                            "Data": "2026-12-18",
                            "DataReferencia": str(date.today().year + 1),
                            "Mediana": 4.35,
                        }
                    ]
                },
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        bcb = BcbClient(http_client=client)
        points, snapshot = await bcb.fetch_macro_bundle()

    assert len(points) >= 5
    assert snapshot.selic_target_annual_pct == Decimal("12.25")
    assert snapshot.cdi_annual_pct == Decimal("12.15")
    assert snapshot.focus_ipca_median_pct == Decimal("4.35")
    assert snapshot.provenance.source == "live_fetch"


def test_parse_tesouro_ipca_csv_filters_principal_and_picks_latest() -> None:
    sample_csv = "\n".join(
        [
            "Tipo Titulo;Data Vencimento;Data Base;Taxa Compra Manha;Taxa Venda Manha;PU Compra Manha;PU Base Manha",
            "Tesouro IPCA+;15/08/2035;17/12/2026;6,45;6,57;2500,10;2490,00",
            "Tesouro IPCA+;15/08/2035;18/12/2026;6,80;6,92;2450,50;2440,00",
            "Tesouro IPCA+ com Juros Semestrais;15/08/2035;18/12/2026;6,99;7,11;4100,00;4080,00",
            "Tesouro IPCA+;15/08/2045;18/12/2026;6,65;6,77;1300,00;1295,00",
        ]
    )
    bonds = parse_tesouro_ipca_csv(sample_csv)
    assert len(bonds) == 2
    assert bonds[0].bond_name == "Tesouro IPCA+ 2035"
    assert bonds[0].buy_real_rate_pct == Decimal("6.80")
    assert bonds[0].unit_price_brl == Decimal("2450.50")
    assert bonds[1].bond_name == "Tesouro IPCA+ 2045"


def test_parse_fipezap_xlsx_bytes_computes_gross_yield_when_missing() -> None:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Residencial"
    ws.append(["Cidade", "Mês", "Preço Venda m²", "Preço Aluguel m²"])
    ws.append(["São Paulo", "2026-11", 11200, 56])
    ws.append(["Curitiba", "2026-11", 9500, 42])

    buf = io.BytesIO()
    wb.save(buf)
    items = parse_fipezap_xlsx_bytes(buf.getvalue())

    assert len(items) == 2
    sp = next(i for i in items if i.city == "São Paulo")
    assert sp.segment == "residential"
    assert sp.avg_sale_price_m2_brl == Decimal("11200.00")
    assert sp.gross_yield_pct == Decimal("6.00")


async def test_brapi_client_separates_prices_and_distributions_and_caches() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        body = {
            "results": [
                {
                    "symbol": "HGLG11",
                    "shortName": "CSHG LOGISTICA",
                    "regularMarketPrice": 155.00,
                    "regularMarketTime": "2026-12-18T20:00:00Z",
                    "historicalDataPrice": [
                        {
                            "date": "2026-12-17",
                            "open": 154.0,
                            "high": 156.0,
                            "low": 153.5,
                            "close": 154.5,
                            "adjustedClose": 153.2,
                            "volume": 120000,
                        },
                        {
                            "date": "2026-12-18",
                            "open": 154.5,
                            "high": 156.5,
                            "low": 154.0,
                            "close": 155.0,
                            "adjustedClose": 155.0,
                            "volume": 150000,
                        },
                    ],
                    "dividendsData": {
                        "cashDividends": [
                            {
                                "paymentDate": "2026-12-15",
                                "lastDatePrior": "2026-11-30",
                                "rate": 1.10,
                                "label": "RENDIMENTO",
                            }
                        ]
                    },
                }
            ]
        }
        return httpx.Response(
            200, content=json.dumps(body), headers={"Content-Type": "application/json"}
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        brapi = BrapiClient(http_client=client, valkey_url=None, cache_ttl_seconds=300)
        quote, bars, events = await brapi.fetch_bundle("HGLG11")
        quote_cached, _, _ = await brapi.fetch_bundle("HGLG11")

    assert calls == 1
    assert quote.yield_label == "unverified_headline_yield"
    assert quote.regular_market_price_brl == Decimal("155.00")
    assert quote_cached.regular_market_price_brl == Decimal("155.00")
    assert bars[0].close_unadjusted_brl != bars[0].close_split_adjusted_brl
    assert len(events) == 1
    assert events[0].amount_per_share_brl == Decimal("1.10")


async def test_parquet_publish_and_duckdb_readonly_round_trip(tmp_path: Path) -> None:
    publisher = ParquetSnapshotPublisher(local_dir=tmp_path)
    sample_csv = "\n".join(
        [
            "Tipo Titulo;Data Vencimento;Data Base;Taxa Compra Manha;Taxa Venda Manha;PU Compra Manha;PU Base Manha",
            "Tesouro IPCA+;15/08/2035;18/12/2026;6,75;6,87;2450,00;2440,00",
        ]
    )
    bonds = parse_tesouro_ipca_csv(sample_csv)
    await publisher.write_tesouro_curve(bonds)

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["City", "Month", "Sale", "Rent"])
    ws.append(["São Paulo", "2026-12", 11000, 55])
    buf = io.BytesIO()
    wb.save(buf)
    await publisher.write_fipezap_benchmarks(parse_fipezap_xlsx_bytes(buf.getvalue()))

    settings = SalomonSettings(
        storage_backend="memory",
        parquet_local_dir=str(tmp_path),
        enable_live_benchmark_fallback=False,
    )
    reader = DuckDbMarketBenchmarkReader(settings=settings)

    tesouro = await reader.get_tesouro_ipca_curve()
    assert tesouro.provenance.source == "parquet_snapshot"
    assert len(tesouro.bonds) == 1
    assert tesouro.bonds[0].buy_real_rate_pct == Decimal("6.75")

    fipezap = await reader.list_fipezap_benchmarks(city="são paulo", segment="residential")
    assert fipezap.provenance.source == "parquet_snapshot"
    assert len(fipezap.items) == 1
    assert fipezap.items[0].gross_yield_pct == Decimal("6.00")

    macro = await reader.get_macro_snapshot()
    assert macro.provenance.source == "manual"
    assert macro.provenance.stale is True
