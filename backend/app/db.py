"""The database: an async engine, and the migrations in ../migrations applied in order at startup."""
import ssl
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"
_LOCK = 72_345_118  # pg_advisory_lock key: one instance migrates at a time


def _ssl(settings) -> object:
    if settings is None or settings.mode == "disable":
        return False
    if settings.mode == "verify-full":
        ctx = ssl.create_default_context(cafile=settings.root_cert)
        ctx.check_hostname = True
        return ctx
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def engine(url: str, database_ssl=None) -> AsyncEngine:
    # An sslmode in the URL (libpq style) isn't something asyncpg takes: DATABASE_SSLMODE says it instead.
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k not in ("sslmode", "sslrootcert")]
    url = urlunsplit(parts._replace(query=urlencode(query)))
    return create_async_engine(url, pool_size=5, max_overflow=5, pool_pre_ping=True, connect_args={"ssl": _ssl(database_ssl)})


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
