"""Hand-checked semantics and the evaluator's independence from the encoder."""

import pytest

from deduction.core import (
    Board,
    ColumnRegion,
    CompareClue,
    CountClue,
    CountKind,
    DifferentClue,
    FactClue,
    InvalidCellError,
    Parity,
    ParityClue,
    Relation,
    RowRegion,
    SameClue,
    Status,
)
from deduction.logic import encoder
from deduction.logic.evaluator import evaluate_clue


BOARD = Board(2)
ASSIGNMENT = {
    "A1": Status.CRIMINAL,
    "B1": Status.INNOCENT,
    "A2": Status.CRIMINAL,
    "B2": Status.CRIMINAL,
}


@pytest.mark.parametrize(
    "clue, expected",
    [
        (FactClue("A1", Status.CRIMINAL), True),
        (FactClue("A1", Status.INNOCENT), False),
        (FactClue("B1", Status.INNOCENT), True),
        (SameClue("A1", "A2"), True),
        (SameClue("A1", "B1"), False),
        (DifferentClue("A1", "B1"), True),
        (DifferentClue("A1", "A2"), False),
        (CountClue(CountKind.EXACTLY, 1, RowRegion(1)), True),
        (CountClue(CountKind.EXACTLY, 2, RowRegion(1)), False),
        (CountClue(CountKind.AT_LEAST, 1, RowRegion(1)), True),
        (CountClue(CountKind.AT_LEAST, 2, RowRegion(1)), False),
        (CountClue(CountKind.AT_MOST, 1, RowRegion(1)), True),
        (CountClue(CountKind.AT_MOST, 0, RowRegion(1)), False),
        (ParityClue(Parity.ODD, RowRegion(1)), True),
        (ParityClue(Parity.EVEN, RowRegion(1)), False),
        (ParityClue(Parity.EVEN, RowRegion(2)), True),
        (ParityClue(Parity.ODD, RowRegion(2)), False),
        (CompareClue(RowRegion(1), Relation.FEWER, RowRegion(2)), True),
        (CompareClue(RowRegion(1), Relation.MORE, RowRegion(2)), False),
        (CompareClue(RowRegion(1), Relation.EQUAL, RowRegion(2)), False),
        (CompareClue(ColumnRegion("A"), Relation.EQUAL, RowRegion(2)), True),
        (CompareClue(RowRegion(1), Relation.EQUAL, RowRegion(1)), True),
        (CompareClue(RowRegion(1), Relation.MORE, RowRegion(1)), False),
    ],
)
def test_direct_semantics_against_hand_checked_examples(clue, expected):
    assert evaluate_clue(clue, BOARD, ASSIGNMENT) is expected


@pytest.mark.parametrize("missing", list(BOARD.cells))
def test_assignment_must_cover_the_entire_board(missing):
    assignment = dict(ASSIGNMENT)
    del assignment[missing]
    with pytest.raises(ValueError, match="missing cell"):
        evaluate_clue(FactClue("A1", Status.CRIMINAL), BOARD, assignment)


@pytest.mark.parametrize("invalid", [True, False, 1, 0, "CRIMINAL", None])
def test_assignment_requires_status_values(invalid):
    assignment = dict(ASSIGNMENT)
    assignment["B2"] = invalid
    with pytest.raises(ValueError, match="Status value"):
        evaluate_clue(FactClue("A1", Status.CRIMINAL), BOARD, assignment)


@pytest.mark.parametrize("clue", [FactClue("C1", Status.CRIMINAL), SameClue("A1", "C1")])
def test_invalid_referenced_cells_are_rejected(clue):
    with pytest.raises(InvalidCellError):
        evaluate_clue(clue, BOARD, ASSIGNMENT)


def test_evaluator_never_calls_encoder_or_knowledge_base(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("the semantic evaluator must be independent of the encoder")

    for name in ("encode_clue", "validate_clue", "build_knowledge_base"):
        monkeypatch.setattr(encoder, name, forbidden)
    for clue in (
        FactClue("A1", Status.CRIMINAL),
        SameClue("A1", "A2"),
        DifferentClue("A1", "B1"),
        *(CountClue(kind, 1, RowRegion(1)) for kind in CountKind),
        ParityClue(Parity.ODD, RowRegion(1)),
        ParityClue(Parity.EVEN, RowRegion(2)),
        CompareClue(RowRegion(1), Relation.FEWER, RowRegion(2)),
        CompareClue(RowRegion(2), Relation.MORE, RowRegion(1)),
        CompareClue(ColumnRegion("A"), Relation.EQUAL, RowRegion(2)),
    ):
        assert evaluate_clue(clue, BOARD, ASSIGNMENT)


def test_evaluator_does_not_mutate_assignment():
    assignment = dict(ASSIGNMENT)
    evaluate_clue(CountClue(CountKind.EXACTLY, 1, RowRegion(1)), BOARD, assignment)
    assert assignment == ASSIGNMENT


def test_unknown_clue_type_is_rejected():
    with pytest.raises(TypeError):
        evaluate_clue(object(), BOARD, ASSIGNMENT)
