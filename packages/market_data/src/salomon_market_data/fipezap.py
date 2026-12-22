"""FipeZAP Excel workbook parser supporting URL download and local `--fipezap-xlsx` ingestion."""

from __future__ import annotations

import io
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import httpx
from openpyxl import load_workbook

from salomon_core.benchmarks import (
    BenchmarkProvenance,
    FipeZapCityBenchmark,
    FipeZapSnapshot,
    PropertySegment,
)


def _to_decimal(raw: Any) -> Decimal | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, Decimal):
        return raw
    if isinstance(raw, int):
        return Decimal(raw)
    text = str(raw).strip()
    if not text or text in {"-", "n/d", "N/D", "ND"}:
        return None
    # Normalize Brazilian comma decimal when present without breaking standard dot strings.
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _to_month_str(raw: Any) -> str | None:
    if isinstance(raw, datetime):
        return f"{raw.year:04d}-{raw.month:02d}"
    if isinstance(raw, date):
        return f"{raw.year:04d}-{raw.month:02d}"
    if isinstance(raw, str):
        stripped = raw.strip()
        if len(stripped) >= 7 and stripped[4] == "-" and stripped[:4].isdigit():
            return stripped[:7]
    return None


def _infer_segment(sheet_name: str, explicit_value: str | None = None) -> PropertySegment:
    probe = f"{sheet_name} {explicit_value or ''}".lower()
    if "comerc" in probe or "commercial" in probe:
        return "commercial"
    return "residential"


def parse_fipezap_xlsx_bytes(xlsx_bytes: bytes) -> list[FipeZapCityBenchmark]:
    """Parses a normalized or official FipeZAP Excel workbook into city/segment benchmarks.

    Supports two layouts:
    1. **Tabular / normalized sheets** containing columns for city, month, sale price/m2, rent/m2,
       and optional segment / gross yield.
    2. **Official multi-sheet summary layouts** where each sheet represents a city/segment block
       with header row mentioning `venda`, `locação`/`aluguel`, and `yield`.
    """
    workbook = load_workbook(io.BytesIO(xlsx_bytes), read_only=True, data_only=True)
    results: dict[tuple[str, PropertySegment], FipeZapCityBenchmark] = {}

    try:
        for sheet_name in workbook.sheetnames:
            ws = workbook[sheet_name]
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                continue

            header_idx: int | None = None
            col_map: dict[str, int] = {}
            for idx, row in enumerate(rows[:25]):
                normalized_headers = [
                    str(cell).strip().lower() if cell is not None else "" for cell in row
                ]
                joined = " ".join(normalized_headers)
                if ("cidade" in joined or "city" in joined) and (
                    "venda" in joined or "sale" in joined or "aluguel" in joined or "rent" in joined
                ):
                    header_idx = idx
                    for col_i, h in enumerate(normalized_headers):
                        if any(k in h for k in ("cidade", "city")):
                            col_map["city"] = col_i
                        elif any(k in h for k in ("segmento", "segment")):
                            col_map["segment"] = col_i
                        elif any(k in h for k in ("mês", "mes", "month", "data", "date")):
                            col_map["month"] = col_i
                        elif any(k in h for k in ("venda", "sale")):
                            col_map["sale"] = col_i
                        elif any(k in h for k in ("aluguel", "locação", "locacao", "rent")):
                            col_map["rent"] = col_i
                        elif "yield" in h or "rentabilidade" in h:
                            col_map["yield"] = col_i
                    break

            if header_idx is None or "city" not in col_map:
                continue

            for row in rows[header_idx + 1 :]:
                city_raw = row[col_map["city"]] if col_map["city"] < len(row) else None
                if not city_raw or not str(city_raw).strip():
                    continue
                city = str(city_raw).strip()

                seg_raw = (
                    str(row[col_map["segment"]])
                    if "segment" in col_map
                    and col_map["segment"] < len(row)
                    and row[col_map["segment"]]
                    else None
                )
                segment = _infer_segment(sheet_name, seg_raw)

                month_raw = (
                    row[col_map["month"]]
                    if "month" in col_map and col_map["month"] < len(row)
                    else None
                )
                month = _to_month_str(month_raw) or date.today().strftime("%Y-%m")

                sale_m2 = (
                    _to_decimal(row[col_map["sale"]])
                    if "sale" in col_map and col_map["sale"] < len(row)
                    else None
                )
                rent_m2 = (
                    _to_decimal(row[col_map["rent"]])
                    if "rent" in col_map and col_map["rent"] < len(row)
                    else None
                )
                gross_yield = (
                    _to_decimal(row[col_map["yield"]])
                    if "yield" in col_map and col_map["yield"] < len(row)
                    else None
                )
                if (
                    gross_yield is None
                    and sale_m2 is not None
                    and rent_m2 is not None
                    and sale_m2 > Decimal("0")
                ):
                    gross_yield = ((rent_m2 * Decimal("12") / sale_m2) * Decimal("100")).quantize(
                        Decimal("0.01")
                    )

                if sale_m2 is None and rent_m2 is None and gross_yield is None:
                    continue

                item = FipeZapCityBenchmark(
                    city=city,
                    segment=segment,
                    month=month,
                    avg_sale_price_m2_brl=sale_m2.quantize(Decimal("0.01"))
                    if sale_m2 is not None
                    else None,
                    avg_rent_price_m2_brl=rent_m2.quantize(Decimal("0.01"))
                    if rent_m2 is not None
                    else None,
                    gross_yield_pct=gross_yield.quantize(Decimal("0.01"))
                    if gross_yield is not None
                    else None,
                )
                key = (city.lower(), segment)
                prev = results.get(key)
                if prev is None or item.month >= prev.month:
                    results[key] = item
    finally:
        workbook.close()

    return sorted(results.values(), key=lambda i: (i.city.lower(), i.segment))


def load_fipezap_xlsx_file(path: Path) -> FipeZapSnapshot:
    """Ingests a local FipeZAP Excel workbook (`--fipezap-xlsx`)."""
    items = parse_fipezap_xlsx_bytes(path.read_bytes())
    as_of = _latest_month_as_date(items)
    return FipeZapSnapshot(
        items=items,
        provenance=BenchmarkProvenance(
            source="live_fetch",
            dataset="fipezap_city_indices",
            as_of_date=as_of,
            stale=False,
            detail=f"Parsed local FipeZAP workbook '{path.name}'.",
        ),
    )


def _latest_month_as_date(items: list[FipeZapCityBenchmark]) -> date | None:
    if not items:
        return None
    latest_month = max(i.month for i in items)
    return date.fromisoformat(f"{latest_month}-01")


class FipeZapClient:
    """Async downloader for FipeZAP Excel historical workbooks."""

    def __init__(
        self,
        *,
        xlsx_url: str,
        http_client: httpx.AsyncClient | None = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._xlsx_url = xlsx_url
        self._client = http_client
        self._timeout = timeout_seconds

    async def fetch_benchmarks(self) -> FipeZapSnapshot:
        if self._client is not None:
            response = await self._client.get(self._xlsx_url, timeout=self._timeout)
            response.raise_for_status()
            raw_bytes = response.content
        else:
            async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=True) as client:
                response = await client.get(self._xlsx_url)
                response.raise_for_status()
                raw_bytes = response.content

        items = parse_fipezap_xlsx_bytes(raw_bytes)
        return FipeZapSnapshot(
            items=items,
            provenance=BenchmarkProvenance(
                source="live_fetch",
                dataset="fipezap_city_indices",
                as_of_date=_latest_month_as_date(items),
                stale=False,
                detail="Fetched from configured FipeZAP workbook URL.",
            ),
        )
