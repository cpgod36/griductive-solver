"""The public knowledge state: everything a player or the Logic Agent may see."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from typing import Any

from .board import Board, CellId
from .clues import Clue, Status


@dataclass(frozen=True)
class CharacterInfo:
    """What is printed on a card even while it is face-down."""

    cell: CellId
    name: str
    occupation: str


@dataclass(frozen=True)
class RevealedCard:
    """A face-up card. ``cell`` also serves as the identifier of its clue."""

    cell: CellId
    status: Status
    clue: Clue

    def to_dict(self) -> dict[str, Any]:
        return {"cell": self.cell, "status": self.status.value, "clue": self.clue.to_dict()}


@dataclass(frozen=True)
class PublicState:
    size: int
    characters: tuple[CharacterInfo, ...]  # Row-major order.
    revealed: tuple[RevealedCard, ...]  # Initial cards first, then in reveal order.

    @cached_property
    def board(self) -> Board:
        return Board(self.size)

    def card(self, cell: CellId) -> RevealedCard | None:
        """Return the face-up card at ``cell``, or ``None`` while it is face-down."""
        for card in self.revealed:
            if card.cell == cell:
                return card
        return None

    @property
    def unresolved(self) -> tuple[CellId, ...]:
        """Face-down cells in row-major order."""
        known = {card.cell for card in self.revealed}
        return tuple(cell for cell in self.board.cells if cell not in known)

    @property
    def is_solved(self) -> bool:
        return len(self.revealed) == self.size * self.size

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON form sent to the browser. Face-down cards carry no status or clue."""
        characters = []
        for info in self.characters:
            card = self.card(info.cell)
            characters.append(
                {
                    "cell": info.cell,
                    "name": info.name,
                    "occupation": info.occupation,
                    "status": card.status.value if card else None,
                    "clue": card.clue.to_dict() if card else None,
                }
            )
        return {
            "size": self.size,
            "characters": characters,
            "referenced": {
                card.cell: list(card.clue.referenced_cells(self.board)) for card in self.revealed
            },
            "solved": self.is_solved,
        }
