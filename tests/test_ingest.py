import pytest

from cow_checks import ingest


def test_last_n_ends_at_the_finalized_block():
    args = ingest.parse_args(["--last", "300"])
    assert ingest.resolve_range(args, finalized=1000) == (701, 1000)


def test_explicit_range_is_kept():
    args = ingest.parse_args(["--from-block", "10", "--to-block", "20"])
    assert ingest.resolve_range(args, finalized=1000) == (10, 20)


def test_blocks_past_finality_are_refused():
    args = ingest.parse_args(["--from-block", "990", "--to-block", "1001"])
    with pytest.raises(SystemExit):
        ingest.resolve_range(args, finalized=1000)


def test_inverted_range_is_refused():
    args = ingest.parse_args(["--from-block", "20", "--to-block", "10"])
    with pytest.raises(SystemExit):
        ingest.resolve_range(args, finalized=1000)


@pytest.mark.parametrize(
    "argv", [[], ["--from-block", "1"], ["--from-block", "1", "--to-block", "2", "--last", "5"]]
)
def test_range_and_last_are_mutually_exclusive(argv):
    with pytest.raises(SystemExit):
        ingest.parse_args(argv)
