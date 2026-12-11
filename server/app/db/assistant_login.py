"""Give the assistant's database login its password (BACKEND_PLAN.md §4d). Safe to run again.

    docker compose run --rm api python -m app.db.assistant_login

The migration creates the role terralink_assistant without a password, so none is kept in the repository. This reads
ASSISTANT_DB_PASSWORD from server/.env and sets it, connecting as the database owner (DATABASE_URL)."""

import asyncio
import sys

import asyncpg

from app.core.config import get_settings

ROLE = "terralink_assistant"
MIN_LENGTH = 16


async def set_password(owner_url: str, password: str) -> None:
    if len(password) < MIN_LENGTH:
        raise ValueError(f"ASSISTANT_DB_PASSWORD needs at least {MIN_LENGTH} characters: openssl rand -hex 24")
    connection = await asyncpg.connect(owner_url)
    try:
        # ALTER ROLE takes no query parameters, so Postgres quotes the password itself with format(%L).
        statement = await connection.fetchval(
            f"select format('alter role {ROLE} login password %L', $1::text)", password
        )
        await connection.execute(statement)
    finally:
        await connection.close()


def main() -> int:
    settings = get_settings()
    try:
        asyncio.run(set_password(settings.database_url, settings.assistant_db_password))
    except ValueError as problem:
        print(problem, file=sys.stderr)
        return 1
    print(f"The {ROLE} login is ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
