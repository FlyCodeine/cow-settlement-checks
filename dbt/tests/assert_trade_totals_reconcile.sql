-- Totals must survive every layer: raw trades = fct_trades rows = sum of
-- n_trades over settlements. A difference means a join dropped or duplicated rows.
with totals as (
    select
        (select count(*) from {{ source('raw', 'trades') }}) as raw_trades,
        (select count(*) from {{ ref('fct_trades') }}) as fct_trades,
        (select coalesce(sum(n_trades), 0) from {{ ref('fct_settlements') }}) as settlement_trades,
        (select count(distinct tx_hash) from {{ source('raw', 'settlements') }}) as raw_settlement_txs,
        (select count(*) from {{ ref('fct_settlements') }}) as fct_settlements
)

select *
from totals
where raw_trades <> fct_trades
    or raw_trades <> settlement_trades
    or raw_settlement_txs <> fct_settlements
