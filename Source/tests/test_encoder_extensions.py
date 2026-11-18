"""Extension semantics, existential auxiliary checks and public-state integration."""

from copy import deepcopy
from itertools import combinations, product
from pathlib import Path

import pytest

from deduction.core import (
    Board,
    Classification,
    ColumnRegion,
    CompareClue,
    ExplicitRegion,
    GameEngine,
    InvalidCellError,
    InvalidRegionError,
    NeighborsRegion,
    Parity,
    ParityClue,
    PublicState,
    PuzzleFormatError,
    Relation,
    RevealedCard,
    RowRegion,
    Status,
    load_puzzle,
    parse_puzzle,
)
from deduction.logic.dpll import DpllSolver
from deduction.logic.encoder import build_knowledge_base, encode_clue, validate_clue
from deduction.logic.evaluator import evaluate_clue


BOARD = Board(3)
REGIONS = (
    RowRegion(1), ColumnRegion("B"),
    NeighborsRegion("A1"), NeighborsRegion("B1"), NeighborsRegion("B2"),
    ExplicitRegion(("C3",)), ExplicitRegion(("C3", "A1")),
    ExplicitRegion(("C3", "A1", "B2")),
    ExplicitRegion(BOARD.cells),
)
REGION_PAIRS = (
    (RowRegion(1), RowRegion(3)),
    (RowRegion(1), ColumnRegion("A")),
    (NeighborsRegion("A1"), NeighborsRegion("B1")),
    (NeighborsRegion("B2"), RowRegion(1)),
    (RowRegion(1), ExplicitRegion(("A1", "B1"))),
    (ExplicitRegion(("A1",)), RowRegion(1)),
    (ExplicitRegion(("C3", "A1")), ExplicitRegion(("A1", "C3"))),
)


def assignments(board):
    for bits in product((False, True), repeat=len(board.cells)):
        yield bits, {
            cell: Status.CRIMINAL if bit else Status.INNOCENT
            for cell, bit in zip(board.cells, bits)
        }


def satisfies(cnf, bits):
    return all(
        any(bits[abs(literal) - 1] == (literal > 0) for literal in clause)
        for clause in cnf.clauses
    )


def extension_count(cnf, primary_bits):
    """Independent truth table over all auxiliary assignments, without DPLL."""
    return sum(
        satisfies(cnf, primary_bits + auxiliary_bits)
        for auxiliary_bits in product((False, True), repeat=cnf.num_auxiliary)
    )


@pytest.mark.parametrize("region", REGIONS)
@pytest.mark.parametrize("parity", list(Parity))
def test_parity_cnf_matches_evaluator_for_every_primary_and_auxiliary_assignment(region, parity):
    clue = ParityClue(parity, region)
    cnf = encode_clue(clue, BOARD)
    for bits, assignment in assignments(BOARD):
        # Exactly one auxiliary extension for a true clue; none for a false one.
        assert extension_count(cnf, bits) == int(evaluate_clue(clue, BOARD, assignment)), (
            clue, bits
        )


@pytest.mark.parametrize("regions", REGION_PAIRS)
@pytest.mark.parametrize("relation", list(Relation))
def test_compare_cnf_matches_evaluator_on_every_3x3_assignment(regions, relation):
    clue = CompareClue(regions[0], relation, regions[1])
    cnf = encode_clue(clue, BOARD)
    assert cnf.num_auxiliary == 0
    for bits, assignment in assignments(BOARD):
        assert satisfies(cnf, bits) == evaluate_clue(clue, BOARD, assignment), (clue, bits)


@pytest.mark.parametrize("relation", list(Relation))
def test_compare_all_pairs_of_nonempty_2x2_cell_sets(relation):
    board = Board(2)
    regions = [
        ExplicitRegion(cells)
        for size in range(1, 5)
        for cells in combinations(board.cells, size)
    ]
    # Covers every overlap, containment and relative-size arrangement.
    for left, right in product(regions, repeat=2):
        clue = CompareClue(left, relation, right)
        cnf = encode_clue(clue, board)
        for bits, assignment in assignments(board):
            assert satisfies(cnf, bits) == evaluate_clue(clue, board, assignment), (clue, bits)


@pytest.mark.parametrize("parity", list(Parity))
def test_parity_of_empty_neighbors_on_1x1_board(parity):
    board = Board(1)
    clue = ParityClue(parity, NeighborsRegion("A1"))
    cnf = encode_clue(clue, board)
    assert cnf.num_auxiliary == 0
    assert cnf.clauses == (() if parity is Parity.EVEN else ((),))
    for bits, assignment in assignments(board):
        assert satisfies(cnf, bits) == evaluate_clue(clue, board, assignment)


@pytest.mark.parametrize("relation", list(Relation))
@pytest.mark.parametrize("left_empty,right_empty", [(True, True), (True, False), (False, True)])
def test_compare_handles_valid_empty_neighbor_regions(relation, left_empty, right_empty):
    board = Board(1)
    empty = NeighborsRegion("A1")
    nonempty = ExplicitRegion(("A1",))
    clue = CompareClue(
        empty if left_empty else nonempty, relation, empty if right_empty else nonempty
    )
    cnf = encode_clue(clue, board)
    for bits, assignment in assignments(board):
        assert satisfies(cnf, bits) == evaluate_clue(clue, board, assignment)


@pytest.mark.parametrize("relation", list(Relation))
def test_identical_regions_are_tautological_or_contradictory(relation):
    clue = CompareClue(RowRegion(1), relation, RowRegion(1))
    cnf = encode_clue(clue, BOARD)
    assert cnf.num_auxiliary == 0
    assert cnf.clauses == (() if relation is Relation.EQUAL else ((),))


@pytest.mark.parametrize("parity", list(Parity))
def test_parity_on_5x5_has_linear_size_and_works_with_dpll(parity):
    board = Board(5)
    clue = ParityClue(parity, ExplicitRegion(board.cells))
    cnf = encode_clue(clue, board)
    assert cnf.num_primary == 25
    assert cnf.num_auxiliary == 23
    assert cnf.num_clauses == 4 * 23 + 2
    auxiliary_ids = {abs(lit) for clause in cnf.clauses for lit in clause if abs(lit) > 25}
    assert auxiliary_ids == set(range(26, 49))
    for criminal_cells in (set(), {"A1"}, {"A1", "E5"}, set(board.cells)):
        assignment = {
            cell: Status.CRIMINAL if cell in criminal_cells else Status.INNOCENT
            for cell in board.cells
        }
        assumptions = tuple(
            i if cell in criminal_cells else -i for i, cell in enumerate(board.cells, 1)
        )
        result = DpllSolver().solve(cnf, assumptions)
        assert result.is_sat == evaluate_clue(clue, board, assignment)
        if result.is_sat:
            assert set(result.model) == set(range(1, cnf.num_vars + 1))
            assert satisfies(cnf, tuple(result.model[i] for i in range(1, cnf.num_vars + 1)))


@pytest.mark.parametrize(
    "clue",
    [
        ParityClue("ODD", RowRegion(1)),
        ParityClue(None, RowRegion(1)),
        CompareClue(RowRegion(1), "MORE", RowRegion(2)),
        CompareClue(RowRegion(1), None, RowRegion(2)),
    ],
)
def test_invalid_extension_enums_are_rejected(clue):
    for operation in (validate_clue, encode_clue):
        with pytest.raises(PuzzleFormatError):
            operation(clue, BOARD)
    with pytest.raises(ValueError):
        evaluate_clue(clue, BOARD, {cell: Status.INNOCENT for cell in BOARD.cells})


@pytest.mark.parametrize(
    "region,error",
    [
        (RowRegion(4), InvalidRegionError),
        (RowRegion(True), InvalidRegionError),
        (ColumnRegion("D"), InvalidRegionError),
        (NeighborsRegion("D4"), InvalidCellError),
        (ExplicitRegion(()), InvalidRegionError),
        (ExplicitRegion(("A1", "A1")), InvalidRegionError),
        (ExplicitRegion(("A1", "D1")), InvalidCellError),
    ],
)
def test_invalid_regions_are_checked_in_every_extension_position(region, error):
    for clue in (
        ParityClue(Parity.EVEN, region),
        CompareClue(region, Relation.EQUAL, RowRegion(1)),
        CompareClue(RowRegion(1), Relation.EQUAL, region),
    ):
        for operation in (validate_clue, encode_clue):
            with pytest.raises(error):
                operation(clue, BOARD)


def test_multiple_parity_clues_use_separate_auxiliary_ranges_and_preserve_all_models():
    cards = (
        RevealedCard("A3", Status.INNOCENT, ParityClue(Parity.EVEN, RowRegion(1))),
        RevealedCard("B3", Status.CRIMINAL, ParityClue(Parity.ODD, RowRegion(2))),
        RevealedCard(
            "C3", Status.INNOCENT, CompareClue(RowRegion(1), Relation.FEWER, RowRegion(2))
        ),
    )
    state = PublicState(3, (), cards)
    cnf = build_knowledge_base(state)
    assert cnf.num_primary == 9
    assert cnf.num_auxiliary == 2
    assert {abs(lit) for clause in cnf.clauses[:7] for lit in clause if abs(lit) > 9} == {10}
    assert {abs(lit) for clause in cnf.clauses[7:14] for lit in clause if abs(lit) > 9} == {11}
    model_count = 0
    for bits, assignment in assignments(BOARD):
        expected = all(
            assignment[card.cell] is card.status
            and evaluate_clue(card.clue, BOARD, assignment)
            for card in cards
        )
        assert extension_count(cnf, bits) == int(expected), bits
        model_count += expected
    assert model_count > 0
    assert state.revealed == cards
    assert build_knowledge_base(state) == cnf


def test_opposite_parities_for_the_same_region_are_unsatisfiable():
    state = PublicState(3, (), (
        RevealedCard("A3", Status.INNOCENT, ParityClue(Parity.ODD, RowRegion(1))),
        RevealedCard("B3", Status.INNOCENT, ParityClue(Parity.EVEN, RowRegion(1))),
    ))
    cnf = build_knowledge_base(state)
    assert cnf.num_auxiliary == 2
    assert not DpllSolver().solve(cnf).is_sat


def test_auxiliary_allocation_is_deterministic_and_has_no_global_state():
    clue = ParityClue(Parity.ODD, RowRegion(1))
    expected = encode_clue(clue, BOARD)
    assert expected.num_auxiliary == 1
    assert any(abs(lit) == 10 for clause in expected.clauses for lit in clause)
    encode_clue(ParityClue(Parity.EVEN, ExplicitRegion(BOARD.cells)), BOARD)
    build_knowledge_base(PublicState(3, (), (RevealedCard("A1", Status.INNOCENT, clue),)))
    assert encode_clue(clue, BOARD) == expected
    reordered = ParityClue(Parity.ODD, ExplicitRegion(("C1", "A1", "B1")))
    assert encode_clue(reordered, BOARD) == expected


def test_hidden_extensions_and_statuses_do_not_affect_public_kb(sample_data):
    # Reveal a parity clue initially so the invariant also covers auxiliary ids.
    for card in sample_data["characters"]:
        if card["cell"] == "B2":
            card["clue"] = {
                "type": "PARITY", "parity": "ODD",
                "region": {"type": "COLUMN", "column": "A"},
            }
    changed = deepcopy(sample_data)
    for card in changed["characters"]:
        if card["cell"] not in changed["initial"]:
            card["status"] = "INNOCENT" if card["status"] == "CRIMINAL" else "CRIMINAL"
            card["clue"] = {
                "type": "PARITY", "parity": "EVEN",
                "region": {"type": "ROW", "row": 1},
            }
    first = GameEngine(parse_puzzle(sample_data), _PublicSatJudge()).public_state()
    second = GameEngine(parse_puzzle(changed), _PublicSatJudge()).public_state()
    cnf = build_knowledge_base(first)
    assert cnf.num_auxiliary == 1
    assert cnf == build_knowledge_base(second)


class _PublicSatJudge:
    """Test adapter for core integration while the production agent is pending."""

    def __init__(self):
        self.solver = DpllSolver()

    def classify(self, state, cell):
        cnf = build_knowledge_base(state)
        if not self.solver.solve(cnf).is_sat:
            return Classification.INCONSISTENT
        variable = state.board.index(cell) + 1
        if not self.solver.solve(cnf, (-variable,)).is_sat:
            return Classification.CRIMINAL
        if not self.solver.solve(cnf, (variable,)).is_sat:
            return Classification.INNOCENT
        return Classification.UNKNOWN


@pytest.mark.parametrize("name", ["sample_core_3x3.json", "sample_3x3.json"])
def test_samples_solve_without_guessing_through_encoder_dpll_and_game_engine(name):
    puzzle = load_puzzle(Path(__file__).parent / "fixtures" / name)
    judge = _PublicSatJudge()
    engine = GameEngine(puzzle, judge)
    auxiliary_counts = []
    while not engine.is_solved:
        state = engine.public_state()
        auxiliary_counts.append(build_knowledge_base(state).num_auxiliary)
        next_verdict = next(
            (
                (cell, classification)
                for cell in state.unresolved
                if (classification := judge.classify(state, cell))
                in (Classification.CRIMINAL, Classification.INNOCENT)
            ),
            None,
        )
        assert next_verdict is not None, f"no provable verdict after {state.revealed}"
        cell, classification = next_verdict
        assert engine.submit_verdict(cell, Status(classification.value)).accepted
    final = engine.public_state()
    assert len(final.revealed) == 9
    assert all(card.status is puzzle.character(card.cell).status for card in final.revealed)
    if name == "sample_3x3.json":
        assert max(auxiliary_counts) > 0
        assert any(isinstance(card.clue, ParityClue) for card in final.revealed)
        assert any(isinstance(card.clue, CompareClue) for card in final.revealed)
