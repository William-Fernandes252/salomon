"""Unit tests for Real Estate Underwriting and market benchmark domain models."""

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from salomon_core.benchmarks import B3QuoteSnapshot, BenchmarkProvenance
from salomon_core.real_estate import FiiBenchmarkInput, RealEstateUnderwritingInput


def _base_fii() -> FiiBenchmarkInput:
    return FiiBenchmarkInput(
        ticker="HGLG11",
        monthly_recurring_yield_pct=Decimal("0.75"),
        expected_price_appreciation_annual_pct=Decimal("4.5"),
        yield_source="verified_audit_recurring",
    )


def test_accepts_valid_sac_and_cash_inputs() -> None:
    sac = RealEstateUnderwritingInput(
        purchase_price_brl=Decimal("1000000"),
        monthly_gross_rent_brl=Decimal("5000"),
        selic_cdi_annual_pct=Decimal("11.0"),
        fii_benchmarks=[_base_fii()],
    )
    assert sac.amortization_system == "sac"
    assert sac.down_payment_pct == Decimal("20")

    cash = RealEstateUnderwritingInput(
        purchase_price_brl=Decimal("1000000"),
        down_payment_pct=Decimal("100"),
        amortization_system="cash",
        loan_term_months=0,
        monthly_gross_rent_brl=Decimal("5000"),
        selic_cdi_annual_pct=Decimal("11.0"),
        fii_benchmarks=[_base_fii()],
    )
    assert cash.loan_term_months == 0


def test_rejects_inconsistent_cash_and_financed_bounds() -> None:
    with pytest.raises(ValidationError):
        RealEstateUnderwritingInput(
            purchase_price_brl=Decimal("1000000"),
            down_payment_pct=Decimal("5"),
            monthly_gross_rent_brl=Decimal("5000"),
            selic_cdi_annual_pct=Decimal("11.0"),
            fii_benchmarks=[_base_fii()],
        )

    with pytest.raises(ValidationError):
        RealEstateUnderwritingInput(
            purchase_price_brl=Decimal("1000000"),
            down_payment_pct=Decimal("20"),
            amortization_system="cash",
            loan_term_months=0,
            monthly_gross_rent_brl=Decimal("5000"),
            selic_cdi_annual_pct=Decimal("11.0"),
            fii_benchmarks=[_base_fii()],
        )


def test_b3_quote_defaults_to_unverified_headline_yield() -> None:
    quote = B3QuoteSnapshot(
        ticker="HGLG11",
        regular_market_price_brl=Decimal("158.50"),
        trailing_monthly_headline_yield_pct=Decimal("0.69"),
        provenance=BenchmarkProvenance(
            source="live_fetch",
            dataset="market_eod_ohlcv",
            as_of_date=date(2026, 12, 18),
        ),
    )
    assert quote.yield_label == "unverified_headline_yield"
