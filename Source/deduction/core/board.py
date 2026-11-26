"""Board geometry: cell identifiers, rows, columns and neighbors.

A cell identifier is a column letter followed by a row number, so ``C2`` is
column C, row 2. Rows run top to bottom and columns run left to right. Every
function returning several cells uses row-major order: A1, B1, ..., A2, B2, ...
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cached_property
from typing import Iterable

from .errors import InvalidCellError, InvalidRegionError

CellId = str

MAX_SIZE = 26  # One letter per column.
_CELL_PATTERN = re.compile(r"([A-Z])([1-9][0-9]{0,2})")  # Rows never exceed MAX_SIZE.


def _make_cell_id(column: int, row: int) -> CellId:
    return f"{chr(ord('A') + column)}{row + 1}"


@dataclass(frozen=True)
class Board:
    """An N x N grid. Holds geometry only, never statuses or clues."""

    size: int

    def __post_init__(self) -> None:
        if isinstance(self.size, bool) or not isinstance(self.size, int):
            raise InvalidRegionError(f"board size must be an integer, got {self.size!r}")
        if not 1 <= self.size <= MAX_SIZE:
            raise InvalidRegionError(f"board size must be in 1..{MAX_SIZE}, got {self.size}")

    @cached_property
    def cells(self) -> tuple[CellId, ...]:
        return tuple(
            _make_cell_id(column, row)
            for row in range(self.size)
            for column in range(self.size)
        )

    def position(self, cell: CellId) -> tuple[int, int]:
        """Return the zero-based ``(column, row)`` of a cell."""
        match = _CELL_PATTERN.fullmatch(cell) if isinstance(cell, str) else None
        if match is None:
            raise InvalidCellError(f"malformed cell identifier: {cell!r}")
        column = ord(match.group(1)) - ord("A")
        row = int(match.group(2)) - 1
        if column >= self.size or row >= self.size:
            raise InvalidCellError(f"cell {cell} is outside the {self.size}x{self.size} board")
        return column, row

    def contains(self, cell: CellId) -> bool:
        try:
            self.position(cell)
        except InvalidCellError:
            return False
        return True

    def index(self, cell: CellId) -> int:
        """Return the zero-based row-major index of a cell."""
        column, row = self.position(cell)
        return row * self.size + column

    def sort_cells(self, cells: Iterable[CellId]) -> tuple[CellId, ...]:
        """Return the distinct cells in row-major order."""
        return tuple(sorted(set(cells), key=self.index))

    def row(self, number: int) -> tuple[CellId, ...]:
        """Return row ``number``, counted from 1."""
        if not 1 <= number <= self.size:
            raise InvalidRegionError(f"row {number} is outside the board")
        return tuple(_make_cell_id(column, number - 1) for column in range(self.size))

    def column(self, letter: str) -> tuple[CellId, ...]:
        """Return the column named by ``letter``."""
        if len(letter) != 1 or not "A" <= letter < chr(ord("A") + self.size):
            raise InvalidRegionError(f"column {letter!r} is outside the board")
        index = ord(letter) - ord("A")
        return tuple(_make_cell_id(index, row) for row in range(self.size))

    def neighbors(self, cell: CellId) -> tuple[CellId, ...]:
        """Return the cells touching ``cell`` by side or corner, excluding itself."""
        column, row = self.position(cell)
        return tuple(
            _make_cell_id(c, r)
            for r in range(max(row - 1, 0), min(row + 2, self.size))
            for c in range(max(column - 1, 0), min(column + 2, self.size))
            if (c, r) != (column, row)
        )
