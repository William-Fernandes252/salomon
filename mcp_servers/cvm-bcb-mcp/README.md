# `cvm-bcb-mcp`

External MCP server (Spec `2026-07-28`, Streamable HTTP) wrapping CVM Dados Abertos, Fundos.NET, and Banco Central do Brasil SGS/Olinda series (including Tesouro Direto / Selic / CDI / IPCA / PTAX curves).

- **Analytical read path:** Queries versioned `public/parquet/` snapshots read-only via embedded DuckDB for historical DFP/ITR, FII monthly indicators, and FipeZAP series.
- **Upstream constraint:** BCB SGS enforces a < 10-year query window per request; paginate automatically across intervals.
- **Planned tools:** `get_cvm_financials`, `list_fii_reports`, `get_bcb_macro_series`, `get_tesouro_benchmark_curve`.
