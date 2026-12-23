select
    block_number,
    scanned_at
from {{ source('raw', 'scanned_blocks') }}
