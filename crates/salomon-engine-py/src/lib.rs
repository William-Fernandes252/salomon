#![allow(unsafe_code)] // PyO3 proc-macros emit FFI boundary glue.

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rust_decimal::Decimal;
use salomon_engine::{ENGINE_VERSION, EngineError, NetYieldResult};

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

#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<PyNetYieldResult>()?;
    m.add_function(wrap_pyfunction!(engine_version, m)?)?;
    m.add_function(wrap_pyfunction!(compute_net_yield_pct, m)?)?;
    Ok(())
}
