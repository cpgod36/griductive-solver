"""The Deductive Logic Agent: entailment classification, deduction loop, trace and hint.

The agent operates strictly on ``PublicState`` and never inspects hidden puzzle
solutions or unrevealed clues. Every verdict is backed by an unsatisfiability
proof of its negation under the current public knowledge base ``KB_t``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Sequence

from deduction.core import (
    CellId,
    Classification,
    Clue,
    CNF,
    GameEngine,
    InvalidCellError,
    Literal,
    PublicState,
    RevealedCard,
    SatResult,
    SatSolver,
    SatStatus,
    SolverStats,
    Status,
    VerdictOutcome,
    VerdictResult,
)
from .dpll import DpllSolver
from .encoder import build_knowledge_base, variable_for_cell

__all__ = [
    "KnowledgeBaseBuilder",
    "LogicAgent",
    "TraceStatus",
    "SatQueryRecord",
    "DeductionStep",
    "DeductionTrace",
    "Hint",
]

KnowledgeBaseBuilder = Callable[[PublicState], CNF]


def _stats_to_dict(stats: SolverStats) -> dict[str, Any]:
    return {
        "decisions": stats.decisions,
        "propagations": stats.propagations,
        "backtracks": stats.backtracks,
        "runtime_seconds": stats.runtime_seconds,
    }


def _sum_stats(queries: Sequence[SatQueryRecord]) -> SolverStats:
    total = SolverStats()
    for query in queries:
        total = total + query.stats
    return total


class TraceStatus(str, Enum):
    """Why a deduction run stopped.

    - ``SOLVED``: every card is face-up.
    - ``STUCK``: ``KB_t`` is consistent but no face-down cell is forced.
    - ``INCONSISTENT``: ``KB_t`` is UNSAT, so no sound verdict exists.
    - ``REJECTED``: the agent proved a verdict but the engine refused it; the
      engine's reason is kept in ``DeductionTrace.rejected_outcome``.
    """

    SOLVED = "SOLVED"
    STUCK = "STUCK"
    INCONSISTENT = "INCONSISTENT"
    REJECTED = "REJECTED"


@dataclass(frozen=True)
class SatQueryRecord:
    """One SAT call: is ``KB_t`` plus ``cell = assumed_status`` satisfiable?"""

    cell: CellId
    assumed_status: Status
    result_status: SatStatus
    stats: SolverStats = SolverStats()

    def to_dict(self) -> dict[str, Any]:
        return {
            "cell": self.cell,
            "assumed_status": self.assumed_status.value,
            "result_status": self.result_status.value,
            "stats": _stats_to_dict(self.stats),
        }


@dataclass(frozen=True)
class DeductionStep:
    """One accepted forced verdict in a play-through."""

    step_number: int  # 1-based.
    active_clues: tuple[CellId, ...]  # Host cells of clues face-up before this step.
    sat_queries: tuple[SatQueryRecord, ...]  # Two per face-down cell, row-major.
    cell: CellId
    status: Status
    revealed_card: RevealedCard
    verdict_result: VerdictResult
    # Every face-down cell before this step, row-major, with its entailment label.
    classifications: tuple[tuple[CellId, Classification], ...] = ()

    @property
    def verdict(self) -> tuple[CellId, Status]:
        return (self.cell, self.status)

    @property
    def forced_cells(self) -> tuple[CellId, ...]:
        """Cells whose status was forced at this step; the verdict is the first."""
        return tuple(
            cell
            for cell, label in self.classifications
            if label in (Classification.CRIMINAL, Classification.INNOCENT)
        )

    @property
    def newly_revealed_clue(self) -> Clue:
        return self.revealed_card.clue

    @property
    def stats(self) -> SolverStats:
        return _sum_stats(self.sat_queries)

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_number": self.step_number,
            "active_clues": list(self.active_clues),
            "classifications": {cell: label.value for cell, label in self.classifications},
            "sat_queries": [query.to_dict() for query in self.sat_queries],
            "verdict": {"cell": self.cell, "status": self.status.value},
            "newly_revealed_clue": self.newly_revealed_clue.to_dict(),
            "stats": _stats_to_dict(self.stats),
        }


@dataclass(frozen=True)
class DeductionTrace:
    """Chronological record of a deduction run and why it stopped.

    ``final_queries`` holds the SAT calls of the last, unsuccessful attempt
    (empty when ``SOLVED``). They are the evidence for ``STUCK`` or
    ``INCONSISTENT`` and are included in ``total_stats`` and ``total_sat_calls``.
    """

    steps: tuple[DeductionStep, ...]
    initial_cards: tuple[CellId, ...]
    status: TraceStatus
    final_queries: tuple[SatQueryRecord, ...] = ()
    rejected_outcome: VerdictOutcome | None = None  # Set only when ``REJECTED``.
    # Labels of the face-down cells in the last attempt; all UNKNOWN when STUCK.
    final_classifications: tuple[tuple[CellId, Classification], ...] = ()

    @property
    def is_solved(self) -> bool:
        return self.status is TraceStatus.SOLVED

    @property
    def num_steps(self) -> int:
        return len(self.steps)

    @property
    def total_sat_calls(self) -> int:
        return sum(len(step.sat_queries) for step in self.steps) + len(self.final_queries)

    @property
    def total_stats(self) -> SolverStats:
        total = _sum_stats(self.final_queries)
        for step in self.steps:
            total = total + step.stats
        return total

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "rejected_outcome": self.rejected_outcome.value if self.rejected_outcome else None,
            "initial_cards": list(self.initial_cards),
            "num_steps": self.num_steps,
            "steps": [step.to_dict() for step in self.steps],
            "final_queries": [query.to_dict() for query in self.final_queries],
            "final_classifications": {cell: label.value for cell, label in self.final_classifications},
            "total_sat_calls": self.total_sat_calls,
            "total_stats": _stats_to_dict(self.total_stats),
        }


@dataclass(frozen=True)
class Hint:
    """The next forced verdict and a minimal set of revealed clues that entail it."""

    cell: CellId
    status: Status
    supporting_clues: tuple[CellId, ...]  # Host cells of the necessary clues.

    def to_dict(self) -> dict[str, Any]:
        return {
            "cell": self.cell,
            "status": self.status.value,
            "supporting_clues": list(self.supporting_clues),
        }


@dataclass(frozen=True)
class _Attempt:
    """Outcome of one deduction attempt, used internally by the trace loop."""

    queries: tuple[SatQueryRecord, ...]
    status: TraceStatus
    result: VerdictResult | None = None
    classifications: tuple[tuple[CellId, Classification], ...] = ()


class LogicAgent:
    """Deductive agent that classifies cells by entailment and never guesses.

    ``stats`` and ``sat_calls`` accumulate over every SAT call this instance
    makes, including those made by ``hint``. Use a separate instance (or
    ``reset_stats``) when measuring a single run.
    """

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

    # ------------------------------------------------------------------ hint

    def _kb_with_clue_subset(
        self, state: PublicState, clue_cards: Sequence[RevealedCard]
    ) -> CNF:
        """``KB`` from the clues of ``clue_cards`` plus the status of every revealed card.

        Dropping a clue must not drop the proved status of its card, since that
        status is a verdict already in ``KB_t``.
        """
        kb = self._kb_builder(
            PublicState(size=state.size, characters=state.characters, revealed=tuple(clue_cards))
        )
        kept = {card.cell for card in clue_cards}
        board = state.board
        status_units = tuple(
            (variable_for_cell(card.cell, board) * (1 if card.status is Status.CRIMINAL else -1),)
            for card in state.revealed
            if card.cell not in kept
        )
        return CNF(
            num_primary=kb.num_primary,
            num_auxiliary=kb.num_auxiliary,
            clauses=kb.clauses + status_units,
        )

    def hint(self, state: PublicState) -> Hint | None:
        """Return the next forced verdict with a minimal set of supporting clues.

        The target is ``next_forced_verdict(state)``. Each revealed clue is then
        dropped in turn; if the target is still forced the same way without it,
        it stays dropped, otherwise it is necessary and kept. Entailment is
        monotone, so every kept clue is necessary given the others.

        Uses only ``state``. Returns ``None`` when solved, stuck or inconsistent.
        """
        forced = self.next_forced_verdict(state)
        if forced is None:
            return None

        cell, status = forced
        expected = Classification(status.value)
        var = variable_for_cell(cell, state.board)

        kept = list(state.revealed)
        for candidate in state.revealed:
            trial = [card for card in kept if card.cell != candidate.cell]
            if self.classify_cnf(self._kb_with_clue_subset(state, trial), var) is expected:
                kept = trial

        return Hint(cell, status, tuple(card.cell for card in kept))

    # ----------------------------------------------------------------- trace

    def _attempt(self, engine: GameEngine) -> _Attempt:
        """Classify every unresolved cell, then submit the first forced one (row-major).

        Every face-down character gets a CRIMINAL / INNOCENT / UNKNOWN label from
        two SAT queries, as spec 4.4 asks. If ``KB_t`` itself is UNSAT the first
        cell is already INCONSISTENT, and so is every other, so the scan stops.
        """
        state = engine.public_state()
        if state.is_solved:
            return _Attempt(queries=(), status=TraceStatus.SOLVED)

        kb = self._kb_builder(state)
        board = state.board
        queries: list[SatQueryRecord] = []
        classifications: list[tuple[CellId, Classification]] = []

        for cell in state.unresolved:
            var = variable_for_cell(cell, board)
            refuted: dict[Status, bool] = {}
            for assumed, literal in ((Status.INNOCENT, -var), (Status.CRIMINAL, var)):
                result = self._query_sat(kb, assumptions=(literal,))
                queries.append(SatQueryRecord(cell, assumed, result.status, result.stats))
                refuted[assumed] = not result.is_sat

            if refuted[Status.INNOCENT] and refuted[Status.CRIMINAL]:
                classifications.append((cell, Classification.INCONSISTENT))
                return _Attempt(tuple(queries), TraceStatus.INCONSISTENT, None, tuple(classifications))
            if refuted[Status.INNOCENT]:
                classifications.append((cell, Classification.CRIMINAL))
            elif refuted[Status.CRIMINAL]:
                classifications.append((cell, Classification.INNOCENT))
            else:
                classifications.append((cell, Classification.UNKNOWN))

        forced = [
            (cell, Status(label.value))
            for cell, label in classifications
            if label in (Classification.CRIMINAL, Classification.INNOCENT)
        ]
        if not forced:
            return _Attempt(tuple(queries), TraceStatus.STUCK, None, tuple(classifications))

        cell, status = forced[0]
        verdict = engine.submit_verdict(cell, status)
        if not verdict.accepted:
            return _Attempt(tuple(queries), TraceStatus.REJECTED, verdict, tuple(classifications))
        next_status = TraceStatus.SOLVED if engine.is_solved else TraceStatus.STUCK
        return _Attempt(tuple(queries), next_status, verdict, tuple(classifications))

    def step_with_trace(
        self, engine: GameEngine, step_number: int = 1
    ) -> tuple[VerdictResult | None, DeductionStep | None]:
        """Perform one forced deduction step, recording active clues and SAT queries.

        Returns ``(None, None)`` when no verdict was submitted and
        ``(result, None)`` when the engine rejected the verdict.
        """
        active_clues = tuple(card.cell for card in engine.public_state().revealed)
        attempt = self._attempt(engine)
        result = attempt.result
        if result is None or not result.accepted or result.card is None:
            return result, None
        card = result.card
        return result, DeductionStep(
            step_number=step_number,
            active_clues=active_clues,
            sat_queries=attempt.queries,
            cell=card.cell,
            status=card.status,
            revealed_card=card,
            verdict_result=result,
            classifications=attempt.classifications,
        )

    def step(self, engine: GameEngine) -> VerdictResult | None:
        """Perform one forced deduction step on ``engine``, or return ``None`` if stuck."""
        result, _ = self.step_with_trace(engine)
        return result

    def advance(self, engine: GameEngine) -> tuple[TraceStatus, VerdictResult | None]:
        """Perform one deduction step and say why it stopped when nothing was submitted.

        Returns ``(STUCK or INCONSISTENT, None)`` when no verdict is provable,
        ``(REJECTED, result)`` when the engine refused the verdict, and
        ``(SOLVED or STUCK, result)`` after an accepted verdict.
        """
        attempt = self._attempt(engine)
        return attempt.status, attempt.result

    def solve_with_trace(self, engine: GameEngine) -> DeductionTrace:
        """Run the no-guess deduction loop and return its full trace."""
        initial_cards = tuple(card.cell for card in engine.public_state().revealed)
        steps: list[DeductionStep] = []

        while True:
            active_clues = tuple(card.cell for card in engine.public_state().revealed)
            attempt = self._attempt(engine)
            result = attempt.result
            if result is None or not result.accepted or result.card is None:
                return DeductionTrace(
                    steps=tuple(steps),
                    initial_cards=initial_cards,
                    status=attempt.status,
                    final_queries=attempt.queries,
                    rejected_outcome=result.outcome if result is not None else None,
                    final_classifications=attempt.classifications,
                )
            card = result.card
            steps.append(
                DeductionStep(
                    step_number=len(steps) + 1,
                    active_clues=active_clues,
                    sat_queries=attempt.queries,
                    cell=card.cell,
                    status=card.status,
                    revealed_card=card,
                    verdict_result=result,
                    classifications=attempt.classifications,
                )
            )

    def solve(self, engine: GameEngine) -> list[VerdictResult]:
        """Run the deduction loop until the puzzle is solved or no forced move exists.

        Never guesses: stops immediately when every remaining face-down cell is
        ``UNKNOWN`` or when ``INCONSISTENT`` is detected.
        """
        return [step.verdict_result for step in self.solve_with_trace(engine).steps]
