#![forbid(unsafe_code)]
//! Pure, stateless deterministic financial calculation engine for Salomon.
//!
//! All monetary amounts and percentages use base-10 [`rust_decimal::Decimal`].
//! Floating-point arithmetic is forbidden at compile time via workspace Clippy lints.
//!
//! Unit convention:
//! - `*_pct` parameters and return values are percentage points in `[0, 100]` (e.g., `10` = 10%).
//! - `*_ratio` / `*_rate` parameters are decimal fractions in `[0, 1]` (e.g., `0.10` = 10%).

use rust_decimal::Decimal;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use thiserror::Error;

pub mod fii;
pub mod real_estate;
pub use fii::{
    AnnualizationConventionMatch, DreArithmeticStatus, FiiDreVerificationInput,
    FiiYieldVerificationResult, YieldVerificationStatus, verify_fii_recurring_yield,
};
pub use real_estate::{
    AmortizationComparisonSummary, AmortizationSystem, AnnualCashFlowRow, FiiBenchmarkInput,
    FiiYieldSource, FipeZapComparisonResult, FipeZapReferenceInput, IrrStatus, LoanIndexer,
    OpportunityCostLegResult, RealEstateUnderwritingInput, RealEstateUnderwritingResult,
    RentalTaxMode, SensitivityAxis, SensitivityCell, SensitivityGrid, underwrite_br_real_estate,
};

/// Semantic version of the Rust financial engine exposed for health checks and calculation hashes.
pub const ENGINE_VERSION: &str = env!("CARGO_PKG_VERSION");

/// Domain validation errors raised by deterministic financial calculations.
#[derive(Debug, Error, PartialEq, Eq)]
pub enum EngineError {
    /// Raised when a monetary denominator is zero or negative.
    #[error("{field} must be strictly positive, got {value}")]
    NonPositiveValue { field: &'static str, value: Decimal },

    /// Raised when a monetary amount is negative.
    #[error("{field} must be non-negative, got {value}")]
    NegativeValue { field: &'static str, value: Decimal },

    /// Raised when a `*_pct` percentage-point input falls outside `[0, 100]`.
    #[error("{field} must be within [0, 100] percentage points, got {value}")]
    PercentageOutOfRange { field: &'static str, value: Decimal },

    /// Raised when a signed percentage-point rate falls outside its allowed range `[min, max]`.
    #[error("{field} must be within [{min}, {max}] percentage points, got {value}")]
    RateOutOfRange {
        field: &'static str,
        min: Decimal,
        max: Decimal,
        value: Decimal,
    },

    /// Raised when an input parameter violates a domain invariant.
    #[error("invalid {field}: {detail}")]
    InvalidParameter { field: &'static str, detail: String },
}

/// Output of a deterministic net yield calculation with a reproducible SHA-256 audit hash.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct NetYieldResult {
    /// Annualized gross yield in percentage points (`0..=100+`).
    pub gross_yield_pct: Decimal,
    /// Annualized net yield after effective tax in percentage points.
    pub net_yield_pct: Decimal,
    /// Deterministic SHA-256 hex digest of inputs, outputs, and engine version.
    pub calculation_hash: String,
}

/// Computes annualized gross and after-tax net yield in percentage points using exact base-10 math.
///
/// # Errors
/// Returns [`EngineError`] if `principal <= 0`, `annual_gross_income < 0`, or `tax_pct` is outside
/// `[0, 100]`.
pub fn compute_net_yield_pct(
    principal: Decimal,
    annual_gross_income: Decimal,
    tax_pct: Decimal,
) -> Result<NetYieldResult, EngineError> {
    let zero = Decimal::ZERO;
    let hundred = Decimal::ONE_HUNDRED;

    if principal <= zero {
        return Err(EngineError::NonPositiveValue {
            field: "principal",
            value: principal,
        });
    }
    if annual_gross_income < zero {
        return Err(EngineError::NegativeValue {
            field: "annual_gross_income",
            value: annual_gross_income,
        });
    }
    if tax_pct < zero || tax_pct > hundred {
        return Err(EngineError::PercentageOutOfRange {
            field: "tax_pct",
            value: tax_pct,
        });
    }

    let gross_yield_pct = ((annual_gross_income / principal) * hundred).round_dp(4);
    let after_tax_factor = (hundred - tax_pct) / hundred;
    let net_yield_pct = (gross_yield_pct * after_tax_factor).round_dp(4);

    let calculation_hash = canonical_hash(&[
        ("engine_version", ENGINE_VERSION),
        ("operation", "compute_net_yield_pct"),
        ("principal", &principal.normalize().to_string()),
        (
            "annual_gross_income",
            &annual_gross_income.normalize().to_string(),
        ),
        ("tax_pct", &tax_pct.normalize().to_string()),
        ("gross_yield_pct", &gross_yield_pct.normalize().to_string()),
        ("net_yield_pct", &net_yield_pct.normalize().to_string()),
    ]);

    Ok(NetYieldResult {
        gross_yield_pct,
        net_yield_pct,
        calculation_hash,
    })
}

/// Computes a deterministic SHA-256 hex digest over ordered `(key, value)` string pairs.
#[must_use]
pub fn canonical_hash(fields: &[(&str, &str)]) -> String {
    let mut hasher = Sha256::new();
    for (key, value) in fields {
        hasher.update(key.as_bytes());
        hasher.update(b"=");
        hasher.update(value.as_bytes());
        hasher.update(b"\n");
    }
    hex::encode(hasher.finalize())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::str::FromStr;

    fn dec(input: &str) -> Decimal {
        Decimal::from_str(input).unwrap_or(Decimal::ZERO)
    }

    #[test]
    fn computes_exact_after_tax_net_yield() {
        let result = compute_net_yield_pct(dec("100000"), dec("12000"), dec("15"));
        assert!(result.is_ok());

        if let Ok(output) = result {
            assert_eq!(output.gross_yield_pct, dec("12.0000"));
            assert_eq!(output.net_yield_pct, dec("10.2000"));
            assert_eq!(output.calculation_hash.len(), 64);
        }
    }

    #[test]
    fn rejects_percentage_above_hundred() {
        let result = compute_net_yield_pct(dec("100000"), dec("12000"), dec("105"));
        assert_eq!(
            result,
            Err(EngineError::PercentageOutOfRange {
                field: "tax_pct",
                value: dec("105"),
            })
        );
    }

    #[test]
    fn rejects_non_positive_principal() {
        let result = compute_net_yield_pct(dec("0"), dec("1000"), dec("15"));
        assert_eq!(
            result,
            Err(EngineError::NonPositiveValue {
                field: "principal",
                value: dec("0"),
            })
        );
    }

    #[test]
    fn calculation_hash_is_deterministic() {
        let first = compute_net_yield_pct(dec("50000"), dec("4500"), dec("0"));
        let second = compute_net_yield_pct(dec("50000.00"), dec("4500.0"), dec("0.0"));
        assert_eq!(first, second);
    }
}
