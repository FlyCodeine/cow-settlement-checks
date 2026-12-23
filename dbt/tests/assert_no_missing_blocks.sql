-- The scanned blocks must form one continuous range: if N blocks were scanned,
-- max - min + 1 must be N. A returned row means there is a gap (a chunk that
-- was never ingested, or two separate ranges loaded in the same database).
select
    min(block_number) as first_block,
    max(block_number) as last_block,
    count(*) as scanned_blocks
from {{ ref('stg_scanned_blocks') }}
having count(*) <> max(block_number) - min(block_number) + 1
