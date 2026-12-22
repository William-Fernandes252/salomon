"""BCB SGS (paginated <10y windows) and Olinda Focus expectations adapter."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from salomon_core.benchmarks import BenchmarkProvenance, MacroBenchmarkSnapshot, MacroSeriesPoint

SGS_BASE_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{series_id}/dados"
FOCUS_IPCA_URL = (
    "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"
    "ExpectativasMercadoAnuais?$filter=Indicador%20eq%20'IPCA'%20and%20baseCalculo%20eq%200"
    "&$orderby=Data%20desc&$top=12&$format=json"
)

# BCB SGS series codes
SERIES_IPCA_MONTHLY = "433"
SERIES_SELIC_TARGET = "432"
SERIES_CDI_ANNUAL = "4389"
SERIES_TR_MONTHLY = "226"

_MAX_WINDOW_DAYS = 3600  # Strictly under BCB's 10-year window limit.


def _parse_br_date(raw: str) -> date:
    day, month, year = raw.strip().split("/")
    return date(int(year), int(month), int(day))


def _parse_decimal(raw: str | int | float | None) -> Decimal | None:
    if raw is None:
        return None
    text = str(raw).strip().replace(",", ".")
    if not text:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def iter_sgs_windows(start_date: date, end_date: date) -> list[tuple[date, date]]:
    """Splits a date interval into chunks strictly smaller than BCB SGS's 10-year cap."""
    if start_date > end_date:
        return []
    windows: list[tuple[date, date]] = []
    cursor = start_date
    while cursor <= end_date:
        window_end = min(cursor + timedelta(days=_MAX_WINDOW_DAYS), end_date)
        windows.append((cursor, window_end))
        cursor = window_end + timedelta(days=1)
    return windows


def _compound_monthly_to_annual_pct(monthly_rates_pct: list[Decimal]) -> Decimal | None:
    if not monthly_rates_pct:
        return None
    acc = Decimal("1")
    for rate_pct in monthly_rates_pct:
        acc *= Decimal("1") + (rate_pct / Decimal("100"))
    if len(monthly_rates_pct) < 12:
        # Annualize partial window geometrically using exact Decimal exponentiation via integer root/pow.
        exponent = Decimal("12") / Decimal(len(monthly_rates_pct))
        # Use exp/ln in Decimal to stay binary-float-free.
        acc = (exponent * acc.ln()).exp()
    return ((acc - Decimal("1")) * Decimal("100")).quantize(Decimal("0.0001"))


class BcbClient:
    """Async HTTP client for Banco Central do Brasil SGS and Focus expectations."""

    def __init__(
        self,
        *,
        http_client: httpx.AsyncClient | None = None,
        timeout_seconds: float = 15.0,
    ) -> None:
        self._client = http_client
        self._timeout = timeout_seconds

    async def _get_json(self, url: str, params: dict[str, str] | None = None) -> Any:
        if self._client is not None:
            response = await self._client.get(url, params=params, timeout=self._timeout)
            response.raise_for_status()
            return response.json()
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            return response.json()

    async def fetch_sgs_series(
        self,
        series_id: str,
        *,
        start_date: date,
        end_date: date | None = None,
        vintage_date: date | None = None,
    ) -> list[MacroSeriesPoint]:
        """Fetches a BCB SGS series across any span by paginating `<10y` windows."""
        resolved_end = end_date or date.today()
        resolved_vintage = vintage_date or date.today()
        points: list[MacroSeriesPoint] = []
        url = SGS_BASE_URL.format(series_id=series_id)

        for win_start, win_end in iter_sgs_windows(start_date, resolved_end):
            params = {
                "formato": "json",
                "dataInicial": win_start.strftime("%d/%m/%Y"),
                "dataFinal": win_end.strftime("%d/%m/%Y"),
            }
            payload = await self._get_json(url, params=params)
            if not isinstance(payload, list):
                continue
            for row in payload:
                if not isinstance(row, dict):
                    continue
                obs_raw = row.get("data")
                val = _parse_decimal(row.get("valor"))
                if not isinstance(obs_raw, str) or val is None:
                    continue
                points.append(
                    MacroSeriesPoint(
                        series_id=f"BCB_SGS_{series_id}",
                        observation_date=_parse_br_date(obs_raw),
                        vintage_date=resolved_vintage,
                        series_value=val,
                    )
                )

        points.sort(key=lambda p: p.observation_date)
        return points

    async def fetch_focus_ipca_median(self) -> tuple[Decimal | None, date | None]:
        """Fetches latest BCB Focus median IPCA expectation for the next reference year."""
        payload = await self._get_json(FOCUS_IPCA_URL)
        items = payload.get("value") if isinstance(payload, dict) else None
        if not isinstance(items, list) or not items:
            return (None, None)

        target_year = str(date.today().year + 1)
        chosen: dict[str, Any] | None = None
        for row in items:
            if isinstance(row, dict) and str(row.get("DataReferencia", "")) == target_year:
                chosen = row
                break
        if chosen is None and isinstance(items[0], dict):
            chosen = items[0]
        if chosen is None:
            return (None, None)

        median = _parse_decimal(chosen.get("Mediana"))
        obs_str = chosen.get("Data")
        obs_date = date.fromisoformat(obs_str) if isinstance(obs_str, str) else None
        return (median.quantize(Decimal("0.01")) if median is not None else None, obs_date)

    async def fetch_macro_bundle(
        self,
        *,
        lookback_days: int = 420,
    ) -> tuple[list[MacroSeriesPoint], MacroBenchmarkSnapshot]:
        """Fetches core Brazilian macro series and computes a summary snapshot."""
        today = date.today()
        start = today - timedelta(days=lookback_days)

        ipca_pts = await self.fetch_sgs_series(
            SERIES_IPCA_MONTHLY, start_date=start, end_date=today
        )
        selic_pts = await self.fetch_sgs_series(
            SERIES_SELIC_TARGET, start_date=today - timedelta(days=90), end_date=today
        )
        cdi_pts = await self.fetch_sgs_series(
            SERIES_CDI_ANNUAL, start_date=today - timedelta(days=90), end_date=today
        )
        tr_pts = await self.fetch_sgs_series(SERIES_TR_MONTHLY, start_date=start, end_date=today)

        focus_median: Decimal | None = None
        focus_date: date | None = None
        try:
            focus_median, focus_date = await self.fetch_focus_ipca_median()
        except httpx.HTTPError:
            focus_median, focus_date = None, None

        all_points = [*ipca_pts, *selic_pts, *cdi_pts, *tr_pts]
        if focus_median is not None and focus_date is not None:
            all_points.append(
                MacroSeriesPoint(
                    series_id="BCB_FOCUS_IPCA_MEDIAN",
                    observation_date=focus_date,
                    vintage_date=today,
                    series_value=focus_median,
                )
            )

        ipca_12m = _compound_monthly_to_annual_pct([p.series_value for p in ipca_pts[-12:]])
        tr_12m = _compound_monthly_to_annual_pct([p.series_value for p in tr_pts[-12:]])
        selic_val = selic_pts[-1].series_value.quantize(Decimal("0.01")) if selic_pts else None
        cdi_val = cdi_pts[-1].series_value.quantize(Decimal("0.01")) if cdi_pts else None

        latest_dates = [p.observation_date for p in all_points]
        as_of = max(latest_dates) if latest_dates else None

        snapshot = MacroBenchmarkSnapshot(
            ipca_12m_pct=ipca_12m,
            focus_ipca_median_pct=focus_median,
            selic_target_annual_pct=selic_val,
            cdi_annual_pct=cdi_val,
            tr_annual_pct=tr_12m,
            provenance=BenchmarkProvenance(
                source="live_fetch",
                dataset="macro_series_vintage",
                as_of_date=as_of,
                stale=False,
                detail="Fetched from BCB SGS & Olinda Focus APIs.",
            ),
        )
        return (all_points, snapshot)
