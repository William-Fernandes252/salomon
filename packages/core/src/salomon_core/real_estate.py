"""Real Estate Underwriting domain contracts aligned with GLOSSARY.md and ADR-0008."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from salomon_core.benchmarks import BenchmarkProvenance, PropertySegment
from salomon_core.domain import PercentagePoints

AmortizationSystem = Literal["cash", "sac", "price"]
LoanIndexer = Literal["tr", "ipca", "fixed"]
RentalTaxMode = Literal["marginal_rate", "standalone_progressive_table"]
IrrStatus = Literal["converged", "negative_terminal_equity", "no_real_root"]
FiiYieldSource = Literal[
    "verified_audit_recurring",
    "manual_recurring",
    "unverified_headline_yield",
]
SensitivityAxis = Literal[
    "vacancy_pct",
    "appreciation_annual_pct",
    "interest_rate_annual_pct",
]


class FiiBenchmarkInput(BaseModel):
    """Liquid Brazilian FII benchmark input for Opportunity-Cost Comparison."""

    ticker: str = Field(min_length=1, max_length=16)
    monthly_recurring_yield_pct: Decimal = Field(ge=Decimal("0"), le=Decimal("20"))
    expected_price_appreciation_annual_pct: Decimal = Field(ge=Decimal("-50"), le=Decimal("100"))
    yield_source: FiiYieldSource = "manual_recurring"
    source_audit_id: str | None = None


class FipeZapReferenceInput(BaseModel):
    """Optional FipeZAP reference averages for informational per-m2 sanity checks."""

    area_sqm: Decimal = Field(gt=Decimal("0"))
    avg_sale_price_m2_brl: Decimal | None = Field(default=None, ge=Decimal("0"))
    avg_rent_price_m2_brl: Decimal | None = Field(default=None, ge=Decimal("0"))
    gross_yield_pct: Decimal | None = Field(default=None, ge=Decimal("0"))


class RealEstateUnderwritingInput(BaseModel):
    """Validated inputs passed losslessly to the Rust real estate underwriting engine."""

    # Purchase & closing drag
    purchase_price_brl: Decimal = Field(gt=Decimal("0"))
    itbi_pct: PercentagePoints = Decimal("3")
    notary_registry_pct: PercentagePoints = Decimal("1.5")
    initial_capex_brl: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))

    # Financing
    down_payment_pct: Decimal = Field(default=Decimal("20"), ge=Decimal("10"), le=Decimal("100"))
    amortization_system: AmortizationSystem = "sac"
    loan_term_months: int = Field(default=360, ge=0, le=600)
    interest_rate_annual_pct: PercentagePoints = Decimal("10.5")
    loan_indexer: LoanIndexer = "tr"
    tr_annual_pct: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("50"))
    monthly_loan_insurance_and_admin_brl: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))

    # Operations
    monthly_gross_rent_brl: Decimal = Field(ge=Decimal("0"))
    rent_growth_annual_pct: Decimal = Field(
        default=Decimal("4.5"), ge=Decimal("-50"), le=Decimal("100")
    )
    vacancy_allowance_pct: PercentagePoints = Decimal("8.33")
    property_management_pct: PercentagePoints = Decimal("0")
    maintenance_reserve_pct: PercentagePoints = Decimal("5")
    property_tax_annual_brl: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    monthly_condo_fee_brl: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    landlord_pays_iptu_condo_year_round: bool = False

    # PF taxes & exit
    rental_tax_mode: RentalTaxMode = "marginal_rate"
    marginal_rental_tax_pct: PercentagePoints = Decimal("27.5")
    holding_period_years: int = Field(default=10, ge=1, le=50)
    expected_appreciation_annual_pct: Decimal = Field(
        default=Decimal("4.5"), ge=Decimal("-50"), le=Decimal("100")
    )
    selling_brokerage_pct: PercentagePoints = Decimal("6")
    apply_residential_rollover_exemption: bool = False

    # Macro & benchmarks
    expected_ipca_annual_pct: Decimal = Field(
        default=Decimal("4.5"), ge=Decimal("-20"), le=Decimal("100")
    )
    selic_cdi_annual_pct: PercentagePoints = Decimal("11.0")
    tesouro_ipca_real_rate_pct: Decimal = Field(
        default=Decimal("6.5"), ge=Decimal("-10"), le=Decimal("50")
    )
    tesouro_b3_custody_fee_pct: Decimal = Field(
        default=Decimal("0.20"), ge=Decimal("0"), le=Decimal("5")
    )
    fii_benchmarks: list[FiiBenchmarkInput] = Field(min_length=1, max_length=10)
    fipezap_reference: FipeZapReferenceInput | None = None

    # Sensitivity grid config
    sensitivity_x_axis: SensitivityAxis = "vacancy_pct"
    sensitivity_y_axis: SensitivityAxis = "appreciation_annual_pct"
    sensitivity_x_values: list[Decimal] = Field(default_factory=list, max_length=7)
    sensitivity_y_values: list[Decimal] = Field(default_factory=list, max_length=7)

    @model_validator(mode="after")
    def _validate_financing_consistency(self) -> RealEstateUnderwritingInput:
        if self.amortization_system == "cash":
            if self.down_payment_pct != Decimal("100"):
                msg = "cash purchases require down_payment_pct = 100."
                raise ValueError(msg)
            if self.loan_term_months != 0:
                msg = "cash purchases require loan_term_months = 0."
                raise ValueError(msg)
        else:
            if self.down_payment_pct == Decimal("100"):
                msg = "use amortization_system='cash' when down_payment_pct = 100."
                raise ValueError(msg)
            if self.loan_term_months < 1:
                msg = "financed deals require loan_term_months >= 1."
                raise ValueError(msg)
        return self


class OpportunityCostLegResult(BaseModel):
    """Standardized Opportunity-Cost Comparison result for one asset leg."""

    leg_id: str
    label: str
    asset_class: str
    yield_source: FiiYieldSource | None = None
    source_audit_id: str | None = None
    initial_equity_outlay_brl: Decimal
    total_out_of_pocket_brl: Decimal
    peak_cumulative_outlay_brl: Decimal
    gross_terminal_wealth_brl: Decimal
    liquidation_tax_brl: Decimal
    nominal_terminal_net_wealth_brl: Decimal
    real_terminal_net_wealth_brl: Decimal
    irr_status: IrrStatus
    nominal_net_irr_pct: Decimal | None = None
    real_net_irr_pct: Decimal | None = None
    standalone_nominal_net_irr_pct: Decimal | None = None
    standalone_real_net_irr_pct: Decimal | None = None
    real_spread_vs_tesouro_pct: Decimal | None = None


class AnnualCashFlowRow(BaseModel):
    """Annual rollup of direct property rent, operating costs, debt service, and equity."""

    year: int = Field(ge=1)
    gross_rent_brl: Decimal
    operating_costs_and_tax_brl: Decimal
    debt_service_interest_brl: Decimal
    debt_service_amortization_brl: Decimal
    debt_service_fees_brl: Decimal
    net_cash_flow_brl: Decimal
    out_of_pocket_contribution_brl: Decimal
    ending_loan_balance_brl: Decimal
    estimated_property_value_brl: Decimal


class AmortizationComparisonSummary(BaseModel):
    """Side-by-side summary comparing SAC vs. PRICE under identical deal assumptions."""

    amortization_system: AmortizationSystem
    first_installment_brl: Decimal
    last_installment_brl: Decimal
    total_interest_paid_brl: Decimal
    total_out_of_pocket_brl: Decimal
    real_terminal_net_wealth_brl: Decimal
    irr_status: IrrStatus
    nominal_net_irr_pct: Decimal | None = None
    real_net_irr_pct: Decimal | None = None
    real_spread_vs_tesouro_pct: Decimal | None = None


class FipeZapComparisonResult(BaseModel):
    """Informational comparison of property per-m2 metrics against FipeZAP averages."""

    area_sqm: Decimal
    property_price_per_sqm_brl: Decimal
    property_rent_per_sqm_brl: Decimal
    property_gross_yield_pct: Decimal
    fipezap_avg_sale_price_m2_brl: Decimal | None = None
    fipezap_avg_rent_price_m2_brl: Decimal | None = None
    fipezap_gross_yield_pct: Decimal | None = None
    sale_price_vs_fipezap_pct: Decimal | None = None
    rent_vs_fipezap_pct: Decimal | None = None
    gross_yield_vs_fipezap_pp: Decimal | None = None


class SensitivityCell(BaseModel):
    """Single cell inside the deterministic 2D stress-test matrix."""

    x_value: Decimal
    y_value: Decimal
    irr_status: IrrStatus
    real_net_irr_pct: Decimal | None = None
    real_spread_vs_tesouro_pct: Decimal | None = None
    real_terminal_net_wealth_brl: Decimal


class SensitivityGrid(BaseModel):
    """Deterministic 2D sensitivity matrix computed by salomon-engine."""

    x_axis: SensitivityAxis
    y_axis: SensitivityAxis
    x_values: list[Decimal]
    y_values: list[Decimal]
    cells: list[SensitivityCell]


class RealEstateUnderwritingResult(BaseModel):
    """Complete deterministic output returned by salomon-engine."""

    initial_equity_outlay_brl: Decimal
    itbi_brl: Decimal
    notary_registry_brl: Decimal
    initial_loan_principal_brl: Decimal
    adjusted_cost_basis_brl: Decimal
    gross_exit_price_brl: Decimal
    selling_brokerage_brl: Decimal
    exit_capital_gains_tax_brl: Decimal
    remaining_loan_balance_at_exit_brl: Decimal
    cash_sweep_after_tax_brl: Decimal
    ipca_deflator_at_exit: Decimal
    property_leg: OpportunityCostLegResult
    tesouro_leg: OpportunityCostLegResult
    fii_legs: list[OpportunityCostLegResult]
    annual_schedule: list[AnnualCashFlowRow]
    alternate_amortization: AmortizationComparisonSummary | None = None
    fipezap_comparison: FipeZapComparisonResult | None = None
    sensitivity_grid: SensitivityGrid
    calculation_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class RealEstateUnderwritingRequest(BaseModel):
    """Request payload for previewing or persisting a Real Estate Underwriting run."""

    name: str = Field(default="Untitled Property Underwriting", min_length=1, max_length=160)
    city: str | None = Field(default=None, max_length=120)
    property_segment: PropertySegment | None = None
    inputs: RealEstateUnderwritingInput
    benchmark_provenance: list[BenchmarkProvenance] = Field(default_factory=list)


class RealEstateUnderwritingPreviewResponse(BaseModel):
    """Stateless preview output with deterministic Rust result and optional audit warnings."""

    result: RealEstateUnderwritingResult
    warnings: list[str] = Field(default_factory=list)


class RealEstateUnderwritingRecord(BaseModel):
    """Immutable Workspace-scoped Real Estate Underwriting snapshot."""

    underwriting_id: str
    workspace_id: str
    name: str
    city: str | None = None
    property_segment: PropertySegment | None = None
    inputs: RealEstateUnderwritingInput
    benchmark_provenance: list[BenchmarkProvenance] = Field(default_factory=list)
    result: RealEstateUnderwritingResult
    calculation_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime


class RealEstateUnderwritingSummary(BaseModel):
    """Compact summary row for listing persisted Workspace Real Estate Underwritings."""

    underwriting_id: str
    name: str
    city: str | None = None
    property_segment: PropertySegment | None = None
    purchase_price_brl: Decimal
    amortization_system: AmortizationSystem
    holding_period_years: int
    property_real_net_irr_pct: Decimal | None = None
    tesouro_real_net_irr_pct: Decimal | None = None
    real_spread_vs_tesouro_pct: Decimal | None = None
    calculation_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    created_at: datetime
