"""The Game Engine: sole owner of the hidden solution and unrevealed clues.

The engine decides nothing about logic. Whether a verdict is forced comes from
a ``VerdictJudge``, which is given only the public state. This keeps ``core``
independent of ``logic`` and makes every reveal pass through one proof check.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import threading
from typing import Any, Protocol, runtime_checkable

from .board import CellId
from .clues import Status
from .errors import InvalidCellError, InvalidVerdictError, PuzzleIntegrityError
from .puzzle import Puzzle
from .state import CharacterInfo, PublicState, RevealedCard


class Classification(str, Enum):
    """What the public knowledge base entails about one character."""

    CRIMINAL = "CRIMINAL"
    INNOCENT = "INNOCENT"
    UNKNOWN = "UNKNOWN"
    INCONSISTENT = "INCONSISTENT"


@runtime_checkable
class VerdictJudge(Protocol):
    """Implemented by the Logic Agent."""

    def classify(self, state: PublicState, cell: CellId) -> Classification:
        ...


class VerdictOutcome(str, Enum):
    ACCEPTED = "ACCEPTED"
    NOT_PROVABLE = "NOT_PROVABLE"
    CONTRADICTED = "CONTRADICTED"
    INCONSISTENT = "INCONSISTENT"
    ALREADY_RESOLVED = "ALREADY_RESOLVED"


@dataclass(frozen=True)
class VerdictResult:
    outcome: VerdictOutcome
    card: RevealedCard | None = None  # Present only when the verdict is accepted.

    @property
    def accepted(self) -> bool:
        return self.outcome is VerdictOutcome.ACCEPTED

    def to_dict(self) -> dict[str, Any]:
        return {
            "outcome": self.outcome.value,
            "card": self.card.to_dict() if self.card else None,
        }


class GameEngine:
    """Runs one play-through of a puzzle."""

    def __init__(self, puzzle: Puzzle, judge: VerdictJudge) -> None:
        self._puzzle = puzzle
        self._judge = judge
        self._characters = tuple(
            CharacterInfo(c.cell, c.name, c.occupation) for c in puzzle.characters
        )
        self._revealed: list[RevealedCard] = []
        # A verdict is checked and then applied; the lock keeps that pair atomic
        # when several threads (e.g. web requests) share one engine.
        self._lock = threading.RLock()
        self.restart()

    def restart(self) -> None:
        """Return to the initial face-up cards."""
        with self._lock:
            self._revealed = [self._card_at(cell) for cell in self._puzzle.initial]

    def public_state(self) -> PublicState:
        with self._lock:
            return PublicState(self._puzzle.size, self._characters, tuple(self._revealed))

    @property
    def is_solved(self) -> bool:
        return self.public_state().is_solved

    def submit_verdict(self, cell: CellId, status: Status) -> VerdictResult:
        """Accept ``status`` for ``cell`` only if the public knowledge forces it.

        A rejected verdict leaves the game unchanged and reveals nothing.
        """
        with self._lock:
            return self._submit_verdict(cell, status)

    def _submit_verdict(self, cell: CellId, status: Status) -> VerdictResult:
        state = self.public_state()
        if not state.board.contains(cell):
            raise InvalidCellError(f"cell {cell!r} is not on the board")
        try:
            verdict = Status(status)
        except ValueError:
            raise InvalidVerdictError(f"verdict must be CRIMINAL or INNOCENT, got {status!r}") from None
        if state.card(cell) is not None:
            return VerdictResult(VerdictOutcome.ALREADY_RESOLVED)

        classification = self._judge.classify(state, cell)
        if classification is Classification.INCONSISTENT:
            return VerdictResult(VerdictOutcome.INCONSISTENT)
        if classification is Classification.UNKNOWN:
            return VerdictResult(VerdictOutcome.NOT_PROVABLE)
        if classification.value != verdict.value:
            return VerdictResult(VerdictOutcome.CONTRADICTED)

        card = self._card_at(cell)
        if card.status is not verdict:
            # Deliberately vague: naming the cell would tell the player its hidden status.
            raise PuzzleIntegrityError("the puzzle data contradicts its own clues")
        self._revealed.append(card)
        return VerdictResult(VerdictOutcome.ACCEPTED, card)

    def _card_at(self, cell: CellId) -> RevealedCard:
        character = self._puzzle.character(cell)
        return RevealedCard(character.cell, character.status, character.clue)
