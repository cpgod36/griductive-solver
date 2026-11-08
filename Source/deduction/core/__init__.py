"""Game rules, data types and the Game Engine. Knows nothing about logic or the web."""

from .board import Board, CellId
from .clues import (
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
    parse_clue,
)
from .cnf import CNF, Clause, Literal, SatResult, SatSolver, SatStatus, SolverStats
from .engine import Classification, GameEngine, VerdictJudge, VerdictOutcome, VerdictResult
from .errors import (
    CoreError,
    InvalidCellError,
    InvalidRegionError,
    InvalidVerdictError,
    PuzzleFormatError,
    PuzzleIntegrityError,
)
from .puzzle import Character, Puzzle, load_puzzle, parse_puzzle
from .regions import ColumnRegion, ExplicitRegion, NeighborsRegion, Region, RowRegion, parse_region
from .state import CharacterInfo, PublicState, RevealedCard

__all__ = [
    "Board", "CellId", "Character", "CharacterInfo", "Classification", "Clause", "Clue", "CNF",
    "ColumnRegion", "CompareClue", "CoreError", "CountClue", "CountKind", "DifferentClue",
    "ExplicitRegion", "FactClue", "GameEngine", "InvalidCellError", "InvalidRegionError",
    "InvalidVerdictError", "Literal", "NeighborsRegion", "Parity", "ParityClue", "PublicState", "Puzzle",
    "PuzzleFormatError", "PuzzleIntegrityError", "Region", "Relation", "RevealedCard",
    "RowRegion", "SameClue", "SatResult", "SatSolver", "SatStatus", "SolverStats", "Status",
    "VerdictJudge", "VerdictOutcome", "VerdictResult", "load_puzzle", "parse_clue",
    "parse_puzzle", "parse_region",
]
