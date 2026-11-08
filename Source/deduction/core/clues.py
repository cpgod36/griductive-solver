"""Structured clue types: the six required templates and two extensions.

Clues are plain immutable data. Converting them to CNF and evaluating them on
an assignment belong to ``deduction.logic``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Union

from ._parsing import require_enum, require_int, require_keys, require_mapping, require_str
from .board import Board, CellId
from .errors import PuzzleFormatError
from .regions import Region, parse_region


class Status(str, Enum):
    CRIMINAL = "CRIMINAL"
    INNOCENT = "INNOCENT"


class CountKind(str, Enum):
    EXACTLY = "EXACTLY"
    AT_LEAST = "AT_LEAST"
    AT_MOST = "AT_MOST"


class Parity(str, Enum):
    EVEN = "EVEN"
    ODD = "ODD"


class Relation(str, Enum):
    """How the left criminal count compares with the right one."""

    MORE = "MORE"
    FEWER = "FEWER"
    EQUAL = "EQUAL"


@dataclass(frozen=True)
class FactClue:
    """``cell`` has the given status."""

    cell: CellId
    status: Status

    def referenced_cells(self, board: Board) -> tuple[CellId, ...]:
        return board.sort_cells([self.cell])

    def to_dict(self) -> dict[str, Any]:
        return {"type": "FACT", "cell": self.cell, "status": self.status.value}


@dataclass(frozen=True)
class SameClue:
    """``a`` and ``b`` have the same status."""

    a: CellId
    b: CellId

    def referenced_cells(self, board: Board) -> tuple[CellId, ...]:
        return board.sort_cells([self.a, self.b])

    def to_dict(self) -> dict[str, Any]:
        return {"type": "SAME", "a": self.a, "b": self.b}


@dataclass(frozen=True)
class DifferentClue:
    """``a`` and ``b`` have different statuses."""

    a: CellId
    b: CellId

    def referenced_cells(self, board: Board) -> tuple[CellId, ...]:
        return board.sort_cells([self.a, self.b])

    def to_dict(self) -> dict[str, Any]:
        return {"type": "DIFFERENT", "a": self.a, "b": self.b}


@dataclass(frozen=True)
class CountClue:
    """The number of criminals in ``region`` is exactly, at least or at most ``k``."""

    kind: CountKind
    k: int
    region: Region

    def referenced_cells(self, board: Board) -> tuple[CellId, ...]:
        return board.sort_cells(self.region.resolve(board))

    def to_dict(self) -> dict[str, Any]:
        return {"type": self.kind.value, "k": self.k, "region": self.region.to_dict()}


@dataclass(frozen=True)
class ParityClue:
    """Extension: the number of criminals in ``region`` is even or odd."""

    parity: Parity
    region: Region

    def referenced_cells(self, board: Board) -> tuple[CellId, ...]:
        return board.sort_cells(self.region.resolve(board))

    def to_dict(self) -> dict[str, Any]:
        return {"type": "PARITY", "parity": self.parity.value, "region": self.region.to_dict()}


@dataclass(frozen=True)
class CompareClue:
    """Extension: count(left) is more than, fewer than or equal to count(right)."""

    left: Region
    relation: Relation
    right: Region

    def referenced_cells(self, board: Board) -> tuple[CellId, ...]:
        return board.sort_cells(self.left.resolve(board) + self.right.resolve(board))

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "COMPARE",
            "left": self.left.to_dict(),
            "relation": self.relation.value,
            "right": self.right.to_dict(),
        }


Clue = Union[FactClue, SameClue, DifferentClue, CountClue, ParityClue, CompareClue]


def parse_clue(data: Any, where: str = "clue") -> Clue:
    """Build a clue from its JSON object.

    This checks the shape only. Range checks such as ``0 <= k <= |R|`` belong
    to the encoder, as the spec requires.
    """
    data = require_mapping(data, where)
    kind = data.get("type")
    if kind == "FACT":
        require_keys(data, {"type", "cell", "status"}, where)
        return FactClue(
            require_str(data["cell"], f"{where}.cell"),
            require_enum(Status, data["status"], f"{where}.status"),
        )
    if kind in ("SAME", "DIFFERENT"):
        require_keys(data, {"type", "a", "b"}, where)
        pair = (require_str(data["a"], f"{where}.a"), require_str(data["b"], f"{where}.b"))
        return SameClue(*pair) if kind == "SAME" else DifferentClue(*pair)
    if kind in ("EXACTLY", "AT_LEAST", "AT_MOST"):
        require_keys(data, {"type", "k", "region"}, where)
        return CountClue(
            CountKind(kind),
            require_int(data["k"], f"{where}.k"),
            parse_region(data["region"], f"{where}.region"),
        )
    if kind == "PARITY":
        require_keys(data, {"type", "parity", "region"}, where)
        return ParityClue(
            require_enum(Parity, data["parity"], f"{where}.parity"),
            parse_region(data["region"], f"{where}.region"),
        )
    if kind == "COMPARE":
        require_keys(data, {"type", "left", "relation", "right"}, where)
        return CompareClue(
            parse_region(data["left"], f"{where}.left"),
            require_enum(Relation, data["relation"], f"{where}.relation"),
            parse_region(data["right"], f"{where}.right"),
        )
    raise PuzzleFormatError(f"{where}: unknown clue type {kind!r}")
