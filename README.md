# cow-settlement-checks

A small, complete data pipeline on CoW Protocol settlements: it reads the events
of the `GPv2Settlement` contract on Ethereum mainnet for a block range, stores
them in PostgreSQL, models them with dbt, tests the data, and flags settlements
that deserve a second look.

## Problem

On-chain data looks clean because it comes from a contract, but a pipeline on top
of it can still go wrong in quiet ways: a block range that was never read, a run
repeated twice, a token with unusual decimals that makes every amount wrong by a
factor of a million. This project is an exercise in making those failures visible.

## How it works

```mermaid
flowchart LR
    RPC[Ethereum JSON-RPC] -->|eth_getLogs, finalized blocks only| ING[Python ingestion]
    ING -->|one transaction per chunk, ON CONFLICT DO NOTHING| RAW[(raw schema)]
    RAW --> STG[dbt staging views]
    STG --> MART[dbt marts]
    MART --> FLAGS[fct_settlement_flags]
    RAW -.-> T1[pytest]
    STG -.-> T2[dbt data tests]
    MART -.-> T2
```

| Layer | Objects | Content |
|---|---|---|
| raw | `raw.trades`, `raw.settlements` | one row per `Trade` / `Settlement` event, amounts as `NUMERIC(78,0)` |
| raw | `raw.scanned_blocks` | every block that was read, with or without events, and when (`scanned_at`) |
| raw | `raw.tokens` | symbol and decimals of each traded token |
| staging | `stg_*` | renamed columns and keys, no logic |
| marts | `fct_trades` | one row per trade, amounts in token units, price per pair |
| marts | `fct_settlements` | one row per settlement transaction |
| marts | `fct_settlement_flags` | one row per settlement and rule that fired |

The contract address (`0x9008D19f58AAbD9eD0D60971565AA8510560ab41`) and the ABI are
taken from the official deployment artifact in
[cowprotocol/contracts](https://github.com/cowprotocol/contracts/blob/main/deployments/mainnet/GPv2Settlement.json).

## Quick start

Requirements: Python 3.11+, Docker, `psql`.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env            # set RPC_URL if you have your own endpoint
docker compose up -d --wait
```

Then load data in one of two ways.

**A. From the chain.** Free public endpoints usually serve logs only for recent
blocks, so the simplest option is the last N finalized blocks:

```bash
python -m cow_checks.ingest --last 300
# or an explicit range, if your endpoint has the history:
python -m cow_checks.ingest --from-block 26691000 --to-block 26691999
```

**B. From the committed snapshot** (the exact data behind the numbers below, no RPC needed):

```bash
psql postgresql://cow:cow@localhost:5432/cow -f src/cow_checks/schema.sql
psql postgresql://cow:cow@localhost:5432/cow -f data/raw_snapshot_26691000_26691999.sql
```

Do not mix the two in the same database: two separate block ranges leave a gap
and the missing-blocks test fails, as it should.

The snapshot does not carry `scanned_at`, so for snapshot rows that column holds
the time of the load, not of the original scan.

Build the models and run the checks:

```bash
dbt build --project-dir dbt --profiles-dir dbt
pytest
```

Look at the flags:

```bash
psql postgresql://cow:cow@localhost:5432/cow \
  -c "select rule, count(*) from analytics.fct_settlement_flags group by rule"
```

To start again from an empty database: `docker compose down -v`.

## Checks

| What can go wrong | Where it is caught |
|---|---|
| Duplicates after a repeated run | primary key `(tx_hash, log_index)` with `ON CONFLICT DO NOTHING`; pytest runs the same range twice; dbt `unique` tests |
| Nulls | `NOT NULL` in the raw tables; dbt `not_null` tests |
| Missing blocks | `raw.scanned_blocks` plus the dbt test `assert_no_missing_blocks`; every event must sit in a scanned block |
| A chunk that fails halfway | events and scanned blocks are written in one transaction; pytest checks that a failed chunk leaves nothing behind |
| Token decimals | amounts stay integers until `fct_trades`; unknown decimals give NULL units, never a guess; `assert_token_decimals_in_range` |
| Totals that drift between layers | `assert_trade_totals_reconcile`: raw trades = `fct_trades` rows = sum of `n_trades` |
| Trades without a settlement | dbt `relationships` test from trades to settlements |
| Reorgs | the ingestion refuses blocks past the finalized block |

## Anomaly rules

A flag is a case to check, not a confirmed error. The thresholds are in
`dbt/dbt_project.yml` and are judgement calls.

| Rule | Fires when | Why it is worth a look |
|---|---|---|
| `no_trades` | a `Settlement` event has no `Trade` event in the same transaction | a settlement normally settles at least one order |
| `large_batch` | 5 or more trades in one settlement | rare in this data, where 95% of settlements have one trade |
| `unknown_decimals` | a trade uses a token whose `decimals()` call failed | its amounts cannot be converted, so price checks skip it |
| `price_outlier` | a trade is more than 5% away from the median price of its token pair (pairs with at least 5 trades) | possible bad execution, illiquid token, or dust trade |

## Results

Blocks 26691000 to 26691999 (23 Dec 2026, 05:26 to 08:47 UTC), ingested from a
public endpoint in about 70 seconds, almost all of it spent on token metadata.

| | |
|---|---|
| Blocks scanned | 1,000 |
| Settlement transactions | 963 |
| Trades | 1,020 |
| Distinct solvers | 31 |
| Distinct order owners | 330 |
| Tokens | 184, all with symbol and decimals |
| Token pairs | 246, of which 27 have 5 or more trades |

- `dbt build`: 7 models and 40 data tests, all passing. `pytest`: 24 tests, all passing.
- Running the ingestion a second time on the same range left every row count unchanged.
- 916 of 963 settlements contain exactly one trade. The largest has 10.
- `fee_amount` is 0 in all 1,020 trades. Fees are not visible in this event field
  in today's data, so I did not build a rule on it.
- Token decimals in the range: 18 (146 tokens), 6, 8, 9, and also 0, 2 and 24.

Flags: 22 settlements out of 963.

| Rule | Flags | What they turned out to be |
|---|---|---|
| `price_outlier` | 19 | 9 dust trades below one dollar, 5 trades in DIA, 4 in ADO, 1 in TORN |
| `large_batch` | 2 | settlements with 5 and 10 trades, same solver |
| `no_trades` | 1 | `0x7e9a3bc7...2112`: 12 `PreSignature` events and one WETH transfer, no trade. Not investigated further |
| `unknown_decimals` | 0 | |

One flag is analysed end to end in [docs/case-study.md](docs/case-study.md): a
trade 20.8% away from its pair median that turns out to be a correct execution
during a fast price move. It shows the main weakness of the `price_outlier` rule.

## Technical choices

- **`eth_getLogs` filtered by contract and event topic**, in chunks of 200 blocks.
  Simple, and each chunk is small enough to retry.
- **Idempotency from the natural key.** `(tx_hash, log_index)` identifies a log on
  a finalized chain, so inserts can be repeated safely without tracking state.
- **`scanned_blocks` as a table.** Most blocks have no settlement, so the absence
  of rows proves nothing. Recording what was scanned makes gaps testable.
  `scanned_at` is set by PostgreSQL (`DEFAULT now()`) the first time a block is
  scanned and a repeated run leaves it alone, so it tells when each range first
  arrived. An existing database gets the column the next time the ingestion runs.
- **Amounts as `NUMERIC(78,0)`.** uint256 does not fit in a bigint and floats lose
  digits. Division by `10^decimals` happens once, in `fct_trades`.
- **Finalized blocks only.** The pipeline never updates or deletes, so it must not
  read data that can still change.
- **dbt for everything after raw.** Models are plain SQL, and the tests live next
  to them. Staging is views, marts are tables.
- **No orchestration, no incremental models.** The range is small and a full
  rebuild takes about a second.

## Limits

- One contract, one chain, a block range of a few hours. Nothing here says the
  rules behave well on a different day.
- The `price_outlier` median covers the whole range, so a token that moves fast is
  flagged for moving (see the case study). There is no external price feed.
- A trade is linked to a settlement by transaction hash. If one transaction
  contained two `Settlement` events the grain would be wrong; a dbt test warns
  about it, and it never happens in this data.
- Order data (limit price, order kind, surplus, fees) is off chain in the CoW
  order book API and is not ingested. Without it the pipeline cannot say how good
  an execution was.
- `Interaction`, `OrderInvalidated` and `PreSignature` events are not ingested.
- A token whose `decimals()` or `symbol()` call fails is stored with NULL and not
  retried. Symbols stored as `bytes32` (MKR is the classic example) end up NULL.
- No retry or backoff on RPC errors: a failed run is simply run again.
- CI loads the committed snapshot instead of calling an RPC endpoint.

## License

MIT
