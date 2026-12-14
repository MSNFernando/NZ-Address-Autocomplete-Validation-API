"""One PostgreSQL (in a container) for the run: the app migrates it, the importer loads the NZ and AU fixtures."""
import hashlib
import sys
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from testcontainers.community.postgres import PostgresContainer

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "importer")]

from address_import import gnaf, linz, swap  # noqa: E402
from app.config import DatabaseSsl, Settings  # noqa: E402
from app.main import create_app  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
ADMIN = "admin-token-for-tests-0123456789abcdefghij"
ORIGIN = "https://shop.example.nz"


@pytest.fixture(scope="session")
def postgres():
    with PostgresContainer("postgres:17-alpine", driver=None) as pg:
        yield pg.get_connection_url()


@pytest.fixture(scope="session")
def dsn(postgres):
    url = postgres.replace("postgresql+psycopg2://", "postgresql://")
    # What a database admin does once on a managed database (README): the app's migrations don't create extensions.
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    return url


@pytest.fixture(scope="session")
def client(dsn):
    settings = Settings(database_url=dsn.replace("postgresql://", "postgresql+asyncpg://"), admin_token=ADMIN,
                        database_ssl=DatabaseSsl("disable"), allowed_origins=[ORIGIN])
    app = create_app(settings)
    with TestClient(app) as c:
        swap.load(dsn, "NZ", linz.rows(FIXTURES / "linz-nz-addresses.csv"), "fixture", "test-nz", log=lambda *_: None)
        swap.load(dsn, "AU", gnaf.rows(FIXTURES / "gnaf-core-sample.psv"), "fixture", "test-au", log=lambda *_: None)
        yield c


def admin_headers():
    return {"Authorization": f"Bearer {ADMIN}"}


@pytest.fixture
def make_key(client):
    def make(plan="free", mode="live", email="dev@example.nz"):
        r = client.post("/api/admin/keys", headers=admin_headers(), json={"email": email, "plan": plan, "mode": mode})
        assert r.status_code == 201, r.text
        return r.json()
    return make


@pytest.fixture
def key(make_key):
    return {"Authorization": f"Bearer {make_key()['key']}"}


def sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()
