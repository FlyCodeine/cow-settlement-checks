-- One row per trade, with amounts converted to human units using token decimals.
-- When a token has no known decimals the unit columns and the price are NULL:
-- better no number than a wrong one.

with trades as (
    select
        t.*,
        sell.symbol as sell_symbol,
        buy.symbol as buy_symbol,
        t.sell_amount / power(10::numeric, sell.decimals) as sell_units,
        t.buy_amount / power(10::numeric, buy.decimals) as buy_units
    from {{ ref('stg_trades') }} as t
    left join {{ ref('stg_tokens') }} as sell on t.sell_token = sell.address
    left join {{ ref('stg_tokens') }} as buy on t.buy_token = buy.address
)

select
    *,
    -- A pair is the same whatever the direction of the trade, so the two token
    -- addresses are sorted: token_a is the smaller one, token_b the larger one.
    least(sell_token, buy_token) as pair_token_a,
    greatest(sell_token, buy_token) as pair_token_b,
    -- Price as "units of token_b per one unit of token_a", comparable across directions.
    case
        when sell_token < buy_token then buy_units / nullif(sell_units, 0)
        else sell_units / nullif(buy_units, 0)
    end as price_b_per_a
from trades
