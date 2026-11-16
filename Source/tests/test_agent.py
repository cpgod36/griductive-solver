from __future__ import annotations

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
    Status,
    VerdictJudge,
    VerdictOutcome,
    load_puzzle,
    parse_puzzle,
)
from deduction.logic.agent import LogicAgent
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
    """sample_3x3.json requires PARITY and COMPARE extensions (milestone 17/11)."""
    agent = LogicAgent()
    engine = GameEngine(sample_puzzle, LogicAgent())
    try:
        results = agent.solve(engine)
    except NotImplementedError:
        pytest.skip("sample_3x3.json needs the PARITY and COMPARE extensions (milestone 17/11)")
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
