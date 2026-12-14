# `us-quotes-mcp`

External MCP server (Spec `2026-07-28`, Streamable HTTP) serving US equity historical daily OHLCV, splits, and dividend distributions via Tiingo / Massive.

- **Caching & rate limits:** Valkey 8 TTL cache and per-provider token-bucket limits.
- **Planned tools:** `get_us_quote`, `get_us_ohlcv`, `get_us_corporate_actions`.
