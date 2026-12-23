select block_number
from {{ source('raw', 'scanned_blocks') }}
