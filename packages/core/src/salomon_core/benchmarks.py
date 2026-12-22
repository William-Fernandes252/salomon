"""Market benchmark domain contracts shared across worker ETL, DuckDB reader, API, and MCP servers."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

ProvenanceSource = Literal["parquet_snapshot", "live_fetch", "manual"]
PropertySegment = Literal["residential", "commercial"]
B3YieldReliability = Literal["unverified_headline_yield"]


class BenchmarkProvenance(BaseModel):
    """Explicit lineage metadata attached to every market benchmark payload."""

    source: ProvenanceSource
    dataset: str = Field(min_length=1)
    as_of_date: date | None = None
    stale: bool = False
    detail: str | None = None


class MacroSeriesPoint(BaseModel):
    """Single observation of a Brazilian macro series (BCB SGS or Focus)."""

    series_id: str = Field(min_length=1)
    observation_date: date
    vintage_date: date
    series_value: Decimal


class MacroBenchmarkSnapshot(BaseModel):
    """Latest Brazilian macro rates used for underwriting defaults and real deflation."""

    ipca_12m_pct: Decimal | None = None
    focus_ipca_median_pct: Decimal | None = None
    selic_target_annual_pct: Decimal | None = None
    cdi_annual_pct: Decimal | None = None
    tr_annual_pct: Decimal | None = None
    provenance: BenchmarkProvenance


class TesouroIpcaBondQuote(BaseModel):
    """Single Tesouro IPCA+ Principal (NTN-B Principal) maturity quote."""

    bond_name: str = Field(min_length=1)
    maturity_date: date
    years_to_maturity: Decimal = Field(ge=Decimal("0"))
    buy_real_rate_pct: Decimal
    sell_real_rate_pct: Decimal | None = None
    unit_price_brl: Decimal | None = None
    reference_date: date


class TesouroIpcaCurveSnapshot(BaseModel):
    """Term structure of Tesouro IPCA+ Principal bonds for maturity matching."""

    bonds: list[TesouroIpcaBondQuote] = Field(default_factory=list)
    provenance: BenchmarkProvenance


class FipeZapCityBenchmark(BaseModel):
    """Monthly FipeZAP residential or commercial price/m2 and rental yield benchmark."""

    city: str = Field(min_length=1)
    segment: PropertySegment
    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    avg_sale_price_m2_brl: Decimal | None = Field(default=None, ge=Decimal("0"))
    avg_rent_price_m2_brl: Decimal | None = Field(default=None, ge=Decimal("0"))
    gross_yield_pct: Decimal | None = Field(default=None, ge=Decimal("0"))


class FipeZapSnapshot(BaseModel):
    """Collection of FipeZAP city/segment benchmarks with provenance."""

    items: list[FipeZapCityBenchmark] = Field(default_factory=list)
    provenance: BenchmarkProvenance


class B3OhlcvBar(BaseModel):
    """Daily B3 price bar strictly separating unadjusted and split-adjusted prices."""

    ticker: str = Field(min_length=1)
    trading_date: date
    open_brl: Decimal = Field(ge=Decimal("0"))
    high_brl: Decimal = Field(ge=Decimal("0"))
    low_brl: Decimal = Field(ge=Decimal("0"))
    close_unadjusted_brl: Decimal = Field(ge=Decimal("0"))
    close_split_adjusted_brl: Decimal = Field(ge=Decimal("0"))
    volume: int = Field(default=0, ge=0)


class B3DistributionEvent(BaseModel):
    """Cash dividend, JCP, or FII distribution event kept separate from price series."""

    ticker: str = Field(min_length=1)
    payment_date: date
    ex_date: date | None = None
    amount_per_share_brl: Decimal = Field(ge=Decimal("0"))
    event_type: str = Field(default="distribution", min_length=1)


class B3QuoteSnapshot(BaseModel):
    """Point-in-time B3 equity or FII quote separating price from cash distributions."""

    ticker: str = Field(min_length=1)
    short_name: str | None = None
    currency: Literal["BRL"] = "BRL"
    regular_market_price_brl: Decimal = Field(gt=Decimal("0"))
    split_adjusted_price_brl: Decimal | None = Field(default=None, gt=Decimal("0"))
    quoted_at: datetime | None = None
    trailing_12m_distributions_brl: Decimal | None = Field(default=None, ge=Decimal("0"))
    trailing_monthly_headline_yield_pct: Decimal | None = Field(default=None, ge=Decimal("0"))
    yield_label: B3YieldReliability = "unverified_headline_yield"
    provenance: BenchmarkProvenance


class B3OhlcvSnapshot(BaseModel):
    """Historical EOD OHLCV bars for a B3 ticker with provenance."""

    ticker: str = Field(min_length=1)
    bars: list[B3OhlcvBar] = Field(default_factory=list)
    provenance: BenchmarkProvenance


class B3DistributionsSnapshot(BaseModel):
    """Historical cash distributions for a B3 ticker with provenance."""

    ticker: str = Field(min_length=1)
    events: list[B3DistributionEvent] = Field(default_factory=list)
    provenance: BenchmarkProvenance
