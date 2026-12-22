# Salomon unified developer & CI task runner (https://github.com/casey/just)
set shell := ["bash", "-euo", "pipefail", "-c"]

default:
    @just --list

# Install / synchronize all locked dependencies across Rust, Python 3.15, and Web
bootstrap:
    uv sync --all-packages
    pnpm install

# Run the complete Tier 1 verification suite (same checks enforced in CI)
check: rust-check py-check web-check compose-check

# Format all source files in place
fmt:
    cargo fmt --all
    uv run ruff format .
    uv run ruff check --fix .
    pnpm format

# --- Rust (salomon-engine + PyO3 bindings) ---

rust-fmt:
    cargo fmt --all -- --check

rust-lint:
    cargo clippy --workspace --all-targets --locked -- -D warnings

rust-test:
    cargo test --workspace --locked

rust-check: rust-fmt rust-lint rust-test

# --- Python 3.15 (uv workspace + PyO3 extension) ---

py-lint:
    uv run ruff check .
    uv run ruff format --check .

py-typecheck:
    uv run ty check

py-test:
    uv run pytest

py-check: py-lint py-typecheck py-test

# --- Web (React 19 + TypeScript + Vite + Biome + Vitest) ---

web-lint:
    pnpm lint

web-typecheck:
    pnpm typecheck

web-test:
    pnpm test

web-build:
    pnpm build

web-check: web-lint web-typecheck web-test web-build

# --- OpenAPI Contract Codegen (FastAPI -> apps/web TypeScript types) ---

api-types:
    uv run python -m salomon_api.export_openapi apps/web/src/api/openapi.json
    pnpm api:types

# --- Docker Compose & Local Infrastructure ---

compose-check:
    docker compose config --quiet
    docker compose --profile app config --quiet
    docker compose --profile mcp config --quiet
    docker compose --profile observability config --quiet

infra-up:
    docker compose up -d

infra-down:
    docker compose down

# --- Local Dev Servers ---

dev-api:
    uv run uvicorn salomon_api.main:app --reload --host 127.0.0.1 --port 8000

dev-worker:
    uv run salomon-worker --once

dev-web:
    pnpm dev

db-upgrade:
    cd apps/api && uv run alembic upgrade head

audit-fii pdf *args:
    uv run python -m salomon_api.cli.audit_fii "{{pdf}}" {{args}}

underwrite-real-estate *args:
    uv run python -m salomon_api.cli.underwrite_real_estate {{args}}

# --- Dependency Security Audits ---

# Ignore unfixed transitive pillow 13.0.0 CVE-2026-137940 (GHSA-rr9w-vmjp-9cg9, PIL.ImageMath
# INT32_MIN / -1 DoS on 32-bit TIFFs; unreachable in Salomon, fix_versions=[]). Remove once
# a patched Pillow release clears the 7-day cooldown.
audit-python:
    uv run pip-audit --skip-editable --ignore-vuln CVE-2026-137940

audit-web:
    pnpm audit --audit-level=high

audit: audit-python audit-web
