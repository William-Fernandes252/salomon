# syntax=docker/dockerfile:1

FROM python:3.15-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /uvx /usr/local/bin/

WORKDIR /app
COPY .python-version pyproject.toml uv.lock ./
COPY apps/api/pyproject.toml ./apps/api/pyproject.toml
COPY apps/worker ./apps/worker
COPY packages/core ./packages/core
COPY packages/market_data ./packages/market_data
COPY packages/parsing ./packages/parsing
COPY mcp_servers/cvm-bcb-mcp/pyproject.toml ./mcp_servers/cvm-bcb-mcp/pyproject.toml
COPY mcp_servers/b3-quotes-mcp/pyproject.toml ./mcp_servers/b3-quotes-mcp/pyproject.toml
COPY crates/salomon-engine-py/pyproject.toml ./crates/salomon-engine-py/pyproject.toml

RUN uv sync --locked --no-dev --package salomon-worker

FROM python:3.15-slim AS runtime

RUN useradd --create-home --uid 10001 salomon
WORKDIR /app

COPY --from=builder --chown=salomon:salomon /app/.venv /app/.venv
COPY --from=builder --chown=salomon:salomon /app/apps/worker/src /app/apps/worker/src
COPY --from=builder --chown=salomon:salomon /app/packages/core/src /app/packages/core/src
COPY --from=builder --chown=salomon:salomon /app/packages/market_data/src /app/packages/market_data/src
COPY --from=builder --chown=salomon:salomon /app/packages/parsing/src /app/packages/parsing/src

ENV PATH="/app/.venv/bin:${PATH}"
USER salomon

CMD ["salomon-worker", "--loop"]
