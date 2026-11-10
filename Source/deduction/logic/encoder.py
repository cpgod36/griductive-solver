"""Automatic CNF encoding for the six core clue templates.

Primary variable ids follow ``board.index(cell) + 1``. Counting clues use a
combinatorial encoding, suitable for the small regions in this project, and
allocate no auxiliary variables. PARITY and COMPARE belong to the next milestone.
"""

from __future__ import annotations

from itertools import combinations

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
    ParityClue,
    PublicState,
    PuzzleFormatError,
    Region,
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
    """Validate one core clue before encoding.

    Invalid fields raise ``PuzzleFormatError``; invalid cells and regions keep
    the core's ``InvalidCellError`` and ``InvalidRegionError``. Extensions raise
    ``NotImplementedError`` until their encoding is implemented.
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
    elif isinstance(clue, (ParityClue, CompareClue)):
        raise NotImplementedError("PARITY and COMPARE are not implemented yet")
    else:
        raise TypeError(f"unsupported clue type: {type(clue).__name__}")


def _at_most(variables: tuple[int, ...], k: int) -> tuple[Clause, ...]:
    # No group of k + 1 variables may be entirely true. When k == n, there
    # are no such groups and the conjunction is true (no clauses).
    return tuple(
        tuple(-variable for variable in group)
        for group in combinations(variables, k + 1)
    )


def _at_least(variables: tuple[int, ...], k: int) -> tuple[Clause, ...]:
    # No group of n - k + 1 variables may be entirely false. For k == 0,
    # there are no such groups and no clauses are needed.
    return tuple(combinations(variables, len(variables) - k + 1))


def encode_clue(clue: Clue, board: Board) -> CNF:
    """Encode a validated core clue; the result always has N squared primaries.

    All six core templates use only primary variables, so independently encoded
    clues can be combined by concatenating their clauses. Clause order is stable.
    """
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
    else:
        # validate_clue rejects unsupported templates before any formula is built.
        raise TypeError(f"unsupported clue type: {type(clue).__name__}")
    return CNF(num_primary=board.size * board.size, num_auxiliary=0, clauses=clauses)


def build_knowledge_base(state: PublicState) -> CNF:
    """Encode only revealed clues and statuses, including the initial face-up cards.

    No complete puzzle or hidden data is accepted. Contradictory public facts
    remain contradictory clauses for the SAT solver to detect.
    """
    board = state.board
    clauses: list[Clause] = []
    for card in state.revealed:
        variable = variable_for_cell(card.cell, board)
        if not isinstance(card.status, Status):
            raise PuzzleFormatError("revealed status must be a Status value")
        clauses.extend(encode_clue(card.clue, board).clauses)
        literal = variable if card.status is Status.CRIMINAL else -variable
        clauses.append((literal,))
    return CNF(
        num_primary=board.size * board.size,
        num_auxiliary=0,
        clauses=tuple(clauses),
    )
