---
status: accepted
---

# Three-Tier Capability Packaging Boundaries

Agent capabilities are partitioned across three explicit boundaries to prevent context bloat, stay within Anthropic's strict tool grammar limits (`<= 20` strict tools per request), and isolate upstream third-party failures:

1. **In-Process SDK MCP Tools (`create_sdk_mcp_server`)**: Deterministic Rust-backed financial calculations and typed read-only portfolio ledger queries executing inside the backend process.
2. **External MCP Server Fleet (5 Streamable HTTP servers, MCP Spec `2026-07-28`)**: Standalone adapters (`edgartools-mcp`, `cvm-bcb-mcp`, `b3-quotes-mcp`, `us-quotes-mcp`, `fred-mcp`; `rentcast-mcp` deferred to Phase 2+) encapsulating upstream rate limits, auth, and caching.
3. **Agent Skills (`skills/*/SKILL.md`)**: Progressive-disclosure domain procedures loaded into subagent context only when matched to query intent.

## Considered Options

- **All external connectors as internal Python modules**: Fewer deployable artifacts initially, but loses process/credential fault isolation per upstream data provider and diverges from CCDV-F v1.1 MCP architecture.
- **All capabilities (including math) as external MCP servers**: Uniform transport, but moves pure deterministic math out-of-process and adds serialization latency on every sensitivity calculation.

## Consequences

- `apps/api` connects to external MCP servers over stateless Streamable HTTP (`2026-07-28`) in container deployments (grouped under an optional `mcp` Compose profile locally and deployable as lightweight tasks/sidecars on lean AWS).
- Sovereign fixed-income benchmarks (Tesouro Direto / Selic / CDI / IPCA) are served through `cvm-bcb-mcp`, and US Treasury curves through `fred-mcp`.
