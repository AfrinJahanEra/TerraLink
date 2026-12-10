"""The Postgres connection pool. The API and the worker use a role that bypasses row security (BACKEND_PLAN.md §1)."""

import json

import asyncpg

from app.core.config import Settings


async def _prepare_connection(connection: asyncpg.Connection) -> None:
    # jsonb columns come back as Python dicts and lists, and dicts go in as jsonb.
    await connection.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")
    await connection.set_type_codec("json", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")


async def create_pool(settings: Settings, *, min_size: int = 1, max_size: int = 10) -> asyncpg.Pool:
    return await asyncpg.create_pool(
        settings.database_url, min_size=min_size, max_size=max_size, init=_prepare_connection, command_timeout=30
    )
