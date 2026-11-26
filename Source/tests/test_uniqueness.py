"""Uniqueness of primary assignments, checked through the production encoder."""

from pathlib import Path

import pytest

from deduction.core import (
    Board, CNF, DifferentClue, FactClue, InvalidCellError, Parity, ParityClue,
    PuzzleFormatError, RowRegion, SameClue, SolverStats, Status, load_puzzle,
)
from deduction.logic.dpll import DpllSolver
from deduction.logic.encoder import encode_clue
from deduction.logic.evaluator import evaluate_clue
from deduction.logic.uniqueness import check_uniqueness


def assert_solution(model, board, clues, initial_statuses):
    assert set(model) == set(range(1, len(board.cells) + 1))
    assert all(type(value) is bool for value in model.values())
    assignment = {
        cell: Status.CRIMINAL if model[i] else Status.INNOCENT
        for i, cell in enumerate(board.cells, 1)
    }
    assert all(evaluate_clue(clue, board, assignment) for _, clue in clues)
    assert all(assignment[cell] is status for cell, status in initial_statuses.items())


def test_initial_status_breaks_symmetry_and_yields_one_solution():
    board = Board(2)
    clues = [
        ("A1", DifferentClue("A1", "B1")),
        ("B1", SameClue("A1", "A2")),
        ("A2", DifferentClue("A2", "B2")),
        ("B2", SameClue("B1", "B2")),
    ]
    initial = {"A1": Status.INNOCENT}

    result = check_uniqueness(clues, board, initial)

    assert result.solution_count == 1
    assert result.first_solution == {1: False, 2: True, 3: False, 4: True}
    assert result.second_solution is None
    assert result.sat_calls == 2
    assert_solution(result.first_solution, board, clues, initial)
    assert check_uniqueness(clues, board, {}).solution_count == 2


def test_removing_one_clue_returns_two_distinct_witnesses():
    board = Board(2)
    clues = [(cell, FactClue(cell, Status.INNOCENT)) for cell in board.cells]
    initial = {"A1": Status.INNOCENT}
    assert check_uniqueness(clues, board, initial).solution_count == 1

    result = check_uniqueness(clues[:-1], board, initial)

    assert result.solution_count == 2
    assert result.sat_calls == 2
    assert result.first_solution != result.second_solution
    for model in (result.first_solution, result.second_solution):
        assert_solution(model, board, clues[:-1], initial)


def test_contradictory_clues_return_zero_solutions_after_one_sat_call():
    clues = [
        ("A1", FactClue("A2", Status.INNOCENT)),
        ("B1", FactClue("A2", Status.CRIMINAL)),
    ]

    result = check_uniqueness(clues, Board(2), {})

    assert result.solution_count == 0
    assert result.first_solution is None
    assert result.second_solution is None
    assert result.sat_calls == 1
    assert result.stats.propagations > 0
    assert result.stats.runtime_seconds >= 0


def test_unconstrained_board_stops_at_two_solutions():
    board = Board(2)

    result = check_uniqueness([], board, {})

    assert result.solution_count == 2  # A capped count, not all sixteen models.
    assert result.sat_calls == 2
    assert result.first_solution != result.second_solution
    for model in (result.first_solution, result.second_solution):
        assert_solution(model, board, [], {})


def test_initial_status_conflicting_with_clue_returns_zero_solutions():
    result = check_uniqueness(
        [("A1", FactClue("A1", Status.CRIMINAL))],
        Board(1),
        {"A1": Status.INNOCENT},
    )
    assert result.solution_count == 0
    assert result.first_solution is result.second_solution is None
    assert result.sat_calls == 1


def test_initial_statuses_alone_can_determine_the_solution():
    result = check_uniqueness([], Board(1), {"A1": Status.CRIMINAL})
    assert result.solution_count == 1
    assert result.first_solution == {1: True}
    assert result.second_solution is None


def test_multiple_parity_clues_keep_auxiliaries_separate():
    board = Board(3)
    clues = [
        ("A3", ParityClue(Parity.EVEN, RowRegion(1))),
        ("B3", ParityClue(Parity.ODD, RowRegion(2))),
    ]
    # The two prefix XOR auxiliaries must have different values: False and True.
    initial = {
        cell: Status.CRIMINAL if cell == "A2" else Status.INNOCENT
        for cell in board.cells if cell not in ("C1", "C2")
    }
    result = check_uniqueness(clues, board, initial)

    assert result.solution_count == 1
    assert result.first_solution == {i: i == 4 for i in range(1, 10)}
    assert result.second_solution is None
    assert_solution(result.first_solution, board, clues, initial)


def test_free_auxiliary_does_not_create_a_second_character_solution(monkeypatch):
    # A redundant free auxiliary preserves clue semantics but gives every
    # primary assignment two SAT models. Uniqueness must ignore that difference.
    def encode_with_free_auxiliary(clue, board):
        encoded = encode_clue(clue, board)
        return CNF(encoded.num_primary, encoded.num_auxiliary + 1, encoded.clauses)

    monkeypatch.setattr(
        "deduction.logic.uniqueness.encode_clue", encode_with_free_auxiliary
    )
    board = Board(3)
    clues = [("A1", ParityClue(Parity.EVEN, RowRegion(1)))]
    initial = {cell: Status.INNOCENT for cell in board.cells}

    result = check_uniqueness(clues, board, initial)

    assert result.solution_count == 1
    assert result.first_solution == {i: False for i in range(1, 10)}
    assert result.second_solution is None


PROJECT_SOURCE = Path(__file__).resolve().parents[1]
PUZZLE_PATHS = sorted((PROJECT_SOURCE / "puzzles").glob("*.json")) + sorted(
    (PROJECT_SOURCE / "tests" / "fixtures").glob("*.json")
)


@pytest.mark.parametrize("path", PUZZLE_PATHS, ids=lambda path: path.name)
def test_every_committed_puzzle_and_fixture_has_one_solution(path):
    puzzle = load_puzzle(path)
    clues = [(character.cell, character.clue) for character in puzzle.characters]
    initial = {cell: puzzle.character(cell).status for cell in puzzle.initial}

    result = check_uniqueness(clues, puzzle.board, initial)

    assert result.solution_count == 1
    assert result.second_solution is None
    assert_solution(result.first_solution, puzzle.board, clues, initial)
    assert result.first_solution == {
        i: character.status is Status.CRIMINAL
        for i, character in enumerate(puzzle.characters, 1)
    }


class RecordingSolver:
    def __init__(self):
        self.cnfs = []
        self.results = []

    def solve(self, cnf, assumptions=()):
        self.cnfs.append(cnf)
        result = DpllSolver().solve(cnf, assumptions)
        self.results.append(result)
        return result


@pytest.mark.parametrize("contradictory", [False, True])
def test_statistics_come_from_solver_and_inputs_are_unchanged(contradictory):
    solver = RecordingSolver()
    board = Board(1)
    clues = [("A1", FactClue("A1", Status.INNOCENT))]
    initial = {"A1": Status.CRIMINAL if contradictory else Status.INNOCENT}
    original_clues, original_initial = clues.copy(), initial.copy()

    result = check_uniqueness(clues, board, initial, solver=solver)

    assert result.solution_count == (0 if contradictory else 1)
    assert result.sat_calls == len(solver.results) == (1 if contradictory else 2)
    assert result.stats == sum((entry.stats for entry in solver.results), SolverStats())
    assert clues == original_clues
    assert initial == original_initial
    assert solver.cnfs[0].clauses == ((-1,), (-1 if not contradictory else 1,))
    if not contradictory:
        assert solver.cnfs[1].clauses == solver.cnfs[0].clauses + ((1,),)


def test_input_order_and_previous_calls_do_not_change_witnesses_or_search_counts():
    board = Board(3)
    clues = [
        ("A3", ParityClue(Parity.EVEN, RowRegion(1))),
        ("B3", ParityClue(Parity.ODD, RowRegion(2))),
    ]
    initial = {"A3": Status.INNOCENT, "B3": Status.CRIMINAL}
    first = check_uniqueness(clues, board, initial)
    check_uniqueness([], Board(1), {})
    second = check_uniqueness(list(reversed(clues)), board, dict(reversed(initial.items())))

    assert first.solution_count == second.solution_count == 2
    assert first.first_solution == second.first_solution
    assert first.second_solution == second.second_solution
    assert first.sat_calls == second.sat_calls == 2
    for field in ("decisions", "propagations", "backtracks"):
        assert getattr(first.stats, field) == getattr(second.stats, field)
    for model in (first.first_solution, first.second_solution):
        assert_solution(model, board, clues, initial)


@pytest.mark.parametrize(
    "clues,initial,error",
    [
        ([("B1", FactClue("A1", Status.INNOCENT))], {}, InvalidCellError),
        ([], {"B1": Status.INNOCENT}, InvalidCellError),
        ([("A1", FactClue("B1", Status.INNOCENT))], {}, InvalidCellError),
        ([("A1", SameClue("A1", "A1"))], {}, PuzzleFormatError),
        ([("A1", FactClue("A1", Status.INNOCENT))] * 2, {}, PuzzleFormatError),
        ([], {"A1": "INNOCENT"}, PuzzleFormatError),
        ([], {"A1": False}, PuzzleFormatError),
        ([], {"A1": None}, PuzzleFormatError),
    ],
)
def test_invalid_inputs_are_rejected(clues, initial, error):
    with pytest.raises(error):
        check_uniqueness(clues, Board(1), initial)


@pytest.mark.parametrize(
    "path", sorted((PROJECT_SOURCE / "puzzles").glob("*.json")), ids=lambda path: path.name
)
def test_every_committed_puzzle_is_unique_from_its_clues_alone(path):
    puzzle = load_puzzle(path)
    clues = [(character.cell, character.clue) for character in puzzle.characters]

    result = check_uniqueness(clues, puzzle.board, {})

    assert result.solution_count == 1
    assert result.first_solution == {
        i: character.status is Status.CRIMINAL
        for i, character in enumerate(puzzle.characters, 1)
    }
