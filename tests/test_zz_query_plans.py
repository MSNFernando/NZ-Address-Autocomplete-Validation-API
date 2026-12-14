"""On a table big enough for the planner to care (100k rows), searches use the indexes, not a sequential scan."""
import psycopg


def test_searches_use_the_indexes(client, dsn):
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("""
            INSERT INTO addresses_au (id, source_id, full_address, state, postcode)
            SELECT 'AU:SYN' || g, 'SYN' || g, g || ' Synthetic ' || (ARRAY['Street','Road','Avenue','Lane'])[1 + g % 4]
                   || ', Locality' || (g % 997) || ' NSW ' || (2000 + g % 800), 'NSW', (2000 + g % 800)::text
            FROM generate_series(1, 100000) g""")
        conn.execute("ANALYZE addresses_au")
        try:
            words = "\n".join(r[0] for r in conn.execute(
                "EXPLAIN SELECT id FROM addresses_au WHERE search_norm LIKE '%synthetic%' AND search_norm LIKE '%locality42%' "
                "ORDER BY similarity(search_norm, 'synthetic locality42') DESC LIMIT 10"))
            assert "idx_addresses_au_trgm" in words and "Seq Scan" not in words, words
            prefix = "\n".join(r[0] for r in conn.execute(
                "EXPLAIN SELECT id FROM addresses_au WHERE search_norm LIKE '98765 synth%' LIMIT 10"))
            assert "idx_addresses_au_prefix" in prefix and "Seq Scan" not in prefix, prefix
            exact = "\n".join(r[0] for r in conn.execute(
                "EXPLAIN SELECT id FROM addresses_au WHERE search_norm = '12 synthetic rd locality12 nsw 2012' LIMIT 1"))
            assert "Seq Scan" not in exact, exact
        finally:
            conn.execute("DELETE FROM addresses_au WHERE id LIKE 'AU:SYN%'")
