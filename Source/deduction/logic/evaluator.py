"""Direct clue semantics, independent of CNF encoding and SAT solving."""

from __future__ import annotations

from typing import Mapping

from deduction.core import (
    Board,
    CellId,
    Clue,
    CompareClue,
    CountClue,
    CountKind,
    DifferentClue,
    FactClue,
    Parity,
    ParityClue,
    Relation,
    SameClue,
    Status,
)


def evaluate_clue(
    clue: Clue,
    board: Board,
    assignment: Mapping[CellId, Status],
) -> bool:
    """Evaluate a valid core or extension clue on a complete board assignment.

    Every board cell must have a ``Status`` value, including cells not referenced
    by this clue. Incomplete assignments or invalid statuses raise ``ValueError``.
    The caller validates clue parameters before evaluation. This function does
    not import or call the encoder, construct CNF, or invoke a SAT solver.
    """
    if not isinstance(
        clue, (FactClue, SameClue, DifferentClue, CountClue, ParityClue, CompareClue)
    ):
        raise TypeError(f"unsupported clue type: {type(clue).__name__}")
    for cell in board.cells:
        if cell not in assignment:
            raise ValueError(f"assignment is missing cell {cell}")
        if not isinstance(assignment[cell], Status):
            raise ValueError(f"assignment for {cell} must be a Status value")

    if isinstance(clue, FactClue):
        board.index(clue.cell)
        return assignment[clue.cell] is clue.status
    if isinstance(clue, (SameClue, DifferentClue)):
        board.index(clue.a)
        board.index(clue.b)
        same = assignment[clue.a] is assignment[clue.b]
        return same if isinstance(clue, SameClue) else not same
    if isinstance(clue, CountClue):
        count = sum(
            assignment[cell] is Status.CRIMINAL for cell in clue.region.resolve(board)
        )
        if clue.kind is CountKind.EXACTLY:
            return count == clue.k
        if clue.kind is CountKind.AT_LEAST:
            return count >= clue.k
        if clue.kind is CountKind.AT_MOST:
            return count <= clue.k
        raise ValueError("count kind must be a CountKind value")
    if isinstance(clue, ParityClue):
        if not isinstance(clue.parity, Parity):
            raise ValueError("parity must be a Parity value")
        count = sum(
            assignment[cell] is Status.CRIMINAL for cell in clue.region.resolve(board)
        )
        return count % 2 == (1 if clue.parity is Parity.ODD else 0)
    if isinstance(clue, CompareClue):
        left_count = sum(
            assignment[cell] is Status.CRIMINAL for cell in clue.left.resolve(board)
        )
        right_count = sum(
            assignment[cell] is Status.CRIMINAL for cell in clue.right.resolve(board)
        )
        if clue.relation is Relation.MORE:
            return left_count > right_count
        if clue.relation is Relation.FEWER:
            return left_count < right_count
        if clue.relation is Relation.EQUAL:
            return left_count == right_count
        raise ValueError("comparison relation must be a Relation value")
    raise TypeError(f"unsupported clue type: {type(clue).__name__}")
