"""The complete puzzle, including its hidden solution, and the JSON loader.

A ``Puzzle`` holds secrets. Only ``GameEngine`` and offline tools may use it;
``deduction.logic`` works from ``PublicState`` and must never import this module.
"""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

from ._parsing import (
    require_enum,
    require_int,
    require_keys,
    require_list,
    require_mapping,
    require_str,
)
from .board import Board, CellId
from .clues import Clue, Status, parse_clue
from .errors import CoreError, PuzzleFormatError


@dataclass(frozen=True)
class Character:
    cell: CellId
    name: str
    occupation: str
    status: Status
    clue: Clue


@dataclass(frozen=True)
class Puzzle:
    name: str
    size: int
    characters: tuple[Character, ...]  # Row-major order.
    initial: tuple[CellId, ...]  # Face-up cells, row-major order.

    @cached_property
    def board(self) -> Board:
        return Board(self.size)

    def character(self, cell: CellId) -> Character:
        return self.characters[self.board.index(cell)]


def _parse_character(data: Any, where: str) -> Character:
    data = require_mapping(data, where)
    require_keys(data, {"cell", "name", "occupation", "status", "clue"}, where)
    return Character(
        cell=require_str(data["cell"], f"{where}.cell"),
        name=require_str(data["name"], f"{where}.name"),
        occupation=require_str(data["occupation"], f"{where}.occupation"),
        status=require_enum(Status, data["status"], f"{where}.status"),
        clue=parse_clue(data["clue"], f"{where}.clue"),
    )


def _parse_board(value: Any) -> Board:
    size = require_int(value, "size")
    try:
        return Board(size)
    except CoreError as error:
        raise PuzzleFormatError(f"size: {error}") from None


def _order_characters(entries: list[Character], board: Board) -> tuple[Character, ...]:
    """Check that each cell has exactly one character and sort them row-major."""
    by_cell: dict[CellId, Character] = {}
    for position, character in enumerate(entries):
        if not board.contains(character.cell):
            raise PuzzleFormatError(f"characters[{position}].cell: {character.cell!r} is not on the board")
        if character.cell in by_cell:
            raise PuzzleFormatError(f"characters[{position}].cell: duplicate cell {character.cell}")
        by_cell[character.cell] = character
    missing = [cell for cell in board.cells if cell not in by_cell]
    if missing:
        raise PuzzleFormatError(f"characters: no character for cell(s) {missing}")
    return tuple(by_cell[cell] for cell in board.cells)


def _alphabetical_key(name: str) -> str:
    """Compare letters without diacritics, so Vietnamese names sort as people read them."""
    decomposed = unicodedata.normalize("NFD", name.casefold().replace("đ", "d"))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _check_names(characters: tuple[Character, ...]) -> None:
    """Names must be unique and alphabetical in row-major order, as the spec states."""
    keys = [unicodedata.normalize("NFC", character.name).casefold() for character in characters]
    if len(set(keys)) != len(keys):
        raise PuzzleFormatError("characters: display names must be unique")
    for earlier, later in zip(characters, characters[1:]):
        if _alphabetical_key(earlier.name) > _alphabetical_key(later.name):
            raise PuzzleFormatError(
                f"characters: names must be alphabetical in row-major order, "
                f"but {earlier.name} ({earlier.cell}) comes before {later.name} ({later.cell})"
            )


def _check_clue_references(characters: tuple[Character, ...], board: Board) -> None:
    for character in characters:
        try:
            character.clue.referenced_cells(board)
        except CoreError as error:
            raise PuzzleFormatError(f"clue of {character.cell}: {error}") from None


def _parse_initial(value: Any, board: Board) -> tuple[CellId, ...]:
    cells = [require_str(cell, f"initial[{i}]") for i, cell in enumerate(require_list(value, "initial"))]
    if not cells:
        raise PuzzleFormatError("initial: at least one card must start face-up")
    if len(set(cells)) != len(cells):
        raise PuzzleFormatError("initial: a cell is listed twice")
    for cell in cells:
        if not board.contains(cell):
            raise PuzzleFormatError(f"initial: {cell!r} is not on the board")
    return board.sort_cells(cells)


def parse_puzzle(data: Any) -> Puzzle:
    """Build a ``Puzzle`` from decoded JSON, or raise ``PuzzleFormatError``."""
    data = require_mapping(data, "puzzle")
    require_keys(data, {"name", "size", "characters", "initial"}, "puzzle")
    board = _parse_board(data["size"])
    entries = [
        _parse_character(entry, f"characters[{i}]")
        for i, entry in enumerate(require_list(data["characters"], "characters"))
    ]
    characters = _order_characters(entries, board)
    _check_names(characters)
    _check_clue_references(characters, board)
    return Puzzle(
        name=require_str(data["name"], "name"),
        size=board.size,
        characters=characters,
        initial=_parse_initial(data["initial"], board),
    )


def load_puzzle(path: str | Path) -> Puzzle:
    """Read and validate a puzzle JSON file."""
    path = Path(path)
    try:
        # utf-8-sig also accepts the byte-order mark that Windows editors may add.
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except UnicodeDecodeError:
        raise PuzzleFormatError(f"{path.name}: the file is not UTF-8 text") from None
    except json.JSONDecodeError as error:
        raise PuzzleFormatError(f"{path.name}: invalid JSON: {error}") from None
    return parse_puzzle(data)
