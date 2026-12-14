---
status: accepted
---

# Open-Core MIT and Proprietary Enterprise Boundary

Salomon uses an open-core repository model: all core runtime code (`apps/`, `packages/`, `crates/`, `mcp_servers/`, `skills/`, `evals/`) is MIT-licensed, while SaaS-commercial and enterprise-only extensions (subscription billing and `plan_tier` enforcement, dynamic per-plan metered quotas, AWS KMS envelope-encrypted BYOK with key rotation, enterprise SSO/SAML/SCIM, and centralized multi-tenant compliance exports) reside strictly inside `ee/` under a proprietary license. MIT packages may never statically import `ee/`; enterprise adapters register dynamically against `packages/core` ports only when `SALOMON_EDITION=ee`.

## Considered Options

- **Pure MIT everywhere**: Lowest adoption friction, but allows third parties to commercialize an identical hosted SaaS without contributing back.
- **Full AGPL-3.0**: Protects hosted modifications via network copyleft, but creates procurement friction for enterprise users and complicates permissive library reuse.
- **Stricter open-core (moving multi-workspace and standard OIDC into `ee/`)**: Maximizes commercial surface area, but prevents self-hosters from running standard OIDC (Authentik/Keycloak) and fractures RLS testability in the MIT core.

## Consequences

- `ruff` (`flake8-tidy-imports.banned-api`) enforces in Tier 1 CI that no MIT package imports `ee`, preventing coding agents from accidentally introducing proprietary coupling into the open-source core.
- Every commercial capability must be expressed as a clean port in `packages/core` with a working MIT default adapter so self-hosted builds operate completely standalone.
