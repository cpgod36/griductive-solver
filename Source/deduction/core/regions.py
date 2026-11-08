"""Regions: named groups of cells that clues count over."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Union

from ._parsing import require_int, require_keys, require_list, require_mapping, require_str
from .board import Board, CellId
from .errors import InvalidRegionError, PuzzleFormatError


@dataclass(frozen=True)
class RowRegion:
    row: int

    def resolve(self, board: Board) -> tuple[CellId, ...]:
        return board.row(self.row)

    def to_dict(self) -> dict[str, Any]:
        return {"type": "ROW", "row": self.row}


@dataclass(frozen=True)
class ColumnRegion:
    column: str

    def resolve(self, board: Board) -> tuple[CellId, ...]:
        return board.column(self.column)

    def to_dict(self) -> dict[str, Any]:
        return {"type": "COLUMN", "column": self.column}


@dataclass(frozen=True)
class NeighborsRegion:
    center: CellId

    def resolve(self, board: Board) -> tuple[CellId, ...]:
        return board.neighbors(self.center)

    def to_dict(self) -> dict[str, Any]:
        return {"type": "NEIGHBORS", "of": self.center}


@dataclass(frozen=True)
class ExplicitRegion:
    cells: tuple[CellId, ...]

    def resolve(self, board: Board) -> tuple[CellId, ...]:
        if not self.cells:
            raise InvalidRegionError("an explicit region needs at least one cell")
        if len(set(self.cells)) != len(self.cells):
            raise InvalidRegionError(f"explicit region repeats a cell: {list(self.cells)}")
        return board.sort_cells(self.cells)

    def to_dict(self) -> dict[str, Any]:
        return {"type": "CELLS", "cells": list(self.cells)}


Region = Union[RowRegion, ColumnRegion, NeighborsRegion, ExplicitRegion]


def parse_region(data: Any, where: str = "region") -> Region:
    """Build a region from its JSON object. Board membership is checked by ``resolve``."""
    data = require_mapping(data, where)
    kind = data.get("type")
    if kind == "ROW":
        require_keys(data, {"type", "row"}, where)
        return RowRegion(require_int(data["row"], f"{where}.row"))
    if kind == "COLUMN":
        require_keys(data, {"type", "column"}, where)
        return ColumnRegion(require_str(data["column"], f"{where}.column"))
    if kind == "NEIGHBORS":
        require_keys(data, {"type", "of"}, where)
        return NeighborsRegion(require_str(data["of"], f"{where}.of"))
    if kind == "CELLS":
        require_keys(data, {"type", "cells"}, where)
        cells = require_list(data["cells"], f"{where}.cells")
        return ExplicitRegion(
            tuple(require_str(cell, f"{where}.cells[{i}]") for i, cell in enumerate(cells))
        )
    raise PuzzleFormatError(f"{where}: unknown region type {kind!r}")
