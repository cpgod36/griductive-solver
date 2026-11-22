"""Judge factory and public-state hint helper for the web layer.

Uses ``LogicAgent`` from ``deduction.logic.agent`` so every deduction, hint,
and step strictly operates on ``PublicState`` without inspecting hidden secrets.
"""

from __future__ import annotations

from dataclasses import dataclass

from deduction.core import (
    CellId,
    Classification,
    PublicState,
    Status,
    VerdictJudge,
)
from deduction.logic.agent import LogicAgent

NO_MOVE_REASONS = {
    "SOLVED": "The puzzle is solved: every card is face-up.",
    "STUCK": (
        "No face-down character is forced by the revealed clues: every one is UNKNOWN. "
        "A verdict now would be a guess."
    ),
    "INCONSISTENT": (
        "The revealed clues contradict each other: the public knowledge base is "
        "unsatisfiable (INCONSISTENT), so no verdict can be proved soundly."
    ),
}


def describe_no_move(state: PublicState, judge: VerdictJudge) -> dict[str, str]:
    """Explain why no verdict is provable: SOLVED, STUCK (all UNKNOWN) or INCONSISTENT."""
    if state.is_solved:
        status = "SOLVED"
    elif judge.classify(state, state.unresolved[0]) is Classification.INCONSISTENT:
        # An unsatisfiable KB makes every cell INCONSISTENT, so one cell is enough.
        status = "INCONSISTENT"
    else:
        status = "STUCK"
    return {"status": status, "reason": NO_MOVE_REASONS[status]}


@dataclass(frozen=True)
class HintSuggestion:
    """A provable next move derived solely from ``PublicState``."""

    cell: CellId
    status: Status
    supporting_clues: tuple[CellId, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "found": True,
            "cell": self.cell,
            "status": self.status.value,
            "supporting_clues": list(self.supporting_clues),
        }


def create_default_judge() -> VerdictJudge:
    """Create a fresh ``LogicAgent`` instance without sharing state."""
    return LogicAgent()


def _supporting_clues_for(state: PublicState, target_cell: CellId) -> tuple[CellId, ...]:
    """Fallback helper for custom ``VerdictJudge`` implementations without ``hint``."""
    board = state.board
    direct = [
        card.cell
        for card in state.revealed
        if target_cell in card.clue.referenced_cells(board)
    ]
    if direct:
        return tuple(direct)
    return tuple(card.cell for card in state.revealed)


def find_next_forced(state: PublicState, judge: VerdictJudge) -> tuple[CellId, Status] | None:
    """Return the first forced ``(cell, status)`` in row-major order, or ``None``."""
    if state.is_solved:
        return None
    if isinstance(judge, LogicAgent):
        return judge.next_forced_verdict(state)
    for cell in state.unresolved:
        classification = judge.classify(state, cell)
        if classification is Classification.INCONSISTENT:
            return None
        if classification is Classification.CRIMINAL:
            return cell, Status.CRIMINAL
        if classification is Classification.INNOCENT:
            return cell, Status.INNOCENT
    return None


def find_hint(state: PublicState, judge: VerdictJudge) -> HintSuggestion | None:
    """Find the first forced unresolved cell and its supporting clues, or ``None``."""
    if state.is_solved:
        return None
    if isinstance(judge, LogicAgent):
        hint = judge.hint(state)
        if hint is None:
            return None
        return HintSuggestion(
            cell=hint.cell,
            status=hint.status,
            supporting_clues=hint.supporting_clues,
        )
    forced = find_next_forced(state, judge)
    if forced is None:
        return None
    cell, status = forced
    return HintSuggestion(
        cell=cell,
        status=status,
        supporting_clues=_supporting_clues_for(state, cell),
    )
