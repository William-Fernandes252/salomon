# `edgartools-mcp`

External MCP server (Spec `2026-07-28`, Streamable HTTP) wrapping SEC EDGAR regulatory filings and XBRL facts.

- **Rate limit:** Strictly <= 10 requests/second enforced via Valkey 8 token bucket.
- **Required header:** Custom SEC-compliant `User-Agent` from environment config.
- **Anti-look-ahead invariant:** All historical filing queries filter strictly by `filing_date <= as_of_date`.
- **Planned tools:** `search_sec_filings`, `fetch_filing_text`, `get_xbrl_company_facts`.
