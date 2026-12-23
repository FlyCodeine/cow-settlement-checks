select
    address,
    symbol,
    decimals
from {{ source('raw', 'tokens') }}
