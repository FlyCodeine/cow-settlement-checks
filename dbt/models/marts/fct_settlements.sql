-- One row per settlement transaction.

with settlement_events as (
    select
        tx_hash,
        min(block_number) as block_number,
        min(block_time) as block_time,
        min(solver) as solver,
        count(*) as n_settlement_events
    from {{ ref('stg_settlements') }}
    group by tx_hash
),

trades as (
    select
        tx_hash,
        count(*) as n_trades,
        count(distinct owner) as n_owners,
        count(*) filter (where sell_units is null or buy_units is null) as n_trades_unknown_decimals
    from {{ ref('fct_trades') }}
    group by tx_hash
)

select
    s.tx_hash,
    s.block_number,
    s.block_time,
    s.solver,
    s.n_settlement_events,
    coalesce(t.n_trades, 0) as n_trades,
    coalesce(t.n_owners, 0) as n_owners,
    coalesce(t.n_trades_unknown_decimals, 0) as n_trades_unknown_decimals
from settlement_events as s
left join trades as t on s.tx_hash = t.tx_hash
