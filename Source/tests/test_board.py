import pytest

from deduction.core import (
    Board,
    ColumnRegion,
    ExplicitRegion,
    InvalidCellError,
    InvalidRegionError,
    NeighborsRegion,
    PuzzleFormatError,
    RowRegion,
    parse_region,
)


def test_cells_are_row_major():
    assert Board(2).cells == ("A1", "B1", "A2", "B2")


def test_cell_c2_is_column_c_row_2():
    assert Board(3).position("C2") == (2, 1)


@pytest.mark.parametrize("bad", ["", "A0", "a1", "1A", "AA1", "A01", "D1", "A4", 7, None])
def test_invalid_cells_are_rejected(bad):
    board = Board(3)
    assert not board.contains(bad)
    with pytest.raises(InvalidCellError):
        board.position(bad)


@pytest.mark.parametrize("size", [0, -1, 27, True, "3"])
def test_invalid_board_sizes(size):
    with pytest.raises(InvalidRegionError):
        Board(size)


def test_row_and_column():
    board = Board(3)
    assert board.row(2) == ("A2", "B2", "C2")
    assert board.column("B") == ("B1", "B2", "B3")


@pytest.mark.parametrize("call", [lambda b: b.row(0), lambda b: b.row(4), lambda b: b.column("D"), lambda b: b.column("AB")])
def test_row_or_column_outside_board(call):
    with pytest.raises(InvalidRegionError):
        call(Board(3))


@pytest.mark.parametrize(
    "cell, expected",
    [
        ("B2", ("A1", "B1", "C1", "A2", "C2", "A3", "B3", "C3")),  # Interior: 8.
        ("A1", ("B1", "A2", "B2")),  # Corner: 3.
        ("B1", ("A1", "C1", "A2", "B2", "C2")),  # Edge: 5.
        ("C3", ("B2", "C2", "B3")),  # Opposite corner: 3.
    ],
)
def test_neighbors_exclude_the_cell_and_respect_edges(cell, expected):
    assert Board(3).neighbors(cell) == expected


def test_regions_resolve_row_major():
    board = Board(3)
    assert RowRegion(1).resolve(board) == ("A1", "B1", "C1")
    assert ColumnRegion("C").resolve(board) == ("C1", "C2", "C3")
    assert NeighborsRegion("A1").resolve(board) == ("B1", "A2", "B2")
    assert ExplicitRegion(("C3", "A1")).resolve(board) == ("A1", "C3")


@pytest.mark.parametrize("cells", [(), ("A1", "A1")])
def test_explicit_region_must_be_non_empty_and_distinct(cells):
    with pytest.raises(InvalidRegionError):
        ExplicitRegion(cells).resolve(Board(3))


def test_explicit_region_rejects_off_board_cell():
    with pytest.raises(InvalidCellError):
        ExplicitRegion(("A1", "Z9")).resolve(Board(3))


@pytest.mark.parametrize(
    "region",
    [RowRegion(2), ColumnRegion("A"), NeighborsRegion("B2"), ExplicitRegion(("A1", "C3"))],
)
def test_region_json_round_trip(region):
    assert parse_region(region.to_dict()) == region


@pytest.mark.parametrize(
    "data",
    [
        {"type": "DIAGONAL"},
        {"type": "ROW"},
        {"type": "ROW", "row": "1"},
        {"type": "ROW", "row": True},
        {"type": "ROW", "row": 1, "extra": 2},
        {"type": "CELLS", "cells": "A1"},
        "ROW",
    ],
)
def test_malformed_regions(data):
    with pytest.raises(PuzzleFormatError):
        parse_region(data)


def test_row_number_with_thousands_of_digits_is_a_clean_invalid_cell():
    huge = "A" + "9" * 5000
    assert not Board(3).contains(huge)
    with pytest.raises(InvalidCellError):
        Board(3).position(huge)
