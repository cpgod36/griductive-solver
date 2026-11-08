import json

import pytest

from deduction.core import (
    Classification,
    GameEngine,
    InvalidCellError,
    InvalidVerdictError,
    PublicState,
    PuzzleIntegrityError,
    Status,
    VerdictJudge,
    VerdictOutcome,
)


class StubJudge:
    """Returns a fixed classification and records what it was shown."""

    def __init__(self, answer=Classification.UNKNOWN):
        self.answer = answer
        self.seen = []

    def classify(self, state, cell):
        self.seen.append((state, cell))
        return self.answer


@pytest.fixture
def judge():
    return StubJudge()


@pytest.fixture
def engine(sample_puzzle, judge):
    return GameEngine(sample_puzzle, judge)


def test_stub_matches_the_judge_protocol(judge):
    assert isinstance(judge, VerdictJudge)


def test_initial_state_shows_only_initial_cards(engine):
    state = engine.public_state()
    assert [card.cell for card in state.revealed] == ["B2"]
    assert state.unresolved == ("A1", "B1", "C1", "A2", "C2", "A3", "B3", "C3")
    assert not engine.is_solved


def test_accepted_verdict_reveals_status_and_clue(engine, judge):
    judge.answer = Classification.CRIMINAL
    result = engine.submit_verdict("B1", Status.CRIMINAL)
    assert result.outcome is VerdictOutcome.ACCEPTED
    assert result.accepted
    assert result.card.cell == "B1"
    assert result.card.status is Status.CRIMINAL
    assert engine.public_state().card("B1") == result.card


@pytest.mark.parametrize(
    "classification, outcome",
    [
        (Classification.UNKNOWN, VerdictOutcome.NOT_PROVABLE),
        (Classification.INNOCENT, VerdictOutcome.CONTRADICTED),
        (Classification.INCONSISTENT, VerdictOutcome.INCONSISTENT),
    ],
)
def test_rejected_verdict_changes_nothing_and_reveals_nothing(engine, judge, classification, outcome):
    before = engine.public_state()
    judge.answer = classification
    result = engine.submit_verdict("B1", Status.CRIMINAL)
    assert result.outcome is outcome
    assert result.card is None
    assert not result.accepted
    assert engine.public_state() == before


def test_outcome_depends_on_the_proof_not_on_the_solution(engine, judge):
    """B1 really is a criminal, but an unproved correct guess must still be rejected."""
    judge.answer = Classification.UNKNOWN
    assert engine.submit_verdict("B1", Status.CRIMINAL).outcome is VerdictOutcome.NOT_PROVABLE


def test_judge_receives_only_the_public_state(engine, judge):
    engine.submit_verdict("B1", Status.CRIMINAL)
    state, cell = judge.seen[0]
    assert isinstance(state, PublicState)
    assert cell == "B1"


def test_already_resolved_card_skips_the_judge(engine, judge):
    assert engine.submit_verdict("B2", Status.INNOCENT).outcome is VerdictOutcome.ALREADY_RESOLVED
    assert judge.seen == []


def test_off_board_cell_is_an_error(engine):
    with pytest.raises(InvalidCellError):
        engine.submit_verdict("Z9", Status.CRIMINAL)


@pytest.mark.parametrize("classification", list(Classification))
@pytest.mark.parametrize("cell", ["B1", "B2"], ids=["face-down", "face-up"])
def test_invalid_verdict_is_always_an_error(engine, judge, classification, cell):
    judge.answer = classification
    with pytest.raises(InvalidVerdictError):
        engine.submit_verdict(cell, "GARBAGE")


def test_verdict_may_be_given_as_text(engine, judge):
    judge.answer = Classification.CRIMINAL
    assert engine.submit_verdict("B1", "CRIMINAL").accepted


def test_partly_revealed_board_is_not_solved(engine, judge):
    judge.answer = Classification.INNOCENT
    for cell in ("A1", "C1", "C2"):
        engine.submit_verdict(cell, Status.INNOCENT)
    assert not engine.is_solved


def test_proof_that_disagrees_with_the_solution_is_not_revealed(engine, judge):
    """B1 is a criminal, so a judge proving INNOCENT signals bad data or a bug."""
    before = engine.public_state()
    judge.answer = Classification.INNOCENT
    with pytest.raises(PuzzleIntegrityError) as caught:
        engine.submit_verdict("B1", Status.INNOCENT)
    assert engine.public_state() == before
    assert "CRIMINAL" not in str(caught.value)


def test_restart_returns_to_initial_cards(engine, judge):
    before = engine.public_state()
    judge.answer = Classification.CRIMINAL
    engine.submit_verdict("B1", Status.CRIMINAL)
    engine.restart()
    assert engine.public_state() == before


def test_game_is_solved_after_every_card_is_revealed(sample_puzzle, engine, judge):
    for character in sample_puzzle.characters:
        judge.answer = Classification(character.status.value)
        engine.submit_verdict(character.cell, character.status)
    assert engine.is_solved
    assert engine.public_state().unresolved == ()


def test_reveal_order_is_kept(engine, judge):
    judge.answer = Classification.INNOCENT
    engine.submit_verdict("C1", Status.INNOCENT)
    engine.submit_verdict("A1", Status.INNOCENT)
    assert [card.cell for card in engine.public_state().revealed] == ["B2", "C1", "A1"]


# Information boundary


def test_public_json_hides_face_down_cards(engine):
    payload = engine.public_state().to_dict()
    face_down = [c for c in payload["characters"] if c["cell"] != "B2"]
    assert len(face_down) == 8
    assert all(c["status"] is None and c["clue"] is None for c in face_down)
    assert set(payload["referenced"]) == {"B2"}


def test_public_json_contains_no_hidden_content(sample_puzzle, engine):
    text = json.dumps(engine.public_state().to_dict(), ensure_ascii=False)
    # Only B2 is face-up, and B2 is innocent with a clue about A1 and C1.
    assert "CRIMINAL" not in text
    assert "COMPARE" not in text
    assert "PARITY" not in text
    assert sample_puzzle.character("B3").clue.to_dict()["type"] not in text


def test_public_json_shows_names_and_occupations_of_face_down_cards(engine):
    entry = next(c for c in engine.public_state().to_dict()["characters"] if c["cell"] == "A1")
    assert entry["name"] == "An"
    assert entry["occupation"] == "Cook"


def test_rejected_result_json_has_no_card(engine, judge):
    assert engine.submit_verdict("B1", Status.CRIMINAL).to_dict() == {
        "outcome": "NOT_PROVABLE",
        "card": None,
    }


def test_accepted_result_json_has_the_card(engine, judge):
    judge.answer = Classification.CRIMINAL
    card = engine.submit_verdict("B1", Status.CRIMINAL).to_dict()["card"]
    assert card["cell"] == "B1"
    assert card["status"] == "CRIMINAL"
    assert card["clue"]["type"] == "AT_LEAST"
