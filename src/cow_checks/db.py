"""PostgreSQL writes for the raw layer. Every insert is safe to repeat."""

from pathlib import Path

import psycopg

from cow_checks.chain import Settlement, Token, Trade

SCHEMA_PATH = Path(__file__).parent / "schema.sql"


def connect(database_url: str) -> psycopg.Connection:
    return psycopg.connect(database_url)


def create_schema(conn: psycopg.Connection) -> None:
    conn.execute(SCHEMA_PATH.read_text())
    conn.commit()


def insert_chunk(
    conn: psycopg.Connection,
    from_block: int,
    to_block: int,
    trades: list[Trade],
    settlements: list[Settlement],
) -> None:
    """Write one scanned block range in a single transaction.

    Either the events and the "scanned" marker of the range are all stored, or
    none of them is. ON CONFLICT DO NOTHING on the primary keys makes a repeated
    run of the same range a no-op instead of a source of duplicates.
    """
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO raw.settlements (tx_hash, log_index, block_number, block_time, solver)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (tx_hash, log_index) DO NOTHING
            """,
            [(s.tx_hash, s.log_index, s.block_number, s.block_time, s.solver) for s in settlements],
        )
        cur.executemany(
            """
            INSERT INTO raw.trades (
                tx_hash, log_index, block_number, block_time, owner,
                sell_token, buy_token, sell_amount, buy_amount, fee_amount, order_uid
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (tx_hash, log_index) DO NOTHING
            """,
            [
                (
                    t.tx_hash,
                    t.log_index,
                    t.block_number,
                    t.block_time,
                    t.owner,
                    t.sell_token,
                    t.buy_token,
                    t.sell_amount,
                    t.buy_amount,
                    t.fee_amount,
                    t.order_uid,
                )
                for t in trades
            ],
        )
        cur.execute(
            """
            INSERT INTO raw.scanned_blocks (block_number)
            SELECT generate_series(%s::bigint, %s::bigint)
            ON CONFLICT (block_number) DO NOTHING
            """,
            (from_block, to_block),
        )


def tokens_without_metadata(conn: psycopg.Connection) -> list[str]:
    """Token addresses that appear in trades but are not in raw.tokens yet."""
    rows = conn.execute(
        """
        SELECT address
        FROM (
            SELECT sell_token AS address FROM raw.trades
            UNION
            SELECT buy_token AS address FROM raw.trades
        ) AS traded
        WHERE address NOT IN (SELECT address FROM raw.tokens)
        ORDER BY address
        """
    ).fetchall()
    return [row[0] for row in rows]


def insert_token(conn: psycopg.Connection, token: Token) -> None:
    conn.execute(
        """
        INSERT INTO raw.tokens (address, symbol, decimals)
        VALUES (%s, %s, %s)
        ON CONFLICT (address) DO NOTHING
        """,
        (token.address, token.symbol, token.decimals),
    )
    conn.commit()
