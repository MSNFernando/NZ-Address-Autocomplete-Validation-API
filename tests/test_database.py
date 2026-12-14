"""The database side of running on a managed PostgreSQL: no extensions created by the app, counts in a table."""
import asyncio

import psycopg
import pytest

from app.db import engine, migrate


def test_without_pg_trgm_the_migration_says_what_an_admin_must_do(dsn):
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("DROP DATABASE IF EXISTS no_extensions")
        conn.execute("CREATE DATABASE no_extensions")
    url = dsn.rsplit("/", 1)[0] + "/no_extensions"

    async def run():
        from app.config import DatabaseSsl
        e = engine(url.replace("postgresql://", "postgresql+asyncpg://"), DatabaseSsl("disable"))
        try:
            await migrate(e)
        finally:
            await e.dispose()

    with pytest.raises(Exception) as raised:
        asyncio.run(run())
    assert "CREATE EXTENSION pg_trgm" in str(raised.value)


def test_requests_are_counted_per_key_per_day(client, make_key, dsn):
    made = make_key()
    h = {"Authorization": f"Bearer {made['key']}"}
    for _ in range(3):
        client.get("/api/autocomplete", params={"q": "kauri"}, headers=h)
    with psycopg.connect(dsn) as conn:
        assert conn.execute("SELECT requests FROM usage_counts WHERE key_id = %s AND day = (now() AT TIME ZONE 'UTC')::date",
                            (made["id"],)).fetchone()[0] == 3
