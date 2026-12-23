from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from web3.exceptions import ContractLogicError

from cow_checks import chain

BLOCK_TIME = datetime(2026, 12, 23, 5, 26, 35, tzinfo=UTC)


def test_chunk_ranges_cover_the_range_without_gaps_or_overlaps():
    chunks = list(chain.chunk_ranges(100, 349, 100))
    assert chunks == [(100, 199), (200, 299), (300, 349)]
    covered = [block for start, end in chunks for block in range(start, end + 1)]
    assert covered == list(range(100, 350))


def test_chunk_ranges_single_block():
    assert list(chain.chunk_ranges(7, 7, 200)) == [(7, 7)]


def test_chunk_ranges_rejects_zero_size():
    with pytest.raises(ValueError):
        list(chain.chunk_ranges(1, 10, 0))


def test_decode_trade_matches_values_checked_by_hand(contract, raw_logs):
    # First log of block 26691000: 200 USDT sold for 199.798971 USDC.
    trade = chain.decode_log(contract, raw_logs[0], BLOCK_TIME)
    assert trade == chain.Trade(
        tx_hash="0xee038153d9d78feb333ed553f13793d734f58cd3118dd24527665b9b928985bd",
        log_index=536,
        block_number=26691000,
        block_time=BLOCK_TIME,
        owner="0x57281d1045b459e738393bfdfc17b8e961965474",
        sell_token="0xdac17f958d2ee523a2206206994597c13d831ec7",
        buy_token="0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
        sell_amount=200_000_000,
        buy_amount=199_798_971,
        fee_amount=0,
        order_uid=trade.order_uid,
    )
    # An order uid is 56 bytes: order digest (32) + owner (20) + valid_to (4).
    assert len(trade.order_uid) == 2 + 56 * 2
    assert trade.owner[2:] in trade.order_uid


def test_decode_settlement(contract, raw_logs):
    settlement = chain.decode_log(contract, raw_logs[1], BLOCK_TIME)
    assert isinstance(settlement, chain.Settlement)
    assert settlement.tx_hash == raw_logs[0]["transactionHash"].to_0x_hex()
    assert settlement.log_index == 547
    assert settlement.solver == settlement.solver.lower()


def test_fetch_events_splits_trades_and_settlements(fake_w3, contract):
    trades, settlements = chain.fetch_events(fake_w3, contract, 26691000, 26691005)
    assert len(trades) == 8
    assert len(settlements) == 7
    # Every trade sits in a transaction that also has a Settlement event.
    assert {t.tx_hash for t in trades} <= {s.tx_hash for s in settlements}
    # (tx_hash, log_index) is the primary key, so it must be unique.
    keys = [(e.tx_hash, e.log_index) for e in trades + settlements]
    assert len(keys) == len(set(keys))


def test_block_time_comes_from_the_log_when_present(fake_w3, raw_logs):
    assert chain.block_time_of(fake_w3, raw_logs[0]) == BLOCK_TIME


def test_block_time_falls_back_to_the_block_header(fake_w3, raw_logs):
    log = dict(raw_logs[0])
    del log["blockTimestamp"]
    expected = datetime.fromtimestamp(1_700_000_000, tz=UTC)
    assert chain.block_time_of(fake_w3, log) == expected


def test_native_eth_needs_no_rpc_call():
    token = chain.fetch_token(None, chain.ETH_SENTINEL)
    assert token == chain.Token(address=chain.ETH_SENTINEL, symbol="ETH", decimals=18)


def test_token_that_reverts_gets_null_metadata_instead_of_a_guess():
    def reverting_call():
        raise ContractLogicError("execution reverted")

    function = SimpleNamespace(call=reverting_call)
    erc20 = SimpleNamespace(
        functions=SimpleNamespace(decimals=lambda: function, symbol=lambda: function)
    )
    w3 = SimpleNamespace(eth=SimpleNamespace(contract=lambda address, abi: erc20))

    address = "0x9008d19f58aabd9ed0d60971565aa8510560ab41"
    assert chain.fetch_token(w3, address) == chain.Token(address, symbol=None, decimals=None)
