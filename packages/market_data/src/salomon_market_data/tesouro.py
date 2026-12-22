"""Tesouro Transparente CSV adapter for the Tesouro IPCA+ Principal (NTN-B Principal) curve."""

from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal, InvalidOperation

import httpx

from salomon_core.benchmarks import (
    BenchmarkProvenance,
    TesouroIpcaBondQuote,
    TesouroIpcaCurveSnapshot,
)


def _parse_br_date(raw: str) -> date | None:
    parts = raw.strip().split("/")
    if len(parts) != 3:
        return None
    try:
        return date(int(parts[2]), int(parts[1]), int(parts[0]))
    except ValueError:
        return None


def _parse_br_decimal(raw: str | None) -> Decimal | None:
    if raw is None:
        return None
    cleaned = raw.strip().replace(".", "").replace(",", ".")
    if not cleaned:
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def parse_tesouro_ipca_csv(csv_text: str) -> list[TesouroIpcaBondQuote]:
    """Extracts the latest Tesouro IPCA+ Principal (no semiannual coupon) term structure."""
    reader = csv.DictReader(io.StringIO(csv_text), delimiter=";")
    by_maturity: dict[date, TesouroIpcaBondQuote] = {}

    for row in reader:
        bond_name = (row.get("Tipo Titulo") or "").strip()
        if bond_name != "Tesouro IPCA+":
            continue

        maturity = _parse_br_date(row.get("Data Vencimento") or "")
        ref_date = _parse_br_date(row.get("Data Base") or "")
        buy_rate = _parse_br_decimal(row.get("Taxa Compra Manha"))
        sell_rate = _parse_br_decimal(row.get("Taxa Venda Manha"))
        unit_price = _parse_br_decimal(row.get("PU Compra Manha")) or _parse_br_decimal(
            row.get("PU Base Manha")
        )

        if maturity is None or ref_date is None or buy_rate is None:
            continue

        existing = by_maturity.get(maturity)
        if existing is not None and existing.reference_date >= ref_date:
            continue

        years = max(
            Decimal("0"),
            (Decimal((maturity - ref_date).days) / Decimal("365.25")).quantize(Decimal("0.01")),
        )
        by_maturity[maturity] = TesouroIpcaBondQuote(
            bond_name=f"{bond_name} {maturity.year}",
            maturity_date=maturity,
            years_to_maturity=years,
            buy_real_rate_pct=buy_rate.quantize(Decimal("0.01")),
            sell_real_rate_pct=sell_rate.quantize(Decimal("0.01"))
            if sell_rate is not None
            else None,
            unit_price_brl=unit_price.quantize(Decimal("0.01")) if unit_price is not None else None,
            reference_date=ref_date,
        )

    # Keep active maturities strictly in the future relative to the latest reference date.
    if not by_maturity:
        return []
    latest_ref = max(q.reference_date for q in by_maturity.values())
    active = [q for q in by_maturity.values() if q.maturity_date > latest_ref]
    active.sort(key=lambda q: q.maturity_date)
    return active


class TesouroClient:
    """Async downloader for Tesouro Transparente's public PrecoTaxaTesouroDireto CSV."""

    def __init__(
        self,
        *,
        csv_url: str,
        http_client: httpx.AsyncClient | None = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._csv_url = csv_url
        self._client = http_client
        self._timeout = timeout_seconds

    async def fetch_ipca_curve(self) -> TesouroIpcaCurveSnapshot:
        """Downloads and parses the latest Tesouro IPCA+ Principal curve."""
        if self._client is not None:
            response = await self._client.get(self._csv_url, timeout=self._timeout)
            response.raise_for_status()
            csv_text = response.text
        else:
            async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=True) as client:
                response = await client.get(self._csv_url)
                response.raise_for_status()
                csv_text = response.text

        bonds = parse_tesouro_ipca_csv(csv_text)
        as_of = max((b.reference_date for b in bonds), default=None)
        return TesouroIpcaCurveSnapshot(
            bonds=bonds,
            provenance=BenchmarkProvenance(
                source="live_fetch",
                dataset="tesouro_ipca_curve",
                as_of_date=as_of,
                stale=False,
                detail="Fetched from Tesouro Transparente PrecoTaxaTesouroDireto.csv.",
            ),
        )
