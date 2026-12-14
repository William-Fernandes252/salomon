---
status: accepted
---

# Object-Store Parquet Truth with Read-Only Embedded DuckDB

Salomon pairs PostgreSQL 16 (ACID OLTP store for workspaces, portfolios, ledger entries, theses, IC memos, citation anchors, and audit logs) with versioned Parquet datasets in S3-compatible object storage (RustFS in Docker Compose, Amazon S3 on lean AWS) queried read-only through embedded DuckDB inside the backend and MCP adapters. The unified batch ETL worker is the sole writer producing atomic Parquet snapshots, eliminating embedded DuckDB's single-writer lock across containers.

## Considered Options

- **Shared mutable DuckDB file on a local/EBS volume**: Breaks across multi-container Compose stacks and AWS ECS/Lambda boundaries due to DuckDB's exclusive writer lock.
- **PostgreSQL-only (deferring DuckDB)**: Simplifies backup and ops, but scans over multi-year CVM DFP/ITR, FII monthly history, and EOD OHLCV tables threaten the `<1s` dashboard SLA and bloat OLTP storage.
- **DuckLake (Postgres metadata catalog + Parquet)**: Adds ACID multi-writer time travel natively, but introduces an extra catalog layer before single-writer nightly Parquet snapshots prove insufficient.

## Consequences

- Identical read/write concurrency semantics in local Docker Compose, self-hosted deployments, and lean single-AZ AWS without paying for a hosted OLAP service.
- Analytical freshness follows the batch ETL cadence (nightly or on-demand snapshot publish), while transactional portfolio changes remain immediately consistent in PostgreSQL.
