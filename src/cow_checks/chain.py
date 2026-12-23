"""Read and decode GPv2Settlement events from an Ethereum JSON-RPC node."""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from web3 import Web3
from web3.contract import Contract
from web3.exceptions import Web3Exception

# Address and ABI come from the official deployment artifact:
# https://github.com/cowprotocol/contracts/blob/main/deployments/mainnet/GPv2Settlement.json
SETTLEMENT_ADDRESS = "0x9008D19f58AAbD9eD0D60971565AA8510560ab41"
ABI_PATH = Path(__file__).parent / "abi" / "GPv2Settlement.json"

# The settlement contract uses this placeholder address when an order buys native ETH.
ETH_SENTINEL = "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"

ERC20_ABI = [
    {
        "name": "decimals",
        "type": "function",
        "stateMutability": "view",
        "inputs": [],
        "outputs": [{"name": "", "type": "uint8"}],
    },
    {
        "name": "symbol",
        "type": "function",
        "stateMutability": "view",
        "inputs": [],
        "outputs": [{"name": "", "type": "string"}],
    },
]


@dataclass(frozen=True)
class Settlement:
    tx_hash: str
    log_index: int
    block_number: int
    block_time: datetime
    solver: str


@dataclass(frozen=True)
class Trade:
    tx_hash: str
    log_index: int
    block_number: int
    block_time: datetime
    owner: str
    sell_token: str
    buy_token: str
    sell_amount: int
    buy_amount: int
    fee_amount: int
    order_uid: str


@dataclass(frozen=True)
class Token:
    address: str
    symbol: str | None
    decimals: int | None


def chunk_ranges(from_block: int, to_block: int, size: int) -> Iterator[tuple[int, int]]:
    """Split an inclusive block range into consecutive inclusive chunks of at most `size`."""
    if size < 1:
        raise ValueError("size must be at least 1")
    start = from_block
    while start <= to_block:
        end = min(start + size - 1, to_block)
        yield start, end
        start = end + 1


def settlement_contract(w3: Web3) -> Contract:
    abi = json.loads(ABI_PATH.read_text())
    return w3.eth.contract(address=SETTLEMENT_ADDRESS, abi=abi)


def decode_log(contract: Contract, log: Any, block_time: datetime) -> Trade | Settlement:
    """Turn one raw log into a Trade or a Settlement. Addresses are stored lowercase."""
    trade_topic = contract.events.Trade().topic
    is_trade = Web3.to_hex(log["topics"][0]) == trade_topic
    event = contract.events.Trade() if is_trade else contract.events.Settlement()
    decoded = event.process_log(log)
    args = decoded["args"]
    tx_hash = Web3.to_hex(decoded["transactionHash"])
    if not is_trade:
        return Settlement(
            tx_hash=tx_hash,
            log_index=decoded["logIndex"],
            block_number=decoded["blockNumber"],
            block_time=block_time,
            solver=args["solver"].lower(),
        )
    return Trade(
        tx_hash=tx_hash,
        log_index=decoded["logIndex"],
        block_number=decoded["blockNumber"],
        block_time=block_time,
        owner=args["owner"].lower(),
        sell_token=args["sellToken"].lower(),
        buy_token=args["buyToken"].lower(),
        sell_amount=args["sellAmount"],
        buy_amount=args["buyAmount"],
        fee_amount=args["feeAmount"],
        order_uid=Web3.to_hex(args["orderUid"]),
    )


def block_time_of(w3: Web3, log: Any) -> datetime:
    """Timestamp of the block that contains a log.

    Many nodes now return `blockTimestamp` inside each log. When it is missing
    we ask for the block header, which costs one extra RPC call per block.
    """
    raw = log.get("blockTimestamp")
    if raw is not None:
        timestamp = int(raw, 16) if isinstance(raw, str) else int(raw)
    else:
        timestamp = w3.eth.get_block(log["blockNumber"])["timestamp"]
    return datetime.fromtimestamp(timestamp, tz=UTC)


def fetch_events(
    w3: Web3, contract: Contract, from_block: int, to_block: int
) -> tuple[list[Trade], list[Settlement]]:
    """Fetch and decode all Trade and Settlement events in an inclusive block range."""
    wanted_topics = [contract.events.Trade().topic, contract.events.Settlement().topic]
    logs = w3.eth.get_logs(
        {
            "address": contract.address,
            "fromBlock": from_block,
            "toBlock": to_block,
            "topics": [wanted_topics],  # a nested list means "topic0 is any of these"
        }
    )
    block_times: dict[int, datetime] = {}
    trades: list[Trade] = []
    settlements: list[Settlement] = []
    for log in logs:
        number = log["blockNumber"]
        if number not in block_times:
            block_times[number] = block_time_of(w3, log)
        event = decode_log(contract, log, block_times[number])
        if isinstance(event, Trade):
            trades.append(event)
        else:
            settlements.append(event)
    return trades, settlements


def fetch_token(w3: Web3, address: str) -> Token:
    """Read symbol and decimals of an ERC-20 token.

    A field is None when the contract does not answer in the standard way (for
    example a reverted call, or a symbol stored as bytes32). Network errors are
    not caught here: they stop the run, and the next run retries the token.
    """
    if address == ETH_SENTINEL:
        return Token(address=address, symbol="ETH", decimals=18)
    erc20 = w3.eth.contract(address=Web3.to_checksum_address(address), abi=ERC20_ABI)
    try:
        decimals = erc20.functions.decimals().call()
    except (Web3Exception, OverflowError):
        decimals = None
    try:
        symbol = erc20.functions.symbol().call()
        # PostgreSQL text cannot hold NUL bytes, and a symbol should be short.
        symbol = symbol.replace("\x00", "").strip()[:32] or None
    except (Web3Exception, OverflowError, UnicodeDecodeError):
        symbol = None
    return Token(address=address, symbol=symbol, decimals=decimals)
