# `fred-mcp`

External MCP server (Spec `2026-07-28`, Streamable HTTP) serving St. Louis FRED / ALFRED macroeconomic indicators and US Treasury yield curves.

- **Anti-look-ahead invariant:** Always query ALFRED vintage dates (`vintage_date <= as_of_date`) for historical analyses and backtests.
- **Planned tools:** `get_fred_series`, `get_alfred_vintage_series`, `get_us_treasury_curve`.
