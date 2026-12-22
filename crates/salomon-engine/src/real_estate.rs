//! Deterministic direct Brazilian physical real estate underwriting & Opportunity-Cost Comparison.
//!
//! All calculations execute in pure base-10 [`rust_decimal::Decimal`] with zero binary
//! floating-point arithmetic, implementing Matched Cash-Flow Parity (ADR-0008):
//! - At `t = 0`, every liquid benchmark invests the exact initial equity outlay of the property
//!   (down payment + ITBI + notary/registry + initial capex).
//! - Whenever the property has negative monthly net cash flow (`out_of_pocket > 0`), each liquid
//!   benchmark receives that exact same monthly contribution.
//! - Positive monthly property surpluses sweep into an after-tax CDI/Selic cash reserve held until
//!   exit (`t = N`).
//! - FII benchmarks reinvest tax-exempt recurring distributions (Law 11.033/2004) and pay 20% CGT
//!   on nominal exit gain over weighted-average cost basis.
//! - Tesouro IPCA+ Principal (NTN-B Principal) deducts the B3 custody fee continuously and applies
//!   Brazil's regressive fixed-income IR table per monthly contribution tranche at liquidation.
//!
//! Unit convention:
//! - `*_pct` parameters and return values are percentage points (`10` = 10%).
//! - `*_pp` values are percentage-point differences.
//! - `*_ratio` / `*_rate` values are decimal fractions (`0.10` = 10%).

use rust_decimal::Decimal;
use serde::{Deserialize, Serialize};

use crate::{ENGINE_VERSION, EngineError, canonical_hash};

const TWELVE: u32 = 12;
const HUNDRED: Decimal = Decimal::ONE_HUNDRED;

// Brazilian progressive GCAP capital-gains brackets (Lei 13.259/2016), in BRL.
const GCAP_BRACKET_1: i64 = 5_000_000;
const GCAP_BRACKET_2: i64 = 10_000_000;
const GCAP_BRACKET_3: i64 = 30_000_000;

/// Financing amortization method for a direct Brazilian real estate acquisition.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum AmortizationSystem {
    /// 100% cash acquisition (`down_payment_pct == 100`, `loan_term_months == 0`).
    Cash,
    /// Constant Amortization System (`Sistema de Amortização Constante`).
    Sac,
    /// Constant Installment System (`Tabela Price`).
    Price,
}

impl AmortizationSystem {
    /// Canonical snake-case string representation.
    #[must_use]
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::Cash => "cash",
            Self::Sac => "sac",
            Self::Price => "price",
        }
    }
}

/// Monthly monetary correction index applied to the remaining mortgage principal balance.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum LoanIndexer {
    /// Taxa Referencial (SFH default).
    Tr,
    /// IPCA inflation indexation.
    Ipca,
    /// No monthly principal balance correction (`0%`).
    Fixed,
}

impl LoanIndexer {
    /// Canonical snake-case string representation.
    #[must_use]
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::Tr => "tr",
            Self::Ipca => "ipca",
            Self::Fixed => "fixed",
        }
    }
}

/// Brazilian Individual (`PF`) rental income taxation mode (`Carnê-Leão`).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum RentalTaxMode {
    /// Applies `marginal_rental_tax_pct` directly to monthly taxable rent.
    MarginalRate,
    /// Applies the official monthly progressive IRPF table deflated to real today's BRL.
    StandaloneProgressiveTable,
}

impl RentalTaxMode {
    /// Canonical snake-case string representation.
    #[must_use]
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::MarginalRate => "marginal_rate",
            Self::StandaloneProgressiveTable => "standalone_progressive_table",
        }
    }
}

/// Convergence status of the pure-`Decimal` monthly IRR solver.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum IrrStatus {
    /// A unique real root converged within tolerance.
    Converged,
    /// Terminal net equity is `<= 0` (underwater at exit); no finite positive-equity IRR reported.
    NegativeTerminalEquity,
    /// Cash flows did not change sign or no real root existed inside the solver bracket.
    NoRealRoot,
}

impl IrrStatus {
    /// Canonical snake-case string representation.
    #[must_use]
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::Converged => "converged",
            Self::NegativeTerminalEquity => "negative_terminal_equity",
            Self::NoRealRoot => "no_real_root",
        }
    }
}

/// Provenance tag for a liquid FII benchmark's monthly distribution yield input.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum FiiYieldSource {
    /// Verified Recurring Yield imported from a Workspace FII Monthly Audit.
    VerifiedAuditRecurring,
    /// Manually entered Recurring Yield assumption.
    ManualRecurring,
    /// Trailing headline distribution yield from a market quote without a FII Monthly Audit.
    UnverifiedHeadlineYield,
}

impl FiiYieldSource {
    /// Canonical snake-case string representation.
    #[must_use]
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::VerifiedAuditRecurring => "verified_audit_recurring",
            Self::ManualRecurring => "manual_recurring",
            Self::UnverifiedHeadlineYield => "unverified_headline_yield",
        }
    }
}

/// Selectable axis variable for the deterministic 2D sensitivity matrix.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SensitivityAxis {
    /// Structural vacancy allowance in percentage points (`[0, 100]`).
    VacancyPct,
    /// Annual nominal property appreciation in percentage points (`[-50, 100]`).
    AppreciationAnnualPct,
    /// Annual nominal financing interest rate in percentage points (`[0, 100]`).
    InterestRateAnnualPct,
}

impl SensitivityAxis {
    /// Canonical snake-case string representation.
    #[must_use]
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::VacancyPct => "vacancy_pct",
            Self::AppreciationAnnualPct => "appreciation_annual_pct",
            Self::InterestRateAnnualPct => "interest_rate_annual_pct",
        }
    }
}

/// Liquid Brazilian FII benchmark input for Opportunity-Cost Comparison.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct FiiBenchmarkInput {
    /// B3 FII ticker (e.g., `HGLG11`).
    pub ticker: String,
    /// Monthly distribution yield in percentage points (must be `>= 0`).
    pub monthly_recurring_yield_pct: Decimal,
    /// Expected annual nominal share-price appreciation in percentage points (`[-50, 100]`).
    pub expected_price_appreciation_annual_pct: Decimal,
    /// Provenance of the monthly yield input.
    pub yield_source: FiiYieldSource,
    /// Optional Workspace `audit_id` when imported from a FII Monthly Audit.
    #[serde(default)]
    pub source_audit_id: Option<String>,
}

/// Optional `FipeZAP` sub-market reference metrics for informational per-m2 sanity checks.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct FipeZapReferenceInput {
    /// Property usable area in square meters (`> 0`).
    pub area_sqm: Decimal,
    /// `FipeZAP` average sale price per m2 in BRL, if available.
    #[serde(default)]
    pub avg_sale_price_m2_brl: Option<Decimal>,
    /// `FipeZAP` average monthly asking rent per m2 in BRL, if available.
    #[serde(default)]
    pub avg_rent_price_m2_brl: Option<Decimal>,
    /// `FipeZAP` reported annualized gross rental yield in percentage points, if available.
    #[serde(default)]
    pub gross_yield_pct: Option<Decimal>,
}

/// Complete deterministic inputs for a Brazilian Real Estate Underwriting run.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RealEstateUnderwritingInput {
    // Purchase & closing drag
    pub purchase_price_brl: Decimal,
    pub itbi_pct: Decimal,
    pub notary_registry_pct: Decimal,
    pub initial_capex_brl: Decimal,

    // Financing
    pub down_payment_pct: Decimal,
    pub amortization_system: AmortizationSystem,
    pub loan_term_months: u32,
    pub interest_rate_annual_pct: Decimal,
    pub loan_indexer: LoanIndexer,
    pub tr_annual_pct: Decimal,
    pub monthly_loan_insurance_and_admin_brl: Decimal,

    // Operations
    pub monthly_gross_rent_brl: Decimal,
    pub rent_growth_annual_pct: Decimal,
    pub vacancy_allowance_pct: Decimal,
    pub property_management_pct: Decimal,
    pub maintenance_reserve_pct: Decimal,
    pub property_tax_annual_brl: Decimal,
    pub monthly_condo_fee_brl: Decimal,
    pub landlord_pays_iptu_condo_year_round: bool,

    // PF taxes & exit
    pub rental_tax_mode: RentalTaxMode,
    pub marginal_rental_tax_pct: Decimal,
    pub holding_period_years: u32,
    pub expected_appreciation_annual_pct: Decimal,
    pub selling_brokerage_pct: Decimal,
    pub apply_residential_rollover_exemption: bool,

    // Macro & benchmarks
    pub expected_ipca_annual_pct: Decimal,
    pub selic_cdi_annual_pct: Decimal,
    pub tesouro_ipca_real_rate_pct: Decimal,
    pub tesouro_b3_custody_fee_pct: Decimal,
    pub fii_benchmarks: Vec<FiiBenchmarkInput>,
    #[serde(default)]
    pub fipezap_reference: Option<FipeZapReferenceInput>,

    // Sensitivity grid configuration
    #[serde(default = "default_sensitivity_x_axis")]
    pub sensitivity_x_axis: SensitivityAxis,
    #[serde(default = "default_sensitivity_y_axis")]
    pub sensitivity_y_axis: SensitivityAxis,
    #[serde(default)]
    pub sensitivity_x_values: Vec<Decimal>,
    #[serde(default)]
    pub sensitivity_y_values: Vec<Decimal>,
}

const fn default_sensitivity_x_axis() -> SensitivityAxis {
    SensitivityAxis::VacancyPct
}

const fn default_sensitivity_y_axis() -> SensitivityAxis {
    SensitivityAxis::AppreciationAnnualPct
}

/// Standardized Opportunity-Cost Comparison result for a single leg.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct OpportunityCostLegResult {
    pub leg_id: String,
    pub label: String,
    pub asset_class: String,
    pub yield_source: Option<FiiYieldSource>,
    pub source_audit_id: Option<String>,
    pub initial_equity_outlay_brl: Decimal,
    pub total_out_of_pocket_brl: Decimal,
    pub peak_cumulative_outlay_brl: Decimal,
    pub gross_terminal_wealth_brl: Decimal,
    pub liquidation_tax_brl: Decimal,
    pub nominal_terminal_net_wealth_brl: Decimal,
    pub real_terminal_net_wealth_brl: Decimal,
    pub irr_status: IrrStatus,
    pub nominal_net_irr_pct: Option<Decimal>,
    pub real_net_irr_pct: Option<Decimal>,
    pub standalone_nominal_net_irr_pct: Option<Decimal>,
    pub standalone_real_net_irr_pct: Option<Decimal>,
    pub real_spread_vs_tesouro_pct: Option<Decimal>,
}

/// Annual aggregation of property cash flows and debt balance.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct AnnualCashFlowRow {
    pub year: u32,
    pub gross_rent_brl: Decimal,
    pub operating_costs_and_tax_brl: Decimal,
    pub debt_service_interest_brl: Decimal,
    pub debt_service_amortization_brl: Decimal,
    pub debt_service_fees_brl: Decimal,
    pub net_cash_flow_brl: Decimal,
    pub out_of_pocket_contribution_brl: Decimal,
    pub ending_loan_balance_brl: Decimal,
    pub estimated_property_value_brl: Decimal,
}

/// Side-by-side summary comparing SAC vs. PRICE for the same financing parameters.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct AmortizationComparisonSummary {
    pub amortization_system: AmortizationSystem,
    pub first_installment_brl: Decimal,
    pub last_installment_brl: Decimal,
    pub total_interest_paid_brl: Decimal,
    pub total_out_of_pocket_brl: Decimal,
    pub real_terminal_net_wealth_brl: Decimal,
    pub irr_status: IrrStatus,
    pub nominal_net_irr_pct: Option<Decimal>,
    pub real_net_irr_pct: Option<Decimal>,
    pub real_spread_vs_tesouro_pct: Option<Decimal>,
}

/// Informational comparison of subject property metrics against `FipeZAP` city averages.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct FipeZapComparisonResult {
    pub area_sqm: Decimal,
    pub property_price_per_sqm_brl: Decimal,
    pub property_rent_per_sqm_brl: Decimal,
    pub property_gross_yield_pct: Decimal,
    pub fipezap_avg_sale_price_m2_brl: Option<Decimal>,
    pub fipezap_avg_rent_price_m2_brl: Option<Decimal>,
    pub fipezap_gross_yield_pct: Option<Decimal>,
    pub sale_price_vs_fipezap_pct: Option<Decimal>,
    pub rent_vs_fipezap_pct: Option<Decimal>,
    pub gross_yield_vs_fipezap_pp: Option<Decimal>,
}

/// One cell of the deterministic 2D sensitivity stress-test matrix.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct SensitivityCell {
    pub x_value: Decimal,
    pub y_value: Decimal,
    pub irr_status: IrrStatus,
    pub real_net_irr_pct: Option<Decimal>,
    pub real_spread_vs_tesouro_pct: Option<Decimal>,
    pub real_terminal_net_wealth_brl: Decimal,
}

/// Deterministic 2D sensitivity grid over two underwriting stress-test variables.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct SensitivityGrid {
    pub x_axis: SensitivityAxis,
    pub y_axis: SensitivityAxis,
    pub x_values: Vec<Decimal>,
    pub y_values: Vec<Decimal>,
    pub cells: Vec<SensitivityCell>,
}

/// Complete deterministic output of a Brazilian Real Estate Underwriting run.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RealEstateUnderwritingResult {
    pub initial_equity_outlay_brl: Decimal,
    pub itbi_brl: Decimal,
    pub notary_registry_brl: Decimal,
    pub initial_loan_principal_brl: Decimal,
    pub adjusted_cost_basis_brl: Decimal,
    pub gross_exit_price_brl: Decimal,
    pub selling_brokerage_brl: Decimal,
    pub exit_capital_gains_tax_brl: Decimal,
    pub remaining_loan_balance_at_exit_brl: Decimal,
    pub cash_sweep_after_tax_brl: Decimal,
    pub ipca_deflator_at_exit: Decimal,
    pub property_leg: OpportunityCostLegResult,
    pub tesouro_leg: OpportunityCostLegResult,
    pub fii_legs: Vec<OpportunityCostLegResult>,
    pub annual_schedule: Vec<AnnualCashFlowRow>,
    pub alternate_amortization: Option<AmortizationComparisonSummary>,
    pub fipezap_comparison: Option<FipeZapComparisonResult>,
    pub sensitivity_grid: SensitivityGrid,
    pub calculation_hash: String,
}

/// Internal result of simulating the physical property timeline over `N` months.
struct PropertySimulation {
    initial_equity_outlay_brl: Decimal,
    itbi_brl: Decimal,
    notary_registry_brl: Decimal,
    initial_loan_principal_brl: Decimal,
    adjusted_cost_basis_brl: Decimal,
    gross_exit_price_brl: Decimal,
    selling_brokerage_brl: Decimal,
    exit_capital_gains_tax_brl: Decimal,
    remaining_loan_balance_at_exit_brl: Decimal,
    cash_sweep_after_tax_brl: Decimal,
    ipca_deflator_at_exit: Decimal,
    first_installment_brl: Decimal,
    last_installment_brl: Decimal,
    total_interest_paid_brl: Decimal,
    out_of_pocket_by_month: Vec<Decimal>,
    annual_schedule: Vec<AnnualCashFlowRow>,
    leg: OpportunityCostLegResult,
}

/// Executes deterministic direct Brazilian real estate underwriting with Matched Cash-Flow Parity.
///
/// # Errors
/// Returns [`EngineError`] if any monetary amount, percentage, horizon, or financing invariant is
/// violated.
pub fn underwrite_br_real_estate(
    input: &RealEstateUnderwritingInput,
) -> Result<RealEstateUnderwritingResult, EngineError> {
    validate_input(input)?;

    let prop = simulate_property(input, input.amortization_system);
    let tesouro_leg = simulate_tesouro_ipca(
        input,
        &prop.out_of_pocket_by_month,
        prop.ipca_deflator_at_exit,
    );
    let tesouro_real_irr = tesouro_leg.real_net_irr_pct;

    let mut property_leg = prop.leg;
    property_leg.real_spread_vs_tesouro_pct =
        compute_spread(property_leg.real_net_irr_pct, tesouro_real_irr);

    let mut fii_legs = Vec::with_capacity(input.fii_benchmarks.len());
    for fii in &input.fii_benchmarks {
        let mut leg = simulate_fii(
            input,
            fii,
            &prop.out_of_pocket_by_month,
            prop.ipca_deflator_at_exit,
        );
        leg.real_spread_vs_tesouro_pct = compute_spread(leg.real_net_irr_pct, tesouro_real_irr);
        fii_legs.push(leg);
    }

    let alternate_amortization = match input.amortization_system {
        AmortizationSystem::Cash => None,
        AmortizationSystem::Sac => Some(build_alternate_summary(input, AmortizationSystem::Price)),
        AmortizationSystem::Price => Some(build_alternate_summary(input, AmortizationSystem::Sac)),
    };

    let fipezap_comparison = input
        .fipezap_reference
        .as_ref()
        .map(|fz| compute_fipezap_comparison(input, fz));

    let sensitivity_grid = build_sensitivity_grid(input);

    let mut result = RealEstateUnderwritingResult {
        initial_equity_outlay_brl: prop.initial_equity_outlay_brl,
        itbi_brl: prop.itbi_brl,
        notary_registry_brl: prop.notary_registry_brl,
        initial_loan_principal_brl: prop.initial_loan_principal_brl,
        adjusted_cost_basis_brl: prop.adjusted_cost_basis_brl,
        gross_exit_price_brl: prop.gross_exit_price_brl,
        selling_brokerage_brl: prop.selling_brokerage_brl,
        exit_capital_gains_tax_brl: prop.exit_capital_gains_tax_brl,
        remaining_loan_balance_at_exit_brl: prop.remaining_loan_balance_at_exit_brl,
        cash_sweep_after_tax_brl: prop.cash_sweep_after_tax_brl,
        ipca_deflator_at_exit: prop.ipca_deflator_at_exit,
        property_leg,
        tesouro_leg,
        fii_legs,
        annual_schedule: prop.annual_schedule,
        alternate_amortization,
        fipezap_comparison,
        sensitivity_grid,
        calculation_hash: String::new(),
    };
    result.calculation_hash = build_calculation_hash(input, &result);
    Ok(result)
}

fn validate_pct(field: &'static str, value: Decimal) -> Result<(), EngineError> {
    if value < Decimal::ZERO || value > HUNDRED {
        return Err(EngineError::PercentageOutOfRange { field, value });
    }
    Ok(())
}

fn validate_signed_rate(
    field: &'static str,
    value: Decimal,
    min: Decimal,
    max: Decimal,
) -> Result<(), EngineError> {
    if value < min || value > max {
        return Err(EngineError::RateOutOfRange {
            field,
            min,
            max,
            value,
        });
    }
    Ok(())
}

fn validate_non_negative(field: &'static str, value: Decimal) -> Result<(), EngineError> {
    if value < Decimal::ZERO {
        return Err(EngineError::NegativeValue { field, value });
    }
    Ok(())
}

fn validate_input(input: &RealEstateUnderwritingInput) -> Result<(), EngineError> {
    if input.purchase_price_brl <= Decimal::ZERO {
        return Err(EngineError::NonPositiveValue {
            field: "purchase_price_brl",
            value: input.purchase_price_brl,
        });
    }
    validate_pct("itbi_pct", input.itbi_pct)?;
    validate_pct("notary_registry_pct", input.notary_registry_pct)?;
    validate_non_negative("initial_capex_brl", input.initial_capex_brl)?;
    validate_financing(input)?;
    validate_operations_and_macro(input)?;
    validate_benchmarks(input)
}

fn validate_financing(input: &RealEstateUnderwritingInput) -> Result<(), EngineError> {
    validate_signed_rate(
        "down_payment_pct",
        input.down_payment_pct,
        Decimal::from(10),
        HUNDRED,
    )?;

    if input.amortization_system == AmortizationSystem::Cash {
        if input.down_payment_pct != HUNDRED {
            return Err(EngineError::InvalidParameter {
                field: "down_payment_pct",
                detail: "cash purchases require down_payment_pct = 100".to_owned(),
            });
        }
        if input.loan_term_months != 0 {
            return Err(EngineError::InvalidParameter {
                field: "loan_term_months",
                detail: "cash purchases require loan_term_months = 0".to_owned(),
            });
        }
    } else if input.down_payment_pct == HUNDRED {
        return Err(EngineError::InvalidParameter {
            field: "amortization_system",
            detail: "use amortization_system = 'cash' when down_payment_pct = 100".to_owned(),
        });
    } else if input.loan_term_months == 0 || input.loan_term_months > 600 {
        return Err(EngineError::InvalidParameter {
            field: "loan_term_months",
            detail: "financed deals require loan_term_months in 1..=600".to_owned(),
        });
    }

    validate_pct("interest_rate_annual_pct", input.interest_rate_annual_pct)?;
    validate_signed_rate(
        "tr_annual_pct",
        input.tr_annual_pct,
        Decimal::ZERO,
        Decimal::from(50),
    )?;
    validate_non_negative(
        "monthly_loan_insurance_and_admin_brl",
        input.monthly_loan_insurance_and_admin_brl,
    )
}

fn validate_operations_and_macro(input: &RealEstateUnderwritingInput) -> Result<(), EngineError> {
    validate_non_negative("monthly_gross_rent_brl", input.monthly_gross_rent_brl)?;
    validate_signed_rate(
        "rent_growth_annual_pct",
        input.rent_growth_annual_pct,
        Decimal::from(-50),
        HUNDRED,
    )?;
    validate_pct("vacancy_allowance_pct", input.vacancy_allowance_pct)?;
    validate_pct("property_management_pct", input.property_management_pct)?;
    validate_pct("maintenance_reserve_pct", input.maintenance_reserve_pct)?;
    validate_non_negative("property_tax_annual_brl", input.property_tax_annual_brl)?;
    validate_non_negative("monthly_condo_fee_brl", input.monthly_condo_fee_brl)?;
    validate_pct("marginal_rental_tax_pct", input.marginal_rental_tax_pct)?;

    if input.holding_period_years == 0 || input.holding_period_years > 50 {
        return Err(EngineError::InvalidParameter {
            field: "holding_period_years",
            detail: "holding_period_years must be in 1..=50".to_owned(),
        });
    }

    validate_signed_rate(
        "expected_appreciation_annual_pct",
        input.expected_appreciation_annual_pct,
        Decimal::from(-50),
        HUNDRED,
    )?;
    validate_pct("selling_brokerage_pct", input.selling_brokerage_pct)?;
    validate_signed_rate(
        "expected_ipca_annual_pct",
        input.expected_ipca_annual_pct,
        Decimal::from(-20),
        HUNDRED,
    )?;
    validate_pct("selic_cdi_annual_pct", input.selic_cdi_annual_pct)?;
    validate_signed_rate(
        "tesouro_ipca_real_rate_pct",
        input.tesouro_ipca_real_rate_pct,
        Decimal::from(-10),
        Decimal::from(50),
    )?;
    validate_signed_rate(
        "tesouro_b3_custody_fee_pct",
        input.tesouro_b3_custody_fee_pct,
        Decimal::ZERO,
        Decimal::from(5),
    )
}

fn validate_benchmarks(input: &RealEstateUnderwritingInput) -> Result<(), EngineError> {
    if input.fii_benchmarks.is_empty() || input.fii_benchmarks.len() > 10 {
        return Err(EngineError::InvalidParameter {
            field: "fii_benchmarks",
            detail: "provide between 1 and 10 FII benchmarks".to_owned(),
        });
    }
    for fii in &input.fii_benchmarks {
        if fii.ticker.trim().is_empty() {
            return Err(EngineError::InvalidParameter {
                field: "fii_benchmarks.ticker",
                detail: "FII ticker must not be empty".to_owned(),
            });
        }
        validate_non_negative(
            "fii_benchmarks.monthly_recurring_yield_pct",
            fii.monthly_recurring_yield_pct,
        )?;
        validate_signed_rate(
            "fii_benchmarks.expected_price_appreciation_annual_pct",
            fii.expected_price_appreciation_annual_pct,
            Decimal::from(-50),
            HUNDRED,
        )?;
    }

    if let Some(fz) = &input.fipezap_reference {
        if fz.area_sqm <= Decimal::ZERO {
            return Err(EngineError::NonPositiveValue {
                field: "fipezap_reference.area_sqm",
                value: fz.area_sqm,
            });
        }
        if let Some(sale_m2) = fz.avg_sale_price_m2_brl {
            validate_non_negative("fipezap_reference.avg_sale_price_m2_brl", sale_m2)?;
        }
        if let Some(rent_m2) = fz.avg_rent_price_m2_brl {
            validate_non_negative("fipezap_reference.avg_rent_price_m2_brl", rent_m2)?;
        }
    }

    Ok(())
}

fn build_alternate_summary(
    input: &RealEstateUnderwritingInput,
    alternate: AmortizationSystem,
) -> AmortizationComparisonSummary {
    let sim = simulate_property(input, alternate);
    let tesouro = simulate_tesouro_ipca(
        input,
        &sim.out_of_pocket_by_month,
        sim.ipca_deflator_at_exit,
    );
    let spread = compute_spread(sim.leg.real_net_irr_pct, tesouro.real_net_irr_pct);

    AmortizationComparisonSummary {
        amortization_system: alternate,
        first_installment_brl: sim.first_installment_brl,
        last_installment_brl: sim.last_installment_brl,
        total_interest_paid_brl: sim.total_interest_paid_brl,
        total_out_of_pocket_brl: sim.leg.total_out_of_pocket_brl,
        real_terminal_net_wealth_brl: sim.leg.real_terminal_net_wealth_brl,
        irr_status: sim.leg.irr_status,
        nominal_net_irr_pct: sim.leg.nominal_net_irr_pct,
        real_net_irr_pct: sim.leg.real_net_irr_pct,
        real_spread_vs_tesouro_pct: spread,
    }
}

#[allow(clippy::too_many_lines)]
fn simulate_property(
    input: &RealEstateUnderwritingInput,
    system: AmortizationSystem,
) -> PropertySimulation {
    let total_months = input.holding_period_years * TWELVE;
    let itbi_brl = (input.purchase_price_brl * input.itbi_pct / HUNDRED).round_dp(2);
    let notary_registry_brl =
        (input.purchase_price_brl * input.notary_registry_pct / HUNDRED).round_dp(2);
    let down_payment_brl =
        (input.purchase_price_brl * input.down_payment_pct / HUNDRED).round_dp(2);
    let initial_loan_principal_brl = (input.purchase_price_brl - down_payment_brl).round_dp(2);
    let adjusted_cost_basis_brl =
        (input.purchase_price_brl + itbi_brl + notary_registry_brl + input.initial_capex_brl)
            .round_dp(2);
    let initial_equity_outlay_brl =
        (down_payment_brl + itbi_brl + notary_registry_brl + input.initial_capex_brl).round_dp(2);

    let ipca_annual_factor = Decimal::ONE + input.expected_ipca_annual_pct / HUNDRED;
    let ipca_deflator_at_exit =
        pow_u32(ipca_annual_factor, input.holding_period_years).round_dp(12);
    let rent_growth_factor = Decimal::ONE + input.rent_growth_annual_pct / HUNDRED;
    let appreciation_factor = Decimal::ONE + input.expected_appreciation_annual_pct / HUNDRED;
    let monthly_appreciation_rate = annual_to_monthly_rate(input.expected_appreciation_annual_pct);
    let monthly_interest_rate = annual_to_monthly_rate(input.interest_rate_annual_pct);
    let monthly_indexer_rate = match input.loan_indexer {
        LoanIndexer::Tr => annual_to_monthly_rate(input.tr_annual_pct),
        LoanIndexer::Ipca => annual_to_monthly_rate(input.expected_ipca_annual_pct),
        LoanIndexer::Fixed => Decimal::ZERO,
    };
    let monthly_cdi_rate = annual_to_monthly_rate(input.selic_cdi_annual_pct);

    let vacancy_ratio = input.vacancy_allowance_pct / HUNDRED;
    let occupancy_ratio = Decimal::ONE - vacancy_ratio;
    let management_ratio = input.property_management_pct / HUNDRED;
    let maintenance_ratio = input.maintenance_reserve_pct / HUNDRED;
    let landlord_fixed_share = if input.landlord_pays_iptu_condo_year_round {
        Decimal::ONE
    } else {
        vacancy_ratio
    };

    let mut loan_balance = initial_loan_principal_brl;
    let mut first_installment_brl = Decimal::ZERO;
    let mut last_installment_brl = Decimal::ZERO;
    let mut total_interest_paid_brl = Decimal::ZERO;

    let mut out_of_pocket_by_month = Vec::with_capacity(total_months as usize);
    let mut matched_cash_flows = Vec::with_capacity((total_months + 1) as usize);
    let mut standalone_cash_flows = Vec::with_capacity((total_months + 1) as usize);
    matched_cash_flows.push(-initial_equity_outlay_brl);
    standalone_cash_flows.push(-initial_equity_outlay_brl);

    let mut surplus_tranches: Vec<(u32, Decimal)> = Vec::new();
    let mut total_out_of_pocket_brl = Decimal::ZERO;
    let mut peak_cumulative_outlay_brl = initial_equity_outlay_brl;
    let mut cumulative_outlay_brl = initial_equity_outlay_brl;

    let mut annual_schedule = Vec::with_capacity(input.holding_period_years as usize);
    let mut yr_gross_rent = Decimal::ZERO;
    let mut yr_opex_tax = Decimal::ZERO;
    let mut yr_interest = Decimal::ZERO;
    let mut yr_amort = Decimal::ZERO;
    let mut yr_fees = Decimal::ZERO;
    let mut yr_net_cf = Decimal::ZERO;
    let mut yr_oop = Decimal::ZERO;

    for m in 1..=total_months {
        let year_idx = (m - 1) / TWELVE;
        let ipca_year_factor = pow_u32(ipca_annual_factor, year_idx).round_dp(12);
        let rent_factor = pow_u32(rent_growth_factor, year_idx).round_dp(12);

        let gross_rent = (input.monthly_gross_rent_brl * rent_factor).round_dp(8);
        let collected_rent = (gross_rent * occupancy_ratio).round_dp(8);
        let monthly_iptu = ((input.property_tax_annual_brl / Decimal::from(TWELVE))
            * ipca_year_factor)
            .round_dp(8);
        let monthly_condo = (input.monthly_condo_fee_brl * ipca_year_factor).round_dp(8);
        let landlord_iptu = (monthly_iptu * landlord_fixed_share).round_dp(8);
        let landlord_condo = (monthly_condo * landlord_fixed_share).round_dp(8);
        let management_fee = (collected_rent * management_ratio).round_dp(8);
        let maintenance_reserve = (gross_rent * maintenance_ratio).round_dp(8);

        let taxable_rent =
            (collected_rent - management_fee - landlord_iptu - landlord_condo).max(Decimal::ZERO);
        let rental_tax = compute_pf_rental_tax(
            taxable_rent,
            ipca_year_factor,
            input.rental_tax_mode,
            input.marginal_rental_tax_pct,
        );
        let opex_and_tax =
            landlord_iptu + landlord_condo + management_fee + maintenance_reserve + rental_tax;

        let (interest_m, amort_m, loan_fees_m) = if system != AmortizationSystem::Cash
            && m <= input.loan_term_months
            && loan_balance > Decimal::ZERO
        {
            let indexed_balance = (loan_balance * (Decimal::ONE + monthly_indexer_rate))
                .round_dp(10)
                .max(Decimal::ZERO);
            let remaining_months = input.loan_term_months - m + 1;
            let interest = (indexed_balance * monthly_interest_rate).round_dp(10);
            let amort = match system {
                AmortizationSystem::Cash => Decimal::ZERO,
                AmortizationSystem::Sac => {
                    (indexed_balance / Decimal::from(remaining_months)).round_dp(10)
                }
                AmortizationSystem::Price => {
                    let pmt = compute_price_payment(
                        indexed_balance,
                        monthly_interest_rate,
                        remaining_months,
                    );
                    (pmt - interest).max(Decimal::ZERO).min(indexed_balance)
                }
            };
            loan_balance = (indexed_balance - amort).max(Decimal::ZERO);
            let fees = input.monthly_loan_insurance_and_admin_brl;
            let total_installment = (interest + amort + fees).round_dp(2);
            if m == 1 {
                first_installment_brl = total_installment;
            }
            last_installment_brl = total_installment;
            total_interest_paid_brl += interest;
            (interest, amort, fees)
        } else {
            (Decimal::ZERO, Decimal::ZERO, Decimal::ZERO)
        };

        let debt_service = interest_m + amort_m + loan_fees_m;
        let net_cf = collected_rent - opex_and_tax - debt_service;

        let out_of_pocket = if net_cf < Decimal::ZERO {
            let top_up = -net_cf;
            total_out_of_pocket_brl += top_up;
            cumulative_outlay_brl += top_up;
            if cumulative_outlay_brl > peak_cumulative_outlay_brl {
                peak_cumulative_outlay_brl = cumulative_outlay_brl;
            }
            top_up
        } else {
            cumulative_outlay_brl = (cumulative_outlay_brl - net_cf).max(Decimal::ZERO);
            if net_cf > Decimal::ZERO {
                surplus_tranches.push((m, net_cf));
            }
            Decimal::ZERO
        };

        out_of_pocket_by_month.push(out_of_pocket);
        matched_cash_flows.push(-out_of_pocket);
        standalone_cash_flows.push(net_cf);

        yr_gross_rent += gross_rent;
        yr_opex_tax += opex_and_tax;
        yr_interest += interest_m;
        yr_amort += amort_m;
        yr_fees += loan_fees_m;
        yr_net_cf += net_cf;
        yr_oop += out_of_pocket;

        if m % TWELVE == 0 {
            let current_year = m / TWELVE;
            let est_value = (input.purchase_price_brl
                * pow_u32(Decimal::ONE + monthly_appreciation_rate, m))
            .round_dp(2);
            annual_schedule.push(AnnualCashFlowRow {
                year: current_year,
                gross_rent_brl: yr_gross_rent.round_dp(2),
                operating_costs_and_tax_brl: yr_opex_tax.round_dp(2),
                debt_service_interest_brl: yr_interest.round_dp(2),
                debt_service_amortization_brl: yr_amort.round_dp(2),
                debt_service_fees_brl: yr_fees.round_dp(2),
                net_cash_flow_brl: yr_net_cf.round_dp(2),
                out_of_pocket_contribution_brl: yr_oop.round_dp(2),
                ending_loan_balance_brl: loan_balance.round_dp(2),
                estimated_property_value_brl: est_value,
            });
            yr_gross_rent = Decimal::ZERO;
            yr_opex_tax = Decimal::ZERO;
            yr_interest = Decimal::ZERO;
            yr_amort = Decimal::ZERO;
            yr_fees = Decimal::ZERO;
            yr_net_cf = Decimal::ZERO;
            yr_oop = Decimal::ZERO;
        }
    }

    // Exit valuation & PF GCAP capital gains tax
    let gross_exit_price_brl = (input.purchase_price_brl
        * pow_u32(appreciation_factor, input.holding_period_years))
    .round_dp(2);
    let selling_brokerage_brl =
        (gross_exit_price_brl * input.selling_brokerage_pct / HUNDRED).round_dp(2);
    let net_sale_proceeds_brl = gross_exit_price_brl - selling_brokerage_brl;
    let capital_gain_brl = (net_sale_proceeds_brl - adjusted_cost_basis_brl).max(Decimal::ZERO);
    let exit_capital_gains_tax_brl = if input.apply_residential_rollover_exemption {
        Decimal::ZERO
    } else {
        compute_progressive_gcap_tax(capital_gain_brl)
    };
    let remaining_loan_balance_at_exit_brl = loan_balance.round_dp(2);
    let property_net_exit_equity_brl =
        net_sale_proceeds_brl - exit_capital_gains_tax_brl - remaining_loan_balance_at_exit_brl;

    // After-tax CDI/Selic cash sweep of positive monthly surpluses
    let (cash_sweep_gross_brl, cash_sweep_tax_brl) =
        liquidate_regressive_tranches(&surplus_tranches, total_months, monthly_cdi_rate);
    let cash_sweep_after_tax_brl = (cash_sweep_gross_brl - cash_sweep_tax_brl).round_dp(2);

    let gross_terminal_wealth_brl = (gross_exit_price_brl - remaining_loan_balance_at_exit_brl
        + cash_sweep_gross_brl)
        .round_dp(2);
    let liquidation_tax_brl =
        (selling_brokerage_brl + exit_capital_gains_tax_brl + cash_sweep_tax_brl).round_dp(2);
    let nominal_terminal_net_wealth_brl =
        (property_net_exit_equity_brl + cash_sweep_after_tax_brl).round_dp(2);
    let real_terminal_net_wealth_brl =
        safe_deflate(nominal_terminal_net_wealth_brl, ipca_deflator_at_exit);

    // Terminal inflow for Matched Cash-Flow Parity IRR
    if let Some(last) = matched_cash_flows.last_mut() {
        *last += nominal_terminal_net_wealth_brl;
    }
    let (irr_status, nominal_net_irr_pct) =
        solve_monthly_irr(&matched_cash_flows, nominal_terminal_net_wealth_brl);
    let real_net_irr_pct =
        nominal_net_irr_pct.map(|nom| fisher_real_pct(nom, input.expected_ipca_annual_pct));

    // Terminal inflow for Standalone Unreinvested Property Net IRR
    if let Some(last) = standalone_cash_flows.last_mut() {
        *last += property_net_exit_equity_brl;
    }
    let (_, standalone_nominal_net_irr_pct) =
        solve_monthly_irr(&standalone_cash_flows, property_net_exit_equity_brl);
    let standalone_real_net_irr_pct = standalone_nominal_net_irr_pct
        .map(|nom| fisher_real_pct(nom, input.expected_ipca_annual_pct));

    let label = match system {
        AmortizationSystem::Cash => "Physical Real Estate (Cash)",
        AmortizationSystem::Sac => "Physical Real Estate (SAC)",
        AmortizationSystem::Price => "Physical Real Estate (PRICE)",
    };

    let leg = OpportunityCostLegResult {
        leg_id: "physical_property".to_owned(),
        label: label.to_owned(),
        asset_class: "DIRECT_BR_REAL_ESTATE".to_owned(),
        yield_source: None,
        source_audit_id: None,
        initial_equity_outlay_brl,
        total_out_of_pocket_brl: total_out_of_pocket_brl.round_dp(2),
        peak_cumulative_outlay_brl: peak_cumulative_outlay_brl.round_dp(2),
        gross_terminal_wealth_brl,
        liquidation_tax_brl,
        nominal_terminal_net_wealth_brl,
        real_terminal_net_wealth_brl,
        irr_status,
        nominal_net_irr_pct,
        real_net_irr_pct,
        standalone_nominal_net_irr_pct,
        standalone_real_net_irr_pct,
        real_spread_vs_tesouro_pct: None,
    };

    PropertySimulation {
        initial_equity_outlay_brl,
        itbi_brl,
        notary_registry_brl,
        initial_loan_principal_brl,
        adjusted_cost_basis_brl,
        gross_exit_price_brl,
        selling_brokerage_brl,
        exit_capital_gains_tax_brl,
        remaining_loan_balance_at_exit_brl,
        cash_sweep_after_tax_brl,
        ipca_deflator_at_exit,
        first_installment_brl,
        last_installment_brl,
        total_interest_paid_brl: total_interest_paid_brl.round_dp(2),
        out_of_pocket_by_month,
        annual_schedule,
        leg,
    }
}

fn simulate_tesouro_ipca(
    input: &RealEstateUnderwritingInput,
    out_of_pocket_by_month: &[Decimal],
    ipca_deflator_at_exit: Decimal,
) -> OpportunityCostLegResult {
    let total_months = input.holding_period_years * TWELVE;
    let initial_equity_outlay_brl = (input.purchase_price_brl * input.down_payment_pct / HUNDRED)
        .round_dp(2)
        + (input.purchase_price_brl * input.itbi_pct / HUNDRED).round_dp(2)
        + (input.purchase_price_brl * input.notary_registry_pct / HUNDRED).round_dp(2)
        + input.initial_capex_brl.round_dp(2);

    let ipca_factor = Decimal::ONE + input.expected_ipca_annual_pct / HUNDRED;
    let real_factor = Decimal::ONE + input.tesouro_ipca_real_rate_pct / HUNDRED;
    let custody_net_factor = Decimal::ONE - input.tesouro_b3_custody_fee_pct / HUNDRED;
    let combined_annual_pct =
        ((ipca_factor * real_factor * custody_net_factor) - Decimal::ONE) * HUNDRED;
    let monthly_rate = annual_to_monthly_rate(combined_annual_pct);

    let mut tranches = Vec::with_capacity(out_of_pocket_by_month.len() + 1);
    tranches.push((0_u32, initial_equity_outlay_brl));

    let mut cash_flows = Vec::with_capacity(out_of_pocket_by_month.len() + 1);
    cash_flows.push(-initial_equity_outlay_brl);

    let mut total_out_of_pocket_brl = Decimal::ZERO;
    for (idx, &top_up) in out_of_pocket_by_month.iter().enumerate() {
        let month_idx = u32::try_from(idx + 1).unwrap_or(total_months);
        if top_up > Decimal::ZERO {
            tranches.push((month_idx, top_up));
            total_out_of_pocket_brl += top_up;
        }
        cash_flows.push(-top_up);
    }

    let (gross_wealth, tax_brl) =
        liquidate_regressive_tranches(&tranches, total_months, monthly_rate);
    let nominal_net_wealth = (gross_wealth - tax_brl).round_dp(2);
    let real_net_wealth = safe_deflate(nominal_net_wealth, ipca_deflator_at_exit);

    if let Some(last) = cash_flows.last_mut() {
        *last += nominal_net_wealth;
    }
    let (irr_status, nominal_net_irr_pct) = solve_monthly_irr(&cash_flows, nominal_net_wealth);
    let real_net_irr_pct =
        nominal_net_irr_pct.map(|nom| fisher_real_pct(nom, input.expected_ipca_annual_pct));

    let peak_cumulative_outlay_brl =
        (initial_equity_outlay_brl + total_out_of_pocket_brl).round_dp(2);

    OpportunityCostLegResult {
        leg_id: "tesouro_ipca".to_owned(),
        label: "Tesouro IPCA+ Principal".to_owned(),
        asset_class: "BR_FIXED_INCOME".to_owned(),
        yield_source: None,
        source_audit_id: None,
        initial_equity_outlay_brl,
        total_out_of_pocket_brl: total_out_of_pocket_brl.round_dp(2),
        peak_cumulative_outlay_brl,
        gross_terminal_wealth_brl: gross_wealth.round_dp(2),
        liquidation_tax_brl: tax_brl.round_dp(2),
        nominal_terminal_net_wealth_brl: nominal_net_wealth,
        real_terminal_net_wealth_brl: real_net_wealth,
        irr_status,
        nominal_net_irr_pct,
        real_net_irr_pct,
        standalone_nominal_net_irr_pct: None,
        standalone_real_net_irr_pct: None,
        real_spread_vs_tesouro_pct: Some(Decimal::ZERO),
    }
}

fn simulate_fii(
    input: &RealEstateUnderwritingInput,
    fii: &FiiBenchmarkInput,
    out_of_pocket_by_month: &[Decimal],
    ipca_deflator_at_exit: Decimal,
) -> OpportunityCostLegResult {
    let initial_equity_outlay_brl = (input.purchase_price_brl * input.down_payment_pct / HUNDRED)
        .round_dp(2)
        + (input.purchase_price_brl * input.itbi_pct / HUNDRED).round_dp(2)
        + (input.purchase_price_brl * input.notary_registry_pct / HUNDRED).round_dp(2)
        + input.initial_capex_brl.round_dp(2);

    let monthly_price_growth = annual_to_monthly_rate(fii.expected_price_appreciation_annual_pct);
    let monthly_yield_rate = fii.monthly_recurring_yield_pct / HUNDRED;

    let mut share_price = HUNDRED;
    let mut shares = initial_equity_outlay_brl / share_price;
    let mut cost_basis = initial_equity_outlay_brl;

    let mut cash_flows = Vec::with_capacity(out_of_pocket_by_month.len() + 1);
    cash_flows.push(-initial_equity_outlay_brl);
    let mut total_out_of_pocket_brl = Decimal::ZERO;

    for &top_up in out_of_pocket_by_month {
        let prev_price = share_price;
        share_price = (share_price * (Decimal::ONE + monthly_price_growth))
            .round_dp(12)
            .max(Decimal::from_parts(1, 0, 0, false, 6));

        // Tax-exempt recurring distribution for eligible individuals (Law 11.033/2004).
        let distribution = shares * prev_price * monthly_yield_rate;
        let reinvest_brl = distribution + top_up;
        shares += reinvest_brl / share_price;
        cost_basis += reinvest_brl;

        total_out_of_pocket_brl += top_up;
        cash_flows.push(-top_up);
    }

    let gross_wealth = (shares * share_price).round_dp(2);
    let capital_gain = (gross_wealth - cost_basis).max(Decimal::ZERO);
    // 20% Brazilian FII share-disposal CGT on nominal gain over weighted-average cost basis.
    let cgt_tax = (capital_gain * Decimal::from_parts(2, 0, 0, false, 1)).round_dp(2);
    let nominal_net_wealth = (gross_wealth - cgt_tax).round_dp(2);
    let real_net_wealth = safe_deflate(nominal_net_wealth, ipca_deflator_at_exit);

    if let Some(last) = cash_flows.last_mut() {
        *last += nominal_net_wealth;
    }
    let (irr_status, nominal_net_irr_pct) = solve_monthly_irr(&cash_flows, nominal_net_wealth);
    let real_net_irr_pct =
        nominal_net_irr_pct.map(|nom| fisher_real_pct(nom, input.expected_ipca_annual_pct));

    let peak_cumulative_outlay_brl =
        (initial_equity_outlay_brl + total_out_of_pocket_brl).round_dp(2);
    let normalized_ticker = fii.ticker.trim().to_uppercase();

    OpportunityCostLegResult {
        leg_id: format!("fii_{}", normalized_ticker.to_lowercase()),
        label: normalized_ticker,
        asset_class: "BR_FII".to_owned(),
        yield_source: Some(fii.yield_source),
        source_audit_id: fii.source_audit_id.clone(),
        initial_equity_outlay_brl,
        total_out_of_pocket_brl: total_out_of_pocket_brl.round_dp(2),
        peak_cumulative_outlay_brl,
        gross_terminal_wealth_brl: gross_wealth,
        liquidation_tax_brl: cgt_tax,
        nominal_terminal_net_wealth_brl: nominal_net_wealth,
        real_terminal_net_wealth_brl: real_net_wealth,
        irr_status,
        nominal_net_irr_pct,
        real_net_irr_pct,
        standalone_nominal_net_irr_pct: None,
        standalone_real_net_irr_pct: None,
        real_spread_vs_tesouro_pct: None,
    }
}

fn liquidate_regressive_tranches(
    tranches: &[(u32, Decimal)],
    total_months: u32,
    monthly_rate: Decimal,
) -> (Decimal, Decimal) {
    let mut gross_total = Decimal::ZERO;
    let mut tax_total = Decimal::ZERO;
    let growth_base = Decimal::ONE + monthly_rate;

    for &(month_idx, principal) in tranches {
        if principal <= Decimal::ZERO {
            continue;
        }
        let months_held = total_months.saturating_sub(month_idx);
        let growth_factor = pow_u32(growth_base, months_held);
        let gross_value = principal * growth_factor;
        let profit = (gross_value - principal).max(Decimal::ZERO);
        let days_held = months_held * 30;
        let ir_rate = brazil_regressive_ir_rate(days_held);
        gross_total += gross_value;
        tax_total += profit * ir_rate;
    }

    (gross_total.round_dp(2), tax_total.round_dp(2))
}

/// Brazilian fixed-income regressive IR schedule based on holding duration in calendar days.
const fn brazil_regressive_ir_rate(days_held: u32) -> Decimal {
    if days_held <= 180 {
        Decimal::from_parts(225, 0, 0, false, 3) // 22.5%
    } else if days_held <= 360 {
        Decimal::from_parts(200, 0, 0, false, 3) // 20.0%
    } else if days_held <= 720 {
        Decimal::from_parts(175, 0, 0, false, 3) // 17.5%
    } else {
        Decimal::from_parts(150, 0, 0, false, 3) // 15.0%
    }
}

/// Brazilian individual monthly IRPF table applied in real today's BRL (`Carnê-Leão`).
fn compute_pf_rental_tax(
    taxable_rent_nominal: Decimal,
    ipca_year_factor: Decimal,
    mode: RentalTaxMode,
    marginal_rental_tax_pct: Decimal,
) -> Decimal {
    if taxable_rent_nominal <= Decimal::ZERO {
        return Decimal::ZERO;
    }
    match mode {
        RentalTaxMode::MarginalRate => {
            (taxable_rent_nominal * marginal_rental_tax_pct / HUNDRED).round_dp(8)
        }
        RentalTaxMode::StandaloneProgressiveTable => {
            let safe_factor = if ipca_year_factor > Decimal::ZERO {
                ipca_year_factor
            } else {
                Decimal::ONE
            };
            let real_base = taxable_rent_nominal / safe_factor;
            let real_tax = if real_base <= Decimal::from_parts(242_880, 0, 0, false, 2) {
                Decimal::ZERO
            } else if real_base <= Decimal::from_parts(282_665, 0, 0, false, 2) {
                real_base * Decimal::from_parts(75, 0, 0, false, 3)
                    - Decimal::from_parts(18_216, 0, 0, false, 2)
            } else if real_base <= Decimal::from_parts(375_105, 0, 0, false, 2) {
                real_base * Decimal::from_parts(150, 0, 0, false, 3)
                    - Decimal::from_parts(39_416, 0, 0, false, 2)
            } else if real_base <= Decimal::from_parts(466_468, 0, 0, false, 2) {
                real_base * Decimal::from_parts(225, 0, 0, false, 3)
                    - Decimal::from_parts(67_549, 0, 0, false, 2)
            } else {
                real_base * Decimal::from_parts(275, 0, 0, false, 3)
                    - Decimal::from_parts(90_873, 0, 0, false, 2)
            };
            (real_tax.max(Decimal::ZERO) * safe_factor).round_dp(8)
        }
    }
}

/// Brazilian progressive PF capital gains tax (`GCAP`) on net real estate profit.
fn compute_progressive_gcap_tax(capital_gain_brl: Decimal) -> Decimal {
    if capital_gain_brl <= Decimal::ZERO {
        return Decimal::ZERO;
    }
    let b1 = Decimal::from(GCAP_BRACKET_1);
    let b2 = Decimal::from(GCAP_BRACKET_2);
    let b3 = Decimal::from(GCAP_BRACKET_3);

    let slice1 = capital_gain_brl.min(b1);
    let slice2 = (capital_gain_brl - b1).max(Decimal::ZERO).min(b2 - b1);
    let slice3 = (capital_gain_brl - b2).max(Decimal::ZERO).min(b3 - b2);
    let slice4 = (capital_gain_brl - b3).max(Decimal::ZERO);

    let tax = slice1 * Decimal::from_parts(150, 0, 0, false, 3)
        + slice2 * Decimal::from_parts(175, 0, 0, false, 3)
        + slice3 * Decimal::from_parts(200, 0, 0, false, 3)
        + slice4 * Decimal::from_parts(225, 0, 0, false, 3);
    tax.round_dp(2)
}

fn compute_price_payment(
    balance: Decimal,
    monthly_rate: Decimal,
    remaining_months: u32,
) -> Decimal {
    if remaining_months == 0 {
        return balance;
    }
    if monthly_rate == Decimal::ZERO {
        return (balance / Decimal::from(remaining_months)).round_dp(10);
    }
    let factor = pow_u32(Decimal::ONE + monthly_rate, remaining_months);
    let denom = factor - Decimal::ONE;
    if denom <= Decimal::ZERO {
        return (balance / Decimal::from(remaining_months)).round_dp(10);
    }
    (balance * monthly_rate * factor / denom).round_dp(10)
}

fn compute_fipezap_comparison(
    input: &RealEstateUnderwritingInput,
    fz: &FipeZapReferenceInput,
) -> FipeZapComparisonResult {
    let price_m2 = (input.purchase_price_brl / fz.area_sqm).round_dp(2);
    let rent_m2 = (input.monthly_gross_rent_brl / fz.area_sqm).round_dp(2);
    let gross_yield_pct = ((input.monthly_gross_rent_brl * Decimal::from(TWELVE)
        / input.purchase_price_brl)
        * HUNDRED)
        .round_dp(4);

    let sale_vs_fz = fz.avg_sale_price_m2_brl.and_then(|avg| {
        if avg > Decimal::ZERO {
            Some((((price_m2 - avg) / avg) * HUNDRED).round_dp(2))
        } else {
            None
        }
    });
    let rent_vs_fz = fz.avg_rent_price_m2_brl.and_then(|avg| {
        if avg > Decimal::ZERO {
            Some((((rent_m2 - avg) / avg) * HUNDRED).round_dp(2))
        } else {
            None
        }
    });
    let yield_vs_fz = fz
        .gross_yield_pct
        .map(|avg| (gross_yield_pct - avg).round_dp(4));

    FipeZapComparisonResult {
        area_sqm: fz.area_sqm,
        property_price_per_sqm_brl: price_m2,
        property_rent_per_sqm_brl: rent_m2,
        property_gross_yield_pct: gross_yield_pct,
        fipezap_avg_sale_price_m2_brl: fz.avg_sale_price_m2_brl,
        fipezap_avg_rent_price_m2_brl: fz.avg_rent_price_m2_brl,
        fipezap_gross_yield_pct: fz.gross_yield_pct,
        sale_price_vs_fipezap_pct: sale_vs_fz,
        rent_vs_fipezap_pct: rent_vs_fz,
        gross_yield_vs_fipezap_pp: yield_vs_fz,
    }
}

fn default_axis_values(axis: SensitivityAxis, input: &RealEstateUnderwritingInput) -> Vec<Decimal> {
    match axis {
        SensitivityAxis::VacancyPct => {
            let base = input.vacancy_allowance_pct;
            vec![
                (base - Decimal::from(8)).max(Decimal::ZERO),
                (base - Decimal::from(4)).max(Decimal::ZERO),
                base,
                (base + Decimal::from(4)).min(HUNDRED),
                (base + Decimal::from(8)).min(HUNDRED),
            ]
        }
        SensitivityAxis::AppreciationAnnualPct => {
            let base = input.expected_appreciation_annual_pct;
            vec![
                (base - Decimal::from(4)).max(Decimal::from(-50)),
                (base - Decimal::from(2)).max(Decimal::from(-50)),
                base,
                (base + Decimal::from(2)).min(HUNDRED),
                (base + Decimal::from(4)).min(HUNDRED),
            ]
        }
        SensitivityAxis::InterestRateAnnualPct => {
            let base = input.interest_rate_annual_pct;
            vec![
                (base - Decimal::from(2)).max(Decimal::ZERO),
                (base - Decimal::ONE).max(Decimal::ZERO),
                base,
                (base + Decimal::ONE).min(HUNDRED),
                (base + Decimal::from(2)).min(HUNDRED),
            ]
        }
    }
}

fn apply_axis_override(
    cloned: &mut RealEstateUnderwritingInput,
    axis: SensitivityAxis,
    value: Decimal,
) {
    match axis {
        SensitivityAxis::VacancyPct => {
            cloned.vacancy_allowance_pct = value.max(Decimal::ZERO).min(HUNDRED);
        }
        SensitivityAxis::AppreciationAnnualPct => {
            cloned.expected_appreciation_annual_pct = value.max(Decimal::from(-50)).min(HUNDRED);
        }
        SensitivityAxis::InterestRateAnnualPct => {
            cloned.interest_rate_annual_pct = value.max(Decimal::ZERO).min(HUNDRED);
        }
    }
}

fn build_sensitivity_grid(input: &RealEstateUnderwritingInput) -> SensitivityGrid {
    let x_values = if input.sensitivity_x_values.is_empty() {
        default_axis_values(input.sensitivity_x_axis, input)
    } else {
        input.sensitivity_x_values.iter().copied().take(7).collect()
    };
    let y_values = if input.sensitivity_y_values.is_empty() {
        default_axis_values(input.sensitivity_y_axis, input)
    } else {
        input.sensitivity_y_values.iter().copied().take(7).collect()
    };

    let mut cells = Vec::with_capacity(x_values.len() * y_values.len());
    for &y in &y_values {
        for &x in &x_values {
            let mut scenario = input.clone();
            apply_axis_override(&mut scenario, input.sensitivity_x_axis, x);
            apply_axis_override(&mut scenario, input.sensitivity_y_axis, y);
            let prop = simulate_property(&scenario, scenario.amortization_system);
            let tesouro = simulate_tesouro_ipca(
                &scenario,
                &prop.out_of_pocket_by_month,
                prop.ipca_deflator_at_exit,
            );
            let spread = compute_spread(prop.leg.real_net_irr_pct, tesouro.real_net_irr_pct);
            cells.push(SensitivityCell {
                x_value: x.round_dp(2),
                y_value: y.round_dp(2),
                irr_status: prop.leg.irr_status,
                real_net_irr_pct: prop.leg.real_net_irr_pct,
                real_spread_vs_tesouro_pct: spread,
                real_terminal_net_wealth_brl: prop.leg.real_terminal_net_wealth_brl,
            });
        }
    }

    SensitivityGrid {
        x_axis: input.sensitivity_x_axis,
        y_axis: input.sensitivity_y_axis,
        x_values: x_values.into_iter().map(|v| v.round_dp(2)).collect(),
        y_values: y_values.into_iter().map(|v| v.round_dp(2)).collect(),
        cells,
    }
}

/// Pure-`Decimal` binary exponentiation with intermediate rounding to prevent 28-digit overflow.
fn pow_u32(base: Decimal, mut exp: u32) -> Decimal {
    if exp == 0 {
        return Decimal::ONE;
    }
    let mut result = Decimal::ONE;
    let mut cur = base.round_dp(18);
    while exp > 0 {
        if exp % 2 == 1 {
            result = result.checked_mul(cur).map_or(result, |v| v.round_dp(18));
        }
        exp /= 2;
        if exp > 0 {
            cur = cur.checked_mul(cur).map_or(cur, |v| v.round_dp(18));
        }
    }
    result
}

/// Converts an annual effective percentage rate (`12` = 12% p.a.) to an equivalent monthly decimal
/// rate using bounded pure-`Decimal` bisection so `(1 + r_m)^12 = 1 + r_a`.
fn annual_to_monthly_rate(annual_pct: Decimal) -> Decimal {
    if annual_pct == Decimal::ZERO {
        return Decimal::ZERO;
    }
    let target = Decimal::ONE + annual_pct / HUNDRED;
    if target <= Decimal::ZERO {
        return Decimal::from_parts(99, 0, 0, true, 2); // -0.99 floor
    }

    let mut lo = Decimal::from_parts(95, 0, 0, true, 2); // -0.95
    let mut hi = Decimal::from(2); // +200%/mo upper bound
    let two = Decimal::from(2);

    for _ in 0..100 {
        let mid = ((lo + hi) / two).round_dp(14);
        let val = pow_u32(Decimal::ONE + mid, TWELVE);
        if val < target {
            lo = mid;
        } else {
            hi = mid;
        }
        if (hi - lo).abs() <= Decimal::from_parts(1, 0, 0, false, 13) {
            break;
        }
    }
    ((lo + hi) / two).round_dp(12)
}

/// Evaluates `sum(cf_t * (1 + r)^(-t))` via Horner's method on discount factor `d = 1 / (1 + r)`.
/// Also guards against extreme `Decimal` overflow by returning `None` when `d^N` would exceed range.
fn evaluate_npv(cash_flows: &[Decimal], monthly_rate: Decimal) -> Option<Decimal> {
    let base = Decimal::ONE + monthly_rate;
    if base <= Decimal::ZERO {
        return None;
    }
    let discount = Decimal::ONE.checked_div(base)?;
    let mut acc = Decimal::ZERO;
    for &cf in cash_flows.iter().rev() {
        let multiplied = acc.checked_mul(discount)?;
        let rounded = multiplied.round_dp(10);
        acc = rounded.checked_add(cf)?;
    }
    Some(acc)
}

/// Deterministic pure-`Decimal` bracketed bisection solver for monthly IRR, annualized in `*_pct`.
fn solve_monthly_irr(
    cash_flows: &[Decimal],
    terminal_net_equity: Decimal,
) -> (IrrStatus, Option<Decimal>) {
    if terminal_net_equity <= Decimal::ZERO {
        return (IrrStatus::NegativeTerminalEquity, None);
    }

    let has_pos = cash_flows.iter().any(|&cf| cf > Decimal::ZERO);
    let has_neg = cash_flows.iter().any(|&cf| cf < Decimal::ZERO);
    if !has_pos || !has_neg {
        return (IrrStatus::NoRealRoot, None);
    }

    // Choose a numerically safe bracket without causing `discount^N` to overflow `Decimal`
    // (for N=600, r=-0.05 gives d=1.0526 and d^600 ≈ 2e13, safely inside Decimal's 28 digits).
    let lo_candidates = [
        Decimal::from_parts(2, 0, 0, true, 1), // -0.20 / mo
        Decimal::from_parts(1, 0, 0, true, 1), // -0.10 / mo
        Decimal::from_parts(5, 0, 0, true, 2), // -0.05 / mo
        Decimal::from_parts(2, 0, 0, true, 2), // -0.02 / mo
        Decimal::from_parts(1, 0, 0, true, 2), // -0.01 / mo
        Decimal::ZERO,
    ];
    let hi_candidates = [
        Decimal::from_parts(5, 0, 0, false, 2),  // +0.05 / mo
        Decimal::from_parts(1, 0, 0, false, 1),  // +0.10 / mo
        Decimal::from_parts(25, 0, 0, false, 2), // +0.25 / mo
        Decimal::from_parts(5, 0, 0, false, 1),  // +0.50 / mo
        Decimal::ONE,                            // +1.00 / mo
    ];

    let mut chosen_lo: Option<(Decimal, Decimal)> = None;
    for candidate in lo_candidates {
        if let Some(val) = evaluate_npv(cash_flows, candidate)
            && val > Decimal::ZERO
        {
            chosen_lo = Some((candidate, val));
            break;
        }
    }
    let Some((mut lo, mut f_lo)) = chosen_lo else {
        return (IrrStatus::NoRealRoot, None);
    };

    let mut chosen_hi: Option<(Decimal, Decimal)> = None;
    for candidate in hi_candidates {
        if candidate <= lo {
            continue;
        }
        if let Some(val) = evaluate_npv(cash_flows, candidate)
            && val <= Decimal::ZERO
        {
            chosen_hi = Some((candidate, val));
            break;
        }
    }
    let Some((mut hi, _f_hi)) = chosen_hi else {
        return (IrrStatus::NoRealRoot, None);
    };

    let two = Decimal::from(2);
    let tol = Decimal::from_parts(1, 0, 0, false, 11);
    let mut mid = ((lo + hi) / two).round_dp(12);
    for _ in 0..100 {
        mid = ((lo + hi) / two).round_dp(12);
        let Some(f_mid) = evaluate_npv(cash_flows, mid) else {
            return (IrrStatus::NoRealRoot, None);
        };
        if f_mid.abs() <= tol || (hi - lo).abs() <= tol {
            break;
        }
        if (f_lo > Decimal::ZERO && f_mid > Decimal::ZERO)
            || (f_lo < Decimal::ZERO && f_mid < Decimal::ZERO)
        {
            lo = mid;
            f_lo = f_mid;
        } else {
            hi = mid;
        }
    }

    let annualized_pct =
        ((pow_u32(Decimal::ONE + mid, TWELVE) - Decimal::ONE) * HUNDRED).round_dp(4);
    (IrrStatus::Converged, Some(annualized_pct))
}

fn fisher_real_pct(nominal_pct: Decimal, ipca_annual_pct: Decimal) -> Decimal {
    let nom_factor = Decimal::ONE + nominal_pct / HUNDRED;
    let ipca_factor = Decimal::ONE + ipca_annual_pct / HUNDRED;
    if ipca_factor <= Decimal::ZERO {
        return nominal_pct.round_dp(4);
    }
    (((nom_factor / ipca_factor) - Decimal::ONE) * HUNDRED).round_dp(4)
}

fn compute_spread(
    leg_real_irr: Option<Decimal>,
    tesouro_real_irr: Option<Decimal>,
) -> Option<Decimal> {
    match (leg_real_irr, tesouro_real_irr) {
        (Some(leg), Some(tesouro)) => Some((leg - tesouro).round_dp(4)),
        _ => None,
    }
}

fn safe_deflate(nominal: Decimal, deflator: Decimal) -> Decimal {
    if deflator <= Decimal::ZERO {
        return nominal.round_dp(2);
    }
    (nominal / deflator).round_dp(2)
}

#[allow(clippy::too_many_lines)]
fn build_calculation_hash(
    input: &RealEstateUnderwritingInput,
    result: &RealEstateUnderwritingResult,
) -> String {
    let prop_irr = result
        .property_leg
        .real_net_irr_pct
        .map_or_else(|| "none".to_owned(), |d| d.normalize().to_string());
    let tesouro_irr = result
        .tesouro_leg
        .real_net_irr_pct
        .map_or_else(|| "none".to_owned(), |d| d.normalize().to_string());
    let spread = result
        .property_leg
        .real_spread_vs_tesouro_pct
        .map_or_else(|| "none".to_owned(), |d| d.normalize().to_string());
    let fii_summary = result
        .fii_legs
        .iter()
        .map(|l| {
            format!(
                "{}:{}:{}",
                l.label,
                l.real_terminal_net_wealth_brl.normalize(),
                l.real_net_irr_pct
                    .map_or_else(|| "none".to_owned(), |d| d.normalize().to_string())
            )
        })
        .collect::<Vec<_>>()
        .join("|");

    canonical_hash(&[
        ("engine_version", ENGINE_VERSION),
        ("operation", "underwrite_br_real_estate"),
        (
            "purchase_price_brl",
            &input.purchase_price_brl.normalize().to_string(),
        ),
        ("itbi_pct", &input.itbi_pct.normalize().to_string()),
        (
            "notary_registry_pct",
            &input.notary_registry_pct.normalize().to_string(),
        ),
        (
            "initial_capex_brl",
            &input.initial_capex_brl.normalize().to_string(),
        ),
        (
            "down_payment_pct",
            &input.down_payment_pct.normalize().to_string(),
        ),
        ("amortization_system", input.amortization_system.as_str()),
        ("loan_term_months", &input.loan_term_months.to_string()),
        (
            "interest_rate_annual_pct",
            &input.interest_rate_annual_pct.normalize().to_string(),
        ),
        ("loan_indexer", input.loan_indexer.as_str()),
        (
            "tr_annual_pct",
            &input.tr_annual_pct.normalize().to_string(),
        ),
        (
            "monthly_gross_rent_brl",
            &input.monthly_gross_rent_brl.normalize().to_string(),
        ),
        (
            "vacancy_allowance_pct",
            &input.vacancy_allowance_pct.normalize().to_string(),
        ),
        ("rental_tax_mode", input.rental_tax_mode.as_str()),
        (
            "marginal_rental_tax_pct",
            &input.marginal_rental_tax_pct.normalize().to_string(),
        ),
        (
            "holding_period_years",
            &input.holding_period_years.to_string(),
        ),
        (
            "expected_appreciation_annual_pct",
            &input
                .expected_appreciation_annual_pct
                .normalize()
                .to_string(),
        ),
        (
            "selling_brokerage_pct",
            &input.selling_brokerage_pct.normalize().to_string(),
        ),
        (
            "rollover_exemption",
            if input.apply_residential_rollover_exemption {
                "true"
            } else {
                "false"
            },
        ),
        (
            "expected_ipca_annual_pct",
            &input.expected_ipca_annual_pct.normalize().to_string(),
        ),
        (
            "selic_cdi_annual_pct",
            &input.selic_cdi_annual_pct.normalize().to_string(),
        ),
        (
            "tesouro_ipca_real_rate_pct",
            &input.tesouro_ipca_real_rate_pct.normalize().to_string(),
        ),
        (
            "tesouro_b3_custody_fee_pct",
            &input.tesouro_b3_custody_fee_pct.normalize().to_string(),
        ),
        (
            "property_real_terminal_brl",
            &result
                .property_leg
                .real_terminal_net_wealth_brl
                .normalize()
                .to_string(),
        ),
        ("property_real_irr_pct", &prop_irr),
        (
            "tesouro_real_terminal_brl",
            &result
                .tesouro_leg
                .real_terminal_net_wealth_brl
                .normalize()
                .to_string(),
        ),
        ("tesouro_real_irr_pct", &tesouro_irr),
        ("real_spread_vs_tesouro_pct", &spread),
        ("fii_legs", &fii_summary),
    ])
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::str::FromStr;

    fn dec(s: &str) -> Decimal {
        Decimal::from_str(s).unwrap_or(Decimal::ZERO)
    }

    fn base_sac_input() -> RealEstateUnderwritingInput {
        RealEstateUnderwritingInput {
            purchase_price_brl: dec("1000000"),
            itbi_pct: dec("3"),
            notary_registry_pct: dec("1.5"),
            initial_capex_brl: dec("50000"),
            down_payment_pct: dec("20"),
            amortization_system: AmortizationSystem::Sac,
            loan_term_months: 360,
            interest_rate_annual_pct: dec("10.5"),
            loan_indexer: LoanIndexer::Fixed,
            tr_annual_pct: dec("0"),
            monthly_loan_insurance_and_admin_brl: dec("120"),
            monthly_gross_rent_brl: dec("5000"),
            rent_growth_annual_pct: dec("4.5"),
            vacancy_allowance_pct: dec("8.33"),
            property_management_pct: dec("8"),
            maintenance_reserve_pct: dec("5"),
            property_tax_annual_brl: dec("6000"),
            monthly_condo_fee_brl: dec("900"),
            landlord_pays_iptu_condo_year_round: false,
            rental_tax_mode: RentalTaxMode::MarginalRate,
            marginal_rental_tax_pct: dec("27.5"),
            holding_period_years: 10,
            expected_appreciation_annual_pct: dec("4.5"),
            selling_brokerage_pct: dec("6"),
            apply_residential_rollover_exemption: false,
            expected_ipca_annual_pct: dec("4.5"),
            selic_cdi_annual_pct: dec("11.0"),
            tesouro_ipca_real_rate_pct: dec("6.5"),
            tesouro_b3_custody_fee_pct: dec("0.20"),
            fii_benchmarks: vec![FiiBenchmarkInput {
                ticker: "HGLG11".to_owned(),
                monthly_recurring_yield_pct: dec("0.75"),
                expected_price_appreciation_annual_pct: dec("4.5"),
                yield_source: FiiYieldSource::VerifiedAuditRecurring,
                source_audit_id: Some("audit-123".to_owned()),
            }],
            fipezap_reference: Some(FipeZapReferenceInput {
                area_sqm: dec("100"),
                avg_sale_price_m2_brl: Some(dec("11000")),
                avg_rent_price_m2_brl: Some(dec("48")),
                gross_yield_pct: Some(dec("5.24")),
            }),
            sensitivity_x_axis: SensitivityAxis::VacancyPct,
            sensitivity_y_axis: SensitivityAxis::AppreciationAnnualPct,
            sensitivity_x_values: vec![],
            sensitivity_y_values: vec![],
        }
    }

    #[test]
    fn sac_underwriting_produces_consistent_outputs_and_alternate_price() {
        let input = base_sac_input();
        let res = underwrite_br_real_estate(&input);
        assert!(res.is_ok());

        if let Ok(out) = res {
            // 20% of 1M = 200k + 30k ITBI + 15k notary + 50k capex = 295k
            assert_eq!(out.initial_equity_outlay_brl, dec("295000.00"));
            assert_eq!(out.initial_loan_principal_brl, dec("800000.00"));
            assert_eq!(out.adjusted_cost_basis_brl, dec("1095000.00"));
            assert_eq!(out.annual_schedule.len(), 10);
            assert_eq!(out.property_leg.irr_status, IrrStatus::Converged);
            assert_eq!(out.tesouro_leg.irr_status, IrrStatus::Converged);
            assert_eq!(out.fii_legs.len(), 1);
            assert_eq!(out.fii_legs[0].label, "HGLG11");
            assert_eq!(out.calculation_hash.len(), 64);

            // Matched cash-flow parity: every leg starts with exact same initial equity
            assert_eq!(out.tesouro_leg.initial_equity_outlay_brl, dec("295000.00"));
            assert_eq!(out.fii_legs[0].initial_equity_outlay_brl, dec("295000.00"));
            assert_eq!(
                out.tesouro_leg.total_out_of_pocket_brl,
                out.property_leg.total_out_of_pocket_brl
            );
            assert_eq!(
                out.fii_legs[0].total_out_of_pocket_brl,
                out.property_leg.total_out_of_pocket_brl
            );

            // Alternate PRICE summary exists and charges more cumulative interest than SAC
            assert!(out.alternate_amortization.is_some());
            if let Some(alt) = out.alternate_amortization {
                assert_eq!(alt.amortization_system, AmortizationSystem::Price);
                let sac_interest: Decimal = out
                    .annual_schedule
                    .iter()
                    .map(|r| r.debt_service_interest_brl)
                    .sum();
                assert!(alt.total_interest_paid_brl > sac_interest);
            }

            // FipeZAP sanity check math
            assert!(out.fipezap_comparison.is_some());
            if let Some(fz) = out.fipezap_comparison {
                assert_eq!(fz.property_price_per_sqm_brl, dec("10000.00"));
                assert_eq!(fz.property_rent_per_sqm_brl, dec("50.00"));
                assert_eq!(fz.property_gross_yield_pct, dec("6.0000"));
                assert_eq!(fz.sale_price_vs_fipezap_pct, Some(dec("-9.09")));
            }

            // 5x5 sensitivity grid
            assert_eq!(out.sensitivity_grid.cells.len(), 25);
        }
    }

    #[test]
    fn cash_purchase_has_zero_loan_and_no_alternate_amortization() {
        let mut input = base_sac_input();
        input.down_payment_pct = dec("100");
        input.amortization_system = AmortizationSystem::Cash;
        input.loan_term_months = 0;

        let res = underwrite_br_real_estate(&input);
        assert!(res.is_ok());
        if let Ok(out) = res {
            assert_eq!(out.initial_loan_principal_brl, dec("0.00"));
            assert_eq!(out.remaining_loan_balance_at_exit_brl, dec("0.00"));
            assert!(out.alternate_amortization.is_none());
            assert_eq!(out.property_leg.total_out_of_pocket_brl, dec("0.00"));
            // Positive cash flows were swept into after-tax CDI reserve
            assert!(out.cash_sweep_after_tax_brl > Decimal::ZERO);
        }
    }

    #[test]
    fn full_term_sac_amortizes_balance_to_zero() {
        let mut input = base_sac_input();
        input.loan_term_months = 120;
        input.holding_period_years = 10;

        let res = underwrite_br_real_estate(&input);
        assert!(res.is_ok());
        if let Ok(out) = res {
            assert_eq!(out.remaining_loan_balance_at_exit_brl, dec("0.00"));
        }
    }

    #[test]
    fn full_term_price_amortizes_balance_to_zero() {
        let mut input = base_sac_input();
        input.amortization_system = AmortizationSystem::Price;
        input.loan_term_months = 120;
        input.holding_period_years = 10;

        let res = underwrite_br_real_estate(&input);
        assert!(res.is_ok());
        if let Ok(out) = res {
            assert!(out.remaining_loan_balance_at_exit_brl <= dec("0.05"));
        }
    }

    #[test]
    fn tr_and_ipca_indexers_increase_remaining_balance() {
        let fixed_in = base_sac_input();
        let mut tr_in = base_sac_input();
        tr_in.loan_indexer = LoanIndexer::Tr;
        tr_in.tr_annual_pct = dec("1.5");

        let mut ipca_in = base_sac_input();
        ipca_in.loan_indexer = LoanIndexer::Ipca;

        let fixed_out = underwrite_br_real_estate(&fixed_in);
        let tr_out = underwrite_br_real_estate(&tr_in);
        let ipca_out = underwrite_br_real_estate(&ipca_in);

        if let (Ok(f), Ok(t), Ok(i)) = (fixed_out, tr_out, ipca_out) {
            assert!(t.remaining_loan_balance_at_exit_brl > f.remaining_loan_balance_at_exit_brl);
            assert!(i.remaining_loan_balance_at_exit_brl > t.remaining_loan_balance_at_exit_brl);
        }
    }

    #[test]
    fn rollover_exemption_zeroes_gcap_and_progressive_brackets_work() {
        assert_eq!(compute_progressive_gcap_tax(dec("0")), dec("0"));
        assert_eq!(
            compute_progressive_gcap_tax(dec("5000000")),
            dec("750000.00")
        );
        // 5M * 15% + 5M * 17.5% = 750k + 875k = 1,625k
        assert_eq!(
            compute_progressive_gcap_tax(dec("10000000")),
            dec("1625000.00")
        );
        // + 20M * 20% = 4,000k -> 5,625k; + 5M * 22.5% = 1,125k -> 6,750k
        assert_eq!(
            compute_progressive_gcap_tax(dec("35000000")),
            dec("6750000.00")
        );

        let mut input = base_sac_input();
        input.expected_appreciation_annual_pct = dec("10");
        let taxed = underwrite_br_real_estate(&input);
        input.apply_residential_rollover_exemption = true;
        let exempt = underwrite_br_real_estate(&input);

        if let (Ok(t), Ok(e)) = (taxed, exempt) {
            assert!(t.exit_capital_gains_tax_brl > Decimal::ZERO);
            assert_eq!(e.exit_capital_gains_tax_brl, dec("0.00"));
            assert!(
                e.property_leg.real_terminal_net_wealth_brl
                    > t.property_leg.real_terminal_net_wealth_brl
            );
        }
    }

    #[test]
    fn standalone_progressive_carne_leao_is_lower_than_top_marginal_for_modest_rent() {
        let mut marginal = base_sac_input();
        marginal.rental_tax_mode = RentalTaxMode::MarginalRate;
        let mut prog = base_sac_input();
        prog.rental_tax_mode = RentalTaxMode::StandaloneProgressiveTable;

        if let (Ok(m), Ok(p)) = (
            underwrite_br_real_estate(&marginal),
            underwrite_br_real_estate(&prog),
        ) {
            assert!(
                p.property_leg.total_out_of_pocket_brl < m.property_leg.total_out_of_pocket_brl
            );
        }
    }

    #[test]
    fn tesouro_regressive_ir_distinguishes_holding_durations() {
        assert_eq!(brazil_regressive_ir_rate(180), dec("0.225"));
        assert_eq!(brazil_regressive_ir_rate(181), dec("0.200"));
        assert_eq!(brazil_regressive_ir_rate(360), dec("0.200"));
        assert_eq!(brazil_regressive_ir_rate(361), dec("0.175"));
        assert_eq!(brazil_regressive_ir_rate(720), dec("0.175"));
        assert_eq!(brazil_regressive_ir_rate(721), dec("0.150"));

        // Over 1 year, a late monthly contribution gets 22.5% while t=0 gets 20.0%.
        let tranches = vec![(0, dec("10000")), (10, dec("10000"))];
        let (gross, tax) = liquidate_regressive_tranches(&tranches, 12, dec("0.01"));
        assert!(gross > dec("20000"));
        assert!(tax > Decimal::ZERO);
    }

    #[test]
    fn underwater_leveraged_deal_reports_negative_terminal_equity_status() {
        let mut input = base_sac_input();
        input.down_payment_pct = dec("10");
        input.expected_appreciation_annual_pct = dec("-15");
        input.holding_period_years = 5;

        let res = underwrite_br_real_estate(&input);
        assert!(res.is_ok());
        if let Ok(out) = res {
            assert_eq!(
                out.property_leg.irr_status,
                IrrStatus::NegativeTerminalEquity
            );
            assert!(out.property_leg.nominal_net_irr_pct.is_none());
            assert!(out.property_leg.real_net_irr_pct.is_none());
            assert!(out.property_leg.real_spread_vs_tesouro_pct.is_none());
            assert!(out.property_leg.real_terminal_net_wealth_brl <= Decimal::ZERO);
        }
    }

    #[test]
    fn rejects_invalid_down_payment_and_cash_mismatch() {
        let mut input = base_sac_input();
        input.down_payment_pct = dec("5");
        assert!(matches!(
            underwrite_br_real_estate(&input),
            Err(EngineError::RateOutOfRange {
                field: "down_payment_pct",
                ..
            })
        ));

        input.down_payment_pct = dec("100");
        input.amortization_system = AmortizationSystem::Sac;
        assert!(matches!(
            underwrite_br_real_estate(&input),
            Err(EngineError::InvalidParameter {
                field: "amortization_system",
                ..
            })
        ));
    }

    #[test]
    fn calculation_hash_is_deterministic_across_trailing_zeroes() {
        let a = base_sac_input();
        let mut b = base_sac_input();
        b.purchase_price_brl = dec("1000000.00");
        b.itbi_pct = dec("3.00");

        if let (Ok(ra), Ok(rb)) = (underwrite_br_real_estate(&a), underwrite_br_real_estate(&b)) {
            assert_eq!(ra.calculation_hash, rb.calculation_hash);
        }
    }
}
