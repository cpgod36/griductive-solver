import pytest

from deduction.core import (
    Board,
    ColumnRegion,
    CompareClue,
    CountClue,
    CountKind,
    DifferentClue,
    FactClue,
    Parity,
    ParityClue,
    PuzzleFormatError,
    Relation,
    RowRegion,
    SameClue,
    Status,
    parse_clue,
)

ALL_CLUES = [
    FactClue("A1", Status.CRIMINAL),
    SameClue("A1", "B2"),
    DifferentClue("A1", "B2"),
    CountClue(CountKind.EXACTLY, 1, RowRegion(1)),
    CountClue(CountKind.AT_LEAST, 2, ColumnRegion("B")),
    CountClue(CountKind.AT_MOST, 0, RowRegion(3)),
    ParityClue(Parity.ODD, RowRegion(2)),
    CompareClue(RowRegion(1), Relation.MORE, ColumnRegion("C")),
]


@pytest.mark.parametrize("clue", ALL_CLUES, ids=lambda c: type(c).__name__)
def test_clue_json_round_trip(clue):
    assert parse_clue(clue.to_dict()) == clue


def test_clues_are_hashable():
    assert len(set(ALL_CLUES)) == len(ALL_CLUES)


def test_referenced_cells():
    board = Board(3)
    assert FactClue("B2", Status.INNOCENT).referenced_cells(board) == ("B2",)
    assert SameClue("C3", "A1").referenced_cells(board) == ("A1", "C3")
    assert DifferentClue("B1", "A1").referenced_cells(board) == ("A1", "B1")
    assert CountClue(CountKind.EXACTLY, 1, RowRegion(1)).referenced_cells(board) == ("A1", "B1", "C1")
    assert ParityClue(Parity.EVEN, ColumnRegion("A")).referenced_cells(board) == ("A1", "A2", "A3")


def test_compare_references_the_union_of_both_regions_once():
    clue = CompareClue(RowRegion(1), Relation.EQUAL, ColumnRegion("A"))
    assert clue.referenced_cells(Board(3)) == ("A1", "B1", "C1", "A2", "A3")


@pytest.mark.parametrize(
    "data",
    [
        {"type": "GUESS"},
        {"cell": "A1"},
        {"type": "FACT", "cell": "A1"},
        {"type": "FACT", "cell": "A1", "status": "GUILTY"},
        {"type": "SAME", "a": "A1"},
        {"type": "EXACTLY", "k": "1", "region": {"type": "ROW", "row": 1}},
        {"type": "EXACTLY", "k": True, "region": {"type": "ROW", "row": 1}},
        {"type": "PARITY", "parity": "PRIME", "region": {"type": "ROW", "row": 1}},
        {"type": "COMPARE", "left": {"type": "ROW", "row": 1}, "relation": "DOUBLE", "right": {"type": "ROW", "row": 2}},
    ],
)
def test_malformed_clues(data):
    with pytest.raises(PuzzleFormatError):
        parse_clue(data)
