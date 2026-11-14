"""Judge factory and public-state hint helper for the web layer.

Uses ``LogicAgent`` from ``deduction.logic.agent`` when available, and falls back
to a small entailment judge built directly on ``DpllSolver`` and
``build_knowledge_base`` so the GUI can run independently during parallel work.
All reasoning operates strictly on ``PublicState``.
"""

from __future__ import annotations

from dataclasses import dataclass

from deduction.core import (
    CellId,
    Classification,
    InvalidCellError,
    PublicState,
    SatSolver,
    Status,
    VerdictJudge,
)
from deduction.logic.dpll import DpllSolver
from deduction.logic.encoder import build_knowledge_base, variable_for_cell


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


class _WebEntailmentJudge:
    """Minimal entailment judge backed by DPLL and the CNF encoder."""

    def __init__(self, solver: SatSolver | None = None) -> None:
        self._solver: SatSolver = solver if solver is not None else DpllSolver()

    def classify(self, state: PublicState, cell: CellId) -> Classification:
        if not state.board.contains(cell):
            raise InvalidCellError(f"cell {cell!r} is not on the board")
        kb = build_knowledge_base(state)
        var = variable_for_cell(cell, state.board)

        assume_innocent = self._solver.solve(kb, assumptions=(-var,))
        assume_criminal = self._solver.solve(kb, assumptions=(var,))

        if not assume_innocent.is_sat and not assume_criminal.is_sat:
            return Classification.INCONSISTENT
        if not assume_innocent.is_sat:
            return Classification.CRIMINAL
        if not assume_criminal.is_sat:
            return Classification.INNOCENT
        return Classification.UNKNOWN


def create_default_judge() -> VerdictJudge:
    """Create a fresh ``VerdictJudge`` instance without sharing state."""
    try:
        from deduction.logic.agent import LogicAgent  # type: ignore[import-not-found]
    except ImportError:
        return _WebEntailmentJudge()
    return LogicAgent()


def _supporting_clues_for(state: PublicState, target_cell: CellId) -> tuple[CellId, ...]:
    """Identify revealed clues relevant to ``target_cell`` from public data only."""
    board = state.board
    direct = [
        card.cell
        for card in state.revealed
        if target_cell in card.clue.referenced_cells(board)
    ]
    if direct:
        return tuple(direct)
    return tuple(card.cell for card in state.revealed)


def find_hint(state: PublicState, judge: VerdictJudge) -> HintSuggestion | None:
    """Find the first forced unresolved cell in row-major order, or ``None``."""
    if state.is_solved:
        return None
    for cell in state.unresolved:
        classification = judge.classify(state, cell)
        if classification is Classification.INCONSISTENT:
            return None
        if classification is Classification.CRIMINAL:
            return HintSuggestion(
                cell=cell,
                status=Status.CRIMINAL,
                supporting_clues=_supporting_clues_for(state, cell),
            )
        if classification is Classification.INNOCENT:
            return HintSuggestion(
                cell=cell,
                status=Status.INNOCENT,
                supporting_clues=_supporting_clues_for(state, cell),
            )
    return None
