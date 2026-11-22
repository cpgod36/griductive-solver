"""Automatic CNF encoding for the six core templates, PARITY and COMPARE.

Primary variable ids follow ``board.index(cell) + 1``. Counting and comparison
clues use a direct combinatorial encoding. Parity uses a linear XOR chain with
auxiliary variables, allocated separately for each clue in a knowledge base.
"""

from __future__ import annotations

from itertools import combinations
from math import comb

from deduction.core import (
    Board,
    CellId,
    Clause,
    Clue,
    CNF,
    ColumnRegion,
    CompareClue,
    CountClue,
    CountKind,
    DifferentClue,
    ExplicitRegion,
    FactClue,
    InvalidRegionError,
    NeighborsRegion,
    Parity,
    ParityClue,
    PublicState,
    PuzzleFormatError,
    Region,
    Relation,
    RowRegion,
    SameClue,
    Status,
)


def variable_for_cell(cell: CellId, board: Board) -> int:
    """Return the primary DIMACS variable for a cell, validating its location."""
    return board.index(cell) + 1


def _validate_region(region: Region, board: Board) -> tuple[CellId, ...]:
    """Resolve core regions, also checking parameters passed without the parser."""
    if isinstance(region, RowRegion):
        if isinstance(region.row, bool) or not isinstance(region.row, int):
            raise InvalidRegionError("row must be an integer")
    elif isinstance(region, ColumnRegion):
        if not isinstance(region.column, str):
            raise InvalidRegionError("column must be a string")
    elif isinstance(region, NeighborsRegion):
        board.index(region.center)
    elif isinstance(region, ExplicitRegion):
        if not isinstance(region.cells, (tuple, list)):
            raise InvalidRegionError("explicit region cells must be a sequence of cell ids")
        for cell in region.cells:
            board.index(cell)
    else:
        raise InvalidRegionError(f"unsupported region type: {type(region).__name__}")
    return region.resolve(board)


def validate_clue(clue: Clue, board: Board) -> None:
    """Validate a core or extension clue before encoding.

    Invalid fields raise ``PuzzleFormatError``; invalid cells and regions keep
    the core's ``InvalidCellError`` and ``InvalidRegionError``.
    """
    if isinstance(clue, FactClue):
        board.index(clue.cell)
        if not isinstance(clue.status, Status):
            raise PuzzleFormatError("FACT status must be a Status value")
    elif isinstance(clue, (SameClue, DifferentClue)):
        board.index(clue.a)
        board.index(clue.b)
        if clue.a == clue.b:
            raise PuzzleFormatError("binary clues require two distinct cells")
    elif isinstance(clue, CountClue):
        if not isinstance(clue.kind, CountKind):
            raise PuzzleFormatError("count kind must be a CountKind value")
        cells = _validate_region(clue.region, board)
        if isinstance(clue.k, bool) or not isinstance(clue.k, int):
            raise PuzzleFormatError("count k must be an integer")
        if not 0 <= clue.k <= len(cells):
            raise PuzzleFormatError(f"count k must be in 0..{len(cells)}, got {clue.k}")
        n = len(cells)
        _check_clause_budget(
            (_at_most_size(n, clue.k) if clue.kind is not CountKind.AT_LEAST else 0)
            + (_at_least_size(n, clue.k) if clue.kind is not CountKind.AT_MOST else 0)
        )
    elif isinstance(clue, ParityClue):
        if not isinstance(clue.parity, Parity):
            raise PuzzleFormatError("parity must be a Parity value")
        _validate_region(clue.region, board)
    elif isinstance(clue, CompareClue):
        if not isinstance(clue.relation, Relation):
            raise PuzzleFormatError("comparison relation must be a Relation value")
        left = set(_validate_region(clue.left, board))
        right = set(_validate_region(clue.right, board))
        # Same reduction as _encode_compare: shared cells cancel out.
        m, t = len(left ^ right), len(right - left)
        sizes = {
            Relation.MORE: _at_least_size(m, t + 1),
            Relation.FEWER: _at_most_size(m, t - 1),
            Relation.EQUAL: _at_least_size(m, t) + _at_most_size(m, t),
        }
        _check_clause_budget(sizes[clue.relation])
    else:
        raise TypeError(f"unsupported clue type: {type(clue).__name__}")


# The direct (combinatorial) cardinality encoding grows like C(n, k). Regions in
# this game are small (a row, a column, at most 8 neighbours), but a hand-made
# puzzle could ask for "exactly 12 of 25 cells", about ten million clauses.
# Such a clue is rejected instead of freezing the solver or the web server.
MAX_CLAUSES_PER_CLUE = 100_000


def _at_most_size(n: int, k: int) -> int:
    """Number of clauses ``_at_most`` produces for n literals."""
    if k < 0:
        return 1
    return 0 if k >= n else comb(n, k + 1)


def _at_least_size(n: int, k: int) -> int:
    """Number of clauses ``_at_least`` produces for n literals."""
    if k <= 0:
        return 0
    return 1 if k > n else comb(n, n - k + 1)


def _check_clause_budget(clauses: int) -> None:
    if clauses > MAX_CLAUSES_PER_CLUE:
        raise PuzzleFormatError(
            f"clue would need {clauses} CNF clauses with the direct encoding "
            f"(limit {MAX_CLAUSES_PER_CLUE}); use a smaller region"
        )


def _at_most(literals: tuple[int, ...], k: int) -> tuple[Clause, ...]:
    """Count true literals, allowing negative literals and impossible bounds."""
    if k < 0:
        return ((),)  # False: even zero true literals exceeds a negative bound.
    if k >= len(literals):
        return ()
    # No group of k + 1 literals may be entirely true.
    return tuple(
        tuple(-literal for literal in group)
        for group in combinations(literals, k + 1)
    )


def _at_least(literals: tuple[int, ...], k: int) -> tuple[Clause, ...]:
    if k <= 0:
        return ()
    if k > len(literals):
        return ((),)
    # No group of n - k + 1 literals may be entirely false.
    return tuple(combinations(literals, len(literals) - k + 1))


def _encode_parity(
    variables: tuple[int, ...],
    parity: Parity,
    next_auxiliary: int,
) -> tuple[tuple[Clause, ...], int]:
    """Encode parity with n - 2 auxiliary prefix XORs when n >= 2.

    Each prefix is defined by an equivalence, so every satisfying primary
    assignment has exactly one extension to auxiliary variables.
    """
    if not variables:
        return (() if parity is Parity.EVEN else ((),)), next_auxiliary
    if len(variables) == 1:
        literal = variables[0] if parity is Parity.ODD else -variables[0]
        return ((literal,),), next_auxiliary

    clauses: list[Clause] = []
    prefix = variables[0]
    for variable in variables[1:-1]:
        auxiliary = next_auxiliary
        next_auxiliary += 1
        # auxiliary <-> (prefix XOR variable).
        clauses.extend(
            (
                (prefix, variable, -auxiliary),
                (-prefix, -variable, -auxiliary),
                (prefix, -variable, auxiliary),
                (-prefix, variable, auxiliary),
            )
        )
        prefix = auxiliary
    last = variables[-1]
    if parity is Parity.ODD:
        clauses.extend(((prefix, last), (-prefix, -last)))
    else:
        clauses.extend(((-prefix, last), (prefix, -last)))
    return tuple(clauses), next_auxiliary


def _encode_compare(clue: CompareClue, board: Board) -> tuple[Clause, ...]:
    """Cancel shared cells, then compare counts through signed cardinality.

    Let A = left minus right and B = right minus left. For the literals
    (C_a for a in A) and (NOT C_b for b in B), the true-literal count is
    count(A) - count(B) + len(B). Compare it with len(B).
    """
    left = clue.left.resolve(board)
    right = clue.right.resolve(board)
    shared = set(left) & set(right)
    left_only = tuple(variable_for_cell(cell, board) for cell in left if cell not in shared)
    right_only = tuple(variable_for_cell(cell, board) for cell in right if cell not in shared)
    literals = left_only + tuple(-variable for variable in right_only)
    threshold = len(right_only)
    if clue.relation is Relation.MORE:
        return _at_least(literals, threshold + 1)
    if clue.relation is Relation.FEWER:
        return _at_most(literals, threshold - 1)
    return _at_least(literals, threshold) + _at_most(literals, threshold)


def _encode_clue(
    clue: Clue,
    board: Board,
    next_auxiliary: int,
) -> tuple[tuple[Clause, ...], int]:
    """Encode using a caller-owned auxiliary counter, without global state."""
    validate_clue(clue, board)
    clauses: tuple[Clause, ...]
    if isinstance(clue, FactClue):
        variable = variable_for_cell(clue.cell, board)
        literal = variable if clue.status is Status.CRIMINAL else -variable
        clauses = ((literal,),)
    elif isinstance(clue, SameClue):
        a = variable_for_cell(clue.a, board)
        b = variable_for_cell(clue.b, board)
        clauses = ((-a, b), (a, -b))
    elif isinstance(clue, DifferentClue):
        a = variable_for_cell(clue.a, board)
        b = variable_for_cell(clue.b, board)
        clauses = ((a, b), (-a, -b))
    elif isinstance(clue, CountClue):
        variables = tuple(variable_for_cell(cell, board) for cell in clue.region.resolve(board))
        if clue.kind is CountKind.AT_LEAST:
            clauses = _at_least(variables, clue.k)
        elif clue.kind is CountKind.AT_MOST:
            clauses = _at_most(variables, clue.k)
        else:
            clauses = _at_least(variables, clue.k) + _at_most(variables, clue.k)
    elif isinstance(clue, ParityClue):
        variables = tuple(variable_for_cell(cell, board) for cell in clue.region.resolve(board))
        return _encode_parity(variables, clue.parity, next_auxiliary)
    elif isinstance(clue, CompareClue):
        clauses = _encode_compare(clue, board)
    else:
        raise TypeError(f"unsupported clue type: {type(clue).__name__}")
    return clauses, next_auxiliary


def encode_clue(clue: Clue, board: Board) -> CNF:
    """Encode one clue, allocating any auxiliaries immediately after primaries.

    Clause order and variable allocation are deterministic. Use
    ``build_knowledge_base`` to combine public clues: blindly concatenating
    standalone CNFs may reuse the same auxiliary ids for different clues.
    """
    num_primary = board.size * board.size
    clauses, next_auxiliary = _encode_clue(clue, board, num_primary + 1)
    return CNF(
        num_primary=num_primary,
        num_auxiliary=next_auxiliary - num_primary - 1,
        clauses=clauses,
    )


def build_knowledge_base(state: PublicState) -> CNF:
    """Encode only revealed clues and statuses, including the initial face-up cards.

    No complete puzzle or hidden data is accepted. Contradictory public facts
    remain contradictory clauses for the SAT solver to detect. Auxiliary ids
    are shared across the build, but each clue receives its own fresh range.
    """
    board = state.board
    num_primary = board.size * board.size
    next_auxiliary = num_primary + 1
    clauses: list[Clause] = []
    for card in state.revealed:
        variable = variable_for_cell(card.cell, board)
        if not isinstance(card.status, Status):
            raise PuzzleFormatError("revealed status must be a Status value")
        clue_clauses, next_auxiliary = _encode_clue(card.clue, board, next_auxiliary)
        clauses.extend(clue_clauses)
        literal = variable if card.status is Status.CRIMINAL else -variable
        clauses.append((literal,))
    return CNF(
        num_primary=num_primary,
        num_auxiliary=next_auxiliary - num_primary - 1,
        clauses=tuple(clauses),
    )
