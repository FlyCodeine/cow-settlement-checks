-- One row per Trade event. Amounts are still raw integers (smallest token unit).
select
    tx_hash || '-' || log_index as trade_id,
    tx_hash,
    log_index,
    block_number,
    block_time,
    owner,
    sell_token,
    buy_token,
    sell_amount,
    buy_amount,
    fee_amount,
    order_uid
from {{ source('raw', 'trades') }}
