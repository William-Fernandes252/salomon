#![allow(unsafe_code)] // PyO3 proc-macros emit FFI boundary glue.

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rust_decimal::Decimal;
use salomon_engine::{
    ENGINE_VERSION, EngineError, FiiDreVerificationInput, FiiYieldVerificationResult,
    NetYieldResult,
};

/// Python-visible result container returned by `compute_net_yield_pct`.
#[pyclass(frozen, get_all)]
#[derive(Debug, Clone)]
pub struct PyNetYieldResult {
    /// Annualized gross yield in percentage points (`0..=100+`).
    pub gross_yield_pct: Decimal,
    /// Annualized net yield after effective tax in percentage points.
    pub net_yield_pct: Decimal,
    /// Deterministic SHA-256 hex digest of inputs, outputs, and engine version.
    pub calculation_hash: String,
}

impl From<NetYieldResult> for PyNetYieldResult {
    fn from(value: NetYieldResult) -> Self {
        Self {
            gross_yield_pct: value.gross_yield_pct,
            net_yield_pct: value.net_yield_pct,
            calculation_hash: value.calculation_hash,
        }
    }
}

/// Python-visible input container for `verify_fii_recurring_yield`.
#[pyclass(frozen, get_all)]
#[derive(Debug, Clone)]
pub struct PyFiiDreVerificationInput {
    pub shares_outstanding: Decimal,
    pub recurring_revenues_brl: Decimal,
    pub recurring_expenses_brl: Decimal,
    pub non_recurring_net_result_brl: Decimal,
    pub reserve_movement_brl: Decimal,
    pub reported_total_net_result_brl: Option<Decimal>,
    pub reported_total_net_result_per_share_brl: Option<Decimal>,
    pub headline_distribution_total_brl: Option<Decimal>,
    pub headline_distribution_per_share_brl: Decimal,
    pub effective_share_price_brl: Option<Decimal>,
    pub nav_per_share_brl: Option<Decimal>,
    pub reported_monthly_headline_yield_pct: Option<Decimal>,
    pub reported_annualized_headline_yield_pct: Option<Decimal>,
    pub reported_monthly_recurring_yield_pct: Option<Decimal>,
    pub reported_annualized_recurring_yield_pct: Option<Decimal>,
}

#[pymethods]
impl PyFiiDreVerificationInput {
    #[new]
    #[allow(clippy::too_many_arguments)]
    #[pyo3(signature = (
        *,
        shares_outstanding,
        recurring_revenues_brl,
        recurring_expenses_brl,
        non_recurring_net_result_brl,
        reserve_movement_brl,
        headline_distribution_per_share_brl,
        reported_total_net_result_brl = None,
        reported_total_net_result_per_share_brl = None,
        headline_distribution_total_brl = None,
        effective_share_price_brl = None,
        nav_per_share_brl = None,
        reported_monthly_headline_yield_pct = None,
        reported_annualized_headline_yield_pct = None,
        reported_monthly_recurring_yield_pct = None,
        reported_annualized_recurring_yield_pct = None,
    ))]
    fn new(
        shares_outstanding: Decimal,
        recurring_revenues_brl: Decimal,
        recurring_expenses_brl: Decimal,
        non_recurring_net_result_brl: Decimal,
        reserve_movement_brl: Decimal,
        headline_distribution_per_share_brl: Decimal,
        reported_total_net_result_brl: Option<Decimal>,
        reported_total_net_result_per_share_brl: Option<Decimal>,
        headline_distribution_total_brl: Option<Decimal>,
        effective_share_price_brl: Option<Decimal>,
        nav_per_share_brl: Option<Decimal>,
        reported_monthly_headline_yield_pct: Option<Decimal>,
        reported_annualized_headline_yield_pct: Option<Decimal>,
        reported_monthly_recurring_yield_pct: Option<Decimal>,
        reported_annualized_recurring_yield_pct: Option<Decimal>,
    ) -> Self {
        Self {
            shares_outstanding,
            recurring_revenues_brl,
            recurring_expenses_brl,
            non_recurring_net_result_brl,
            reserve_movement_brl,
            reported_total_net_result_brl,
            reported_total_net_result_per_share_brl,
            headline_distribution_total_brl,
            headline_distribution_per_share_brl,
            effective_share_price_brl,
            nav_per_share_brl,
            reported_monthly_headline_yield_pct,
            reported_annualized_headline_yield_pct,
            reported_monthly_recurring_yield_pct,
            reported_annualized_recurring_yield_pct,
        }
    }
}

impl From<&PyFiiDreVerificationInput> for FiiDreVerificationInput {
    fn from(value: &PyFiiDreVerificationInput) -> Self {
        Self {
            shares_outstanding: value.shares_outstanding,
            recurring_revenues_brl: value.recurring_revenues_brl,
            recurring_expenses_brl: value.recurring_expenses_brl,
            non_recurring_net_result_brl: value.non_recurring_net_result_brl,
            reserve_movement_brl: value.reserve_movement_brl,
            reported_total_net_result_brl: value.reported_total_net_result_brl,
            reported_total_net_result_per_share_brl: value.reported_total_net_result_per_share_brl,
            headline_distribution_total_brl: value.headline_distribution_total_brl,
            headline_distribution_per_share_brl: value.headline_distribution_per_share_brl,
            effective_share_price_brl: value.effective_share_price_brl,
            nav_per_share_brl: value.nav_per_share_brl,
            reported_monthly_headline_yield_pct: value.reported_monthly_headline_yield_pct,
            reported_annualized_headline_yield_pct: value.reported_annualized_headline_yield_pct,
            reported_monthly_recurring_yield_pct: value.reported_monthly_recurring_yield_pct,
            reported_annualized_recurring_yield_pct: value.reported_annualized_recurring_yield_pct,
        }
    }
}

/// Python-visible result container returned by `verify_fii_recurring_yield`.
#[pyclass(frozen, get_all)]
#[derive(Debug, Clone)]
pub struct PyFiiYieldVerificationResult {
    pub recurring_result_brl: Decimal,
    pub computed_total_net_result_brl: Decimal,
    pub recurring_result_per_share_brl: Decimal,
    pub non_recurring_result_per_share_brl: Decimal,
    pub reserve_movement_per_share_brl: Decimal,
    pub computed_total_net_result_per_share_brl: Decimal,
    pub implied_distribution_per_share_brl: Decimal,
    pub net_result_per_share_delta_brl: Option<Decimal>,
    pub distribution_per_share_delta_brl: Decimal,
    pub distribution_coverage_ratio: Option<Decimal>,
    pub p_vp_ratio: Option<Decimal>,
    pub monthly_recurring_yield_pct: Option<Decimal>,
    pub simple_annualized_recurring_yield_pct: Option<Decimal>,
    pub compound_annualized_recurring_yield_pct: Option<Decimal>,
    pub monthly_headline_yield_pct: Option<Decimal>,
    pub simple_annualized_headline_yield_pct: Option<Decimal>,
    pub compound_annualized_headline_yield_pct: Option<Decimal>,
    pub non_recurring_yield_spread_pct: Option<Decimal>,
    pub dre_arithmetic_status: &'static str,
    pub yield_verification_status: &'static str,
    pub annualized_recurring_match: &'static str,
    pub annualized_headline_match: &'static str,
    pub calculation_hash: String,
}

impl From<FiiYieldVerificationResult> for PyFiiYieldVerificationResult {
    fn from(value: FiiYieldVerificationResult) -> Self {
        Self {
            recurring_result_brl: value.recurring_result_brl,
            computed_total_net_result_brl: value.computed_total_net_result_brl,
            recurring_result_per_share_brl: value.recurring_result_per_share_brl,
            non_recurring_result_per_share_brl: value.non_recurring_result_per_share_brl,
            reserve_movement_per_share_brl: value.reserve_movement_per_share_brl,
            computed_total_net_result_per_share_brl: value.computed_total_net_result_per_share_brl,
            implied_distribution_per_share_brl: value.implied_distribution_per_share_brl,
            net_result_per_share_delta_brl: value.net_result_per_share_delta_brl,
            distribution_per_share_delta_brl: value.distribution_per_share_delta_brl,
            distribution_coverage_ratio: value.distribution_coverage_ratio,
            p_vp_ratio: value.p_vp_ratio,
            monthly_recurring_yield_pct: value.monthly_recurring_yield_pct,
            simple_annualized_recurring_yield_pct: value.simple_annualized_recurring_yield_pct,
            compound_annualized_recurring_yield_pct: value.compound_annualized_recurring_yield_pct,
            monthly_headline_yield_pct: value.monthly_headline_yield_pct,
            simple_annualized_headline_yield_pct: value.simple_annualized_headline_yield_pct,
            compound_annualized_headline_yield_pct: value.compound_annualized_headline_yield_pct,
            non_recurring_yield_spread_pct: value.non_recurring_yield_spread_pct,
            dre_arithmetic_status: value.dre_arithmetic_status.as_str(),
            yield_verification_status: value.yield_verification_status.as_str(),
            annualized_recurring_match: value.annualized_recurring_match.as_str(),
            annualized_headline_match: value.annualized_headline_match.as_str(),
            calculation_hash: value.calculation_hash,
        }
    }
}

fn map_engine_error(error: &EngineError) -> PyErr {
    PyValueError::new_err(error.to_string())
}

/// Returns the compiled Rust financial engine version string.
#[pyfunction]
#[must_use]
fn engine_version() -> &'static str {
    ENGINE_VERSION
}

/// Computes annualized gross and after-tax net yield in percentage points using `rust_decimal`.
#[pyfunction]
fn compute_net_yield_pct(
    principal: Decimal,
    annual_gross_income: Decimal,
    tax_pct: Decimal,
) -> PyResult<PyNetYieldResult> {
    salomon_engine::compute_net_yield_pct(principal, annual_gross_income, tax_pct)
        .map(PyNetYieldResult::from)
        .map_err(|error| map_engine_error(&error))
}

/// Reconciles FII cash-DRE totals and verifies recurring yield using `rust_decimal`.
#[pyfunction]
fn verify_fii_recurring_yield(
    input: &PyFiiDreVerificationInput,
) -> PyResult<PyFiiYieldVerificationResult> {
    let rust_input = FiiDreVerificationInput::from(input);
    salomon_engine::verify_fii_recurring_yield(&rust_input)
        .map(PyFiiYieldVerificationResult::from)
        .map_err(|error| map_engine_error(&error))
}

/// Runs direct Brazilian real estate underwriting with Matched Cash-Flow Parity via lossless
/// string-serialized `rust_decimal` JSON.
#[pyfunction]
fn underwrite_br_real_estate_json(input_json: &str) -> PyResult<String> {
    let rust_input: salomon_engine::RealEstateUnderwritingInput = serde_json::from_str(input_json)
        .map_err(|error| {
            PyValueError::new_err(format!("invalid underwriting input JSON: {error}"))
        })?;
    let result = salomon_engine::underwrite_br_real_estate(&rust_input)
        .map_err(|error| map_engine_error(&error))?;
    serde_json::to_string(&result).map_err(|error| {
        PyValueError::new_err(format!("failed to serialize underwriting result: {error}"))
    })
}

#[pymodule(name = "_core")]
fn core_module(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<PyNetYieldResult>()?;
    m.add_class::<PyFiiDreVerificationInput>()?;
    m.add_class::<PyFiiYieldVerificationResult>()?;
    m.add_function(wrap_pyfunction!(engine_version, m)?)?;
    m.add_function(wrap_pyfunction!(compute_net_yield_pct, m)?)?;
    m.add_function(wrap_pyfunction!(verify_fii_recurring_yield, m)?)?;
    m.add_function(wrap_pyfunction!(underwrite_br_real_estate_json, m)?)?;
    Ok(())
}
