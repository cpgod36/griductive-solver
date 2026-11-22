"""CNF representation and the SAT solver interface.

Literals follow the DIMACS convention: ``+v`` means variable ``v`` is true and
``-v`` means it is false, with ``v >= 1``. Variables ``1..num_primary`` are the
characters' ``C_i`` in row-major order (true means Criminal). Any auxiliary
variables come after them, so the two groups never mix.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Mapping, Protocol, Sequence, runtime_checkable

Literal = int
Clause = tuple[Literal, ...]


@dataclass(frozen=True)
class CNF:
    num_primary: int
    num_auxiliary: int
    clauses: tuple[Clause, ...]

    def __post_init__(self) -> None:
        if self.num_primary < 0 or self.num_auxiliary < 0:
            raise ValueError("variable counts must not be negative")
        for clause in self.clauses:
            for literal in clause:
                # type() rather than isinstance(): bool is an int subclass but not a literal.
                if type(literal) is not int:
                    raise ValueError(f"literal {literal!r} must be an int")
                if literal == 0 or abs(literal) > self.num_vars:
                    raise ValueError(f"literal {literal} is outside 1..{self.num_vars}")

    @property
    def num_vars(self) -> int:
        return self.num_primary + self.num_auxiliary

    @property
    def num_clauses(self) -> int:
        return len(self.clauses)


class SatStatus(str, Enum):
    SAT = "SAT"
    UNSAT = "UNSAT"


@dataclass(frozen=True)
class SolverStats:
    decisions: int = 0
    propagations: int = 0
    backtracks: int = 0
    runtime_seconds: float = 0.0

    def __add__(self, other: "SolverStats") -> "SolverStats":
        return SolverStats(
            self.decisions + other.decisions,
            self.propagations + other.propagations,
            self.backtracks + other.backtracks,
            self.runtime_seconds + other.runtime_seconds,
        )


@dataclass(frozen=True)
class SatResult:
    status: SatStatus
    model: Mapping[int, bool] | None  # Complete assignment when SAT, otherwise None.
    stats: SolverStats = SolverStats()

    def __post_init__(self) -> None:
        if (self.status is SatStatus.SAT) != (self.model is not None):
            raise ValueError("a model must be present exactly when the result is SAT")

    @property
    def is_sat(self) -> bool:
        return self.status is SatStatus.SAT


@runtime_checkable
class SatSolver(Protocol):
    """Decide ``cnf`` under temporary unit ``assumptions``, without modifying it."""

    def solve(self, cnf: CNF, assumptions: Sequence[Literal] = ()) -> SatResult:
        ...
