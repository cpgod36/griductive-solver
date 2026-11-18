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
from deduction.logic.dpll import DpllSolver
from deduction.logic.encoder import encode_clue, variable_for_cell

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
def test_handwritten_3x3_puzzles_solve_without_guessing_and_have_unique_solution(
    puzzle_path: Path,
):
    puzzle = load_puzzle(puzzle_path)
    assert puzzle.size == 3

    # 1. Full no-guess deduction run from initial cards using the actual agent and encoder.
    engine = GameEngine(puzzle, LogicAgent())
    agent = LogicAgent()
    steps = agent.solve(engine)
    assert engine.is_solved, f"{puzzle_path.name} got stuck before solving"
    assert len(steps) == 9 - len(puzzle.initial)

    # 2. Complete clue set + initial cards has a unique solution checked with DpllSolver.
    clauses = []
    board = puzzle.board
    for cell in puzzle.initial:
        ch = puzzle.character(cell)
        var = variable_for_cell(cell, board)
        clauses.append((var,) if ch.status is Status.CRIMINAL else (-var,))
    for ch in puzzle.characters:
        clauses.extend(encode_clue(ch.clue, board).clauses)
    full_kb = CNF(num_primary=9, num_auxiliary=0, clauses=tuple(clauses))

    solver = DpllSolver()
    sat_res = solver.solve(full_kb)
    assert sat_res.is_sat
    # Blocking the true assignment must be UNSAT (unique solution).
    blocking_clause = tuple(
        -variable_for_cell(ch.cell, board)
        if ch.status is Status.CRIMINAL
        else variable_for_cell(ch.cell, board)
        for ch in puzzle.characters
    )
    second_sol = solver.solve(
        CNF(num_primary=9, num_auxiliary=0, clauses=full_kb.clauses + (blocking_clause,))
    )
    assert not second_sol.is_sat, f"{puzzle_path.name} has more than one solution"


def test_solve_with_trace_on_sample_core_3x3(sample_core_puzzle):
    engine = GameEngine(sample_core_puzzle, LogicAgent())
    agent = LogicAgent()

    trace = agent.solve_with_trace(engine)

    assert isinstance(trace, DeductionTrace)
    assert trace.status is TraceStatus.SOLVED
    assert trace.terminal_state is TraceStatus.SOLVED
    assert trace.is_solved is True
    assert trace.is_stuck is False
    assert trace.is_inconsistent is False
    assert trace.num_steps == 8
    assert len(trace) == 8
    assert trace.initial_cards == ("B3",)

    # Verify exact row-major reveal order on sample_core_3x3.json
    assert [step.cell for step in trace.steps] == [
        "A1",
        "B1",
        "C1",
        "A2",
        "B2",
        "C2",
        "A3",
        "C3",
    ]

    # Check container protocol methods (__iter__, __getitem__)
    assert list(trace) == list(trace.steps)
    assert trace[0] is trace.steps[0]

    # Verify each step's structure and progression
    prev_clue_count = len(trace.initial_cards)
    for i, step in enumerate(trace):
        assert isinstance(step, DeductionStep)
        assert step.step_number == i + 1
        assert len(step.active_clues) == prev_clue_count
        assert step.active_clues[0] == "B3"
        prev_clue_count += 1

        assert step.num_sat_queries >= 2
        assert len(step.sat_queries) == step.num_sat_queries
        for query in step.sat_queries:
            assert isinstance(query, SatQueryRecord)
            assert query.target_cell in sample_core_puzzle.board.cells
            assert query.cell == query.target_cell
            assert query.assumed_status in (Status.INNOCENT, Status.CRIMINAL)
            assert query.stats.decisions >= 0
            assert query.stats.propagations >= 0

        assert step.verdict == (step.cell, step.status)
        assert step.newly_revealed_clue == step.revealed_card.clue
        assert step.verdict_result is not None
        assert step.verdict_result.accepted

    assert trace.total_sat_calls == sum(s.num_sat_queries for s in trace.steps)
    assert trace.total_sat_calls > 0
    assert trace.total_stats.propagations > 0


def test_trace_to_dict_and_json_serialization(sample_core_puzzle):
    engine = GameEngine(sample_core_puzzle, LogicAgent())
    agent = LogicAgent()
    trace = agent.solve_with_trace(engine)

    trace_dict = trace.to_dict()

    assert trace_dict["status"] == "SOLVED"
    assert trace_dict["terminal_state"] == "SOLVED"
    assert trace_dict["is_solved"] is True
    assert trace_dict["initial_cards"] == ["B3"]
    assert trace_dict["num_steps"] == 8
    assert trace_dict["total_sat_calls"] == trace.total_sat_calls
    assert "propagations" in trace_dict["total_stats"]
    assert "runtime_seconds" in trace_dict["total_stats"]
    assert len(trace_dict["steps"]) == 8

    step0 = trace_dict["steps"][0]
    assert step0["step_number"] == 1
    assert step0["active_clues"] == ["B3"]
    assert step0["num_sat_queries"] >= 2
    assert "verdict" in step0
    assert "cell" in step0
    assert "status" in step0
    assert "revealed_card" in step0
    assert "newly_revealed_clue" in step0
    assert "stats" in step0

    query0 = step0["sat_queries"][0]
    assert "target_cell" in query0
    assert "assumed_status" in query0
    assert "result_status" in query0
    assert "propagations" in query0

    # Ensure complete, round-trip JSON serializability
    serialized = json.dumps(trace_dict, indent=2)
    assert len(serialized) > 0
    loaded = json.loads(serialized)
    assert loaded["num_steps"] == 8
    assert loaded["status"] == "SOLVED"
    assert loaded["is_solved"] is True


def test_step_with_trace_single_step(sample_core_puzzle):
    engine = GameEngine(sample_core_puzzle, LogicAgent())
    agent = LogicAgent()

    result, step = agent.step_with_trace(engine, step_number=1)

    assert result is not None
    assert result.accepted
    assert step is not None
    assert step.step_number == 1
    assert step.active_clues == ("B3",)
    assert step.cell == result.card.cell
    assert step.status == result.card.status
    assert step.newly_revealed_clue == result.card.clue


def test_trace_stops_cleanly_on_stuck_puzzle_and_hint_returns_none(sample_data):
    for entry in sample_data["characters"]:
        if entry["cell"] == "B2":
            entry["clue"] = {"type": "SAME", "a": "A1", "b": "C1"}
    puzzle = parse_puzzle(sample_data)
    engine = GameEngine(puzzle, LogicAgent())
    agent = LogicAgent()

    assert agent.hint(engine.public_state()) is None
    assert agent.hint(engine) is None

    trace = agent.solve_with_trace(engine)

    assert trace.status is TraceStatus.STUCK
    assert trace.status == "STUCK"
    assert trace.is_stuck is True
    assert trace.is_solved is False
    assert trace.is_inconsistent is False
    assert trace.num_steps == 0
    assert len(trace.steps) == 0
    assert trace.to_dict()["status"] == "STUCK"
    assert trace.total_sat_calls == 16  # 8 unresolved cells x 2 entailment queries


def test_trace_stops_cleanly_on_partial_puzzle(sample_data):
    for entry in sample_data["characters"]:
        if entry["cell"] == "B2":
            entry["clue"] = {"type": "FACT", "cell": "C1", "status": "INNOCENT"}
        elif entry["cell"] == "C1":
            entry["clue"] = {"type": "SAME", "a": "A1", "b": "B1"}
    puzzle = parse_puzzle(sample_data)
    engine = GameEngine(puzzle, LogicAgent())
    agent = LogicAgent()

    trace = agent.solve_with_trace(engine)

    assert trace.status is TraceStatus.STUCK
    assert trace.is_stuck is True
    assert trace.is_solved is False
    assert trace.num_steps == 1
    assert trace.steps[0].cell == "C1"
    assert trace.steps[0].status is Status.INNOCENT
    assert agent.hint(engine.public_state()) is None


def test_trace_reports_inconsistent_on_contradictory_clues(sample_data):
    sample_data["initial"] = ["B2", "C1"]
    for entry in sample_data["characters"]:
        if entry["cell"] == "B2":
            entry["clue"] = {"type": "FACT", "cell": "A1", "status": "CRIMINAL"}
        elif entry["cell"] == "C1":
            entry["clue"] = {"type": "FACT", "cell": "A1", "status": "INNOCENT"}
    puzzle = parse_puzzle(sample_data)
    engine = GameEngine(puzzle, LogicAgent())
    agent = LogicAgent()

    assert agent.hint(engine.public_state()) is None

    trace = agent.solve_with_trace(engine)

    assert trace.status is TraceStatus.INCONSISTENT
    assert trace.status == "INCONSISTENT"
    assert trace.is_inconsistent is True
    assert trace.is_solved is False
    assert trace.is_stuck is False
    assert trace.num_steps == 0
    assert trace.to_dict()["status"] == "INCONSISTENT"


def test_hint_at_initial_state_of_sample_core_3x3(sample_core_puzzle):
    engine = GameEngine(sample_core_puzzle, LogicAgent())
    agent = LogicAgent()

    hint = agent.hint(engine.public_state())

    assert isinstance(hint, Hint)
    assert hint.cell == "A1"
    assert hint.status is Status.INNOCENT
    assert hint.verdict == ("A1", Status.INNOCENT)
    assert hint.supporting_clues == ("B3",)
    assert hint.relevant_clues == ("B3",)
    assert hint.to_dict() == {
        "found": True,
        "cell": "A1",
        "status": "INNOCENT",
        "supporting_clues": ["B3"],
        "relevant_clues": ["B3"],
    }


def test_hint_drops_irrelevant_revealed_clues_to_find_minimal_set(sample_core_puzzle):
    engine = GameEngine(sample_core_puzzle, LogicAgent())
    agent = LogicAgent()

    # Step 1 reveals A1, Step 2 reveals B1, Step 3 reveals C1.
    for _ in range(3):
        res = agent.step(engine)
        assert res is not None and res.accepted

    # Now revealed = (B3, A1, B1, C1). Next forced cell in row-major order is A2 (INNOCENT),
    # which is forced solely by B3's clue (EXACTLY 0 in {A1, A2}).
    hint_a2 = agent.hint(engine.public_state())
    assert hint_a2 is not None
    assert hint_a2.cell == "A2"
    assert hint_a2.status is Status.INNOCENT
    assert hint_a2.supporting_clues == ("B3",)

    # Step 4 reveals A2, Step 5 reveals B2.
    for _ in range(2):
        res = agent.step(engine)
        assert res is not None and res.accepted

    # Now revealed = (B3, A1, B1, C1, A2, B2). Next forced cell is C2 (INNOCENT),
    # which is forced solely by C1's clue (FACT C2 = INNOCENT).
    hint_c2 = agent.hint(engine.public_state())
    assert hint_c2 is not None
    assert hint_c2.cell == "C2"
    assert hint_c2.status is Status.INNOCENT
    assert hint_c2.supporting_clues == ("C1",)


def test_hint_retains_multiple_clues_when_all_are_needed():
    """When two clues together force a cell and a third clue is irrelevant, keep only the two."""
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
                cell="A1",
                status=Status.INNOCENT,
                clue=SameClue(a="B1", b="C1"),
            ),
            RevealedCard(
                cell="A2",
                status=Status.INNOCENT,
                clue=CountClue(
                    kind=CountKind.AT_LEAST,
                    k=1,
                    region=ExplicitRegion(("B1", "C1")),
                ),
            ),
            RevealedCard(
                cell="A3",
                status=Status.INNOCENT,
                clue=SameClue(a="B3", b="C3"),
            ),
        ),
    )
    agent = LogicAgent()
    hint = agent.hint(state)

    assert hint is not None
    assert hint.cell == "B1"
    assert hint.status is Status.CRIMINAL
    assert hint.supporting_clues == ("A1", "A2")


def test_hint_returns_none_when_puzzle_is_solved(sample_core_puzzle):
    engine = GameEngine(sample_core_puzzle, LogicAgent())
    agent = LogicAgent()
    agent.solve(engine)

    assert engine.is_solved
    assert agent.hint(engine.public_state()) is None


