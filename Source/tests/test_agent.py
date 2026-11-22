from __future__ import annotations

import json
from pathlib import Path

import pytest

from deduction.core import (
    CharacterInfo,
    Classification,
    CNF,
    CountClue,
    CountKind,
    ExplicitRegion,
    FactClue,
    GameEngine,
    InvalidCellError,
    PublicState,
    Puzzle,
    RevealedCard,
    SameClue,
    SatStatus,
    Status,
    VerdictJudge,
    VerdictOutcome,
    load_puzzle,
    parse_puzzle,
)
from deduction.logic.agent import (
    DeductionStep,
    DeductionTrace,
    Hint,
    LogicAgent,
    SatQueryRecord,
    TraceStatus,
)
from deduction.logic.encoder import variable_for_cell
from deduction.logic.evaluator import evaluate_clue
from deduction.logic.uniqueness import check_uniqueness

FIXTURES = Path(__file__).parent / "fixtures"
PUZZLES_DIR = Path(__file__).parent.parent / "puzzles"


@pytest.fixture
def sample_core_puzzle() -> Puzzle:
    return load_puzzle(FIXTURES / "sample_core_3x3.json")


def test_agent_matches_verdict_judge_protocol():
    agent = LogicAgent()
    assert isinstance(agent, VerdictJudge)


def test_variable_for_cell_is_one_based_row_major(sample_core_puzzle):
    board = sample_core_puzzle.board
    assert [variable_for_cell(cell, board) for cell in board.cells] == list(range(1, 10))


def test_spec_section_3_4_two_variable_entailment():
    """Spec 3.4: KB = (C_A v C_B) ^ (~C_A v C_B) entails C_B, leaves C_A UNKNOWN."""
    kb = CNF(num_primary=2, num_auxiliary=0, clauses=((1, 2), (-1, 2)))
    agent = LogicAgent(kb_builder=lambda _state: kb)

    # Test directly on the 2-variable CNF (1 = A, 2 = B).
    assert agent.classify_cnf(kb, 1) is Classification.UNKNOWN
    assert agent.classify_cnf(kb, 2) is Classification.CRIMINAL

    # Also test through PublicState(size=2) where A1 is var 1 and B1 is var 2.
    kb_2x2 = CNF(num_primary=4, num_auxiliary=0, clauses=((1, 2), (-1, 2)))
    state_agent = LogicAgent(kb_builder=lambda _state: kb_2x2)
    dummy_state = PublicState(size=2, characters=(), revealed=())
    assert state_agent.classify(dummy_state, "A1") is Classification.UNKNOWN
    assert state_agent.classify(dummy_state, "B1") is Classification.CRIMINAL


def test_classify_innocent_and_inconsistent():
    kb_innocent = CNF(num_primary=2, num_auxiliary=0, clauses=((-1, -2), (1, -2)))
    agent = LogicAgent()
    assert agent.classify_cnf(kb_innocent, 1) is Classification.UNKNOWN
    assert agent.classify_cnf(kb_innocent, 2) is Classification.INNOCENT

    kb_inconsistent = CNF(num_primary=2, num_auxiliary=0, clauses=((1,), (-1,)))
    assert agent.classify_cnf(kb_inconsistent, 1) is Classification.INCONSISTENT
    assert agent.classify_cnf(kb_inconsistent, 2) is Classification.INCONSISTENT


def test_classify_rejects_off_board_cell_and_bad_variable(sample_core_puzzle):
    engine = GameEngine(sample_core_puzzle, LogicAgent())
    state = engine.public_state()
    agent = LogicAgent()
    with pytest.raises(InvalidCellError):
        agent.classify(state, "Z9")
    with pytest.raises(ValueError):
        agent.classify_cnf(CNF(num_primary=2, num_auxiliary=0, clauses=()), 3)


def test_agent_solves_sample_core_3x3_without_guessing(sample_core_puzzle):
    """Solve the core 3x3 fixture using only the 6 core clue templates (milestone 14/11)."""
    engine_judge = LogicAgent()
    agent = LogicAgent()
    engine = GameEngine(sample_core_puzzle, engine_judge)

    results = agent.solve(engine)

    assert engine.is_solved
    assert len(results) == 8
    assert all(r.outcome is VerdictOutcome.ACCEPTED for r in results)

    # Verify every proved status matches the puzzle's ground truth.
    final_state = engine.public_state()
    for character in sample_core_puzzle.characters:
        card = final_state.card(character.cell)
        assert card is not None
        assert card.status is character.status


def test_sample_3x3_solves_without_guessing_after_milestone_17_11(sample_puzzle):
    """sample_3x3.json uses the PARITY and COMPARE extensions."""
    agent = LogicAgent()
    engine = GameEngine(sample_puzzle, LogicAgent())
    results = agent.solve(engine)
    assert engine.is_solved
    assert len(results) == 8
    assert all(r.outcome is VerdictOutcome.ACCEPTED for r in results)


def test_separate_engine_judge_avoids_double_counting_stats(sample_core_puzzle):
    engine_judge = LogicAgent()
    agent = LogicAgent()
    engine = GameEngine(sample_core_puzzle, engine_judge)

    agent.solve(engine)

    assert agent.sat_calls > 0
    assert engine_judge.sat_calls == 16  # 8 accepted verdicts x 2 refutation queries each
    assert agent.stats.propagations > 0


def test_stuck_state_returns_unknown_and_flips_no_cards(sample_data):
    """When the initial clue does not force any unresolved cell, the agent stops."""
    for entry in sample_data["characters"]:
        if entry["cell"] == "B2":
            entry["clue"] = {"type": "SAME", "a": "A1", "b": "C1"}
    puzzle = parse_puzzle(sample_data)
    agent = LogicAgent()
    engine = GameEngine(puzzle, agent)
    before = engine.public_state()

    classifications = agent.classify_unresolved(before)
    assert all(c is Classification.UNKNOWN for c in classifications.values())
    assert agent.next_forced_verdict(before) is None
    assert agent.step(engine) is None
    assert agent.solve(engine) == []
    assert engine.public_state() == before
    assert not engine.is_solved


def test_partial_deduction_stops_when_stuck_without_guessing(sample_data):
    """If only one cell is forced and its clue forces nothing else, reveal 1 and stop."""
    for entry in sample_data["characters"]:
        if entry["cell"] == "B2":
            entry["clue"] = {"type": "FACT", "cell": "C1", "status": "INNOCENT"}
        elif entry["cell"] == "C1":
            entry["clue"] = {"type": "SAME", "a": "A1", "b": "B1"}
    puzzle = parse_puzzle(sample_data)
    agent = LogicAgent()
    engine = GameEngine(puzzle, agent)

    steps = agent.solve(engine)

    assert len(steps) == 1
    assert steps[0].card is not None
    assert steps[0].card.cell == "C1"
    assert steps[0].card.status is Status.INNOCENT
    assert not engine.is_solved
    assert [c.cell for c in engine.public_state().revealed] == ["B2", "C1"]


def test_row_major_selection_when_multiple_cells_are_forced():
    """When both C1 and A2 are forced at the same time, C1 (earlier row-major) is chosen."""
    state = PublicState(
        size=3,
        characters=tuple(
            CharacterInfo(cell, f"P{i}", "Role")
            for i, cell in enumerate(
                ("A1", "B1", "C1", "A2", "B2", "C2", "A3", "B3", "C3")
            )
        ),
        revealed=(
            RevealedCard(
                cell="B2",
                status=Status.INNOCENT,
                clue=CountClue(
                    kind=CountKind.EXACTLY,
                    k=0,
                    region=ExplicitRegion(("C1", "A2")),
                ),
            ),
        ),
    )
    agent = LogicAgent()
    assert agent.next_forced_verdict(state) == ("C1", Status.INNOCENT)


def test_inconsistent_state_does_not_submit_verdict():
    """If revealed clues contradict each other, next_forced_verdict returns None."""
    state = PublicState(
        size=2,
        characters=tuple(
            CharacterInfo(cell, f"P{i}", "Role")
            for i, cell in enumerate(("A1", "B1", "A2", "B2"))
        ),
        revealed=(
            RevealedCard(
                cell="A1",
                status=Status.INNOCENT,
                clue=FactClue(cell="B1", status=Status.CRIMINAL),
            ),
            RevealedCard(
                cell="A2",
                status=Status.INNOCENT,
                clue=FactClue(cell="B1", status=Status.INNOCENT),
            ),
        ),
    )
    agent = LogicAgent()
    assert agent.classify(state, "B1") is Classification.INCONSISTENT
    assert agent.next_forced_verdict(state) is None


@pytest.mark.parametrize(
    "puzzle_path",
    sorted(PUZZLES_DIR.glob("*.json")),
    ids=lambda p: p.stem,
)
def test_committed_puzzles_solve_without_guessing_and_have_unique_solution(
    puzzle_path: Path,
):
    puzzle = load_puzzle(puzzle_path)
    board = puzzle.board

    # 1. Every clue must hold on the hidden ground-truth statuses.
    truth = {ch.cell: ch.status for ch in puzzle.characters}
    for ch in puzzle.characters:
        assert evaluate_clue(ch.clue, board, truth), f"{puzzle_path.name}: clue {ch.cell} is false"

    # 2. Full no-guess deduction run from initial cards using the actual agent and encoder.
    engine = GameEngine(puzzle, LogicAgent())
    agent = LogicAgent()
    trace = agent.solve_with_trace(engine)
    assert trace.status is TraceStatus.SOLVED, f"{puzzle_path.name} ended with {trace.status}"
    assert trace.num_steps == puzzle.size * puzzle.size - len(puzzle.initial)

    # 3. Complete clue set + initial statuses has exactly one solution matching ground truth.
    clues = [(ch.cell, ch.clue) for ch in puzzle.characters]
    initial_statuses = {cell: puzzle.character(cell).status for cell in puzzle.initial}
    uniqueness = check_uniqueness(clues, board, initial_statuses)
    assert uniqueness.solution_count == 1, (
        f"{puzzle_path.name}: expected 1 solution, found {uniqueness.solution_count}"
    )
    assert uniqueness.first_solution is not None
    for ch in puzzle.characters:
        assert uniqueness.first_solution[variable_for_cell(ch.cell, board)] == (
            ch.status is Status.CRIMINAL
        )



# --------------------------------------------------------------------------- trace


class _AlwaysUnknownJudge:
    """Engine judge that never proves anything, so every verdict is rejected."""

    def classify(self, state: PublicState, cell: str) -> Classification:
        return Classification.UNKNOWN


def _stuck_sample(sample_data) -> Puzzle:
    for entry in sample_data["characters"]:
        if entry["cell"] == "B2":
            entry["clue"] = {"type": "SAME", "a": "A1", "b": "C1"}
    return parse_puzzle(sample_data)


def test_trace_of_sample_core_3x3_has_right_steps_and_flip_order(sample_core_puzzle):
    engine = GameEngine(sample_core_puzzle, LogicAgent())
    trace = LogicAgent().solve_with_trace(engine)

    assert isinstance(trace, DeductionTrace)
    assert trace.status is TraceStatus.SOLVED
    assert trace.is_solved
    assert trace.rejected_outcome is None
    assert trace.final_queries == ()
    assert trace.initial_cards == ("B3",)
    assert trace.num_steps == 8
    assert [step.cell for step in trace.steps] == [
        "A1", "B1", "C1", "A2", "B2", "C2", "A3", "C3",
    ]

    for i, step in enumerate(trace.steps):
        assert isinstance(step, DeductionStep)
        assert step.step_number == i + 1
        # Active clues are the cards face-up before the step, in reveal order.
        assert step.active_clues == ("B3",) + tuple(s.cell for s in trace.steps[:i])
        assert step.verdict == (step.cell, step.status)
        assert step.newly_revealed_clue == step.revealed_card.clue
        assert step.verdict_result.accepted

        # Every face-down cell is classified: one (INNOCENT, CRIMINAL) query pair each, row-major.
        face_down = [c for c in sample_core_puzzle.board.cells if c not in step.active_clues]
        assert all(isinstance(q, SatQueryRecord) for q in step.sat_queries)
        assert [q.cell for q in step.sat_queries] == [c for c in face_down for _ in range(2)]
        assert [q.assumed_status for q in step.sat_queries] == [
            Status.INNOCENT, Status.CRIMINAL,
        ] * len(face_down)
        assert [cell for cell, _ in step.classifications] == face_down
        for cell, label in step.classifications:
            pair = {q.assumed_status: q.result_status for q in step.sat_queries if q.cell == cell}
            expected = {
                (SatStatus.UNSAT, SatStatus.SAT): Classification.CRIMINAL,
                (SatStatus.SAT, SatStatus.UNSAT): Classification.INNOCENT,
                (SatStatus.SAT, SatStatus.SAT): Classification.UNKNOWN,
            }[(pair[Status.INNOCENT], pair[Status.CRIMINAL])]
            assert label is expected
        # The verdict is the first forced cell in row-major order.
        assert step.forced_cells and step.forced_cells[0] == step.cell

    assert trace.total_sat_calls == sum(len(s.sat_queries) for s in trace.steps)
    assert trace.total_stats.propagations > 0


def test_trace_to_dict_is_json_serializable(sample_core_puzzle):
    engine = GameEngine(sample_core_puzzle, LogicAgent())
    trace = LogicAgent().solve_with_trace(engine)

    data = json.loads(json.dumps(trace.to_dict()))

    assert data["status"] == "SOLVED"
    assert data["rejected_outcome"] is None
    assert data["initial_cards"] == ["B3"]
    assert data["num_steps"] == 8
    assert data["final_queries"] == []
    assert data["total_sat_calls"] == trace.total_sat_calls
    assert set(data["total_stats"]) == {"decisions", "propagations", "backtracks", "runtime_seconds"}

    step0 = data["steps"][0]
    assert set(step0) == {
        "step_number", "active_clues", "classifications", "sat_queries", "verdict",
        "newly_revealed_clue", "stats",
    }
    assert len(step0["classifications"]) == 8  # Every face-down cell at the start.
    assert step0["step_number"] == 1
    assert step0["active_clues"] == ["B3"]
    assert step0["verdict"] == {"cell": "A1", "status": "INNOCENT"}
    assert step0["newly_revealed_clue"] == trace.steps[0].newly_revealed_clue.to_dict()
    assert set(step0["sat_queries"][0]) == {"cell", "assumed_status", "result_status", "stats"}


def test_step_with_trace_single_step(sample_core_puzzle):
    engine = GameEngine(sample_core_puzzle, LogicAgent())

    result, step = LogicAgent().step_with_trace(engine, step_number=1)

    assert result is not None and result.accepted
    assert step is not None
    assert step.step_number == 1
    assert step.active_clues == ("B3",)
    assert step.verdict == (result.card.cell, result.card.status)
    assert step.newly_revealed_clue == result.card.clue


def test_trace_stuck_keeps_final_queries_as_evidence(sample_data):
    engine = GameEngine(_stuck_sample(sample_data), LogicAgent())
    before = engine.public_state()

    trace = LogicAgent().solve_with_trace(engine)

    assert trace.status is TraceStatus.STUCK
    assert not trace.is_solved
    assert trace.num_steps == 0
    assert engine.public_state() == before
    # 8 face-down cells x 2 queries, all SAT: nothing is forced.
    assert len(trace.final_queries) == 16
    assert all(q.result_status is SatStatus.SAT for q in trace.final_queries)
    assert trace.total_sat_calls == 16
    assert trace.to_dict()["status"] == "STUCK"
    assert len(trace.to_dict()["final_queries"]) == 16


def test_trace_stops_cleanly_on_partial_puzzle(sample_data):
    for entry in sample_data["characters"]:
        if entry["cell"] == "B2":
            entry["clue"] = {"type": "FACT", "cell": "C1", "status": "INNOCENT"}
        elif entry["cell"] == "C1":
            entry["clue"] = {"type": "SAME", "a": "A1", "b": "B1"}
    engine = GameEngine(parse_puzzle(sample_data), LogicAgent())

    trace = LogicAgent().solve_with_trace(engine)

    assert trace.status is TraceStatus.STUCK
    assert trace.num_steps == 1
    assert trace.steps[0].verdict == ("C1", Status.INNOCENT)
    assert len(trace.final_queries) == 14  # 7 remaining cells x 2.
    assert trace.total_sat_calls == len(trace.steps[0].sat_queries) + 14


def test_trace_reports_inconsistent_on_contradictory_clues(sample_data):
    sample_data["initial"] = ["B2", "C1"]
    for entry in sample_data["characters"]:
        if entry["cell"] == "B2":
            entry["clue"] = {"type": "FACT", "cell": "A1", "status": "CRIMINAL"}
        elif entry["cell"] == "C1":
            entry["clue"] = {"type": "FACT", "cell": "A1", "status": "INNOCENT"}
    engine = GameEngine(parse_puzzle(sample_data), LogicAgent())

    trace = LogicAgent().solve_with_trace(engine)

    assert trace.status is TraceStatus.INCONSISTENT
    assert trace.num_steps == 0
    assert trace.rejected_outcome is None
    # The first face-down cell already shows KB_t is UNSAT on both branches.
    assert [q.result_status for q in trace.final_queries] == [SatStatus.UNSAT, SatStatus.UNSAT]
    assert trace.to_dict()["status"] == "INCONSISTENT"


def test_trace_reports_engine_rejection_with_its_real_outcome(sample_core_puzzle):
    engine = GameEngine(sample_core_puzzle, _AlwaysUnknownJudge())
    before = engine.public_state()

    trace = LogicAgent().solve_with_trace(engine)

    assert trace.status is TraceStatus.REJECTED
    assert trace.rejected_outcome is VerdictOutcome.NOT_PROVABLE
    assert trace.num_steps == 0
    # All 8 face-down cells are classified (2 queries each); A1, the first forced, is refused.
    assert len(trace.final_queries) == 16
    assert trace.final_classifications[0] == ("A1", Classification.INNOCENT)
    assert engine.public_state() == before
    assert trace.to_dict()["rejected_outcome"] == "NOT_PROVABLE"


# ---------------------------------------------------------------------------- hint


def test_hint_at_initial_state_of_sample_core_3x3(sample_core_puzzle):
    engine = GameEngine(sample_core_puzzle, LogicAgent())

    hint = LogicAgent().hint(engine.public_state())

    assert isinstance(hint, Hint)
    assert (hint.cell, hint.status) == ("A1", Status.INNOCENT)
    assert hint.supporting_clues == ("B3",)
    assert hint.to_dict() == {"cell": "A1", "status": "INNOCENT", "supporting_clues": ["B3"]}


def test_hint_does_not_change_the_game(sample_core_puzzle):
    engine = GameEngine(sample_core_puzzle, LogicAgent())
    before = engine.public_state()

    LogicAgent().hint(before)

    assert engine.public_state() == before


def test_hint_drops_irrelevant_revealed_clues(sample_core_puzzle):
    engine = GameEngine(sample_core_puzzle, LogicAgent())
    agent = LogicAgent()
    for _ in range(3):  # Reveal A1, B1, C1.
        assert agent.step(engine).accepted

    # Revealed: B3, A1, B1, C1. A2 is forced only by B3 (EXACTLY 0 of {A1, A2}).
    hint = agent.hint(engine.public_state())
    assert (hint.cell, hint.status, hint.supporting_clues) == ("A2", Status.INNOCENT, ("B3",))

    for _ in range(2):  # Reveal A2, B2.
        assert agent.step(engine).accepted

    # C2 is forced only by C1 (FACT C2 is INNOCENT).
    hint = agent.hint(engine.public_state())
    assert (hint.cell, hint.status, hint.supporting_clues) == ("C2", Status.INNOCENT, ("C1",))


def test_hint_keeps_every_clue_that_is_needed():
    """B1 needs both SAME(B1, C1) and AT_LEAST 1 of {B1, C1}; SAME(B3, C3) is irrelevant."""
    state = PublicState(
        size=3,
        characters=tuple(
            CharacterInfo(cell, f"P{i}", "Role")
            for i, cell in enumerate(("A1", "B1", "C1", "A2", "B2", "C2", "A3", "B3", "C3"))
        ),
        revealed=(
            RevealedCard("A1", Status.INNOCENT, SameClue(a="B1", b="C1")),
            RevealedCard(
                "A2",
                Status.INNOCENT,
                CountClue(kind=CountKind.AT_LEAST, k=1, region=ExplicitRegion(("B1", "C1"))),
            ),
            RevealedCard("A3", Status.INNOCENT, SameClue(a="B3", b="C3")),
        ),
    )

    hint = LogicAgent().hint(state)

    assert (hint.cell, hint.status) == ("B1", Status.CRIMINAL)
    assert hint.supporting_clues == ("A1", "A2")


def test_hint_returns_none_when_stuck(sample_data):
    engine = GameEngine(_stuck_sample(sample_data), LogicAgent())
    assert LogicAgent().hint(engine.public_state()) is None


def test_hint_returns_none_when_inconsistent():
    state = PublicState(
        size=2,
        characters=tuple(
            CharacterInfo(cell, f"P{i}", "Role") for i, cell in enumerate(("A1", "B1", "A2", "B2"))
        ),
        revealed=(
            RevealedCard("A1", Status.INNOCENT, FactClue(cell="B1", status=Status.CRIMINAL)),
            RevealedCard("A2", Status.INNOCENT, FactClue(cell="B1", status=Status.INNOCENT)),
        ),
    )
    assert LogicAgent().hint(state) is None


def test_hint_returns_none_when_solved(sample_core_puzzle):
    engine = GameEngine(sample_core_puzzle, LogicAgent())
    LogicAgent().solve(engine)
    assert engine.is_solved
    assert LogicAgent().hint(engine.public_state()) is None
