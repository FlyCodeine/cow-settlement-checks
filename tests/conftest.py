"""Shared fixtures. Unit tests use real logs saved from mainnet, never the network."""

import json
import os
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
from hexbytes import HexBytes
from web3 import Web3

from cow_checks import chain, db

FIXTURE = Path(__file__).parent / "fixtures" / "logs_26691000_26691005.json"
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://cow:cow@localhost:5432/cow_test"
)


@pytest.fixture
def raw_logs() -> list[dict]:
    """Trade and Settlement logs of blocks 26691000-26691005, as returned by eth_getLogs."""
    logs = json.loads(FIXTURE.read_text())
    for log in logs:
        # JSON stores bytes as hex strings; web3 hands them over as HexBytes.
        log["topics"] = [HexBytes(topic) for topic in log["topics"]]
        log["data"] = HexBytes(log["data"])
        log["transactionHash"] = HexBytes(log["transactionHash"])
        log["blockHash"] = HexBytes(log["blockHash"])
    return logs


@pytest.fixture
def contract():
    # A Web3 object without a provider is enough to decode logs offline.
    return chain.settlement_contract(Web3())


@pytest.fixture
def fake_w3(raw_logs):
    """Stands in for Web3: returns the saved logs and a fixed block header."""
    eth = SimpleNamespace(
        get_logs=lambda _filter: raw_logs,
        get_block=lambda _number: {"timestamp": 1_700_000_000},
    )
    return SimpleNamespace(eth=eth)


@pytest.fixture
def conn():
    """Connection to a separate test database, emptied before each test.

    It is never the database used by the pipeline, so tests cannot delete real data.
    """
    base_url, _, test_name = TEST_DATABASE_URL.rpartition("/")
    try:
        with psycopg.connect(f"{base_url}/postgres", autocommit=True) as admin:
            exists = admin.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (test_name,)
            ).fetchone()
            if not exists:
                admin.execute(f'CREATE DATABASE "{test_name}"')
    except psycopg.OperationalError:
        pytest.skip("PostgreSQL is not running (start it with: docker compose up -d)")

    with db.connect(TEST_DATABASE_URL) as connection:
        db.create_schema(connection)
        connection.execute("TRUNCATE raw.trades, raw.settlements, raw.scanned_blocks, raw.tokens")
        connection.commit()
        yield connection
