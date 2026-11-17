"""Exhaustive encoder checks without depending on the team's DPLL solver."""

from copy import deepcopy
from itertools import product
from math import comb

import pytest

from deduction.core import (
    Board,
    CharacterInfo,
    Classification,
    ColumnRegion,
    CompareClue,
    CountClue,
    CountKind,
    DifferentClue,
    ExplicitRegion,
    FactClue,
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
    SameClue,
    Status,
    parse_puzzle,
)
from deduction.logic.encoder import (
    build_knowledge_base,
    encode_clue,
    validate_clue,
    variable_for_cell,
)
from deduction.logic.evaluator import evaluate_clue


BOARD = Board(3)
REGIONS = (
    RowRegion(2),
    ColumnRegion("C"),
    NeighborsRegion("A1"),
    NeighborsRegion("B1"),
    NeighborsRegion("B2"),
    ExplicitRegion(("C3",)),
    ExplicitRegion(("C3", "A1", "B2")),
)
CORE_CLUES = [FactClue(cell, status) for cell in BOARD.cells for status in Status]
CORE_CLUES += [SameClue("C3", "A1"), DifferentClue("B2", "C1")]
CORE_CLUES += [
    CountClue(kind, k, region)
    for region in REGIONS
    for kind in CountKind
    for k in range(len(region.resolve(BOARD)) + 1)
]


def satisfies(cnf, bits):
    """Evaluate DIMACS clauses directly; bits are ordered by primary variable id."""
    return all(
        any(bits[abs(literal) - 1] == (literal > 0) for literal in clause)
        for clause in cnf.clauses
    )


@pytest.mark.parametrize("clue", CORE_CLUES)
def test_encoder_matches_direct_semantics_on_every_3x3_assignment(clue):
    cnf = encode_clue(clue, BOARD)
    assert cnf.num_primary == 9
    assert cnf.num_auxiliary == 0
    for bits in product((False, True), repeat=9):
        assignment = {
            cell: Status.CRIMINAL if bit else Status.INNOCENT
            for cell, bit in zip(BOARD.cells, bits)
        }
        assert satisfies(cnf, bits) == evaluate_clue(clue, BOARD, assignment), (clue, bits)


@pytest.mark.parametrize("size", [1, 3, 4, 5])
def test_variable_map_is_complete_and_in_row_major_order(size):
    board = Board(size)
    assert [variable_for_cell(cell, board) for cell in board.cells] == list(
        range(1, size * size + 1)
    )


def test_binary_and_fact_clause_signs():
    assert encode_clue(FactClue("C2", Status.CRIMINAL), BOARD).clauses == ((6,),)
    assert encode_clue(FactClue("C2", Status.INNOCENT), BOARD).clauses == ((-6,),)
    assert encode_clue(SameClue("A1", "B1"), BOARD).clauses == ((-1, 2), (1, -2))
    assert encode_clue(DifferentClue("A1", "B1"), BOARD).clauses == ((1, 2), (-1, -2))


def test_exactly_one_derivation():
    clue = CountClue(CountKind.EXACTLY, 1, RowRegion(1))
    assert encode_clue(clue, BOARD).clauses == (
        (1, 2, 3), (-1, -2), (-1, -3), (-2, -3)
    )


@pytest.mark.parametrize("n", range(1, 9))
@pytest.mark.parametrize("kind", list(CountKind))
def test_clause_counts_follow_the_combinatorial_encoding(n, kind):
    region = ExplicitRegion(BOARD.cells[:n])
    for k in range(n + 1):
        lower = comb(n, n - k + 1) if k > 0 else 0
        upper = comb(n, k + 1) if k < n else 0
        expected = {
            CountKind.AT_LEAST: lower,
            CountKind.AT_MOST: upper,
            CountKind.EXACTLY: lower + upper,
        }[kind]
        cnf = encode_clue(CountClue(kind, k, region), BOARD)
        assert cnf.num_clauses == expected


@pytest.mark.parametrize("kind", list(CountKind))
def test_empty_neighbors_on_a_single_cell_board(kind):
    board = Board(1)
    clue = CountClue(kind, 0, NeighborsRegion("A1"))
    cnf = encode_clue(clue, board)
    assert cnf.clauses == ()
    for status in Status:
        assert evaluate_clue(clue, board, {"A1": status})


@pytest.mark.parametrize("bad_k", [-1, 4, True, False, 1.0, "1", None])
@pytest.mark.parametrize("kind", list(CountKind))
def test_invalid_count_parameters_are_rejected(bad_k, kind):
    clue = CountClue(kind, bad_k, RowRegion(1))
    for operation in (validate_clue, encode_clue):
        with pytest.raises(PuzzleFormatError):
            operation(clue, BOARD)


@pytest.mark.parametrize("clue", [SameClue("B2", "B2"), DifferentClue("B2", "B2")])
def test_binary_clues_require_distinct_cells(clue):
    with pytest.raises(PuzzleFormatError):
        encode_clue(clue, BOARD)


@pytest.mark.parametrize(
    "clue",
    [FactClue("A1", "CRIMINAL"), CountClue("EXACTLY", 1, RowRegion(1))],
)
def test_enum_fields_are_validated_even_without_json_parsing(clue):
    with pytest.raises(PuzzleFormatError):
        encode_clue(clue, BOARD)


@pytest.mark.parametrize("cell", ["D1", "A4", "a1", "A0", None])
def test_invalid_primary_cell_is_rejected(cell):
    with pytest.raises(InvalidCellError):
        variable_for_cell(cell, BOARD)
    with pytest.raises(InvalidCellError):
        encode_clue(FactClue(cell, Status.CRIMINAL), BOARD)


@pytest.mark.parametrize(
    "region, error",
    [
        (RowRegion(0), InvalidRegionError),
        (RowRegion(4), InvalidRegionError),
        (RowRegion(True), InvalidRegionError),
        (RowRegion(1.5), InvalidRegionError),
        (ColumnRegion("D"), InvalidRegionError),
        (ColumnRegion(None), InvalidRegionError),
        (NeighborsRegion("D4"), InvalidCellError),
        (ExplicitRegion(()), InvalidRegionError),
        (ExplicitRegion(("A1", "A1")), InvalidRegionError),
        (ExplicitRegion(("A1", "D1")), InvalidCellError),
        (ExplicitRegion(None), InvalidRegionError),
        (object(), InvalidRegionError),
    ],
)
def test_invalid_regions_are_rejected(region, error):
    with pytest.raises(error):
        encode_clue(CountClue(CountKind.EXACTLY, 0, region), BOARD)


@pytest.mark.parametrize(
    "clue",
    [
        ParityClue(Parity.EVEN, RowRegion(1)),
        CompareClue(RowRegion(1), Relation.MORE, RowRegion(2)),
    ],
)
def test_extensions_are_encoded_and_included_in_public_knowledge(clue):
    # The previous milestone rejected these templates explicitly. Now verify
    # actual semantics, including the revealed owner's status, for all models.
    state = PublicState(3, (), (RevealedCard("A1", Status.INNOCENT, clue),))
    cnf = build_knowledge_base(state)
    for bits in product((False, True), repeat=9):
        assignment = {
            cell: Status.CRIMINAL if bit else Status.INNOCENT
            for cell, bit in zip(BOARD.cells, bits)
        }
        expected = not bits[0] and evaluate_clue(clue, BOARD, assignment)
        actual = any(
            satisfies(cnf, bits + auxiliary_bits)
            for auxiliary_bits in product((False, True), repeat=cnf.num_auxiliary)
        )
        assert actual == expected


def test_unknown_clue_type_is_rejected():
    with pytest.raises(TypeError):
        encode_clue(object(), BOARD)


def test_region_input_order_does_not_change_cnf():
    first = CountClue(CountKind.EXACTLY, 1, ExplicitRegion(("C3", "A1", "B2")))
    second = CountClue(CountKind.EXACTLY, 1, ExplicitRegion(("B2", "C3", "A1")))
    assert encode_clue(first, BOARD) == encode_clue(second, BOARD)
    assert encode_clue(first, BOARD) == encode_clue(first, BOARD)


class UnknownJudge:
    def classify(self, state, cell):
        return Classification.UNKNOWN


def test_initial_knowledge_base_uses_only_public_cards(sample_puzzle):
    state = GameEngine(sample_puzzle, UnknownJudge()).public_state()
    cnf = build_knowledge_base(state)
    assert cnf.num_primary == 9
    assert cnf.num_auxiliary == 0
    assert cnf.num_clauses == 3
    assert cnf.clauses == ((-1,), (-3,), (-5,))
    assert {abs(lit) for clause in cnf.clauses for lit in clause} == {1, 3, 5}


def test_changing_hidden_data_does_not_change_knowledge_base(sample_data):
    changed = deepcopy(sample_data)
    for card in changed["characters"]:
        if card["cell"] not in changed["initial"]:
            card["status"] = (
                "INNOCENT" if card["status"] == "CRIMINAL" else "CRIMINAL"
            )
            card["clue"] = {"type": "FACT", "cell": "C3", "status": "INNOCENT"}
    first = GameEngine(parse_puzzle(sample_data), UnknownJudge()).public_state()
    second = GameEngine(parse_puzzle(changed), UnknownJudge()).public_state()
    assert build_knowledge_base(first) == build_knowledge_base(second)


def test_knowledge_base_matches_conjunction_of_revealed_clues_and_statuses():
    board = Board(2)
    cards = (
        RevealedCard("A1", Status.INNOCENT, SameClue("B1", "B2")),
        RevealedCard("B1", Status.CRIMINAL, CountClue(CountKind.EXACTLY, 1, RowRegion(2))),
    )
    state = PublicState(2, (), cards)
    cnf = build_knowledge_base(state)
    models = []
    for bits in product((False, True), repeat=4):
        assignment = {
            cell: Status.CRIMINAL if bit else Status.INNOCENT
            for cell, bit in zip(board.cells, bits)
        }
        expected = all(
            assignment[card.cell] is card.status
            and evaluate_clue(card.clue, board, assignment)
            for card in cards
        )
        assert satisfies(cnf, bits) == expected
        if expected:
            models.append(bits)
    assert models == [(False, True, False, True)]
    assert state.revealed == cards


def test_public_character_names_and_occupations_have_no_logical_effect():
    cards = (RevealedCard("A1", Status.CRIMINAL, FactClue("B1", Status.INNOCENT)),)
    first = PublicState(2, (CharacterInfo("A1", "An", "Cook"),), cards)
    second = PublicState(2, (CharacterInfo("A1", "Zoe", "Pilot"),), cards)
    assert build_knowledge_base(first) == build_knowledge_base(second)


def test_empty_public_state_has_no_constraints():
    cnf = build_knowledge_base(PublicState(3, (), ()))
    assert cnf.num_primary == 9
    assert cnf.num_auxiliary == 0
    assert cnf.clauses == ()


def test_contradictory_public_information_is_preserved_for_solver():
    state = PublicState(
        1, (),
        (RevealedCard("A1", Status.INNOCENT, FactClue("A1", Status.CRIMINAL)),),
    )
    cnf = build_knowledge_base(state)
    assert not any(satisfies(cnf, bits) for bits in product((False, True), repeat=1))


def test_invalid_revealed_status_is_rejected():
    state = PublicState(
        1, (), (RevealedCard("A1", "CRIMINAL", FactClue("A1", Status.CRIMINAL)),)
    )
    with pytest.raises(PuzzleFormatError):
        build_knowledge_base(state)
