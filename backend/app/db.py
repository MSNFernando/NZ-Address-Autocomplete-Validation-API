"""The database: an async engine, and the migrations in ../migrations applied in order at startup."""
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"
_LOCK = 72_345_118  # pg_advisory_lock key: one instance migrates at a time


def engine(url: str) -> AsyncEngine:
    return create_async_engine(url, pool_size=10, max_overflow=10, pool_pre_ping=True)


async def migrate(db: AsyncEngine) -> list[str]:
    """Applies each migration not yet recorded in schema_migrations, each in its own transaction. Returns those applied."""
    applied: list[str] = []
    async with db.connect() as conn:
        await conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": _LOCK})
        try:
            await conn.execute(text("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"))
            await conn.commit()
            done = {r[0] for r in (await conn.execute(text("SELECT name FROM schema_migrations"))).all()}
            for path in sorted(MIGRATIONS.glob("*.sql")):
                if path.name in done:
                    continue
                raw = await conn.get_raw_connection()
                async with raw.driver_connection.transaction():
                    await raw.driver_connection.execute(path.read_text())
                    await raw.driver_connection.execute("INSERT INTO schema_migrations (name) VALUES ($1)", path.name)
                applied.append(path.name)
        finally:
            await conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _LOCK})
            await conn.commit()
    return applied
