---
status: accepted
---

# Always-Multi-Tenant Workspace Model with Postgres RLS

Salomon supports both hosted multi-tenant SaaS and single-node self-hosting from a single codebase by scoping every private table (`portfolios`, `ledger_entries`, `investment_theses`, `ic_memos`, `private_documents`, `agent_runs_audit`) to `workspace_id` enforced by PostgreSQL Row-Level Security (RLS), while storing public regulatory filings, market quotes, macro curves, and FipeZAP indices in a shared global corpus. Self-hosted deployments run the exact same schema and RLS policies with one bootstrapped default `Workspace` (`SALOMON_DEPLOYMENT_MODE=self_hosted`), and environment-specific concerns sit behind `AuthProvider` (OIDC/JWT + `local_single_user`) and `CredentialProvider` (platform-managed keys with quotas + optional envelope-encrypted BYOK, or operator env-var key) ports.

## Considered Options

- **Separate single-tenant vs. multi-tenant code paths**: Avoids `workspace_id` columns for self-hosters, but breeds `if is_saas:` branching bugs and makes SaaS isolation untestable locally.
- **Database-per-tenant**: Strongest physical isolation, but complicates connection pooling, migrations, and lean single-AZ AWS operations.
- **User-scoped rows without a Workspace entity**: Simpler initially, but forces a breaking schema rewrite to support shared family-office or team spaces.

## Consequences

- Tenant isolation is exercised continuously in local development and Tier 1 CI tests.
- Object storage isolates prefixes cleanly: `public/` for deduplicated regulatory filings and Parquet datasets, and `workspaces/{workspace_id}/` for Private Documents.
- Multi-tenancy does *not* make Salomon a commercial investment advisor: all outputs remain user-parameterized research artifacts with neutral thesis signals rather than personalized recommendations.
- Requests run as the non-superuser `salomon_app` role (`SET LOCAL ROLE`) with `app.current_workspace_id` set per transaction; `salomon_app` can only `SELECT` from `workspaces`. Workspace provisioning (self-hosted bootstrap, SaaS sign-up) is an administrative operation performed over the schema-owner connection, never inside a Member request.
- `citation_anchors` are readable when `visibility = 'public'` or owned by the active Workspace, but Members may only write `workspace_private` anchors for their own Workspace. Public Filing anchors are written by the ETL worker's schema-owner connection through a dedicated policy.
