"""Command line entry point: python -m cow_checks.ingest --from-block A --to-block B"""

import argparse
import logging

from web3 import Web3

from cow_checks import chain, db
from cow_checks.config import Settings, load_settings

log = logging.getLogger("cow_checks")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ingest GPv2Settlement events into PostgreSQL.")
    parser.add_argument("--from-block", type=int, help="first block, inclusive")
    parser.add_argument("--to-block", type=int, help="last block, inclusive")
    parser.add_argument("--last", type=int, help="ingest the last N finalized blocks instead")
    args = parser.parse_args(argv)
    explicit_range = args.from_block is not None and args.to_block is not None
    if explicit_range == (args.last is not None):
        parser.error("use either --from-block with --to-block, or --last")
    return args


def resolve_range(args: argparse.Namespace, finalized: int) -> tuple[int, int]:
    """Return the inclusive block range to ingest, never going past the finalized block."""
    if args.last is not None:
        if args.last < 1:
            raise SystemExit("--last must be at least 1")
        return finalized - args.last + 1, finalized
    if args.from_block > args.to_block:
        raise SystemExit("--from-block must not be greater than --to-block")
    if args.to_block > finalized:
        # Blocks that are not finalized can still be reorganised, and this
        # pipeline never rewrites rows. So it only reads finalized blocks.
        raise SystemExit(f"--to-block {args.to_block} is past the finalized block {finalized}")
    return args.from_block, args.to_block


def run(settings: Settings, args: argparse.Namespace) -> None:
    w3 = Web3(Web3.HTTPProvider(settings.rpc_url))
    contract = chain.settlement_contract(w3)
    finalized = w3.eth.get_block("finalized")["number"]
    from_block, to_block = resolve_range(args, finalized)
    log.info("ingesting blocks %s to %s", from_block, to_block)

    with db.connect(settings.database_url) as conn:
        db.create_schema(conn)
        for start, end in chain.chunk_ranges(from_block, to_block, settings.chunk_size):
            trades, settlements = chain.fetch_events(w3, contract, start, end)
            db.insert_chunk(conn, start, end, trades, settlements)
            log.info("%s-%s: %s settlements, %s trades", start, end, len(settlements), len(trades))

        missing = db.tokens_without_metadata(conn)
        log.info("fetching metadata for %s new tokens", len(missing))
        for address in missing:
            db.insert_token(conn, chain.fetch_token(w3, address))
    log.info("done")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    run(load_settings(), parse_args())


if __name__ == "__main__":
    main()
