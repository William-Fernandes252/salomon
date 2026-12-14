"""In-process Python interface to Salomon's Rust deterministic financial engine."""

from salomon_engine_py._core import PyNetYieldResult, compute_net_yield_pct, engine_version

__all__ = [
    "PyNetYieldResult",
    "compute_net_yield_pct",
    "engine_version",
]
