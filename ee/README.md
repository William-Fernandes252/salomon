# Salomon Enterprise Extensions (`ee/`)

This directory holds proprietary SaaS and enterprise adapters excluded from the root MIT license (see [ee/LICENSE](./LICENSE) and [ADR-0005](../docs/adr/0005-open-core-mit-and-ee-boundary.md)).

## Scope of `ee/`

- Subscription billing, Stripe integration, and `plan_tier` enforcement
- Dynamic per-plan metered token and USD quotas
- AWS KMS envelope-encrypted BYOK (`CredentialProvider` adapter) and key rotation
- Enterprise SSO/SAML & SCIM provisioning (`AuthProvider` adapter)
- Centralized multi-tenant admin and compliance audit exports

## Architectural Boundary

- MIT packages (`apps/`, `packages/`, `crates/`, `mcp_servers/`, `evals/`) **must never statically import from `ee/`** — enforced in Tier 1 CI via Ruff `TID251`.
- Adapters in `ee/` implement narrow `Protocol` ports from `packages/core/src/salomon_core/ports.py` and register dynamically only when `SALOMON_EDITION=ee`.
