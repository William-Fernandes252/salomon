# Salomon

Open-core multi-asset investment research and underwriting workbench spanning US and Brazilian equities, Brazilian FIIs, direct Brazilian physical real estate, and fixed income — designed to run identically as a hosted multi-tenant SaaS or self-hosted via Docker Compose.

> **Axiom:** *Models reason, Rust computes, hooks enforce guardrails, and CI verifies.*

## Architecture & Documentation

- [C4 Architecture Design Document (v2.0)](./docs/c4-architecture-document.md)
- [Domain Glossary](./GLOSSARY.md)
- [Architecture Decision Records (`docs/adr/`)](./docs/adr/)
- [Agent Governance & Coding Standards](./AGENTS.md)

## Quickstart (Local Development)

Prerequisites: **Rust** (`>= 1.90`), **Python 3.15** + [`uv`](https://docs.astral.sh/uv/), **Node 26** + [`pnpm`](https://pnpm.io/) `11`, **Docker**, and optionally [`just`](https://github.com/casey/just).

```bash
cp .env.example .env

# Start core local services (PostgreSQL 16, Valkey 8, RustFS 1.0)
docker compose up -d

# Sync locked Python 3.15 workspace (compiles Rust PyO3 extension) & JS dependencies
uv sync --all-packages
pnpm install

# Run full Tier 1 verification (Rust, Python, Web, Docker Compose)
just check

# Run local dev servers (in separate terminals)
just dev-api      # FastAPI on http://127.0.0.1:8000
just dev-web      # Vite SPA on http://localhost:5173
just dev-worker   # One-shot worker pass
```

Optional Docker Compose profiles:
- `docker compose --profile app up --build` — run containerized `api`, `worker`, and `web`
- `docker compose --profile observability up -d` — start local LangFuse (`:3000`) and Grafana (`:3001`)

## Open-Core Licensing

Everything outside [`ee/`](./ee/) is licensed under the [MIT License](./LICENSE). Files inside [`ee/`](./ee/) are proprietary enterprise/SaaS extensions governed by [ee/LICENSE](./ee/LICENSE). MIT packages are statically prevented from importing `ee/` in CI.
