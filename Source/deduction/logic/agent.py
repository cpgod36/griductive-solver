"""The Deductive Logic Agent: entailment classification, trace, hint, and deduction loop.

The agent operates strictly on ``PublicState`` and never inspects hidden puzzle
solutions or unrevealed clues. Every verdict is backed by an unsatisfiability
proof of its negation under the current public knowledge base ``KB_t``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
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
    "HintSuggestion",
]

KnowledgeBaseBuilder = Callable[[PublicState], CNF]


class TraceStatus(str, Enum):
    """Terminal state of a deduction trace."""

    SOLVED = "SOLVED"
    STUCK = "STUCK"
    INCONSISTENT = "INCONSISTENT"


@dataclass(frozen=True)
class Hint:
    """A provable next move and the minimal set of revealed clues that entail it."""

    cell: CellId
    status: Status
    supporting_clues: tuple[CellId, ...]

    @property
    def relevant_clues(self) -> tuple[CellId, ...]:
        """Host cells of the minimal revealed clues needed for this deduction."""
        return self.supporting_clues

    @property
    def verdict(self) -> tuple[CellId, Status]:
        """The forced ``(cell, status)`` pair."""
        return (self.cell, self.status)

    def to_dict(self) -> dict[str, Any]:
        return {
            "found": True,
            "cell": self.cell,
            "status": self.status.value,
            "supporting_clues": list(self.supporting_clues),
            "relevant_clues": list(self.supporting_clues),
        }


HintSuggestion = Hint


@dataclass(frozen=True)
class SatQueryRecord:
    """Record of a single SAT solver invocation during an entailment check."""

    target_cell: CellId
    assumed_status: Status
    result_status: SatStatus
    stats: SolverStats = field(default_factory=SolverStats)

    @property
    def cell(self) -> CellId:
        return self.target_cell

    @property
    def assumed(self) -> Status:
        return self.assumed_status

    @property
    def status(self) -> SatStatus:
        return self.result_status

    def to_dict(self) -> dict[str, Any]:
        return {
            "cell": self.target_cell,
            "target_cell": self.target_cell,
            "assumed_status": self.assumed_status.value,
            "result_status": self.result_status.value,
            "decisions": self.stats.decisions,
            "propagations": self.stats.propagations,
            "backtracks": self.stats.backtracks,
            "runtime_seconds": self.stats.runtime_seconds,
            "stats": {
                "decisions": self.stats.decisions,
                "propagations": self.stats.propagations,
                "backtracks": self.stats.backtracks,
                "runtime_seconds": self.stats.runtime_seconds,
            },
        }


@dataclass(frozen=True)
class DeductionStep:
    """One successful forced deduction step in a play-through."""

    step_number: int
    active_clues: tuple[CellId, ...]
    sat_queries: tuple[SatQueryRecord, ...]
    cell: CellId
    status: Status
    revealed_card: RevealedCard
    stats: SolverStats = field(default_factory=SolverStats)
    verdict_result: VerdictResult | None = None

    @property
    def verdict(self) -> tuple[CellId, Status]:
        return (self.cell, self.status)

    @property
    def newly_revealed_clue(self) -> Clue:
        return self.revealed_card.clue

    @property
    def revealed_clue(self) -> Clue:
        return self.revealed_card.clue

    @property
    def num_sat_queries(self) -> int:
        return len(self.sat_queries)

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_number": self.step_number,
            "active_clues": list(self.active_clues),
            "sat_queries": [q.to_dict() for q in self.sat_queries],
            "num_sat_queries": self.num_sat_queries,
            "cell": self.cell,
            "status": self.status.value,
            "verdict": {"cell": self.cell, "status": self.status.value},
            "revealed_card": self.revealed_card.to_dict(),
            "newly_revealed_clue": self.newly_revealed_clue.to_dict(),
            "stats": {
                "decisions": self.stats.decisions,
                "propagations": self.stats.propagations,
                "backtracks": self.stats.backtracks,
                "runtime_seconds": self.stats.runtime_seconds,
            },
        }


@dataclass(frozen=True)
class DeductionTrace:
    """Full chronological execution trace of a deduction run."""

    steps: tuple[DeductionStep, ...]
    initial_cards: tuple[CellId, ...]
    status: TraceStatus = TraceStatus.STUCK
    total_stats: SolverStats = field(default_factory=SolverStats)
    total_sat_calls: int = 0

    @property
    def terminal_state(self) -> TraceStatus:
        return self.status

    @property
    def outcome(self) -> TraceStatus:
        return self.status

    @property
    def is_solved(self) -> bool:
        return self.status is TraceStatus.SOLVED

    @property
    def is_stuck(self) -> bool:
        return self.status is TraceStatus.STUCK

    @property
    def is_inconsistent(self) -> bool:
        return self.status is TraceStatus.INCONSISTENT

    @property
    def num_steps(self) -> int:
        return len(self.steps)

    def __iter__(self):
        return iter(self.steps)

    def __len__(self) -> int:
        return len(self.steps)

    def __getitem__(self, index: int) -> DeductionStep:
        return self.steps[index]

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "terminal_state": self.status.value,
            "is_solved": self.is_solved,
            "initial_cards": list(self.initial_cards),
            "num_steps": self.num_steps,
            "total_sat_calls": self.total_sat_calls,
            "total_stats": {
                "decisions": self.total_stats.decisions,
                "propagations": self.total_stats.propagations,
                "backtracks": self.total_stats.backtracks,
                "runtime_seconds": self.total_stats.runtime_seconds,
            },
            "steps": [step.to_dict() for step in self.steps],
        }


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

    def _build_kb_with_clue_subset(
        self,
        state: PublicState,
        clue_cards: Sequence[RevealedCard],
    ) -> CNF:
        """Encode only the clues in ``clue_cards`` while keeping all revealed statuses."""
        subset_state = PublicState(
            size=state.size,
            characters=state.characters,
            revealed=tuple(clue_cards),
        )
        kb = self._kb_builder(subset_state)
        kept_cells = {card.cell for card in clue_cards}
        board = state.board
        extra_status_clauses: list[tuple[int, ...]] = []
        for card in state.revealed:
            if card.cell not in kept_cells:
                var = variable_for_cell(card.cell, board)
                literal = var if card.status is Status.CRIMINAL else -var
                extra_status_clauses.append((literal,))
        if not extra_status_clauses:
            return kb
        return CNF(
            num_primary=kb.num_primary,
            num_auxiliary=kb.num_auxiliary,
            clauses=kb.clauses + tuple(extra_status_clauses),
        )

    def hint(self, state: PublicState | GameEngine) -> Hint | None:
        """Identify the next forced cell and a minimal subset of revealed clues proving it.

        Operates strictly on ``PublicState`` and never inspects hidden answers.
        Tests dropping each revealed clue in turn; if dropping a clue leaves the
        target cell unforced, that clue is necessary and kept.
        Returns ``None`` if the puzzle is already solved, stuck, or inconsistent.
        """
        if isinstance(state, GameEngine):
            state = state.public_state()
        if state.is_solved:
            return None

        forced = self.next_forced_verdict(state)
        if forced is None:
            return None

        target_cell, target_status = forced
        expected = (
            Classification.CRIMINAL
            if target_status is Status.CRIMINAL
            else Classification.INNOCENT
        )
        target_var = variable_for_cell(target_cell, state.board)

        kept_cards: list[RevealedCard] = list(state.revealed)
        for candidate in state.revealed:
            trial_cards = [card for card in kept_cards if card.cell != candidate.cell]
            trial_kb = self._build_kb_with_clue_subset(state, trial_cards)
            if self.classify_cnf(trial_kb, target_var) is expected:
                kept_cards = trial_cards

        return Hint(
            cell=target_cell,
            status=target_status,
            supporting_clues=tuple(card.cell for card in kept_cards),
        )

    def _attempt_step(
        self, engine: GameEngine, step_number: int = 1
    ) -> tuple[VerdictResult | None, DeductionStep | None, TraceStatus]:
        """Attempt one forced deduction step and report the resulting trace status."""
        state = engine.public_state()
        if state.is_solved:
            return None, None, TraceStatus.SOLVED

        active_clues = tuple(card.cell for card in state.revealed)
        kb = self._kb_builder(state)
        board = state.board

        step_queries: list[SatQueryRecord] = []
        forced_verdict: tuple[CellId, Status] | None = None

        for cell in state.unresolved:
            var = variable_for_cell(cell, board)

            res_innocent = self._query_sat(kb, assumptions=(-var,))
            step_queries.append(
                SatQueryRecord(
                    target_cell=cell,
                    assumed_status=Status.INNOCENT,
                    result_status=res_innocent.status,
                    stats=res_innocent.stats,
                )
            )

            res_criminal = self._query_sat(kb, assumptions=(var,))
            step_queries.append(
                SatQueryRecord(
                    target_cell=cell,
                    assumed_status=Status.CRIMINAL,
                    result_status=res_criminal.status,
                    stats=res_criminal.stats,
                )
            )

            if not res_innocent.is_sat and not res_criminal.is_sat:
                # Inconsistent knowledge base: cannot prove any sound verdict.
                return None, None, TraceStatus.INCONSISTENT

            if not res_innocent.is_sat:
                forced_verdict = (cell, Status.CRIMINAL)
                break
            if not res_criminal.is_sat:
                forced_verdict = (cell, Status.INNOCENT)
                break

        if forced_verdict is None:
            return None, None, TraceStatus.STUCK

        cell, status = forced_verdict
        result = engine.submit_verdict(cell, status)
        if not result.accepted or result.card is None:
            return result, None, TraceStatus.INCONSISTENT

        step_stats = SolverStats()
        for q in step_queries:
            step_stats = step_stats + q.stats

        deduction_step = DeductionStep(
            step_number=step_number,
            active_clues=active_clues,
            sat_queries=tuple(step_queries),
            cell=cell,
            status=status,
            revealed_card=result.card,
            stats=step_stats,
            verdict_result=result,
        )
        next_status = TraceStatus.SOLVED if engine.is_solved else TraceStatus.STUCK
        return result, deduction_step, next_status

    def step_with_trace(
        self, engine: GameEngine, step_number: int = 1
    ) -> tuple[VerdictResult | None, DeductionStep | None]:
        """Perform one forced deduction step, recording active clues and SAT queries."""
        result, deduction_step, _ = self._attempt_step(engine, step_number=step_number)
        return result, deduction_step

    def step(self, engine: GameEngine) -> VerdictResult | None:
        """Perform one forced deduction step on ``engine``, or return ``None`` if stuck."""
        result, _ = self.step_with_trace(engine)
        return result

    def solve_with_trace(self, engine: GameEngine) -> DeductionTrace:
        """Run the full deduction loop and produce a complete deduction trace."""
        steps: list[DeductionStep] = []
        initial_cards = tuple(card.cell for card in engine.public_state().revealed)

        stats_before = self._stats
        calls_before = self._sat_calls

        terminal_status = TraceStatus.SOLVED if engine.is_solved else TraceStatus.STUCK
        step_num = 1
        while not engine.is_solved:
            result, step_record, status = self._attempt_step(
                engine, step_number=step_num
            )
            if result is None or not result.accepted or step_record is None:
                terminal_status = status
                break
            steps.append(step_record)
            step_num += 1
            if engine.is_solved:
                terminal_status = TraceStatus.SOLVED
                break

        total_stats = SolverStats(
            decisions=self._stats.decisions - stats_before.decisions,
            propagations=self._stats.propagations - stats_before.propagations,
            backtracks=self._stats.backtracks - stats_before.backtracks,
            runtime_seconds=self._stats.runtime_seconds - stats_before.runtime_seconds,
        )
        total_sat_calls = self._sat_calls - calls_before

        return DeductionTrace(
            steps=tuple(steps),
            initial_cards=initial_cards,
            status=terminal_status,
            total_stats=total_stats,
            total_sat_calls=total_sat_calls,
        )

    def solve(self, engine: GameEngine) -> list[VerdictResult]:
        """Run the deduction loop until the puzzle is solved or no forced move exists.

        Never guesses: stops immediately when every remaining face-down cell is
        ``UNKNOWN`` or when ``INCONSISTENT`` is detected.
        """
        trace = self.solve_with_trace(engine)
        return [
            step.verdict_result
            for step in trace.steps
            if step.verdict_result is not None
        ]
