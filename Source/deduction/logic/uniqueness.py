"""Offline uniqueness checking for the complete clue set and initial statuses.

This check does not prove that progressive reveal can finish without guessing.
Gameplay and Hint must continue to use only the public knowledge base.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from deduction.core import (
    Board, CellId, Clause, Clue, CNF, PuzzleFormatError, SatSolver, SolverStats, Status,
)
from .dpll import DpllSolver
from .encoder import encode_clue, variable_for_cell


@dataclass(frozen=True)
class UniquenessResult:
    """A count capped at two, witnesses and cumulative SAT solver statistics.

    ``solution_count == 2`` means at least two primary assignments exist.
    Witnesses contain only variable ids ``1..num_primary`` in row-major order;
    True means Criminal. Missing witnesses are None. Runtime is the sum of
    solver runtimes, excluding encoding, and sat_calls is either one or two.
    """

    solution_count: int
    first_solution: Mapping[int, bool] | None
    second_solution: Mapping[int, bool] | None
    sat_calls: int
    stats: SolverStats


def check_uniqueness(
    clues: Sequence[tuple[CellId, Clue]],
    board: Board,
    initial_statuses: Mapping[CellId, Status],
    *,
    solver: SatSolver | None = None,
) -> UniquenessResult:
    """Count zero, one or at least two assignments satisfying all inputs.

    ``clues`` pairs each owner cell with its clue, with at most one per owner.
    Subsets and empty clue lists are allowed for testing underconstrained sets.
    ``initial_statuses`` contains only the initially face-up cards' statuses;
    no other solution statuses are needed. Inputs are never modified.

    Owner cells and initial cells must be on the board. Duplicate owners and
    non-Status initial values raise PuzzleFormatError; clue validation is
    delegated to the encoder. Clues and initial units are ordered row-major
    so the default DPLL produces reproducible witnesses and search counts.

    Example::

        from deduction.core import SameClue

        result = check_uniqueness(
            [("A1", SameClue("A1", "B1"))],
            Board(2),
            {"A1": Status.INNOCENT},
        )
        # result.solution_count == 2: A2 and B2 are still unconstrained.
    """
    cnf = _build_complete_cnf(clues, board, initial_statuses)
    solver = solver if solver is not None else DpllSolver()
    first = solver.solve(cnf)
    if first.model is None:
        return UniquenessResult(0, None, None, 1, first.stats)

    first_solution = {var: first.model[var] for var in range(1, cnf.num_primary + 1)}
    # Require a different character assignment, regardless of auxiliary values.
    blocking_clause = tuple(-var if value else var for var, value in first_solution.items())
    blocked = CNF(cnf.num_primary, cnf.num_auxiliary, cnf.clauses + (blocking_clause,))
    second = solver.solve(blocked)
    second_solution = (
        {var: second.model[var] for var in range(1, cnf.num_primary + 1)}
        if second.model is not None else None
    )
    return UniquenessResult(
        1 if second_solution is None else 2,
        first_solution,
        second_solution,
        2,
        first.stats + second.stats,
    )


def _build_complete_cnf(
    clues: Sequence[tuple[CellId, Clue]],
    board: Board,
    initial_statuses: Mapping[CellId, Status],
) -> CNF:
    """Combine standalone encodings, moving auxiliaries into disjoint ranges."""
    num_primary = board.size * board.size
    num_auxiliary = 0
    clauses: list[Clause] = []
    owners: set[CellId] = set()
    for owner, clue in sorted(clues, key=lambda entry: board.index(entry[0])):
        if owner in owners:
            raise PuzzleFormatError(f"duplicate clue owner: {owner}")
        owners.add(owner)
        encoded = encode_clue(clue, board)
        # Each standalone encoding starts its auxiliaries at num_primary + 1.
        clauses.extend(
            tuple(
                literal if abs(literal) <= num_primary
                else literal + (num_auxiliary if literal > 0 else -num_auxiliary)
                for literal in clause
            )
            for clause in encoded.clauses
        )
        num_auxiliary += encoded.num_auxiliary

    for cell in sorted(initial_statuses, key=board.index):
        status = initial_statuses[cell]
        if not isinstance(status, Status):
            raise PuzzleFormatError(f"initial status for {cell} must be a Status value")
        variable = variable_for_cell(cell, board)
        clauses.append((variable if status is Status.CRIMINAL else -variable,))
    return CNF(num_primary, num_auxiliary, tuple(clauses))
