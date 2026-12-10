"""Loading a country's addresses without downtime: into <table>_staging, indexed, then swapped in one short transaction.
Each refresh is recorded in data_refreshes, which /api/status reads."""
import io
import os
from typing import Iterable

import psycopg

COLUMNS = ("id", "source_id", "full_address", "building_name", "unit", "unit_type", "level", "level_type", "number",
           "number_first", "number_last",
           "number_prefix", "number_suffix", "road", "road_name", "road_type", "road_suffix", "suburb_locality", "town_city",
           "territorial_authority", "state", "postcode", "latitude", "longitude")
TABLES = {"NZ": "addresses_nz", "AU": "addresses_au"}


class TooFewRows(RuntimeError):
    pass


def connect_args() -> dict:
    """TLS to PostgreSQL, as the API does: DATABASE_SSLMODE (disable, require, verify-full) and DATABASE_SSLROOTCERT."""
    mode = (os.getenv("DATABASE_SSLMODE") or "require").strip().lower()
    out = {"sslmode": mode}
    if os.getenv("DATABASE_SSLROOTCERT"):
        out["sslrootcert"] = os.environ["DATABASE_SSLROOTCERT"]
    return out


def load(dsn: str, country: str, rows: Iterable[tuple], source: str, release: str | None, force: bool = False,
         log=print, connect: dict | None = None) -> int:
    table = TABLES[country]
    staging = f"{table}_staging"
    # The same database user as the API (it owns the tables): no superuser rights, only to create, rename and drop
    # its own tables.
    with psycopg.connect(dsn, autocommit=True, **(connect or {})) as conn:
        refresh = conn.execute("INSERT INTO data_refreshes (source, country, release) VALUES (%s, %s, %s) RETURNING id",
                               (source, country, release)).fetchone()[0]
        try:
            conn.execute(f"DROP TABLE IF EXISTS {staging}")
            conn.execute(f"CREATE TABLE {staging} (LIKE {table} INCLUDING DEFAULTS INCLUDING GENERATED)")
            n = 0
            with conn.cursor() as cur, cur.copy(f"COPY {staging} ({', '.join(COLUMNS)}) FROM STDIN") as copy:
                for row in rows:
                    copy.write_row(row)
                    n += 1
                    if n % 500_000 == 0:
                        log(f"  {n:,} rows")
            log(f"Loaded {n:,} {country} addresses; indexing")
            current = conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            if not force and current and n < current // 2:
                raise TooFewRows(f"{n:,} rows is under half of the {current:,} in use: not swapping (use --force if that's right)")
            conn.execute(f"ALTER TABLE {staging} ADD CONSTRAINT {staging}_pkey PRIMARY KEY (id)")
            conn.execute(f"CREATE INDEX idx_{staging}_trgm ON {staging} USING GIN (search_norm gin_trgm_ops)")
            conn.execute(f"CREATE INDEX idx_{staging}_prefix ON {staging} (search_norm text_pattern_ops)")
            conn.execute(f"ANALYZE {staging}")
            with conn.transaction():
                conn.execute(f"ALTER TABLE {table} RENAME TO {table}_old")
                conn.execute(f"ALTER TABLE {staging} RENAME TO {table}")
                conn.execute(f"DROP TABLE {table}_old")
                conn.execute(f"ALTER INDEX {staging}_pkey RENAME TO {table}_pkey")
                conn.execute(f"ALTER INDEX idx_{staging}_trgm RENAME TO idx_{table}_trgm")
                conn.execute(f"ALTER INDEX idx_{staging}_prefix RENAME TO idx_{table}_prefix")
                conn.execute("UPDATE data_refreshes SET finished_at = now(), rows = %s, ok = true WHERE id = %s", (n, refresh))
            log(f"Swapped in: {table} now has {n:,} addresses")
            return n
        except Exception as e:
            conn.execute(f"DROP TABLE IF EXISTS {staging}")
            conn.execute("UPDATE data_refreshes SET finished_at = now(), detail = %s WHERE id = %s", (str(e)[:500], refresh))
            raise
