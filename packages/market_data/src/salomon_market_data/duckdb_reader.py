"""Read-only embedded DuckDB query service implementing MarketBenchmarkReader (ADR-0006)."""

from __future__ import annotations

import tempfile
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb
import httpx

from salomon_core.benchmarks import (
    B3DistributionEvent,
    B3DistributionsSnapshot,
    B3OhlcvBar,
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
from salomon_core.ports import DocumentStore
from salomon_core.settings import SalomonSettings
from salomon_market_data.bcb import (
    SERIES_CDI_ANNUAL,
    SERIES_IPCA_MONTHLY,
    SERIES_SELIC_TARGET,
    SERIES_TR_MONTHLY,
    BcbClient,
    _compound_monthly_to_annual_pct,
)
from salomon_market_data.brapi import BrapiClient
from salomon_market_data.fipezap import FipeZapClient
from salomon_market_data.parquet_store import (
    DATASET_B3_DISTRIBUTIONS,
    DATASET_B3_OHLCV,
    DATASET_FIPEZAP,
    DATASET_MACRO,
    DATASET_TESOURO,
)
from salomon_market_data.tesouro import TesouroClient

_STALE_DAYS_MACRO = 45
_STALE_DAYS_MARKET = 7


def _opt_dec(raw: Any) -> Decimal | None:
    return Decimal(str(raw)) if raw is not None else None


class DuckDbMarketBenchmarkReader:
    """Read-only DuckDB reader over worker-published Parquet snapshots with live fallback."""

    def __init__(
        self,
        *,
        settings: SalomonSettings,
        document_store: DocumentStore | None = None,
        bcb_client: BcbClient | None = None,
        tesouro_client: TesouroClient | None = None,
        fipezap_client: FipeZapClient | None = None,
        brapi_client: BrapiClient | None = None,
    ) -> None:
        self._settings = settings
        self._local_dir = Path(settings.parquet_local_dir)
        self._document_store = document_store
        self._bcb = bcb_client or BcbClient()
        self._tesouro = tesouro_client or TesouroClient(csv_url=settings.tesouro_csv_url)
        self._fipezap = fipezap_client or FipeZapClient(xlsx_url=settings.fipezap_xlsx_url)
        self._brapi = brapi_client or BrapiClient(
            api_token=settings.brapi_api_token.get_secret_value()
            if settings.brapi_api_token is not None
            else None,
            valkey_url=settings.valkey_url,
            cache_ttl_seconds=settings.market_data_cache_ttl_seconds,
        )

    async def _load_parquet_bytes(self, dataset: str) -> bytes | None:
        local_path = self._local_dir / dataset / "latest.parquet"
        if local_path.is_file():
            return local_path.read_bytes()
        if self._document_store is not None:
            key = f"public/parquet/{dataset}/latest.parquet"
            try:
                if await self._document_store.exists(key):
                    return await self._document_store.get_bytes(key)
            except Exception:
                return None
        return None

    def _query_parquet(self, data: bytes, sql: str, params: list[Any] | None = None) -> list[Any]:
        with tempfile.TemporaryDirectory() as tmp:
            parquet_path = Path(tmp) / "snapshot.parquet"
            parquet_path.write_bytes(data)
            con = duckdb.connect(":memory:")
            try:
                con.read_parquet(parquet_path.as_posix()).create_view("dataset")
                cursor = con.execute(sql, params or [])
                return cursor.fetchall()
            finally:
                con.close()

    async def get_macro_snapshot(self) -> MacroBenchmarkSnapshot:
        raw = await self._load_parquet_bytes(DATASET_MACRO)
        if raw is not None:
            rows = self._query_parquet(
                raw,
                "SELECT series_id, observation_date, series_value FROM dataset ORDER BY observation_date ASC",
            )
            if rows:
                by_series: dict[str, list[tuple[date, Decimal]]] = {}
                for series_id, obs_date, val_str in rows:
                    by_series.setdefault(str(series_id), []).append(
                        (obs_date, Decimal(str(val_str)))
                    )

                ipca_list = by_series.get(f"BCB_SGS_{SERIES_IPCA_MONTHLY}", [])
                tr_list = by_series.get(f"BCB_SGS_{SERIES_TR_MONTHLY}", [])
                selic_list = by_series.get(f"BCB_SGS_{SERIES_SELIC_TARGET}", [])
                cdi_list = by_series.get(f"BCB_SGS_{SERIES_CDI_ANNUAL}", [])
                focus_list = by_series.get("BCB_FOCUS_IPCA_MEDIAN", [])

                all_dates = [d for entries in by_series.values() for d, _ in entries]
                as_of = max(all_dates) if all_dates else None
                stale = as_of is not None and (date.today() - as_of).days > _STALE_DAYS_MACRO

                return MacroBenchmarkSnapshot(
                    ipca_12m_pct=_compound_monthly_to_annual_pct([v for _, v in ipca_list[-12:]]),
                    focus_ipca_median_pct=focus_list[-1][1].quantize(Decimal("0.01"))
                    if focus_list
                    else None,
                    selic_target_annual_pct=selic_list[-1][1].quantize(Decimal("0.01"))
                    if selic_list
                    else None,
                    cdi_annual_pct=cdi_list[-1][1].quantize(Decimal("0.01")) if cdi_list else None,
                    tr_annual_pct=_compound_monthly_to_annual_pct([v for _, v in tr_list[-12:]]),
                    provenance=BenchmarkProvenance(
                        source="parquet_snapshot",
                        dataset=DATASET_MACRO,
                        as_of_date=as_of,
                        stale=stale,
                        detail="Read-only DuckDB query over worker Parquet snapshot.",
                    ),
                )

        if self._settings.enable_live_benchmark_fallback:
            try:
                _, snapshot = await self._bcb.fetch_macro_bundle()
                return snapshot
            except httpx.HTTPError, ValueError, RuntimeError:
                pass

        return MacroBenchmarkSnapshot(
            provenance=BenchmarkProvenance(
                source="manual",
                dataset=DATASET_MACRO,
                as_of_date=None,
                stale=True,
                detail="No Parquet snapshot found and live BCB fallback unavailable; enter rates manually.",
            )
        )

    async def get_tesouro_ipca_curve(self) -> TesouroIpcaCurveSnapshot:
        raw = await self._load_parquet_bytes(DATASET_TESOURO)
        if raw is not None:
            rows = self._query_parquet(
                raw,
                """
                SELECT bond_name, maturity_date, years_to_maturity,
                       buy_real_rate_pct, sell_real_rate_pct, unit_price_brl, reference_date
                FROM dataset
                ORDER BY maturity_date ASC
                """,
            )
            if rows:
                bonds = [
                    TesouroIpcaBondQuote(
                        bond_name=str(r[0]),
                        maturity_date=r[1],
                        years_to_maturity=Decimal(str(r[2])),
                        buy_real_rate_pct=Decimal(str(r[3])),
                        sell_real_rate_pct=_opt_dec(r[4]),
                        unit_price_brl=_opt_dec(r[5]),
                        reference_date=r[6],
                    )
                    for r in rows
                ]
                as_of = max(b.reference_date for b in bonds)
                stale = (date.today() - as_of).days > _STALE_DAYS_MARKET
                return TesouroIpcaCurveSnapshot(
                    bonds=bonds,
                    provenance=BenchmarkProvenance(
                        source="parquet_snapshot",
                        dataset=DATASET_TESOURO,
                        as_of_date=as_of,
                        stale=stale,
                        detail="Read-only DuckDB query over worker Parquet snapshot.",
                    ),
                )

        if self._settings.enable_live_benchmark_fallback:
            try:
                return await self._tesouro.fetch_ipca_curve()
            except httpx.HTTPError, ValueError, RuntimeError:
                pass

        return TesouroIpcaCurveSnapshot(
            bonds=[],
            provenance=BenchmarkProvenance(
                source="manual",
                dataset=DATASET_TESOURO,
                as_of_date=None,
                stale=True,
                detail="No Tesouro IPCA+ snapshot found and live fetch unavailable; enter real rate manually.",
            ),
        )

    async def list_fipezap_benchmarks(
        self,
        *,
        city: str | None = None,
        segment: PropertySegment | None = None,
    ) -> FipeZapSnapshot:
        raw = await self._load_parquet_bytes(DATASET_FIPEZAP)
        if raw is not None:
            city_filter = f"%{city.strip().lower()}%" if city else None
            rows = self._query_parquet(
                raw,
                """
                SELECT city, segment, month, avg_sale_price_m2_brl, avg_rent_price_m2_brl, gross_yield_pct
                FROM dataset
                WHERE (? IS NULL OR lower(city) LIKE ?)
                  AND (? IS NULL OR segment = ?)
                ORDER BY lower(city) ASC, segment ASC
                """,
                [city_filter, city_filter, segment, segment],
            )
            items = [
                FipeZapCityBenchmark(
                    city=str(r[0]),
                    segment=r[1],
                    month=str(r[2]),
                    avg_sale_price_m2_brl=_opt_dec(r[3]),
                    avg_rent_price_m2_brl=_opt_dec(r[4]),
                    gross_yield_pct=_opt_dec(r[5]),
                )
                for r in rows
            ]
            as_of = date.fromisoformat(f"{max(i.month for i in items)}-01") if items else None
            stale = as_of is not None and (date.today() - as_of).days > 75
            return FipeZapSnapshot(
                items=items,
                provenance=BenchmarkProvenance(
                    source="parquet_snapshot",
                    dataset=DATASET_FIPEZAP,
                    as_of_date=as_of,
                    stale=stale,
                    detail="Read-only DuckDB query over worker Parquet snapshot.",
                ),
            )

        if self._settings.enable_live_benchmark_fallback:
            try:
                snap = await self._fipezap.fetch_benchmarks()
                filtered = [
                    i
                    for i in snap.items
                    if (not city or city.strip().lower() in i.city.lower())
                    and (not segment or i.segment == segment)
                ]
                return FipeZapSnapshot(items=filtered, provenance=snap.provenance)
            except httpx.HTTPError, ValueError, RuntimeError:
                pass

        return FipeZapSnapshot(
            items=[],
            provenance=BenchmarkProvenance(
                source="manual",
                dataset=DATASET_FIPEZAP,
                as_of_date=None,
                stale=True,
                detail="No FipeZAP snapshot found. Run salomon-worker --sync-market-data or --fipezap-xlsx.",
            ),
        )

    async def get_b3_quote(self, ticker: str) -> B3QuoteSnapshot | None:
        normalized = ticker.strip().upper()
        ohlcv_raw = await self._load_parquet_bytes(DATASET_B3_OHLCV)
        dist_raw = await self._load_parquet_bytes(DATASET_B3_DISTRIBUTIONS)
        if ohlcv_raw is not None:
            rows = self._query_parquet(
                ohlcv_raw,
                """
                SELECT trading_date, close_unadjusted_brl, close_split_adjusted_brl
                FROM dataset
                WHERE upper(ticker) = ?
                ORDER BY trading_date DESC
                LIMIT 1
                """,
                [normalized],
            )
            if rows:
                trading_date, close_unadj_raw, close_adj_raw = rows[0]
                price = Decimal(str(close_unadj_raw))
                trailing_12m: Decimal | None = None
                trailing_monthly_pct: Decimal | None = None
                if dist_raw is not None:
                    cutoff = trading_date - timedelta(days=365)
                    dist_rows = self._query_parquet(
                        dist_raw,
                        """
                        SELECT amount_per_share_brl
                        FROM dataset
                        WHERE upper(ticker) = ? AND payment_date >= ?
                        """,
                        [normalized, cutoff],
                    )
                    total = sum((Decimal(str(r[0])) for r in dist_rows), start=Decimal("0"))
                    if total > Decimal("0") and price > Decimal("0"):
                        trailing_12m = total.quantize(Decimal("0.0001"))
                        trailing_monthly_pct = (
                            (total / Decimal("12") / price) * Decimal("100")
                        ).quantize(Decimal("0.0001"))

                stale = (date.today() - trading_date).days > _STALE_DAYS_MARKET
                return B3QuoteSnapshot(
                    ticker=normalized,
                    regular_market_price_brl=price.quantize(Decimal("0.01")),
                    split_adjusted_price_brl=Decimal(str(close_adj_raw)).quantize(Decimal("0.01")),
                    trailing_12m_distributions_brl=trailing_12m,
                    trailing_monthly_headline_yield_pct=trailing_monthly_pct,
                    yield_label="unverified_headline_yield",
                    provenance=BenchmarkProvenance(
                        source="parquet_snapshot",
                        dataset=DATASET_B3_OHLCV,
                        as_of_date=trading_date,
                        stale=stale,
                        detail="Parquet snapshot; trailing yield is unverified headline distribution.",
                    ),
                )

        if self._settings.enable_live_benchmark_fallback:
            try:
                quote, _, _ = await self._brapi.fetch_bundle(normalized)
                return quote
            except httpx.HTTPError, LookupError, ValueError, RuntimeError:
                return None
        return None

    async def get_b3_ohlcv(self, ticker: str, *, limit: int = 252) -> B3OhlcvSnapshot:
        normalized = ticker.strip().upper()
        raw = await self._load_parquet_bytes(DATASET_B3_OHLCV)
        if raw is not None:
            rows = self._query_parquet(
                raw,
                """
                SELECT ticker, trading_date, open_brl, high_brl, low_brl,
                       close_unadjusted_brl, close_split_adjusted_brl, volume
                FROM dataset
                WHERE upper(ticker) = ?
                ORDER BY trading_date DESC
                LIMIT ?
                """,
                [normalized, limit],
            )
            if rows:
                bars = [
                    B3OhlcvBar(
                        ticker=str(r[0]),
                        trading_date=r[1],
                        open_brl=Decimal(str(r[2])),
                        high_brl=Decimal(str(r[3])),
                        low_brl=Decimal(str(r[4])),
                        close_unadjusted_brl=Decimal(str(r[5])),
                        close_split_adjusted_brl=Decimal(str(r[6])),
                        volume=int(r[7]),
                    )
                    for r in reversed(rows)
                ]
                as_of = bars[-1].trading_date
                return B3OhlcvSnapshot(
                    ticker=normalized,
                    bars=bars,
                    provenance=BenchmarkProvenance(
                        source="parquet_snapshot",
                        dataset=DATASET_B3_OHLCV,
                        as_of_date=as_of,
                        stale=(date.today() - as_of).days > _STALE_DAYS_MARKET,
                    ),
                )

        if self._settings.enable_live_benchmark_fallback:
            try:
                return await self._brapi.get_ohlcv_snapshot(normalized, limit=limit)
            except httpx.HTTPError, LookupError, ValueError, RuntimeError:
                pass

        return B3OhlcvSnapshot(
            ticker=normalized,
            bars=[],
            provenance=BenchmarkProvenance(
                source="manual",
                dataset=DATASET_B3_OHLCV,
                as_of_date=None,
                stale=True,
                detail="No B3 OHLCV snapshot found and live Brapi fallback unavailable.",
            ),
        )

    async def get_b3_distributions(
        self, ticker: str, *, limit: int = 60
    ) -> B3DistributionsSnapshot:
        normalized = ticker.strip().upper()
        raw = await self._load_parquet_bytes(DATASET_B3_DISTRIBUTIONS)
        if raw is not None:
            rows = self._query_parquet(
                raw,
                """
                SELECT ticker, payment_date, ex_date, amount_per_share_brl, event_type
                FROM dataset
                WHERE upper(ticker) = ?
                ORDER BY payment_date DESC
                LIMIT ?
                """,
                [normalized, limit],
            )
            if rows:
                events = [
                    B3DistributionEvent(
                        ticker=str(r[0]),
                        payment_date=r[1],
                        ex_date=r[2],
                        amount_per_share_brl=Decimal(str(r[3])),
                        event_type=str(r[4]),
                    )
                    for r in reversed(rows)
                ]
                as_of = events[-1].payment_date
                return B3DistributionsSnapshot(
                    ticker=normalized,
                    events=events,
                    provenance=BenchmarkProvenance(
                        source="parquet_snapshot",
                        dataset=DATASET_B3_DISTRIBUTIONS,
                        as_of_date=as_of,
                        stale=(date.today() - as_of).days > _STALE_DAYS_MACRO,
                    ),
                )

        if self._settings.enable_live_benchmark_fallback:
            try:
                return await self._brapi.get_distributions_snapshot(normalized, limit=limit)
            except httpx.HTTPError, LookupError, ValueError, RuntimeError:
                pass

        return B3DistributionsSnapshot(
            ticker=normalized,
            events=[],
            provenance=BenchmarkProvenance(
                source="manual",
                dataset=DATASET_B3_DISTRIBUTIONS,
                as_of_date=None,
                stale=True,
                detail="No B3 distributions snapshot found and live Brapi fallback unavailable.",
            ),
        )
