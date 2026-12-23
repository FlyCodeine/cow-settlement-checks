-- One row per (settlement, rule) that fired.
-- A flag means "worth a look", not "this is wrong". See README for each rule.

with pair_median as (
    select
        pair_token_a,
        pair_token_b,
        count(*) as n_pair_trades,
        percentile_cont(0.5) within group (order by price_b_per_a) as median_price
    from {{ ref('fct_trades') }}
    where price_b_per_a is not null
    group by pair_token_a, pair_token_b
    having count(*) >= {{ var('price_min_pair_trades') }}
),

price_outliers as (
    select
        t.tx_hash,
        t.trade_id,
        abs(t.price_b_per_a / m.median_price::numeric - 1) as deviation
    from {{ ref('fct_trades') }} as t
    inner join pair_median as m
        on t.pair_token_a = m.pair_token_a and t.pair_token_b = m.pair_token_b
    where abs(t.price_b_per_a / m.median_price::numeric - 1) > {{ var('price_outlier_pct') }}
)

select
    tx_hash,
    'no_trades' as rule,
    'Settlement event without any Trade event in the same transaction' as detail
from {{ ref('fct_settlements') }}
where n_trades = 0

union all

select
    tx_hash,
    'large_batch' as rule,
    n_trades || ' trades in one settlement' as detail
from {{ ref('fct_settlements') }}
where n_trades >= {{ var('large_batch_trades') }}

union all

select
    tx_hash,
    'unknown_decimals' as rule,
    n_trades_unknown_decimals || ' trades with a token whose decimals are unknown' as detail
from {{ ref('fct_settlements') }}
where n_trades_unknown_decimals > 0

union all

select
    tx_hash,
    'price_outlier' as rule,
    'trade ' || trade_id || ' is ' || round(deviation * 100, 1) || '% away from the pair median' as detail
from price_outliers
