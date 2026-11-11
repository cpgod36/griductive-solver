"""The sample puzzles must be valid: one solution and solvable without guessing.

Checked by brute force over every assignment, using the direct evaluator only.
"""

import itertools
from pathlib import Path

import pytest

from deduction.core import CountClue, DifferentClue, FactClue, SameClue, Status, load_puzzle
from deduction.logic.evaluator import evaluate_clue

FIXTURES = Path(__file__).parent / "fixtures"
CORE_TEMPLATES = (FactClue, SameClue, DifferentClue, CountClue)
SAMPLES = ["sample_core_3x3.json", "sample_3x3.json"]


def load(name):
    """Load a sample, skipping it while one of its clue types cannot be evaluated yet."""
    puzzle = load_puzzle(FIXTURES / name)
    solution = {c.cell: c.status for c in puzzle.characters}
    try:
        for character in puzzle.characters:
            evaluate_clue(character.clue, puzzle.board, solution)
    except NotImplementedError:
        pytest.skip("this sample needs the PARITY and COMPARE extensions (milestone 17/11)")
    return puzzle


def models(puzzle, clue_cells, status_cells):
    """Assignments satisfying the clues of ``clue_cells`` and the statuses of ``status_cells``."""
    board = puzzle.board
    found = []
    for statuses in itertools.product(list(Status), repeat=len(board.cells)):
        assignment = dict(zip(board.cells, statuses))
        if all(assignment[cell] is puzzle.character(cell).status for cell in status_cells) and all(
            evaluate_clue(puzzle.character(cell).clue, board, assignment) for cell in clue_cells
        ):
            found.append(assignment)
    return found


def test_core_sample_uses_only_the_six_core_templates():
    puzzle = load_puzzle(FIXTURES / "sample_core_3x3.json")
    assert all(isinstance(c.clue, CORE_TEMPLATES) for c in puzzle.characters)
    assert {type(c.clue) for c in puzzle.characters} == set(CORE_TEMPLATES)
    kinds = {c.clue.kind for c in puzzle.characters if isinstance(c.clue, CountClue)}
    assert len(kinds) == 3


@pytest.mark.parametrize("name", SAMPLES)
def test_every_clue_is_true_for_the_solution(name):
    puzzle = load(name)
    solution = {c.cell: c.status for c in puzzle.characters}
    assert all(evaluate_clue(c.clue, puzzle.board, solution) for c in puzzle.characters)


@pytest.mark.parametrize("name", SAMPLES)
def test_complete_clue_set_has_exactly_one_solution(name):
    """All clues plus the statuses of the initial face-up cards, as agreed in docs/CORE.md."""
    puzzle = load(name)
    assert len(models(puzzle, puzzle.board.cells, puzzle.initial)) == 1


@pytest.mark.parametrize("name", SAMPLES)
def test_solvable_without_guessing_from_the_initial_cards(name):
    puzzle = load(name)
    known = list(puzzle.initial)
    while len(known) < len(puzzle.board.cells):
        alive = models(puzzle, known, known)
        forced = [
            cell
            for cell in puzzle.board.cells
            if cell not in known and len({a[cell] for a in alive}) == 1
        ]
        assert forced, f"stuck after revealing {known}"
        known.append(forced[0])
