# Coding Standards & Agent Guardrails

Detailed conventions referenced from [`AGENTS.md`](../../AGENTS.md). Follow these rules across all pull requests and agent sessions.

## 1. Non-Negotiable Domain & Safety Invariants

- **Domain language:** Use canonical terms from [`GLOSSARY.md`](../../GLOSSARY.md) (`Workspace`, `Member`, `Portfolio`, `Asset`, `Holding`, `Ledger Entry`, `Public Filing`, `Private Document`, `Citation Anchor`, `Grounded Metric`, `Investment Thesis`, `Invalidation Trigger`, `IC Memo`, `Opportunity-Cost Comparison`). Never invent advisory names (`recommendation`, `rating`, `bullish_watchlist`); use neutral `thesis_signal`.
- **Zero LLM arithmetic & zero binary floats in financial math:** All financial calculations live in `crates/salomon-engine` using `rust_decimal::Decimal`. Clippy denies `float_arithmetic`, `unwrap_used`, `expect_used`, and `panic` across the Rust workspace.
- **Numeric unit convention:**
  - `*_pct` fields and parameters are always **percentage points in `[0, 100]`** (e.g., `Decimal("15")` = 15%).
  - `*_ratio` and `*_rate` fields are always **decimal fractions in `[0, 1]`** (e.g., `Decimal("0.15")` = 15%).
- **Always-multi-tenant RLS parity:** Every private PostgreSQL table must carry `workspace_id` and enforce Row-Level Security. Never branch application logic on `if deployment_mode == "saas":` when an infrastructure port (`AuthProvider`, `CredentialProvider`, `DocumentStore`, `DocumentParser`) belongs there instead.
- **Open-core boundary (ADR-0005):** MIT code (`apps/`, `packages/`, `crates/`, `mcp_servers/`, `evals/`) must never statically import from `ee/`. Ruff rule `TID251` enforces this in CI.
- **Anthropic API `v2026-10-21` hygiene:**
  - Never pass `temperature`, `top_p`, or `top_k` (triggers HTTP 400).
  - Never combine `citations.enabled=true` and `output_config.format` in a single request (use the 2-phase pipeline).
  - Never attach non-empty `citations` to user text blocks or `document` blocks to assistant messages.
  - Keep model IDs externalized via `SalomonSettings` environment variables.

## 2. Per-Stack Conventions

### Rust (`crates/salomon-engine`, `crates/salomon-engine-py`)
- Pure business math goes in `crates/salomon-engine` with zero Python dependencies and thorough `cargo test` coverage.
- Keep `crates/salomon-engine-py` strictly a thin PyO3 FFI shim. Whenever an exported function or class changes, update `crates/salomon-engine-py/python/salomon_engine_py/_core.pyi` in the same commit and verify with `uv run ty check`.
- Use `rust_decimal::Decimal` across the Python↔Rust boundary (`pyo3` `rust_decimal` feature).

### Python 3.15 (`apps/api`, `apps/worker`, `packages/core`, `packages/parsing`)
- Place shared models and `Protocol` ports in `packages/core`; keep adapters isolated in dedicated packages (`packages/parsing`, `ee/`).
- Keep optional heavy dependencies (e.g., `docling`) in `[project.optional-dependencies]` so default `uv sync` and Tier 1 CI stay fast.
- Export API schema changes with `just api-types` so `apps/web/src/api/openapi.json` and `schema.d.ts` never drift.

### Web (`apps/web`)
- Strict TypeScript (`strict: true`, `noUncheckedIndexedAccess: true`, Biome `noExplicitAny: error`).
- Consume backend types exclusively from `src/api/schema.d.ts` generated via `openapi-typescript`.
- Never hardcode secrets or upstream provider API keys in client code.

## 3. Dependency Management & Security

- **Lockfiles are mandatory:** Commit `uv.lock`, `Cargo.lock`, and `pnpm-lock.yaml`. CI always installs with `--locked` / `--frozen-lockfile`.
- **Bounded ranges in manifests:** Use upper-bounded semver ranges (`>=X,<Y` / caret ranges) in workspace `pyproject.toml`, `Cargo.toml`, and `package.json`—avoid `*` wildcards and avoid `==` exact pins in internal library packages.
- **7-day supply-chain cooldown:** Aligned across `[tool.uv] exclude-newer = "7 days"`, `pnpm-workspace.yaml` (`minimumReleaseAge: 10080`), and `.github/dependabot.yml`. For urgent CVE patches trapped in the cooldown window, override only the affected package:
  ```bash
  uv lock --upgrade-package=<pkg> --exclude-newer-package=<pkg>="0 days"
  ```
- **Run security audits before merging dependency upgrades:** `just audit` (`pip-audit`, `pnpm audit`) plus RustSec in CI.
