# syntax=docker/dockerfile:1

FROM python:3.15-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    CARGO_HOME=/root/.cargo \
    RUSTUP_HOME=/root/.rustup \
    PATH="/root/.cargo/bin:/root/.local/bin:${PATH}"

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        curl \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && curl -fsSL https://sh.rustup.rs | sh -s -- -y --profile minimal --default-toolchain stable

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /uvx /usr/local/bin/

WORKDIR /app
COPY .python-version pyproject.toml uv.lock Cargo.toml Cargo.lock ./
COPY apps/api ./apps/api
COPY apps/worker ./apps/worker
COPY packages/core ./packages/core
COPY packages/market_data ./packages/market_data
COPY packages/parsing ./packages/parsing
COPY mcp_servers/cvm-bcb-mcp/pyproject.toml ./mcp_servers/cvm-bcb-mcp/pyproject.toml
COPY mcp_servers/b3-quotes-mcp/pyproject.toml ./mcp_servers/b3-quotes-mcp/pyproject.toml
COPY crates ./crates

RUN uv sync --locked --no-dev --package salomon-api

FROM python:3.15-slim AS runtime

RUN useradd --create-home --uid 10001 salomon
WORKDIR /app

COPY --from=builder --chown=salomon:salomon /app/.venv /app/.venv
COPY --from=builder --chown=salomon:salomon /app/apps/api/src /app/apps/api/src
COPY --from=builder --chown=salomon:salomon /app/apps/api/alembic.ini /app/apps/api/alembic.ini
COPY --from=builder --chown=salomon:salomon /app/apps/api/migrations /app/apps/api/migrations
COPY --from=builder --chown=salomon:salomon /app/packages/core/src /app/packages/core/src
COPY --from=builder --chown=salomon:salomon /app/packages/market_data/src /app/packages/market_data/src
COPY --from=builder --chown=salomon:salomon /app/packages/parsing/src /app/packages/parsing/src

ENV PATH="/app/.venv/bin:${PATH}"
USER salomon
EXPOSE 8000

CMD ["uvicorn", "salomon_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
