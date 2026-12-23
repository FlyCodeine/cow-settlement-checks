-- A trade that sells or buys nothing should not exist, and uint256 values
-- cannot be negative. Rows here point to a decoding bug.
select trade_id, sell_amount, buy_amount, fee_amount
from {{ ref('stg_trades') }}
where sell_amount <= 0 or buy_amount <= 0 or fee_amount < 0
