import psycopg
import pytest

from address_import import linz, swap
from conftest import FIXTURES


def test_a_much_smaller_import_is_refused_and_leaves_the_data_alone(client, dsn):
    few = list(linz.rows(FIXTURES / "linz-nz-addresses.csv"))[:2]
    with pytest.raises(swap.TooFewRows):
        swap.load(dsn, "NZ", iter(few), "fixture", "short", log=lambda *_: None)
    with psycopg.connect(dsn) as conn:
        assert conn.execute("SELECT count(*) FROM addresses_nz").fetchone()[0] == 15
        assert conn.execute("SELECT to_regclass('addresses_nz_staging')").fetchone()[0] is None
        failed = conn.execute("SELECT ok, detail FROM data_refreshes WHERE release = 'short'").fetchone()
    assert failed[0] is False and "under half" in failed[1]


def test_a_reimport_swaps_in_and_keeps_the_index_names(client, dsn):
    swap.load(dsn, "NZ", linz.rows(FIXTURES / "linz-nz-addresses.csv"), "fixture", "test-nz", log=lambda *_: None)
    with psycopg.connect(dsn) as conn:
        names = {r[0] for r in conn.execute("SELECT indexname FROM pg_indexes WHERE tablename = 'addresses_nz'")}
    assert names == {"addresses_nz_pkey", "idx_addresses_nz_trgm", "idx_addresses_nz_prefix"}
