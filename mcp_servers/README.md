# External MCP Server Fleet

Five standalone Model Context Protocol servers implementing **MCP Spec `2026-07-28`** over stateless **Streamable HTTP** (see [ADR-0007](../docs/adr/0007-capability-packaging-boundaries.md)).

| Server | Upstream Provider | Primary Domain |
| :--- | :--- | :--- |
| [edgartools-mcp](./edgartools-mcp/README.md) | SEC EDGAR | US 10-K, 10-Q, 8-K filings & XBRL facts |
| [cvm-bcb-mcp](./cvm-bcb-mcp/README.md) | CVM Dados Abertos, Fundos.NET, BCB SGS | BR DFP/ITR, FII reports, Selic/CDI/IPCA/PTAX, Tesouro curves |
| [b3-quotes-mcp](./b3-quotes-mcp/README.md) | Brapi / Bolsai | B3 equity & FII EOD prices, splits, dividends |
| [us-quotes-mcp](./us-quotes-mcp/README.md) | Tiingo / Massive | US equity EOD OHLCV & corporate actions |
| [fred-mcp](./fred-mcp/README.md) | St. Louis FRED / ALFRED | US macro series, US Treasury curves & vintage data |

*Note: `rentcast-mcp` (US physical real estate comps) is intentionally deferred to Phase 2+.*

All responses returned by external MCP servers are wrapped by `apps/api`'s `PostToolUse` guardrail hook in an `untrusted_external_data` JSON envelope before entering agent reasoning context.
