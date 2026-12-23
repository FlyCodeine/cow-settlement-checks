-- One row per Settlement event.
select
    tx_hash || '-' || log_index as settlement_event_id,
    tx_hash,
    log_index,
    block_number,
    block_time,
    solver
from {{ source('raw', 'settlements') }}
