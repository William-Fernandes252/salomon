# `b3-quotes-mcp`

External MCP server (Spec `2026-07-28`, Streamable HTTP) serving Brazilian equity and FII end-of-day pricing, corporate actions, and dividend distributions via Brapi / Bolsai.

- **Caching:** Hot quotes cached in Valkey 8; historical EOD series synced to `public/parquet/market_eod_ohlcv/`.
- **Data hygiene:** Explicitly separate unadjusted price, split-adjusted price, and cash dividends/JCP to prevent double-counting total return.
- **Planned tools:** `get_b3_quote`, `get_b3_ohlcv`, `get_b3_distributions`.
