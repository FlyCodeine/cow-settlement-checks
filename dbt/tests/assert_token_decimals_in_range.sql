-- ERC-20 decimals is a uint8, and real tokens use small values (18 is the norm).
-- A value above 36 is almost certainly a broken or hostile token contract and
-- would make every converted amount meaningless.
select address, symbol, decimals
from {{ ref('stg_tokens') }}
where decimals < 0 or decimals > 36
