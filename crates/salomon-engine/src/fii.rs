//! Deterministic FII cash-DRE reconciliation and recurring-yield verification.
//!
//! All calculations use exact base-10 [`rust_decimal::Decimal`] with zero floating-point math.
//! Unit convention:
//! - `*_pct` values are percentage points (`1.0` = 1%).
//! - `*_ratio` values are decimal fractions (`1.0` = 100% coverage).

use rust_decimal::Decimal;
use serde::{Deserialize, Serialize};

use crate::{ENGINE_VERSION, EngineError, canonical_hash};

/// Maximum per-share rounding discrepancy (`R$ 0.01/share`) allowed in PDF cash-DRE tables.
const DRE_PER_SHARE_TOLERANCE_BRL: Decimal = Decimal::from_parts(1, 0, 0, false, 2);

/// Maximum discrepancy (`0.05` percentage points) allowed against manager-claimed yields.
const YIELD_PCT_TOLERANCE: Decimal = Decimal::from_parts(5, 0, 0, false, 2);

/// Allowable tolerance (`0.005`) around `1.0000` coverage ratio to absorb table rounding.
const COVERAGE_SUSTAINABLE_FLOOR: Decimal = Decimal::from_parts(995, 0, 0, false, 3);

/// Arithmetic reconciliation verdict for a FII monthly cash-DRE statement.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum DreArithmeticStatus {
    /// Computed recurring, non-recurring, and reserve lines reconcile within `R$ 0.01/share`.
    Reconciled,
    /// Computed DRE lines diverge from reported totals or headline distribution by `> R$ 0.01/share`.
    Mismatch,
}

impl DreArithmeticStatus {
    /// Canonical snake-case string representation.
    #[must_use]
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::Reconciled => "reconciled",
            Self::Mismatch => "mismatch",
        }
    }
}

/// Overall sustainability and consistency verdict for a FII Monthly Audit.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum YieldVerificationStatus {
    /// DRE reconciles, price is present, yields match claims, and `coverage >= 1.0`.
    VerifiedSustainable,
    /// DRE reconciles and yields match claims, but `coverage < 1.0` (capital-gain or reserve funded).
    SubsidizedDistribution,
    /// Recurring Result is negative while no Headline Distribution is declared (cash-burn month).
    NegativeRecurringResult,
    /// Manager-claimed monthly or annualized yield diverges from Rust output by `> 0.05` pct points.
    ReportedYieldDiscrepancy,
    /// DRE checked, but no closing or member-supplied share price was available.
    UnverifiableMissingPrice,
    /// Reported cash-DRE lines fail to reconcile within `R$ 0.01/share`.
    DreMismatch,
}

impl YieldVerificationStatus {
    /// Canonical snake-case string representation.
    #[must_use]
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::VerifiedSustainable => "verified_sustainable",
            Self::SubsidizedDistribution => "subsidized_distribution",
            Self::NegativeRecurringResult => "negative_recurring_result",
            Self::ReportedYieldDiscrepancy => "reported_yield_discrepancy",
            Self::UnverifiableMissingPrice => "unverifiable_missing_price",
            Self::DreMismatch => "dre_mismatch",
        }
    }
}

/// Classification of how a PDF's claimed annualized yield compares with compound vs. `12x` math.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum AnnualizationConventionMatch {
    /// The report did not state an annualized yield figure.
    NotReported,
    /// Claimed annualized yield matches compound `((1 + r)^12 - 1) * 100` within `0.05` pct points.
    Compound,
    /// Claimed annualized yield matches linear `monthly * 12` within `0.05` pct points.
    Simple12x,
    /// Claimed annualized yield diverges from both compound and `12x` conventions by `> 0.05` pct points.
    Discrepant,
}

impl AnnualizationConventionMatch {
    /// Canonical snake-case string representation.
    #[must_use]
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::NotReported => "not_reported",
            Self::Compound => "compound",
            Self::Simple12x => "simple_12x",
            Self::Discrepant => "discrepant",
        }
    }
}

/// Inputs for deterministic FII cash-DRE reconciliation and recurring-yield verification.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct FiiDreVerificationInput {
    /// Total shares (cotas) outstanding for per-share normalization (must be `> 0`).
    pub shares_outstanding: Decimal,
    /// Regular ongoing cash revenues in BRL (rent, regular CRI interest/correction, distributions from underlying funds, cash yield).
    pub recurring_revenues_brl: Decimal,
    /// Regular ongoing fund expenses in BRL as a non-negative cost magnitude (`>= 0`).
    pub recurring_expenses_brl: Decimal,
    /// Signed net non-recurring result in BRL (asset/CRI capital gains, penalties, one-offs).
    pub non_recurring_net_result_brl: Decimal,
    /// Signed reserve movement in BRL (`> 0` = drawdown added to the distribution; `< 0` = retained into reserves).
    pub reserve_movement_brl: Decimal,
    /// Total net result reported in the PDF cash-DRE table in BRL, if disclosed.
    pub reported_total_net_result_brl: Option<Decimal>,
    /// Total net result per share reported in the PDF in BRL, if disclosed.
    pub reported_total_net_result_per_share_brl: Option<Decimal>,
    /// Total headline cash distribution in BRL, if disclosed.
    pub headline_distribution_total_brl: Option<Decimal>,
    /// Declared Headline Distribution per share in BRL (`>= 0`).
    pub headline_distribution_per_share_brl: Decimal,
    /// Effective share price in BRL (report month-end close or member override), if available (`> 0`).
    pub effective_share_price_brl: Option<Decimal>,
    /// Net asset value (`VP/cota`) per share in BRL, if available (`> 0`).
    pub nav_per_share_brl: Option<Decimal>,
    /// Manager-reported monthly Headline Distribution yield in percentage points, if disclosed.
    pub reported_monthly_headline_yield_pct: Option<Decimal>,
    /// Manager-reported annualized Headline Distribution yield in percentage points, if disclosed.
    pub reported_annualized_headline_yield_pct: Option<Decimal>,
    /// Manager-reported monthly recurring yield in percentage points, if disclosed.
    pub reported_monthly_recurring_yield_pct: Option<Decimal>,
    /// Manager-reported annualized recurring yield in percentage points, if disclosed.
    pub reported_annualized_recurring_yield_pct: Option<Decimal>,
}

/// Verified deterministic outputs for a FII Monthly Audit.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct FiiYieldVerificationResult {
    /// Recurring Result in BRL (`recurring_revenues_brl - recurring_expenses_brl`).
    pub recurring_result_brl: Decimal,
    /// Computed Total Net Result in BRL (`recurring_result_brl + non_recurring_net_result_brl`).
    pub computed_total_net_result_brl: Decimal,
    /// Recurring Result per share in BRL.
    pub recurring_result_per_share_brl: Decimal,
    /// Non-Recurring Result per share in BRL.
    pub non_recurring_result_per_share_brl: Decimal,
    /// Reserve Movement per share in BRL (`> 0` drawdown, `< 0` retention).
    pub reserve_movement_per_share_brl: Decimal,
    /// Computed Total Net Result per share in BRL.
    pub computed_total_net_result_per_share_brl: Decimal,
    /// Implied Headline Distribution per share (`computed_total_net_result_per_share + reserve_movement_per_share`).
    pub implied_distribution_per_share_brl: Decimal,
    /// Absolute per-share delta against reported total net result, when reported.
    pub net_result_per_share_delta_brl: Option<Decimal>,
    /// Absolute per-share delta between implied and declared Headline Distribution.
    pub distribution_per_share_delta_brl: Decimal,
    /// Distribution Coverage (`recurring_result_per_share / headline_distribution_per_share`), `None` if Headline Distribution is `0`.
    pub distribution_coverage_ratio: Option<Decimal>,
    /// Price-to-NAV ratio (`effective_share_price / nav_per_share`), when both are available.
    pub p_vp_ratio: Option<Decimal>,
    /// Monthly Recurring Yield in percentage points (`0–100` scale).
    pub monthly_recurring_yield_pct: Option<Decimal>,
    /// Simple `12x` annualized Recurring Yield in percentage points.
    pub simple_annualized_recurring_yield_pct: Option<Decimal>,
    /// Compound annualized Recurring Yield `((1 + r)^12 - 1) * 100` in percentage points.
    pub compound_annualized_recurring_yield_pct: Option<Decimal>,
    /// Monthly Headline Distribution Yield in percentage points.
    pub monthly_headline_yield_pct: Option<Decimal>,
    /// Simple `12x` annualized Headline Distribution Yield in percentage points.
    pub simple_annualized_headline_yield_pct: Option<Decimal>,
    /// Compound annualized Headline Distribution Yield in percentage points.
    pub compound_annualized_headline_yield_pct: Option<Decimal>,
    /// Non-recurring/reserve yield spread (`monthly_headline - monthly_recurring`) in percentage points.
    pub non_recurring_yield_spread_pct: Option<Decimal>,
    /// Whether the cash-DRE arithmetic reconciles within `R$ 0.01/share`.
    pub dre_arithmetic_status: DreArithmeticStatus,
    /// Overall recurring-yield verification verdict.
    pub yield_verification_status: YieldVerificationStatus,
    /// Annualization convention match for manager-reported recurring yield.
    pub annualized_recurring_match: AnnualizationConventionMatch,
    /// Annualization convention match for manager-reported headline yield.
    pub annualized_headline_match: AnnualizationConventionMatch,
    /// Deterministic SHA-256 hex digest covering inputs, outputs, statuses, and engine version.
    pub calculation_hash: String,
}

/// Validates and verifies a FII cash-DRE statement and recurring yield in exact base-10 math.
///
/// # Errors
/// Returns [`EngineError`] if `shares_outstanding <= 0`, `recurring_expenses_brl < 0`,
/// `headline_distribution_per_share_brl < 0`, `effective_share_price_brl <= 0`, or
/// `nav_per_share_brl <= 0`.
#[allow(clippy::too_many_lines)]
pub fn verify_fii_recurring_yield(
    input: &FiiDreVerificationInput,
) -> Result<FiiYieldVerificationResult, EngineError> {
    validate_input(input)?;

    let recurring_result_brl =
        (input.recurring_revenues_brl - input.recurring_expenses_brl).round_dp(2);
    let computed_total_net_result_brl =
        (recurring_result_brl + input.non_recurring_net_result_brl).round_dp(2);

    // Internal per-share precision is 6 decimal places; 4 decimal places are used for display.
    let recurring_ps_raw = (recurring_result_brl / input.shares_outstanding).round_dp(6);
    let non_recurring_ps_raw =
        (input.non_recurring_net_result_brl / input.shares_outstanding).round_dp(6);
    let reserve_ps_raw = (input.reserve_movement_brl / input.shares_outstanding).round_dp(6);
    let total_net_ps_raw = (computed_total_net_result_brl / input.shares_outstanding).round_dp(6);
    let implied_dist_ps_raw = total_net_ps_raw + reserve_ps_raw;

    let recurring_result_per_share_brl = recurring_ps_raw.round_dp(4);
    let non_recurring_result_per_share_brl = non_recurring_ps_raw.round_dp(4);
    let reserve_movement_per_share_brl = reserve_ps_raw.round_dp(4);
    let computed_total_net_result_per_share_brl = total_net_ps_raw.round_dp(4);
    let implied_distribution_per_share_brl = implied_dist_ps_raw.round_dp(4);

    let net_result_per_share_delta_brl = input
        .reported_total_net_result_per_share_brl
        .or_else(|| {
            input
                .reported_total_net_result_brl
                .map(|total| (total / input.shares_outstanding).round_dp(4))
        })
        .map(|reported_ps| {
            (computed_total_net_result_per_share_brl - reported_ps)
                .abs()
                .round_dp(4)
        });

    let distribution_per_share_delta_brl = (implied_distribution_per_share_brl
        - input.headline_distribution_per_share_brl)
        .abs()
        .round_dp(4);

    let headline_total_delta_mismatch =
        input
            .headline_distribution_total_brl
            .is_some_and(|reported_total| {
                let implied_total = computed_total_net_result_brl + input.reserve_movement_brl;
                let per_share_diff =
                    ((implied_total - reported_total) / input.shares_outstanding).abs();
                per_share_diff > DRE_PER_SHARE_TOLERANCE_BRL
            });

    let dre_arithmetic_status = if distribution_per_share_delta_brl > DRE_PER_SHARE_TOLERANCE_BRL
        || net_result_per_share_delta_brl.is_some_and(|delta| delta > DRE_PER_SHARE_TOLERANCE_BRL)
        || headline_total_delta_mismatch
    {
        DreArithmeticStatus::Mismatch
    } else {
        DreArithmeticStatus::Reconciled
    };

    let distribution_coverage_ratio = if input.headline_distribution_per_share_brl == Decimal::ZERO
    {
        None
    } else {
        Some((recurring_ps_raw / input.headline_distribution_per_share_brl).round_dp(4))
    };

    let p_vp_ratio = match (input.effective_share_price_brl, input.nav_per_share_brl) {
        (Some(price), Some(nav)) => Some((price / nav).round_dp(4)),
        _ => None,
    };

    let yields = compute_yield_bundle(
        input.effective_share_price_brl,
        recurring_ps_raw,
        input.headline_distribution_per_share_brl,
        input,
    );

    let yield_verification_status = classify_verification_status(
        dre_arithmetic_status,
        input.effective_share_price_brl,
        input.headline_distribution_per_share_brl,
        recurring_ps_raw,
        distribution_coverage_ratio,
        &yields,
    );

    let mut result = FiiYieldVerificationResult {
        recurring_result_brl,
        computed_total_net_result_brl,
        recurring_result_per_share_brl,
        non_recurring_result_per_share_brl,
        reserve_movement_per_share_brl,
        computed_total_net_result_per_share_brl,
        implied_distribution_per_share_brl,
        net_result_per_share_delta_brl,
        distribution_per_share_delta_brl,
        distribution_coverage_ratio,
        p_vp_ratio,
        monthly_recurring_yield_pct: yields.monthly_recurring_pct,
        simple_annualized_recurring_yield_pct: yields.simple_annual_recurring_pct,
        compound_annualized_recurring_yield_pct: yields.compound_annual_recurring_pct,
        monthly_headline_yield_pct: yields.monthly_headline_pct,
        simple_annualized_headline_yield_pct: yields.simple_annual_headline_pct,
        compound_annualized_headline_yield_pct: yields.compound_annual_headline_pct,
        non_recurring_yield_spread_pct: yields.non_recurring_spread_pct,
        dre_arithmetic_status,
        yield_verification_status,
        annualized_recurring_match: yields.annualized_recurring_match,
        annualized_headline_match: yields.annualized_headline_match,
        calculation_hash: String::new(),
    };
    result.calculation_hash = build_calculation_hash(input, &result);
    Ok(result)
}

struct YieldBundle {
    monthly_recurring_pct: Option<Decimal>,
    simple_annual_recurring_pct: Option<Decimal>,
    compound_annual_recurring_pct: Option<Decimal>,
    monthly_headline_pct: Option<Decimal>,
    simple_annual_headline_pct: Option<Decimal>,
    compound_annual_headline_pct: Option<Decimal>,
    non_recurring_spread_pct: Option<Decimal>,
    annualized_recurring_match: AnnualizationConventionMatch,
    annualized_headline_match: AnnualizationConventionMatch,
    has_claim_discrepancy: bool,
}

fn validate_input(input: &FiiDreVerificationInput) -> Result<(), EngineError> {
    if input.shares_outstanding <= Decimal::ZERO {
        return Err(EngineError::NonPositiveValue {
            field: "shares_outstanding",
            value: input.shares_outstanding,
        });
    }
    if input.recurring_expenses_brl < Decimal::ZERO {
        return Err(EngineError::NegativeValue {
            field: "recurring_expenses_brl",
            value: input.recurring_expenses_brl,
        });
    }
    if input.headline_distribution_per_share_brl < Decimal::ZERO {
        return Err(EngineError::NegativeValue {
            field: "headline_distribution_per_share_brl",
            value: input.headline_distribution_per_share_brl,
        });
    }
    if let Some(price) = input.effective_share_price_brl
        && price <= Decimal::ZERO
    {
        return Err(EngineError::NonPositiveValue {
            field: "effective_share_price_brl",
            value: price,
        });
    }
    if let Some(nav) = input.nav_per_share_brl
        && nav <= Decimal::ZERO
    {
        return Err(EngineError::NonPositiveValue {
            field: "nav_per_share_brl",
            value: nav,
        });
    }
    Ok(())
}

fn compute_yield_bundle(
    effective_share_price_brl: Option<Decimal>,
    recurring_ps_raw: Decimal,
    headline_ps: Decimal,
    input: &FiiDreVerificationInput,
) -> YieldBundle {
    let Some(price) = effective_share_price_brl else {
        return YieldBundle {
            monthly_recurring_pct: None,
            simple_annual_recurring_pct: None,
            compound_annual_recurring_pct: None,
            monthly_headline_pct: None,
            simple_annual_headline_pct: None,
            compound_annual_headline_pct: None,
            non_recurring_spread_pct: None,
            annualized_recurring_match: AnnualizationConventionMatch::NotReported,
            annualized_headline_match: AnnualizationConventionMatch::NotReported,
            has_claim_discrepancy: false,
        };
    };

    let (monthly_recurring_pct, simple_annual_recurring_pct, compound_annual_recurring_pct) =
        compute_yield_triple(recurring_ps_raw, price);
    let (monthly_headline_pct, simple_annual_headline_pct, compound_annual_headline_pct) =
        compute_yield_triple(headline_ps, price);
    let non_recurring_spread_pct = (monthly_headline_pct - monthly_recurring_pct).round_dp(4);

    let monthly_rec_discrepancy = input
        .reported_monthly_recurring_yield_pct
        .is_some_and(|rep| (monthly_recurring_pct - rep).abs() > YIELD_PCT_TOLERANCE);
    let monthly_head_discrepancy = input
        .reported_monthly_headline_yield_pct
        .is_some_and(|rep| (monthly_headline_pct - rep).abs() > YIELD_PCT_TOLERANCE);

    let annualized_recurring_match = match_annualized_convention(
        input.reported_annualized_recurring_yield_pct,
        compound_annual_recurring_pct,
        simple_annual_recurring_pct,
    );
    let annualized_headline_match = match_annualized_convention(
        input.reported_annualized_headline_yield_pct,
        compound_annual_headline_pct,
        simple_annual_headline_pct,
    );

    let has_claim_discrepancy = monthly_rec_discrepancy
        || monthly_head_discrepancy
        || annualized_recurring_match == AnnualizationConventionMatch::Discrepant
        || annualized_headline_match == AnnualizationConventionMatch::Discrepant;

    YieldBundle {
        monthly_recurring_pct: Some(monthly_recurring_pct),
        simple_annual_recurring_pct: Some(simple_annual_recurring_pct),
        compound_annual_recurring_pct: Some(compound_annual_recurring_pct),
        monthly_headline_pct: Some(monthly_headline_pct),
        simple_annual_headline_pct: Some(simple_annual_headline_pct),
        compound_annual_headline_pct: Some(compound_annual_headline_pct),
        non_recurring_spread_pct: Some(non_recurring_spread_pct),
        annualized_recurring_match,
        annualized_headline_match,
        has_claim_discrepancy,
    }
}

fn compute_yield_triple(
    per_share_brl: Decimal,
    share_price_brl: Decimal,
) -> (Decimal, Decimal, Decimal) {
    let monthly_rate = (per_share_brl / share_price_brl).round_dp(12);
    let monthly_pct = (monthly_rate * Decimal::ONE_HUNDRED).round_dp(4);
    let simple_annual_pct = (monthly_pct * Decimal::from(12)).round_dp(4);
    let compound_annual_pct = pow_12_compound_pct(monthly_rate);
    (monthly_pct, simple_annual_pct, compound_annual_pct)
}

fn pow_12_compound_pct(monthly_rate: Decimal) -> Decimal {
    let base = Decimal::ONE + monthly_rate;
    if base <= Decimal::ZERO {
        return Decimal::from(-100);
    }
    let mut acc = Decimal::ONE;
    for _ in 0..12 {
        acc = (acc * base).round_dp(16);
    }
    ((acc - Decimal::ONE) * Decimal::ONE_HUNDRED).round_dp(4)
}

fn match_annualized_convention(
    reported: Option<Decimal>,
    compound_pct: Decimal,
    simple_pct: Decimal,
) -> AnnualizationConventionMatch {
    let Some(rep) = reported else {
        return AnnualizationConventionMatch::NotReported;
    };
    if (compound_pct - rep).abs() <= YIELD_PCT_TOLERANCE {
        AnnualizationConventionMatch::Compound
    } else if (simple_pct - rep).abs() <= YIELD_PCT_TOLERANCE {
        AnnualizationConventionMatch::Simple12x
    } else {
        AnnualizationConventionMatch::Discrepant
    }
}

fn classify_verification_status(
    dre_status: DreArithmeticStatus,
    effective_share_price_brl: Option<Decimal>,
    headline_distribution_per_share_brl: Decimal,
    recurring_result_per_share_brl: Decimal,
    coverage_ratio: Option<Decimal>,
    yields: &YieldBundle,
) -> YieldVerificationStatus {
    if dre_status == DreArithmeticStatus::Mismatch {
        return YieldVerificationStatus::DreMismatch;
    }
    if effective_share_price_brl.is_none() {
        return YieldVerificationStatus::UnverifiableMissingPrice;
    }
    if yields.has_claim_discrepancy {
        return YieldVerificationStatus::ReportedYieldDiscrepancy;
    }
    if headline_distribution_per_share_brl > Decimal::ZERO
        && coverage_ratio.is_some_and(|cov| cov < COVERAGE_SUSTAINABLE_FLOOR)
    {
        return YieldVerificationStatus::SubsidizedDistribution;
    }
    // A zero Headline Distribution has no coverage ratio, but a negative Recurring Result
    // means the fund burned cash that month, so it must not be labelled sustainable.
    if headline_distribution_per_share_brl == Decimal::ZERO
        && recurring_result_per_share_brl < Decimal::ZERO
    {
        return YieldVerificationStatus::NegativeRecurringResult;
    }
    YieldVerificationStatus::VerifiedSustainable
}

fn dec_str(value: Decimal) -> String {
    value.normalize().to_string()
}

fn opt_str(value: Option<Decimal>) -> String {
    value.map_or_else(|| "none".to_owned(), dec_str)
}

fn input_hash_fields(input: &FiiDreVerificationInput) -> Vec<(&'static str, String)> {
    vec![
        ("shares_outstanding", dec_str(input.shares_outstanding)),
        (
            "recurring_revenues_brl",
            dec_str(input.recurring_revenues_brl),
        ),
        (
            "recurring_expenses_brl",
            dec_str(input.recurring_expenses_brl),
        ),
        (
            "non_recurring_net_result_brl",
            dec_str(input.non_recurring_net_result_brl),
        ),
        ("reserve_movement_brl", dec_str(input.reserve_movement_brl)),
        (
            "reported_total_net_result_brl",
            opt_str(input.reported_total_net_result_brl),
        ),
        (
            "reported_total_net_result_per_share_brl",
            opt_str(input.reported_total_net_result_per_share_brl),
        ),
        (
            "headline_distribution_total_brl",
            opt_str(input.headline_distribution_total_brl),
        ),
        (
            "headline_distribution_per_share_brl",
            dec_str(input.headline_distribution_per_share_brl),
        ),
        (
            "effective_share_price_brl",
            opt_str(input.effective_share_price_brl),
        ),
        ("nav_per_share_brl", opt_str(input.nav_per_share_brl)),
        (
            "reported_monthly_headline_yield_pct",
            opt_str(input.reported_monthly_headline_yield_pct),
        ),
        (
            "reported_annualized_headline_yield_pct",
            opt_str(input.reported_annualized_headline_yield_pct),
        ),
        (
            "reported_monthly_recurring_yield_pct",
            opt_str(input.reported_monthly_recurring_yield_pct),
        ),
        (
            "reported_annualized_recurring_yield_pct",
            opt_str(input.reported_annualized_recurring_yield_pct),
        ),
    ]
}

fn result_hash_fields(result: &FiiYieldVerificationResult) -> Vec<(&'static str, String)> {
    vec![
        ("recurring_result_brl", dec_str(result.recurring_result_brl)),
        (
            "computed_total_net_result_brl",
            dec_str(result.computed_total_net_result_brl),
        ),
        (
            "recurring_result_per_share_brl",
            dec_str(result.recurring_result_per_share_brl),
        ),
        (
            "non_recurring_result_per_share_brl",
            dec_str(result.non_recurring_result_per_share_brl),
        ),
        (
            "reserve_movement_per_share_brl",
            dec_str(result.reserve_movement_per_share_brl),
        ),
        (
            "computed_total_net_result_per_share_brl",
            dec_str(result.computed_total_net_result_per_share_brl),
        ),
        (
            "implied_distribution_per_share_brl",
            dec_str(result.implied_distribution_per_share_brl),
        ),
        (
            "net_result_per_share_delta_brl",
            opt_str(result.net_result_per_share_delta_brl),
        ),
        (
            "distribution_per_share_delta_brl",
            dec_str(result.distribution_per_share_delta_brl),
        ),
        (
            "distribution_coverage_ratio",
            opt_str(result.distribution_coverage_ratio),
        ),
        ("p_vp_ratio", opt_str(result.p_vp_ratio)),
        (
            "monthly_recurring_yield_pct",
            opt_str(result.monthly_recurring_yield_pct),
        ),
        (
            "simple_annualized_recurring_yield_pct",
            opt_str(result.simple_annualized_recurring_yield_pct),
        ),
        (
            "compound_annualized_recurring_yield_pct",
            opt_str(result.compound_annualized_recurring_yield_pct),
        ),
        (
            "monthly_headline_yield_pct",
            opt_str(result.monthly_headline_yield_pct),
        ),
        (
            "simple_annualized_headline_yield_pct",
            opt_str(result.simple_annualized_headline_yield_pct),
        ),
        (
            "compound_annualized_headline_yield_pct",
            opt_str(result.compound_annualized_headline_yield_pct),
        ),
        (
            "non_recurring_yield_spread_pct",
            opt_str(result.non_recurring_yield_spread_pct),
        ),
        (
            "dre_arithmetic_status",
            result.dre_arithmetic_status.as_str().to_owned(),
        ),
        (
            "yield_verification_status",
            result.yield_verification_status.as_str().to_owned(),
        ),
        (
            "annualized_recurring_match",
            result.annualized_recurring_match.as_str().to_owned(),
        ),
        (
            "annualized_headline_match",
            result.annualized_headline_match.as_str().to_owned(),
        ),
    ]
}

/// Deterministic SHA-256 over every normalized input, every computed output, and the engine version.
fn build_calculation_hash(
    input: &FiiDreVerificationInput,
    result: &FiiYieldVerificationResult,
) -> String {
    let mut fields = input_hash_fields(input);
    fields.extend(result_hash_fields(result));

    let mut pairs: Vec<(&str, &str)> = vec![
        ("engine_version", ENGINE_VERSION),
        ("operation", "verify_fii_recurring_yield"),
    ];
    pairs.extend(fields.iter().map(|(key, value)| (*key, value.as_str())));
    canonical_hash(&pairs)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::str::FromStr;

    fn dec(raw: &str) -> Decimal {
        Decimal::from_str(raw).unwrap_or(Decimal::ZERO)
    }

    fn base_tijolo_input() -> FiiDreVerificationInput {
        FiiDreVerificationInput {
            shares_outstanding: dec("1000000"),
            recurring_revenues_brl: dec("1250000"),
            recurring_expenses_brl: dec("150000"),
            non_recurring_net_result_brl: dec("0"),
            reserve_movement_brl: dec("-50000"),
            reported_total_net_result_brl: Some(dec("1100000")),
            reported_total_net_result_per_share_brl: Some(dec("1.10")),
            headline_distribution_total_brl: Some(dec("1050000")),
            headline_distribution_per_share_brl: dec("1.05"),
            effective_share_price_brl: Some(dec("150.00")),
            nav_per_share_brl: Some(dec("160.00")),
            reported_monthly_headline_yield_pct: Some(dec("0.70")),
            reported_annualized_headline_yield_pct: Some(dec("8.40")),
            reported_monthly_recurring_yield_pct: None,
            reported_annualized_recurring_yield_pct: None,
        }
    }

    #[test]
    fn tijolo_sustainable_distribution_with_reserve_retention() {
        let result = verify_fii_recurring_yield(&base_tijolo_input());
        assert!(result.is_ok());

        if let Ok(res) = result {
            assert_eq!(res.recurring_result_brl, dec("1100000.00"));
            assert_eq!(res.recurring_result_per_share_brl, dec("1.1000"));
            assert_eq!(res.implied_distribution_per_share_brl, dec("1.0500"));
            assert_eq!(res.distribution_coverage_ratio, Some(dec("1.0476")));
            assert_eq!(res.p_vp_ratio, Some(dec("0.9375")));
            assert_eq!(res.monthly_recurring_yield_pct, Some(dec("0.7333")));
            assert_eq!(
                res.simple_annualized_recurring_yield_pct,
                Some(dec("8.7996"))
            );
            assert_eq!(
                res.compound_annualized_recurring_yield_pct,
                Some(dec("9.1638"))
            );
            assert_eq!(res.dre_arithmetic_status, DreArithmeticStatus::Reconciled);
            assert_eq!(
                res.yield_verification_status,
                YieldVerificationStatus::VerifiedSustainable
            );
            assert_eq!(
                res.annualized_headline_match,
                AnnualizationConventionMatch::Simple12x
            );
        }
    }

    #[test]
    fn tijolo_subsidized_by_capital_gain_and_reserve_drawdown() {
        let mut input = base_tijolo_input();
        input.recurring_revenues_brl = dec("1000000");
        input.recurring_expenses_brl = dec("120000"); // recurring = 0.88/share
        input.non_recurring_net_result_brl = dec("170000"); // 0.17/share cap gain
        input.reserve_movement_brl = dec("50000"); // +0.05/share reserve drawdown
        input.reported_total_net_result_brl = Some(dec("1050000"));
        input.reported_total_net_result_per_share_brl = Some(dec("1.05"));
        input.headline_distribution_total_brl = Some(dec("1100000"));
        input.headline_distribution_per_share_brl = dec("1.10");
        input.reported_monthly_headline_yield_pct = None;
        input.reported_annualized_headline_yield_pct = None;

        let result = verify_fii_recurring_yield(&input);
        assert!(result.is_ok());

        if let Ok(res) = result {
            assert_eq!(res.recurring_result_per_share_brl, dec("0.8800"));
            assert_eq!(res.non_recurring_result_per_share_brl, dec("0.1700"));
            assert_eq!(res.reserve_movement_per_share_brl, dec("0.0500"));
            assert_eq!(res.distribution_coverage_ratio, Some(dec("0.8000")));
            assert_eq!(res.dre_arithmetic_status, DreArithmeticStatus::Reconciled);
            assert_eq!(
                res.yield_verification_status,
                YieldVerificationStatus::SubsidizedDistribution
            );
        }
    }

    #[test]
    fn papel_cri_interest_and_monetary_correction_vs_trading_gain() {
        let input = FiiDreVerificationInput {
            shares_outstanding: dec("2000000"),
            recurring_revenues_brl: dec("1800000"), // CRI interest + realized IPCA
            recurring_expenses_brl: dec("160000"),
            non_recurring_net_result_brl: dec("100000"), // secondary CRI trading gain
            reserve_movement_brl: dec("160000"),
            reported_total_net_result_brl: Some(dec("1740000")),
            reported_total_net_result_per_share_brl: Some(dec("0.87")),
            headline_distribution_total_brl: Some(dec("1900000")),
            headline_distribution_per_share_brl: dec("0.95"),
            effective_share_price_brl: Some(dec("95.00")),
            nav_per_share_brl: Some(dec("96.50")),
            reported_monthly_headline_yield_pct: Some(dec("1.00")),
            reported_annualized_headline_yield_pct: Some(dec("12.68")),
            reported_monthly_recurring_yield_pct: Some(dec("0.86")),
            reported_annualized_recurring_yield_pct: Some(dec("10.86")),
        };

        let result = verify_fii_recurring_yield(&input);
        assert!(result.is_ok());

        if let Ok(res) = result {
            assert_eq!(res.recurring_result_per_share_brl, dec("0.8200"));
            assert_eq!(res.distribution_coverage_ratio, Some(dec("0.8632")));
            assert_eq!(res.monthly_headline_yield_pct, Some(dec("1.0000")));
            assert_eq!(
                res.compound_annualized_headline_yield_pct,
                Some(dec("12.6825"))
            );
            assert_eq!(
                res.annualized_headline_match,
                AnnualizationConventionMatch::Compound
            );
            assert_eq!(
                res.annualized_recurring_match,
                AnnualizationConventionMatch::Compound
            );
            assert_eq!(
                res.yield_verification_status,
                YieldVerificationStatus::SubsidizedDistribution
            );
        }
    }

    #[test]
    fn suspended_zero_distribution_returns_none_coverage_without_division_by_zero() {
        let mut input = base_tijolo_input();
        input.recurring_revenues_brl = dec("250000");
        input.recurring_expenses_brl = dec("150000"); // +0.10/share retained
        input.reserve_movement_brl = dec("-100000");
        input.reported_total_net_result_brl = Some(dec("100000"));
        input.reported_total_net_result_per_share_brl = Some(dec("0.10"));
        input.headline_distribution_total_brl = Some(dec("0"));
        input.headline_distribution_per_share_brl = dec("0");
        input.reported_monthly_headline_yield_pct = None;
        input.reported_annualized_headline_yield_pct = None;

        let result = verify_fii_recurring_yield(&input);
        assert!(result.is_ok());

        if let Ok(res) = result {
            assert_eq!(res.distribution_coverage_ratio, None);
            assert_eq!(res.monthly_headline_yield_pct, Some(dec("0.0000")));
            assert_eq!(res.monthly_recurring_yield_pct, Some(dec("0.0667")));
            assert_eq!(
                res.yield_verification_status,
                YieldVerificationStatus::VerifiedSustainable
            );
        }
    }

    #[test]
    fn negative_recurring_result_cash_burn_month() {
        let mut input = base_tijolo_input();
        input.recurring_revenues_brl = dec("100000");
        input.recurring_expenses_brl = dec("250000"); // -0.15/share
        input.non_recurring_net_result_brl = dec("0");
        input.reserve_movement_brl = dec("150000");
        input.reported_total_net_result_brl = Some(dec("-150000"));
        input.reported_total_net_result_per_share_brl = Some(dec("-0.15"));
        input.headline_distribution_total_brl = Some(dec("0"));
        input.headline_distribution_per_share_brl = dec("0");
        input.reported_monthly_headline_yield_pct = None;
        input.reported_annualized_headline_yield_pct = None;

        let result = verify_fii_recurring_yield(&input);
        assert!(result.is_ok());

        if let Ok(res) = result {
            assert_eq!(res.recurring_result_brl, dec("-150000.00"));
            assert_eq!(res.recurring_result_per_share_brl, dec("-0.1500"));
            assert_eq!(res.monthly_recurring_yield_pct, Some(dec("-0.1000")));
            assert_eq!(
                res.simple_annualized_recurring_yield_pct,
                Some(dec("-1.2000"))
            );
            assert_eq!(
                res.compound_annualized_recurring_yield_pct,
                Some(dec("-1.1934"))
            );
            assert_eq!(
                res.yield_verification_status,
                YieldVerificationStatus::NegativeRecurringResult
            );
        }
    }

    #[test]
    fn calculation_hash_changes_with_any_reported_input() {
        let base = verify_fii_recurring_yield(&base_tijolo_input());
        let mut tweaked_input = base_tijolo_input();
        tweaked_input.headline_distribution_total_brl = Some(dec("1050001"));
        let tweaked = verify_fii_recurring_yield(&tweaked_input);
        assert!(base.is_ok() && tweaked.is_ok());
        if let (Ok(a), Ok(b)) = (base, tweaked) {
            assert_ne!(a.calculation_hash, b.calculation_hash);
        }

        let mut claim_input = base_tijolo_input();
        claim_input.reported_annualized_recurring_yield_pct = Some(dec("9.16"));
        let with_claim = verify_fii_recurring_yield(&claim_input);
        let without_claim = verify_fii_recurring_yield(&base_tijolo_input());
        assert!(with_claim.is_ok() && without_claim.is_ok());
        if let (Ok(a), Ok(b)) = (with_claim, without_claim) {
            assert_ne!(a.calculation_hash, b.calculation_hash);
        }
    }

    #[test]
    fn missing_share_price_returns_unverifiable_missing_price() {
        let mut input = base_tijolo_input();
        input.effective_share_price_brl = None;

        let result = verify_fii_recurring_yield(&input);
        assert!(result.is_ok());

        if let Ok(res) = result {
            assert_eq!(res.dre_arithmetic_status, DreArithmeticStatus::Reconciled);
            assert_eq!(res.monthly_recurring_yield_pct, None);
            assert_eq!(res.p_vp_ratio, None);
            assert_eq!(
                res.yield_verification_status,
                YieldVerificationStatus::UnverifiableMissingPrice
            );
        }
    }

    #[test]
    fn dre_rounding_within_one_cent_reconciles_above_triggers_mismatch() {
        let mut ok_input = base_tijolo_input();
        ok_input.headline_distribution_per_share_brl = dec("1.06"); // 0.01 delta
        let ok_res = verify_fii_recurring_yield(&ok_input);
        assert!(ok_res.is_ok());
        if let Ok(res) = ok_res {
            assert_eq!(res.dre_arithmetic_status, DreArithmeticStatus::Reconciled);
        }

        let mut bad_input = base_tijolo_input();
        bad_input.headline_distribution_per_share_brl = dec("1.08"); // 0.03 delta
        let bad_res = verify_fii_recurring_yield(&bad_input);
        assert!(bad_res.is_ok());
        if let Ok(res) = bad_res {
            assert_eq!(res.dre_arithmetic_status, DreArithmeticStatus::Mismatch);
            assert_eq!(
                res.yield_verification_status,
                YieldVerificationStatus::DreMismatch
            );
        }
    }

    #[test]
    fn flags_reported_yield_discrepancy_above_five_bps() {
        let mut input = base_tijolo_input();
        input.reported_monthly_recurring_yield_pct = Some(dec("0.98")); // computed is 0.7333

        let result = verify_fii_recurring_yield(&input);
        assert!(result.is_ok());

        if let Ok(res) = result {
            assert_eq!(
                res.yield_verification_status,
                YieldVerificationStatus::ReportedYieldDiscrepancy
            );
        }
    }
}
