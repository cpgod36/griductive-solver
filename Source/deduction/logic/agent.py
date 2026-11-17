"""The Deductive Logic Agent: entailment classification and no-guess deduction loop.

The agent operates strictly on ``PublicState`` and never inspects hidden puzzle
solutions or unrevealed clues. Every verdict is backed by an unsatisfiability
proof of its negation under the current public knowledge base ``KB_t``.
"""

from __future__ import annotations

from typing import Callable, Sequence

from deduction.core import (
    CellId,
    Classification,
    CNF,
    GameEngine,
    InvalidCellError,
    Literal,
    PublicState,
    SatResult,
    SatSolver,
    SatStatus,
    SolverStats,
    Status,
    VerdictResult,
)
from .dpll import DpllSolver
from .encoder import build_knowledge_base, variable_for_cell

KnowledgeBaseBuilder = Callable[[PublicState], CNF]


class LogicAgent:
    """Deductive agent that classifies cells by entailment and never guesses."""

    def __init__(
        self,
        solver: SatSolver | None = None,
        kb_builder: KnowledgeBaseBuilder | None = None,
    ) -> None:
        self._solver: SatSolver = solver if solver is not None else DpllSolver()
        self._kb_builder: KnowledgeBaseBuilder = (
            kb_builder if kb_builder is not None else build_knowledge_base
        )
        self._stats = SolverStats()
        self._sat_calls = 0

    @property
    def stats(self) -> SolverStats:
        """Cumulative SAT solver statistics recorded by this agent."""
        return self._stats

    @property
    def sat_calls(self) -> int:
        """Total number of SAT queries issued by this agent."""
        return self._sat_calls

    def reset_stats(self) -> None:
        """Clear accumulated SAT call counts and solver statistics."""
        self._stats = SolverStats()
        self._sat_calls = 0

    def _query_sat(self, cnf: CNF, assumptions: Sequence[Literal] = ()) -> SatResult:
        result = self._solver.solve(cnf, assumptions)
        self._stats = self._stats + result.stats
        self._sat_calls += 1
        return result

    def classify_cnf(self, cnf: CNF, var: int) -> Classification:
        """Classify a 1-based primary variable ``var`` against ``cnf`` by entailment.

        Returns:
            - ``CRIMINAL`` if ``cnf AND -var`` is UNSAT (and ``cnf`` is SAT)
            - ``INNOCENT`` if ``cnf AND +var`` is UNSAT (and ``cnf`` is SAT)
            - ``UNKNOWN`` if both ``cnf AND -var`` and ``cnf AND +var`` are SAT
            - ``INCONSISTENT`` if ``cnf`` itself is UNSAT (both branches are UNSAT)
        """
        if not 1 <= var <= cnf.num_primary:
            raise ValueError(f"primary variable {var} is outside 1..{cnf.num_primary}")

        assume_innocent = self._query_sat(cnf, assumptions=(-var,))
        assume_criminal = self._query_sat(cnf, assumptions=(var,))

        if not assume_innocent.is_sat and not assume_criminal.is_sat:
            return Classification.INCONSISTENT
        if not assume_innocent.is_sat:
            return Classification.CRIMINAL
        if not assume_criminal.is_sat:
            return Classification.INNOCENT
        return Classification.UNKNOWN

    def classify(self, state: PublicState, cell: CellId) -> Classification:
        """Classify ``cell`` using only the public state ``KB_t``."""
        if not state.board.contains(cell):
            raise InvalidCellError(f"cell {cell!r} is not on the board")
        kb = self._kb_builder(state)
        var = variable_for_cell(cell, state.board)
        return self.classify_cnf(kb, var)

    def classify_unresolved(self, state: PublicState) -> dict[CellId, Classification]:
        """Classify every face-down cell in row-major order."""
        kb = self._kb_builder(state)
        board = state.board
        results: dict[CellId, Classification] = {}
        for cell in state.unresolved:
            results[cell] = self.classify_cnf(kb, variable_for_cell(cell, board))
        return results

    def next_forced_verdict(self, state: PublicState) -> tuple[CellId, Status] | None:
        """Return the first forced ``(cell, status)`` in row-major order, or ``None``.

        If the knowledge base is inconsistent or no unresolved cell is forced,
        returns ``None`` and never guesses.
        """
        if state.is_solved:
            return None

        kb = self._kb_builder(state)
        board = state.board
        for cell in state.unresolved:
            classification = self.classify_cnf(kb, variable_for_cell(cell, board))
            if classification is Classification.INCONSISTENT:
                return None
            if classification is Classification.CRIMINAL:
                return cell, Status.CRIMINAL
            if classification is Classification.INNOCENT:
                return cell, Status.INNOCENT
        return None

    def step(self, engine: GameEngine) -> VerdictResult | None:
        """Perform one forced deduction step on ``engine``, or return ``None`` if stuck."""
        state = engine.public_state()
        forced = self.next_forced_verdict(state)
        if forced is None:
            return None
        cell, status = forced
        return engine.submit_verdict(cell, status)

    def solve(self, engine: GameEngine) -> list[VerdictResult]:
        """Run the deduction loop until the puzzle is solved or no forced move exists.

        Never guesses: stops immediately when every remaining face-down cell is
        ``UNKNOWN`` or when ``INCONSISTENT`` is detected.
        """
        steps: list[VerdictResult] = []
        while not engine.is_solved:
            result = self.step(engine)
            if result is None or not result.accepted:
                break
            steps.append(result)
        return steps
