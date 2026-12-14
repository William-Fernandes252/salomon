# Salomon — Agent Instructions

**Axiom:** *Models reason, Rust computes, hooks enforce guardrails, and CI verifies.*

Salomon is an open-core (MIT core + proprietary `ee/`) multi-asset investment research and underwriting workbench designed to run identically as a hosted multi-tenant SaaS (`SALOMON_DEPLOYMENT_MODE=saas`) or self-hosted via Docker Compose (`self_hosted`).

Before making architectural or domain changes, read:
- [`GLOSSARY.md`](./GLOSSARY.md) — canonical domain vocabulary (use these exact terms; avoid listed synonyms)
- [`docs/c4-architecture-document.md`](./docs/c4-architecture-document.md) — v2.0 C4 baseline architecture
- [`docs/adr/`](./docs/adr/) — accepted hard-to-reverse architectural decisions
- [`docs/agents/coding-standards.md`](./docs/agents/coding-standards.md) — stack rules, unit conventions, and dependency security policy

## Repository Map

- `crates/salomon-engine/` — pure Rust (`edition = 2024`, `rust_decimal`) stateless financial math (zero Python deps, `float_arithmetic` denied)
- `crates/salomon-engine-py/` — thin PyO3 `0.30` + maturin (`abi3t-py315`) bridge + `.pyi` stubs checked by `ty`
- `packages/core/` — shared Pydantic domain models, SOLID `Protocol` ports (`DocumentParser`, `DocumentStore`, `AuthProvider`, `CredentialProvider`), and `SalomonSettings`
- `packages/parsing/` — pluggable `DocumentParser` adapters (`docling` MIT default behind optional `[docling]` extra)
- `apps/api/` — FastAPI gateway, SSE router, Claude Agent SDK hooks & in-process SDK MCP wiring (Python 3.15)
- `apps/worker/` — unified ETL, sole Parquet writer, and Anthropic Batches worker (`--once` / `--loop`)
- `apps/web/` — React 19 + strict TypeScript + Vite + TailwindCSS v4 + Biome + Vitest (consumes OpenAPI-generated types)
- `mcp_servers/` — 5 Streamable HTTP MCP servers (`2026-07-28` spec): `edgartools-mcp`, `cvm-bcb-mcp`, `b3-quotes-mcp`, `us-quotes-mcp`, `fred-mcp`
- `ee/` — proprietary SaaS/enterprise adapters (billing, metered quotas, KMS BYOK, SSO/SAML). **Never statically imported by MIT packages** (enforced by Ruff `TID251`).
- `skills/` — runtime progressive-disclosure domain `SKILL.md` modules
- `evals/` — stratified 50-case Golden Set harness

## Standard Commands (`justfile`)

Always run verification before concluding a task:

```bash
just check        # Run all Tier 1 gates: Rust, Python 3.15, Web, and Docker Compose
just rust-check   # cargo fmt --check, clippy -D warnings, cargo test
just py-check     # ruff check, ruff format --check, ty check, pytest
just web-check    # biome check, tsc --noEmit, vitest run, vite build
just api-types    # Regenerate apps/web/src/api/openapi.json and schema.d.ts after API schema edits
just audit        # Run pip-audit and pnpm audit
```

## Key Invariants

- Never implement financial calculations in Python floats or LLM prompts; put pure math in `crates/salomon-engine` (`rust_decimal`).
- `*_pct` is always `0–100` percentage points; `*_ratio` / `*_rate` is always `0–1`.
- Keep all private PostgreSQL tables scoped by `workspace_id` with Row-Level Security; store public regulatory filings & Parquet under `public/` and Private Documents under `workspaces/{workspace_id}/`.
- Never read, edit, or commit `.env` or secret files (enforced in [`.claude/settings.json`](./.claude/settings.json)).
- Always keep `uv.lock`, `Cargo.lock`, and `pnpm-lock.yaml` in sync when changing dependencies.

## Agent skills

### Issue tracker

Issues and specs are tracked in GitHub Issues (`William-Fernandes252/salomon`) via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default triage label vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout (`GLOSSARY.md` and `docs/adr/` at the repo root). See `docs/agents/domain.md`.
