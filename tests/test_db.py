"""Tests against a real PostgreSQL (the docker-compose container, database cow_test)."""

from dataclasses import replace

import psycopg
import pytest

from cow_checks import chain, db

pytestmark = pytest.mark.db

FIRST, LAST = 26691000, 26691005


def count(conn, table: str) -> int:
    return conn.execute(f"SELECT count(*) FROM raw.{table}").fetchone()[0]


def test_ingesting_the_same_range_twice_creates_no_duplicates(conn, fake_w3, contract):
    trades, settlements = chain.fetch_events(fake_w3, contract, FIRST, LAST)

    db.insert_chunk(conn, FIRST, LAST, trades, settlements)
    db.insert_chunk(conn, FIRST, LAST, trades, settlements)

    assert count(conn, "trades") == 8
    assert count(conn, "settlements") == 7
    assert count(conn, "scanned_blocks") == 6


def test_scanned_at_is_set_once_and_kept_on_a_repeated_run(conn):
    db.insert_chunk(conn, 100, 109, trades=[], settlements=[])
    first = conn.execute("SELECT block_number, scanned_at FROM raw.scanned_blocks").fetchall()
    assert all(scanned_at is not None for _, scanned_at in first)
    # One chunk is one transaction, so its blocks share one timestamp.
    assert len({scanned_at for _, scanned_at in first}) == 1

    db.insert_chunk(conn, 100, 109, trades=[], settlements=[])
    second = conn.execute("SELECT block_number, scanned_at FROM raw.scanned_blocks").fetchall()
    assert sorted(second) == sorted(first)


def test_create_schema_adds_scanned_at_to_a_table_from_before_the_column(conn):
    conn.execute("DROP TABLE raw.scanned_blocks")
    conn.execute("CREATE TABLE raw.scanned_blocks (block_number BIGINT PRIMARY KEY)")
    conn.execute("INSERT INTO raw.scanned_blocks (block_number) VALUES (1), (2)")
    conn.commit()

    db.create_schema(conn)
    db.create_schema(conn)  # running it again must be harmless

    rows = conn.execute("SELECT block_number, scanned_at FROM raw.scanned_blocks").fetchall()
    assert [number for number, _ in rows] == [1, 2]
    assert all(scanned_at is not None for _, scanned_at in rows)


def test_blocks_without_events_are_still_recorded_as_scanned(conn):
    db.insert_chunk(conn, 100, 109, trades=[], settlements=[])
    assert count(conn, "scanned_blocks") == 10
    assert count(conn, "trades") == 0


def test_a_failed_chunk_leaves_nothing_behind(conn, fake_w3, contract):
    trades, settlements = chain.fetch_events(fake_w3, contract, FIRST, LAST)
    broken = replace(trades[-1], owner=None)  # violates NOT NULL

    with pytest.raises(psycopg.errors.NotNullViolation):
        db.insert_chunk(conn, FIRST, LAST, [*trades[:-1], broken], settlements)

    # No partial data and, above all, the range is not marked as scanned.
    assert count(conn, "trades") == 0
    assert count(conn, "settlements") == 0
    assert count(conn, "scanned_blocks") == 0


def test_uint256_amounts_are_stored_exactly(conn, fake_w3, contract):
    trades, settlements = chain.fetch_events(fake_w3, contract, FIRST, LAST)
    largest = 2**256 - 1
    huge = replace(trades[0], sell_amount=largest)

    db.insert_chunk(conn, FIRST, LAST, [huge], settlements)

    stored = conn.execute("SELECT sell_amount FROM raw.trades").fetchone()[0]
    assert int(stored) == largest


def test_tokens_without_metadata_lists_each_traded_token_once(conn, fake_w3, contract):
    trades, settlements = chain.fetch_events(fake_w3, contract, FIRST, LAST)
    db.insert_chunk(conn, FIRST, LAST, trades, settlements)

    missing = db.tokens_without_metadata(conn)
    assert set(missing) == {t.sell_token for t in trades} | {t.buy_token for t in trades}
    assert len(missing) == len(set(missing))

    for address in missing:
        db.insert_token(conn, chain.Token(address=address, symbol=None, decimals=None))
    assert db.tokens_without_metadata(conn) == []
