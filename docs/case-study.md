# Case study: a trade flagged 20.8% away from the pair median

One flagged settlement, followed from the flag to the on-chain token transfers.
All numbers come from the committed snapshot (blocks 26691000 to 26691999,
23 Dec 2026, 05:26 to 08:47 UTC), so every query below can be re-run.

- Transaction: `0xe3eb35a9f90581e03c4adb970a0ec45987c55d1f2120cdce0a25755ab9141ae5`
- Block: 26691882 (08:24:35 UTC)
- Trade: 500 USDC sold for 1,896.35 DIA
- Rule that fired: `price_outlier`

Short answer: the trade is fine. The price of DIA fell during the window, so a
median taken over three hours is a bad reference for a trade at the end of it.
The flag did its job (it pointed at something worth reading) and the reading
shows a limit of the rule, not a problem with the settlement.

## 1. The flag

```sql
select rule, detail
from analytics.fct_settlement_flags
where tx_hash = '0xe3eb35a9f90581e03c4adb970a0ec45987c55d1f2120cdce0a25755ab9141ae5';
```

```
     rule      | detail
---------------+----------------------------------------------------------------
 price_outlier | trade 0xe3eb...1ae5-699 is 20.8% away from the pair median
```

I picked this one because it is the largest deviation on a trade of meaningful
size. The only larger one (34.1%) is a USDC to USDT trade of 0.08 USDC, where
fixed costs dominate the amounts.

## 2. The trades the median is built from

The rule compares a trade with the median price of the same token pair over the
whole ingested range. For USDC/DIA that is 9 trades. `price_b_per_a` is USDC per
DIA here, because the DIA address sorts before the USDC address.

```sql
select
    block_number,
    to_char(block_time at time zone 'UTC', 'HH24:MI:SS') as utc_time,
    left(owner, 10) as owner,
    sell_symbol,
    buy_symbol,
    round(sell_units, 2) as sell_units,
    round(buy_units, 2) as buy_units,
    round(price_b_per_a, 4) as usdc_per_dia
from analytics.fct_trades
where pair_token_a = '0x84ca8bc7997272c7cfb4d0cd3d55cd942b3c9419'  -- DIA
  and pair_token_b = '0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48'  -- USDC
order by block_number, log_index;
```

```
 block_number | utc_time |   owner    | sell | buy  | sell_units | buy_units | usdc_per_dia
--------------+----------+------------+------+------+------------+-----------+--------------
     26691474 | 07:02:11 | 0x89b537d4 | DIA  | USDC |    6475.04 |   1926.12 |       0.2975
     26691492 | 07:05:47 | 0x3214f38d | DIA  | USDC |      69.59 |     23.16 |       0.3327
     26691508 | 07:08:59 | 0x89b537d4 | DIA  | USDC |    4067.05 |   1376.11 |       0.3384
     26691513 | 07:09:59 | 0x89b537d4 | USDC | DIA  |     500.00 |   1455.29 |       0.3436
     26691553 | 07:17:59 | 0x89b537d4 | DIA  | USDC |    7127.98 |   2515.91 |       0.3530
     26691561 | 07:19:35 | 0x89b537d4 | DIA  | USDC |    3751.34 |   1269.95 |       0.3385
     26691582 | 07:23:47 | 0x89b537d4 | DIA  | USDC |    2540.03 |    839.68 |       0.3306
     26691591 | 07:25:35 | 0x89b537d4 | DIA  | USDC |    1405.78 |    448.18 |       0.3188
     26691882 | 08:24:35 | 0x89b537d4 | USDC | DIA  |     500.00 |   1896.35 |       0.2637
```

The median is 0.3327 and the flagged trade is at 0.2637: 0.2637 / 0.3327 - 1 = -20.8%.

Two things stand out. Eight of the nine trades come from the same owner, so the
"market" the median describes is mostly one trader. And the flagged trade is an
hour later than all the others.

## 3. What the price was doing

DIA also traded against USDT in the same window. Treating USDC and USDT as one
dollar gives 19 trades and a clearer picture of the price over time:

```sql
select
    block_number,
    to_char(block_time at time zone 'UTC', 'HH24:MI') as utc_time,
    case when sell_symbol = 'DIA' then 'sell DIA' else 'buy DIA' end as side,
    round(case when sell_symbol = 'DIA' then sell_units else buy_units end, 0) as dia,
    round(
        case when sell_symbol = 'DIA' then buy_units / sell_units else sell_units / buy_units end,
        4
    ) as usd_per_dia
from analytics.fct_trades
where 'DIA' in (sell_symbol, buy_symbol)
  and (sell_symbol in ('USDC', 'USDT') or buy_symbol in ('USDC', 'USDT'))
order by block_number, log_index;
```

```
 block_number | utc_time |   side   |  dia  | usd_per_dia
--------------+----------+----------+-------+-------------
     26691454 | 06:57    | sell DIA |   466 |      0.3117
     26691472 | 07:01    | sell DIA |   611 |      0.3006
     26691474 | 07:02    | sell DIA |  6475 |      0.2975
     26691488 | 07:04    | sell DIA |  2884 |      0.3169
     26691492 | 07:05    | sell DIA |    70 |      0.3327
     26691508 | 07:08    | sell DIA |  4067 |      0.3384
     26691513 | 07:09    | buy DIA  |  1455 |      0.3436
     26691553 | 07:17    | sell DIA |  7128 |      0.3530
     26691554 | 07:18    | buy DIA  | 13825 |      0.3617
     26691557 | 07:18    | sell DIA |   604 |      0.3436
     26691561 | 07:19    | sell DIA |  3751 |      0.3385
     26691582 | 07:23    | sell DIA |  2540 |      0.3306
     26691591 | 07:25    | sell DIA |  1406 |      0.3188
     26691636 | 07:34    | sell DIA |  1188 |      0.3103
     26691647 | 07:36    | sell DIA |  1096 |      0.3096
     26691650 | 07:37    | sell DIA |   564 |      0.3196
     26691701 | 07:47    | buy DIA  | 16853 |      0.2967
     26691706 | 07:48    | buy DIA  | 21321 |      0.2997
     26691882 | 08:24    | buy DIA  |  1896 |      0.2637
```

The price went from about 0.30 up to 0.36 in twenty minutes, back to 0.30 by
07:47, and the flagged trade at 08:24 is the next data point, at 0.26. Compared
with the previous trade (0.2997, 36 minutes earlier) the move is -12%, not -20.8%.
The other 4 DIA trades flagged by the same rule sit on the way up and down of the
same swing.

## 4. Was 0.2637 the real price at that block?

The pipeline only stores `Trade` and `Settlement` events, so for this step I read
the transaction receipt from the node and listed the ERC-20 `Transfer` logs:

```bash
curl -s "$RPC_URL" -H 'content-type: application/json' -d '{
  "jsonrpc": "2.0", "id": 1, "method": "eth_getTransactionReceipt",
  "params": ["0xe3eb35a9f90581e03c4adb970a0ec45987c55d1f2120cdce0a25755ab9141ae5"]
}'
```

Amounts in human units (USDC has 6 decimals, WETH and DIA 18):

| Log | Token | From | To | Amount |
|---|---|---|---|---|
| 700 | USDC | owner `0x89b5...5c36` | settlement contract | 500.000000 |
| 701 | USDC | settlement contract | `0x644b...6ace` | 500.000000 |
| 705 | USDC | `0x644b...6ace` | `0x0000...8a90` | 145.000002 |
| 706 | WETH | `0x644b...6ace` | `0x4dc0...ce8d` | 0.008219 |
| 707 | DIA | `0x4dc0...ce8d` | settlement contract | 47.7682 |
| 710 | DIA | `0xb60b...78b1` | settlement contract | 502.7689 |
| 711 | WETH | `0x644b...6ace` | `0xb60b...78b1` | 0.086935 |
| 714 | DIA | `0x0000...8a90` | settlement contract | 835.5230 |
| 715 | USDC | `0x644b...6ace` | `0x0000...8a90` | 219.999999 |
| 716 | USDC | `0x644b...6ace` | `0xc965...8078` | 134.999999 |
| 717 | DIA | `0xc965...8078` | settlement contract | 516.9855 |
| 721 | DIA | settlement contract | owner `0x89b5...5c36` | 1,896.3501 |

What this shows:

- **The event matches the money.** The owner paid exactly 500 USDC (log 700) and
  received exactly 1,896.350101751326162543 DIA (log 721), the same values as
  `sell_amount` and `buy_amount` in the `Trade` event.
- **The 500 USDC were split over three routes**, and 145.000002 + 219.999999 +
  134.999999 = 500.000000.
- **Each route paid about the same price:**
  - 135.00 USDC for 516.99 DIA = 0.2611 USDC per DIA
  - 220.00 USDC for 835.52 DIA = 0.2633
  - 145.00 USDC, swapped to 0.095154 WETH and then to 550.54 DIA in two pools = 0.2634
- **The settlement contract received 1,903.0456 DIA and paid out 1,896.3501.** The
  difference, 6.6955 DIA (0.35%), stayed in the contract. I read it as the fee
  taken from the trade, which fits `fee_amount = 0` in the event: the fee is not
  a separate signed amount, it is inside the executed price. I did not verify it
  against the order data.

Several independent liquidity sources priced DIA between 0.261 and 0.263 in that
block, and the user got 0.2637 after the fee. So the execution price was the
market price at that moment.

`0x0000...8a90` is `0x000000000004444c5dc75cb358380d2e3de08a90`. I believe it is the
Uniswap v4 pool manager, but I did not confirm the identity of any venue in this
transaction, and the conclusion does not depend on it.

## 5. Conclusion

| Question | Answer |
|---|---|
| Is the data wrong? | No. Event amounts match the token transfers to the last digit. |
| Is the settlement wrong? | No evidence of that. The price matches three routes in the same block. |
| Why did the rule fire? | DIA ranged from 0.26 to 0.36 within the window, and the median mixes all of it. |

What I would change in the rule, in order:

1. Compare each trade with trades of the same pair that are close in time (for
   example the previous N trades or the last 10 minutes), not with a median over
   the whole range.
2. Require trades from more than one owner before trusting a pair median. Here 8
   of 9 trades had the same owner.
3. Ignore dust trades, or look at them with a separate rule: 9 of the 19
   `price_outlier` flags are trades below one dollar.

What this analysis cannot say: whether the user could have had a better price.
That needs the order itself (limit price, order kind, quote) from the CoW order
book API, and an external price feed. Neither is part of this pipeline.
