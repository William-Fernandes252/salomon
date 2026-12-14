---
status: accepted
---

# Pure Rust Financial Engine via PyO3 and Maturin

All financial calculations (DCF/Reverse DCF, WACC, FII yield normalization and HHI concentration, Brazilian physical real estate SAC/PRICE amortization and net IRR/XIRR, fixed income yield and regressive tax schedules, BR/US tax and opportunity-cost standardization, and canonical calculation hashing) live in a pure, stateless Rust crate (`salomon-engine`) built on `rust_decimal` and exposed in-process to the Python backend via a thin PyO3 + maturin wrapper (`salomon-engine-py`) with checked `.pyi` stubs. LLMs are strictly barred from performing financial arithmetic in natural language.

## Considered Options

- **Pure Python (`decimal.Decimal` + NumPy/SciPy)**: Simpler single-language build, but mixes arbitrary-precision `Decimal` with binary `float64` across modules and lacks Rust's compile-time numeric and unit guarantees.
- **Standalone Rust HTTP/gRPC or MCP microservice**: Decouples Cargo and Python toolchains, but adds a network container to both self-hosted Compose and lean AWS, introduces serialization latency, and complicates in-process hook enforcement.

## Consequences

- Zero IPC overhead inside `create_sdk_mcp_server` and zero extra runtime containers for self-hosters or lean AWS deployments.
- `crates/salomon-engine` remains 100% independent of Python and directly testable with `cargo test`.
- CI and developer builds compile the PyO3 extension via `uv` + `maturin` (`abi3t-py315`), and any exported Rust signature change must keep `salomon_engine_py`'s `.pyi` stub synchronized (verified by `ty`).
- Numerical conventions are uniform across the boundary: `*_pct` fields represent percentage points (`0–100`), while `*_ratio` / `*_rate` fields represent decimal fractions (`0–1`).
