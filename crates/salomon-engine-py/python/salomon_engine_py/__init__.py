"""In-process Python interface to Salomon's Rust deterministic financial engine."""

from salomon_engine_py._core import (
    PyFiiDreVerificationInput,
    PyFiiYieldVerificationResult,
    PyNetYieldResult,
    compute_net_yield_pct,
    engine_version,
    underwrite_br_real_estate_json,
    verify_fii_recurring_yield,
)

__all__ = [
    "PyFiiDreVerificationInput",
    "PyFiiYieldVerificationResult",
    "PyNetYieldResult",
    "compute_net_yield_pct",
    "engine_version",
    "underwrite_br_real_estate_json",
    "verify_fii_recurring_yield",
]
