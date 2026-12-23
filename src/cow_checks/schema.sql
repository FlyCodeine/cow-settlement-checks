-- Raw layer: one row per on-chain event, written only by the ingestion script.
-- Token amounts are uint256 on chain, so they are stored as NUMERIC(78, 0)
-- (2^256 has 78 digits) and never as floats.

CREATE SCHEMA IF NOT EXISTS raw;

-- Every block the ingestion has fully scanned, with or without events.
-- This is what lets us tell "no settlements in this block" from "block never read".
-- scanned_at is filled by the database: now() is the start time of the
-- transaction, so all the blocks of one chunk share the same value.
CREATE TABLE IF NOT EXISTS raw.scanned_blocks (
    block_number BIGINT PRIMARY KEY,
    scanned_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Databases created before scanned_at existed: CREATE TABLE IF NOT EXISTS does
-- not touch an existing table, so the column is added here. Rows that were
-- already there get the time of this upgrade, not of their original scan.
ALTER TABLE raw.scanned_blocks
    ADD COLUMN IF NOT EXISTS scanned_at TIMESTAMPTZ NOT NULL DEFAULT now();

CREATE TABLE IF NOT EXISTS raw.settlements (
    tx_hash      TEXT        NOT NULL,
    log_index    INTEGER     NOT NULL,
    block_number BIGINT      NOT NULL,
    block_time   TIMESTAMPTZ NOT NULL,
    solver       TEXT        NOT NULL,
    PRIMARY KEY (tx_hash, log_index)
);

CREATE TABLE IF NOT EXISTS raw.trades (
    tx_hash      TEXT           NOT NULL,
    log_index    INTEGER        NOT NULL,
    block_number BIGINT         NOT NULL,
    block_time   TIMESTAMPTZ    NOT NULL,
    owner        TEXT           NOT NULL,
    sell_token   TEXT           NOT NULL,
    buy_token    TEXT           NOT NULL,
    sell_amount  NUMERIC(78, 0) NOT NULL,
    buy_amount   NUMERIC(78, 0) NOT NULL,
    fee_amount   NUMERIC(78, 0) NOT NULL,
    order_uid    TEXT           NOT NULL,
    PRIMARY KEY (tx_hash, log_index)
);

-- symbol / decimals are NULL when the token contract does not answer the call.
CREATE TABLE IF NOT EXISTS raw.tokens (
    address  TEXT PRIMARY KEY,
    symbol   TEXT,
    decimals INTEGER
);
