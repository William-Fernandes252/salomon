"""Async SQLAlchemy engine and Workspace-RLS session management."""

from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from salomon_api.storage.models import WorkspaceRow


def create_session_factory(
    database_url: str,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Creates an async SQLAlchemy engine and session factory."""
    engine = create_async_engine(database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    return engine, factory


async def provision_workspace(
    session_factory: async_sessionmaker[AsyncSession],
    workspace_id: str,
    *,
    name: str = "Workspace",
) -> None:
    """Idempotently registers a Workspace using the schema-owner connection (not `salomon_app`).

    Workspace provisioning is an administrative operation (self-hosted bootstrap or SaaS sign-up),
    never part of a Member request. `workspaces` is `FORCE ROW LEVEL SECURITY`, so even the owner
    must declare the target Workspace through `app.current_workspace_id`; this works for superuser
    and non-superuser owners alike. `salomon_app` itself only holds `SELECT` on `workspaces`.
    """
    normalized_ws_id = str(uuid.UUID(workspace_id))
    async with session_factory() as session:
        async with session.begin():
            await session.execute(
                text("SELECT set_config('app.current_workspace_id', :ws_id, true)"),
                {"ws_id": normalized_ws_id},
            )
            stmt = (
                pg_insert(WorkspaceRow)
                .values(
                    workspace_id=uuid.UUID(normalized_ws_id),
                    name=name,
                    created_at=datetime.now(UTC),
                )
                .on_conflict_do_nothing(index_elements=["workspace_id"])
            )
            await session.execute(stmt)


@asynccontextmanager
async def workspace_session(
    session_factory: async_sessionmaker[AsyncSession],
    workspace_id: str,
) -> AsyncGenerator[AsyncSession]:
    """Opens a transaction running under non-superuser `salomon_app` scoped by RLS."""
    normalized_ws_id = str(uuid.UUID(workspace_id))
    async with session_factory() as session:
        async with session.begin():
            await session.execute(text("SET LOCAL ROLE salomon_app"))
            await session.execute(
                text("SELECT set_config('app.current_workspace_id', :ws_id, true)"),
                {"ws_id": normalized_ws_id},
            )
            yield session
