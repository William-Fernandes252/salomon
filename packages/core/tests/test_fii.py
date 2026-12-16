"""Unit tests for FII domain models, ticker patterns, and citation anchor defaults."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from salomon_core.domain import CitationAnchor, GroundedMetric
from salomon_core.fii import FIIExtractedReport


def _not_found(name: str, unit: str = "BRL") -> GroundedMetric:
    return GroundedMetric(
        metric_name=name,
        value=None,
        unit=unit,
        currency="BRL" if unit == "BRL" else None,
        period="2026-10",
        status="not_found",
        citations=[],
    )


def test_fii_ticker_allows_b3_standard_and_otc_suffixes() -> None:
    for ticker in ("HGLG11", "FAMB11B", "MXRF11", "XPML11"):
        report = FIIExtractedReport(
            ticker=ticker,
            fund_name="Fundo Teste",
            segment="tijolo",
            reference_month="2026-10",
            shares_outstanding=_not_found("shares_outstanding", "shares"),
            recurring_revenues_brl=_not_found("recurring_revenues_brl"),
            recurring_expenses_brl=_not_found("recurring_expenses_brl"),
            non_recurring_net_result_brl=_not_found("non_recurring_net_result_brl"),
            performance_fee_brl=_not_found("performance_fee_brl"),
            reserve_movement_brl=_not_found("reserve_movement_brl"),
            reported_total_net_result_brl=_not_found("reported_total_net_result_brl"),
            reported_total_net_result_per_share_brl=_not_found(
                "reported_total_net_result_per_share_brl"
            ),
            headline_distribution_total_brl=_not_found("headline_distribution_total_brl"),
            headline_distribution_per_share_brl=_not_found("headline_distribution_per_share_brl"),
            closing_share_price_brl=_not_found("closing_share_price_brl"),
            nav_per_share_brl=_not_found("nav_per_share_brl"),
            reported_monthly_headline_yield_pct=_not_found(
                "reported_monthly_headline_yield_pct", "pct"
            ),
            reported_annualized_headline_yield_pct=_not_found(
                "reported_annualized_headline_yield_pct", "pct"
            ),
            reported_monthly_recurring_yield_pct=_not_found(
                "reported_monthly_recurring_yield_pct", "pct"
            ),
            reported_annualized_recurring_yield_pct=_not_found(
                "reported_annualized_recurring_yield_pct", "pct"
            ),
            physical_vacancy_pct=_not_found("physical_vacancy_pct", "pct"),
            financial_vacancy_pct=_not_found("financial_vacancy_pct", "pct"),
        )
        assert report.ticker == ticker


def test_fii_ticker_rejects_invalid_pattern() -> None:
    with pytest.raises(ValidationError):
        FIIExtractedReport(
            ticker="PETR4",
            fund_name="Petrobras",
            segment="other",
            reference_month="2026-10",
            shares_outstanding=_not_found("shares_outstanding", "shares"),
            recurring_revenues_brl=_not_found("recurring_revenues_brl"),
            recurring_expenses_brl=_not_found("recurring_expenses_brl"),
            non_recurring_net_result_brl=_not_found("non_recurring_net_result_brl"),
            performance_fee_brl=_not_found("performance_fee_brl"),
            reserve_movement_brl=_not_found("reserve_movement_brl"),
            reported_total_net_result_brl=_not_found("reported_total_net_result_brl"),
            reported_total_net_result_per_share_brl=_not_found(
                "reported_total_net_result_per_share_brl"
            ),
            headline_distribution_total_brl=_not_found("headline_distribution_total_brl"),
            headline_distribution_per_share_brl=_not_found("headline_distribution_per_share_brl"),
            closing_share_price_brl=_not_found("closing_share_price_brl"),
            nav_per_share_brl=_not_found("nav_per_share_brl"),
            reported_monthly_headline_yield_pct=_not_found(
                "reported_monthly_headline_yield_pct", "pct"
            ),
            reported_annualized_headline_yield_pct=_not_found(
                "reported_annualized_headline_yield_pct", "pct"
            ),
            reported_monthly_recurring_yield_pct=_not_found(
                "reported_monthly_recurring_yield_pct", "pct"
            ),
            reported_annualized_recurring_yield_pct=_not_found(
                "reported_annualized_recurring_yield_pct", "pct"
            ),
            physical_vacancy_pct=_not_found("physical_vacancy_pct", "pct"),
            financial_vacancy_pct=_not_found("financial_vacancy_pct", "pct"),
        )


def test_citation_anchor_records_bbox_precision() -> None:
    anchor = CitationAnchor(
        document_sha256="b" * 64,
        visibility="workspace_private",
        file_name="relatorio.pdf",
        page_number=2,
        cited_text="Rendimento distribuido R$ 1,10",
        bbox_coords=(0.0, 0.0, 1.0, 1.0),
        bbox_precision="page_fallback",
    )
    assert anchor.bbox_precision == "page_fallback"
    assert anchor.visibility == "workspace_private"
    assert Decimal("1.10") > Decimal("0")
