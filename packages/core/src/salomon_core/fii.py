"""FII Relatório Gerencial domain contracts aligned with GLOSSARY.md."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from salomon_core.domain import GroundedMetric

FIISegment = Literal["tijolo", "papel", "fof", "hybrid", "other"]
FIITicker = Annotated[str, Field(pattern=r"^[A-Z0-9]{4}11[A-Z]?$")]
FIIReferenceMonth = Annotated[str, Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]
PriceSource = Literal["report_closing_price", "member_override", "missing"]
DreArithmeticStatusLiteral = Literal["reconciled", "mismatch"]
YieldVerificationStatusLiteral = Literal[
    "verified_sustainable",
    "subsidized_distribution",
    "negative_recurring_result",
    "reported_yield_discrepancy",
    "unverifiable_missing_price",
    "dre_mismatch",
]
AnnualizationMatchLiteral = Literal["not_reported", "compound", "simple_12x", "discrepant"]


class FIIExtractedReport(BaseModel):
    """Grounded extraction from a Brazilian FII Relatório Gerencial PDF."""

    ticker: FIITicker
    fund_name: str = Field(min_length=1)
    segment: FIISegment
    reference_month: FIIReferenceMonth

    shares_outstanding: GroundedMetric
    recurring_revenues_brl: GroundedMetric
    recurring_expenses_brl: GroundedMetric
    non_recurring_net_result_brl: GroundedMetric
    performance_fee_brl: GroundedMetric
    reserve_movement_brl: GroundedMetric
    reported_total_net_result_brl: GroundedMetric
    reported_total_net_result_per_share_brl: GroundedMetric
    headline_distribution_total_brl: GroundedMetric
    headline_distribution_per_share_brl: GroundedMetric

    closing_share_price_brl: GroundedMetric
    nav_per_share_brl: GroundedMetric
    reported_monthly_headline_yield_pct: GroundedMetric
    reported_annualized_headline_yield_pct: GroundedMetric
    reported_monthly_recurring_yield_pct: GroundedMetric
    reported_annualized_recurring_yield_pct: GroundedMetric
    physical_vacancy_pct: GroundedMetric
    financial_vacancy_pct: GroundedMetric
    line_item_notes: list[str] = Field(default_factory=list)


class FIIYieldVerification(BaseModel):
    """Deterministic Rust cash-DRE reconciliation and yield verification output."""

    price_source: PriceSource
    effective_share_price_brl: Decimal | None = None
    recurring_result_brl: Decimal
    computed_total_net_result_brl: Decimal
    recurring_result_per_share_brl: Decimal
    non_recurring_result_per_share_brl: Decimal
    reserve_movement_per_share_brl: Decimal
    computed_total_net_result_per_share_brl: Decimal
    implied_distribution_per_share_brl: Decimal
    net_result_per_share_delta_brl: Decimal | None = None
    distribution_per_share_delta_brl: Decimal
    distribution_coverage_ratio: Decimal | None = None
    p_vp_ratio: Decimal | None = None

    monthly_recurring_yield_pct: Decimal | None = None
    simple_annualized_recurring_yield_pct: Decimal | None = None
    compound_annualized_recurring_yield_pct: Decimal | None = None
    monthly_headline_yield_pct: Decimal | None = None
    simple_annualized_headline_yield_pct: Decimal | None = None
    compound_annualized_headline_yield_pct: Decimal | None = None
    non_recurring_yield_spread_pct: Decimal | None = None

    dre_arithmetic_status: DreArithmeticStatusLiteral
    yield_verification_status: YieldVerificationStatusLiteral
    annualized_recurring_match: AnnualizationMatchLiteral
    annualized_headline_match: AnnualizationMatchLiteral
    calculation_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class ExtractionUsageTelemetry(BaseModel):
    """Token and cost telemetry captured for agent_runs_audit."""

    model_id: str
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cache_write_tokens: int = Field(default=0, ge=0)
    cache_read_tokens: int = Field(default=0, ge=0)
    estimated_cost_usd: Decimal = Field(ge=Decimal("0"))


class FIIMonthlyAuditRecord(BaseModel):
    """Full Workspace-scoped FII Monthly Audit persisted and served to the UI."""

    audit_id: str
    workspace_id: str
    extraction_id: str
    document_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    file_name: str
    page_count: int = Field(ge=1)
    parser_name: str
    extraction_cache_hit: bool
    extracted_report: FIIExtractedReport
    verification: FIIYieldVerification
    created_at: datetime


class FIIMonthlyAuditSummary(BaseModel):
    """Compact summary row for listing recent Workspace FII Monthly Audits."""

    audit_id: str
    document_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    file_name: str
    ticker: FIITicker
    fund_name: str
    segment: FIISegment
    reference_month: FIIReferenceMonth
    yield_verification_status: YieldVerificationStatusLiteral
    monthly_recurring_yield_pct: Decimal | None = None
    monthly_headline_yield_pct: Decimal | None = None
    distribution_coverage_ratio: Decimal | None = None
    created_at: datetime
