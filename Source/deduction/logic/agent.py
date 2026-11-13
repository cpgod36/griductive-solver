"""The Deductive Logic Agent: entailment classification and no-guess deduction loop.

The agent operates strictly on ``PublicState`` and never inspects hidden puzzle
solutions or unrevealed clues. Every verdict is backed by an unsatisfiability
proof of its negation under the current public knowledge base ``KB_t``.
"""

from __future__ import annotations

from itertools import combinations
from time import perf_counter
from typing import Callable, Sequence

from deduction.core import (
    Board,
    CellId,
    Classification,
    Clause,
    Clue,
    CNF,
    CompareClue,
    CountClue,
    CountKind,
    DifferentClue,
    FactClue,
    GameEngine,
    InvalidCellError,
    Literal,
    Parity,
    ParityClue,
    PublicState,
    Relation,
    SameClue,
    SatResult,
    SatSolver,
    SatStatus,
    SolverStats,
    Status,
    VerdictResult,
)

KnowledgeBaseBuilder = Callable[[PublicState], CNF]


def cell_variable(board: Board, cell: CellId) -> int:
    """Return the 1-based DIMACS variable index for ``cell`` in row-major order."""
    return board.index(cell) + 1


def _at_least_literals(literals: Sequence[Literal], k: int) -> list[Clause]:
    """Clauses enforcing that at least ``k`` of ``literals`` are true."""
    n = len(literals)
    if k <= 0:
        return []
    if k > n:
        return [()]
    clause_size = n - k + 1
    return [tuple(comb) for comb in combinations(literals, clause_size)]


def _at_most_literals(literals: Sequence[Literal], k: int) -> list[Clause]:
    """Clauses enforcing that at most ``k`` of ``literals`` are true."""
    n = len(literals)
    if k < 0:
        return [()]
    if k >= n:
        return []
    negated = tuple(-lit for lit in literals)
    return [tuple(comb) for comb in combinations(negated, k + 1)]


def _encode_clue_fallback(clue: Clue, board: Board) -> list[Clause]:
    """Convert a single revealed clue to CNF clauses over primary variables."""
    if isinstance(clue, FactClue):
        var = cell_variable(board, clue.cell)
        return [(var,) if clue.status is Status.CRIMINAL else (-var,)]

    if isinstance(clue, SameClue):
        va = cell_variable(board, clue.a)
        vb = cell_variable(board, clue.b)
        if va == vb:
            return []
        return [(-va, vb), (va, -vb)]

    if isinstance(clue, DifferentClue):
        va = cell_variable(board, clue.a)
        vb = cell_variable(board, clue.b)
        if va == vb:
            return [()]
        return [(va, vb), (-va, -vb)]

    if isinstance(clue, CountClue):
        cells = clue.region.resolve(board)
        lits = [cell_variable(board, c) for c in cells]
        if clue.kind is CountKind.AT_LEAST:
            return _at_least_literals(lits, clue.k)
        if clue.kind is CountKind.AT_MOST:
            return _at_most_literals(lits, clue.k)
        if clue.kind is CountKind.EXACTLY:
            return _at_least_literals(lits, clue.k) + _at_most_literals(lits, clue.k)

    if isinstance(clue, ParityClue):
        cells = clue.region.resolve(board)
        lits = [cell_variable(board, c) for c in cells]
        target_rem = 1 if clue.parity is Parity.ODD else 0
        clauses: list[Clause] = []
        n = len(lits)
        for true_count in range(n + 1):
            if true_count % 2 != target_rem:
                for true_indices in combinations(range(n), true_count):
                    true_set = set(true_indices)
                    clause = tuple(
                        -lits[i] if i in true_set else lits[i] for i in range(n)
                    )
                    clauses.append(clause)
        return clauses

    if isinstance(clue, CompareClue):
        left_cells = clue.left.resolve(board)
        right_cells = clue.right.resolve(board)
        left_only = [c for c in left_cells if c not in right_cells]
        right_only = [c for c in right_cells if c not in left_cells]
        # count(left_only) - count(right_only) = count(combined) - len(right_only)
        combined = [cell_variable(board, c) for c in left_only] + [
            -cell_variable(board, c) for c in right_only
        ]
        offset = len(right_only)
        if clue.relation is Relation.MORE:
            return _at_least_literals(combined, offset + 1)
        if clue.relation is Relation.FEWER:
            return _at_most_literals(combined, offset - 1)
        if clue.relation is Relation.EQUAL:
            return _at_least_literals(combined, offset) + _at_most_literals(
                combined, offset
            )

    raise TypeError(f"unsupported clue: {clue!r}")


def _fallback_build_knowledge_base(state: PublicState) -> CNF:
    """Build ``KB_t`` when ``deduction.logic.encoder`` is not yet present."""
    board = state.board
    clauses: list[Clause] = []
    for card in state.revealed:
        var = cell_variable(board, card.cell)
        clauses.append((var,) if card.status is Status.CRIMINAL else (-var,))
        clauses.extend(_encode_clue_fallback(card.clue, board))
    return CNF(num_primary=len(board.cells), num_auxiliary=0, clauses=tuple(clauses))


class _FallbackSatSolver:
    """Minimal deterministic DPLL solver used until ``deduction.logic.dpll`` lands."""

    def solve(self, cnf: CNF, assumptions: Sequence[Literal] = ()) -> SatResult:
        start = perf_counter()
        clauses: list[Clause] = list(cnf.clauses) + [(lit,) for lit in assumptions]
        decisions = 0
        propagations = 0
        backtracks = 0

        def simplify(
            current_clauses: list[Clause], assignment: dict[int, bool]
        ) -> tuple[list[Clause] | None, dict[int, bool], int]:
            assigned = dict(assignment)
            props = 0
            clauses_work = list(current_clauses)

            while True:
                next_clauses: list[Clause] = []
                unit_literal: Literal | None = None
                for clause in clauses_work:
                    reduced: list[Literal] = []
                    satisfied = False
                    for lit in clause:
                        var = abs(lit)
                        val = assigned.get(var)
                        if val is None:
                            reduced.append(lit)
                        elif (lit > 0 and val) or (lit < 0 and not val):
                            satisfied = True
                            break
                    if satisfied:
                        continue
                    if not reduced:
                        return None, assigned, props
                    reduced_tuple = tuple(reduced)
                    if len(reduced_tuple) == 1 and unit_literal is None:
                        unit_literal = reduced_tuple[0]
                    next_clauses.append(reduced_tuple)

                if unit_literal is None:
                    return next_clauses, assigned, props

                var = abs(unit_literal)
                val = unit_literal > 0
                if var in assigned:
                    if assigned[var] != val:
                        return None, assigned, props
                else:
                    assigned[var] = val
                    props += 1
                clauses_work = next_clauses

        def dpll(
            current_clauses: list[Clause], assignment: dict[int, bool]
        ) -> dict[int, bool] | None:
            nonlocal decisions, propagations, backtracks
            reduced, assigned, props = simplify(current_clauses, assignment)
            propagations += props
            if reduced is None:
                return None
            if not reduced:
                for v in range(1, cnf.num_vars + 1):
                    assigned.setdefault(v, False)
                return assigned

            branch_var = min(
                v for v in range(1, cnf.num_vars + 1) if v not in assigned
            )
            for choice in (True, False):
                decisions += 1
                next_assign = dict(assigned)
                next_assign[branch_var] = choice
                lit = branch_var if choice else -branch_var
                model = dpll(reduced + [(lit,)], next_assign)
                if model is not None:
                    return model
                backtracks += 1
            return None

        model = dpll(clauses, {})
        elapsed = perf_counter() - start
        stats = SolverStats(
            decisions=decisions,
            propagations=propagations,
            backtracks=backtracks,
            runtime_seconds=elapsed,
        )
        if model is None:
            return SatResult(SatStatus.UNSAT, None, stats)
        return SatResult(SatStatus.SAT, model, stats)


def _resolve_default_kb_builder() -> KnowledgeBaseBuilder:
    try:
        from .encoder import build_knowledge_base  # type: ignore[import-not-found]

        return build_knowledge_base
    except ImportError:
        return _fallback_build_knowledge_base


def _resolve_default_solver() -> SatSolver:
    try:
        from .dpll import DpllSolver  # type: ignore[import-not-found]

        return DpllSolver()
    except ImportError:
        return _FallbackSatSolver()


class LogicAgent:
    """Deductive agent that classifies cells by entailment and never guesses."""

    def __init__(
        self,
        solver: SatSolver | None = None,
        kb_builder: KnowledgeBaseBuilder | None = None,
    ) -> None:
        self._solver: SatSolver = solver if solver is not None else _resolve_default_solver()
        self._kb_builder: KnowledgeBaseBuilder = (
            kb_builder if kb_builder is not None else _resolve_default_kb_builder()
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
        var = cell_variable(state.board, cell)
        return self.classify_cnf(kb, var)

    def classify_unresolved(self, state: PublicState) -> dict[CellId, Classification]:
        """Classify every face-down cell in row-major order."""
        kb = self._kb_builder(state)
        board = state.board
        results: dict[CellId, Classification] = {}
        for cell in state.unresolved:
            results[cell] = self.classify_cnf(kb, cell_variable(board, cell))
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
            classification = self.classify_cnf(kb, cell_variable(board, cell))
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
