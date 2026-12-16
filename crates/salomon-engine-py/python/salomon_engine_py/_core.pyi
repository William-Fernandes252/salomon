from decimal import Decimal
from typing import Literal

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

class PyNetYieldResult:
    @property
    def gross_yield_pct(self) -> Decimal: ...
    @property
    def net_yield_pct(self) -> Decimal: ...
    @property
    def calculation_hash(self) -> str: ...

class PyFiiDreVerificationInput:
    def __init__(
        self,
        *,
        shares_outstanding: Decimal,
        recurring_revenues_brl: Decimal,
        recurring_expenses_brl: Decimal,
        non_recurring_net_result_brl: Decimal,
        reserve_movement_brl: Decimal,
        headline_distribution_per_share_brl: Decimal,
        reported_total_net_result_brl: Decimal | None = None,
        reported_total_net_result_per_share_brl: Decimal | None = None,
        headline_distribution_total_brl: Decimal | None = None,
        effective_share_price_brl: Decimal | None = None,
        nav_per_share_brl: Decimal | None = None,
        reported_monthly_headline_yield_pct: Decimal | None = None,
        reported_annualized_headline_yield_pct: Decimal | None = None,
        reported_monthly_recurring_yield_pct: Decimal | None = None,
        reported_annualized_recurring_yield_pct: Decimal | None = None,
    ) -> None: ...

class PyFiiYieldVerificationResult:
    @property
    def recurring_result_brl(self) -> Decimal: ...
    @property
    def computed_total_net_result_brl(self) -> Decimal: ...
    @property
    def recurring_result_per_share_brl(self) -> Decimal: ...
    @property
    def non_recurring_result_per_share_brl(self) -> Decimal: ...
    @property
    def reserve_movement_per_share_brl(self) -> Decimal: ...
    @property
    def computed_total_net_result_per_share_brl(self) -> Decimal: ...
    @property
    def implied_distribution_per_share_brl(self) -> Decimal: ...
    @property
    def net_result_per_share_delta_brl(self) -> Decimal | None: ...
    @property
    def distribution_per_share_delta_brl(self) -> Decimal: ...
    @property
    def distribution_coverage_ratio(self) -> Decimal | None: ...
    @property
    def p_vp_ratio(self) -> Decimal | None: ...
    @property
    def monthly_recurring_yield_pct(self) -> Decimal | None: ...
    @property
    def simple_annualized_recurring_yield_pct(self) -> Decimal | None: ...
    @property
    def compound_annualized_recurring_yield_pct(self) -> Decimal | None: ...
    @property
    def monthly_headline_yield_pct(self) -> Decimal | None: ...
    @property
    def simple_annualized_headline_yield_pct(self) -> Decimal | None: ...
    @property
    def compound_annualized_headline_yield_pct(self) -> Decimal | None: ...
    @property
    def non_recurring_yield_spread_pct(self) -> Decimal | None: ...
    @property
    def dre_arithmetic_status(self) -> DreArithmeticStatusLiteral: ...
    @property
    def yield_verification_status(self) -> YieldVerificationStatusLiteral: ...
    @property
    def annualized_recurring_match(self) -> AnnualizationMatchLiteral: ...
    @property
    def annualized_headline_match(self) -> AnnualizationMatchLiteral: ...
    @property
    def calculation_hash(self) -> str: ...

def engine_version() -> str: ...
def compute_net_yield_pct(
    principal: Decimal,
    annual_gross_income: Decimal,
    tax_pct: Decimal,
) -> PyNetYieldResult: ...
def verify_fii_recurring_yield(
    input: PyFiiDreVerificationInput,
) -> PyFiiYieldVerificationResult: ...
