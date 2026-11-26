"""Regression tests for the pre-submission audit: concurrency, terminal states,
upload validation, clause budget, trace export and benchmark outcomes."""

from __future__ import annotations

import io
import json
import random
import threading
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from deduction.core import (
    Board,
    CNF,
    Classification,
    ColumnRegion,
    CompareClue,
    CountClue,
    CountKind,
    ExplicitRegion,
    GameEngine,
    NeighborsRegion,
    PuzzleFormatError,
    Relation,
    RowRegion,
    Status,
    VerdictOutcome,
    load_puzzle,
)
from deduction.logic.agent import LogicAgent, TraceStatus
from deduction.logic.encoder import MAX_CLAUSES_PER_CLUE, encode_clue, validate_clue
from deduction.web import create_app
from deduction.web.judge import describe_no_move

SOURCE = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures"
CORE_SAMPLE = FIXTURES / "sample_core_3x3.json"


def core_data() -> dict:
    return json.loads(CORE_SAMPLE.read_text(encoding="utf-8"))


def stuck_data() -> dict:
    """The core sample with a useless opening clue: nothing is ever forced."""
    data = core_data()
    for entry in data["characters"]:
        if entry["cell"] == "B3":
            entry["clue"] = {"type": "AT_LEAST", "k": 0, "region": {"type": "ROW", "row": 1}}
    return data


def inconsistent_data() -> dict:
    """Two face-up clues that contradict each other (only possible in a hand-made file)."""
    data = core_data()
    data["initial"] = ["B3", "C1"]
    for entry in data["characters"]:
        if entry["cell"] == "B3":
            entry["clue"] = {"type": "FACT", "cell": "A1", "status": "CRIMINAL"}
        elif entry["cell"] == "C1":
            entry["clue"] = {"type": "FACT", "cell": "A1", "status": "INNOCENT"}
    return data


# ---------------------------------------------------------------- concurrency


class SlowJudge:
    """A real LogicAgent that is slow, so concurrent calls really overlap."""

    def __init__(self):
        self._agent = LogicAgent()

    def classify(self, state, cell):
        threading.Event().wait(0.02)
        return self._agent.classify(state, cell)


def test_engine_reveals_a_card_once_under_concurrent_verdicts():
    engine = GameEngine(load_puzzle(CORE_SAMPLE), SlowJudge())
    outcomes = []

    def submit():
        outcomes.append(engine.submit_verdict("A1", Status.INNOCENT).outcome)

    threads = [threading.Thread(target=submit) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert outcomes.count(VerdictOutcome.ACCEPTED) == 1
    assert outcomes.count(VerdictOutcome.ALREADY_RESOLVED) == 7
    cells = [card.cell for card in engine.public_state().revealed]
    assert len(cells) == len(set(cells)) == 2


def test_concurrent_web_steps_never_duplicate_a_card():
    app = create_app(puzzle_dirs=[SOURCE / "puzzles"], secret_key="test")
    app.config["TESTING"] = True
    headers = {"X-Session-Id": "race"}
    app.test_client().post(
        "/api/game/load", json={"puzzle_id": "puzzles/puzzle_5x5_02.json"}, headers=headers
    )
    results = []

    def step():
        response = app.test_client().post("/api/game/step", json={}, headers=headers)
        results.append(response.get_json())

    threads = [threading.Thread(target=step) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    state = app.test_client().get("/api/game/state", headers=headers).get_json()["state"]
    revealed = [c["cell"] for c in state["characters"] if c["status"] is not None]
    accepted = [r for r in results if r.get("stepped") and r["result"]["outcome"] == "ACCEPTED"]
    assert len(accepted) == 6
    assert len({r["cell"] for r in accepted}) == 6
    assert len(revealed) == 3 + 6  # 3 initial cards on puzzle_5x5_02.
    assert state["solved"] is False


# ----------------------------------------------------- terminal states in the web


@pytest.fixture
def client():
    app = create_app(puzzle_dirs=[FIXTURES], secret_key="test")
    return app.test_client()


def test_hint_and_step_report_stuck(client):
    assert client.post("/api/game/load", json={"puzzle_data": stuck_data()}).status_code == 200
    hint = client.post("/api/game/hint", json={}).get_json()
    step = client.post("/api/game/step", json={}).get_json()
    assert hint["found"] is False and hint["status"] == "STUCK"
    assert step["stepped"] is False and step["status"] == "STUCK"
    assert "UNKNOWN" in step["reason"]


def test_hint_and_step_report_solved(client):
    client.post("/api/game/load", json={"puzzle_id": "fixtures/sample_core_3x3.json"})
    while client.post("/api/game/step", json={}).get_json()["stepped"]:
        pass
    hint = client.post("/api/game/hint", json={}).get_json()
    step = client.post("/api/game/step", json={}).get_json()
    assert hint["status"] == step["status"] == "SOLVED"


def test_describe_no_move_reports_inconsistent():
    engine = GameEngine(load_puzzle(CORE_SAMPLE), LogicAgent())
    from deduction.core import parse_puzzle

    state = GameEngine(parse_puzzle(inconsistent_data()), LogicAgent()).public_state()
    assert describe_no_move(state, LogicAgent())["status"] == "INCONSISTENT"
    assert describe_no_move(engine.public_state(), LogicAgent())["status"] == "STUCK"


# ------------------------------------------------------------ upload validation


def test_upload_with_out_of_range_k_is_rejected_at_load(client):
    data = core_data()
    counting = next(entry for entry in data["characters"] if "k" in entry["clue"])
    counting["clue"]["k"] = 99
    response = client.post("/api/game/load", json={"puzzle_data": data})
    assert response.status_code == 400
    assert "count k" in response.get_json()["error"]


def test_upload_whose_statuses_break_its_clues_is_rejected_at_load(client):
    data = core_data()
    data["characters"][0]["status"] = "CRIMINAL"  # A1's own DIFFERENT clue becomes false.
    response = client.post("/api/game/load", json={"puzzle_data": data})
    assert response.status_code == 400
    assert "false for the statuses" in response.get_json()["error"]


def test_inconsistent_upload_is_rejected_at_load(client):
    response = client.post("/api/game/load", json={"puzzle_data": inconsistent_data()})
    assert response.status_code == 400


# ---------------------------------------------------------------- clause budget


def test_clause_budget_estimate_matches_the_encoder():
    board = Board(5)
    rng = random.Random(23)
    for _ in range(300):
        cells = tuple(rng.sample(board.cells, rng.randint(1, 9)))
        if rng.random() < 0.5:
            clue = CountClue(rng.choice(list(CountKind)), rng.randint(0, len(cells)), ExplicitRegion(cells))
        else:
            other = tuple(rng.sample(board.cells, rng.randint(1, 9)))
            clue = CompareClue(ExplicitRegion(cells), rng.choice(list(Relation)), ExplicitRegion(other))
        from deduction.logic import encoder

        validate_clue(clue, board)
        if isinstance(clue, CountClue):
            n, k = len(cells), clue.k
            expected = (
                (encoder._at_most_size(n, k) if clue.kind is not CountKind.AT_LEAST else 0)
                + (encoder._at_least_size(n, k) if clue.kind is not CountKind.AT_MOST else 0)
            )
        else:
            left, right = set(cells), set(other)
            m, t = len(left ^ right), len(right - left)
            expected = {
                Relation.MORE: encoder._at_least_size(m, t + 1),
                Relation.FEWER: encoder._at_most_size(m, t - 1),
                Relation.EQUAL: encoder._at_least_size(m, t) + encoder._at_most_size(m, t),
            }[clue.relation]
        assert len(encode_clue(clue, board).clauses) == expected


@pytest.mark.parametrize(
    "clue",
    [
        CountClue(CountKind.EXACTLY, 12, ExplicitRegion(tuple(Board(5).cells))),
        CompareClue(
            ExplicitRegion(tuple(Board(5).cells[:12])),
            Relation.EQUAL,
            ExplicitRegion(tuple(Board(5).cells[12:])),
        ),
    ],
)
def test_clues_that_would_explode_are_rejected(clue):
    with pytest.raises(PuzzleFormatError, match="limit"):
        validate_clue(clue, Board(5))


def test_every_clue_of_the_normal_regions_fits_the_budget():
    board = Board(5)
    regions = [RowRegion(1), ColumnRegion("C"), NeighborsRegion("C3")]
    for region in regions:
        for kind in CountKind:
            for k in range(len(region.resolve(board)) + 1):
                validate_clue(CountClue(kind, k, region), board)
    assert MAX_CLAUSES_PER_CLUE >= 100_000


def test_cnf_rejects_non_integer_literals():
    for literal in (True, 1.0, "1"):
        with pytest.raises(ValueError):
            CNF(2, 0, ((literal,),))


# --------------------------------------------------------------- trace export


def test_trace_script_prints_every_required_field(tmp_path):
    from scripts.trace import main

    out = io.StringIO()
    json_path = tmp_path / "trace.json"
    with redirect_stdout(out):
        code = main([str(CORE_SAMPLE), "--queries", "--json", str(json_path)])
    text = out.getvalue()

    assert code == 0
    for field in ("Step 1", "Active clues", "Classification", "SAT queries", "KB_t AND",
                  "Verdict", "Revealed clue", "Result: SOLVED"):
        assert field in text
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["status"] == "SOLVED"
    assert len(data["steps"]) == 8
    assert {"step_number", "active_clues", "classifications", "sat_queries", "verdict",
            "newly_revealed_clue"} <= set(data["steps"][0])


def test_trace_classifies_every_face_down_cell_at_every_step():
    trace = LogicAgent().solve_with_trace(GameEngine(load_puzzle(CORE_SAMPLE), LogicAgent()))
    total = 9
    for step in trace.steps:
        assert len(step.classifications) == total - len(step.active_clues)
        assert all(label is not Classification.INCONSISTENT for _, label in step.classifications)


# ------------------------------------------------------------------- benchmark


def test_benchmark_reports_inconsistent_separately(tmp_path):
    from benchmark.runner import _measure_puzzle

    path = tmp_path / "inconsistent.json"
    path.write_text(json.dumps(inconsistent_data()), encoding="utf-8")
    row = _measure_puzzle(path, lambda row: None)
    assert row.outcome == "INCONSISTENT"
    assert row.size == 3


def test_benchmark_rows_use_relative_paths_and_worker_time():
    from benchmark.runner import run_puzzle

    row = run_puzzle(SOURCE / "puzzles" / "puzzle_3x3_01.json", timeout_seconds=30)
    assert row.outcome == "SOLVED"
    assert row.path == "puzzles/puzzle_3x3_01.json"
    assert 0 < row.worker_seconds < row.runtime_seconds


def test_agent_advance_reports_why_it_stopped():
    from deduction.core import parse_puzzle

    status, result = LogicAgent().advance(GameEngine(parse_puzzle(stuck_data()), LogicAgent()))
    assert (status, result) == (TraceStatus.STUCK, None)
    status, result = LogicAgent().advance(GameEngine(parse_puzzle(inconsistent_data()), LogicAgent()))
    assert (status, result) == (TraceStatus.INCONSISTENT, None)


def test_check_puzzles_keeps_the_row_when_the_run_fails(tmp_path):
    from scripts.check_puzzles import check_puzzle

    data = core_data()
    data["characters"][0]["status"] = "CRIMINAL"  # Breaks the data: the run hits an integrity error.
    path = tmp_path / "broken.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    report = check_puzzle(path)
    assert not report.passed
    assert not report.all_clues_true
    assert any("PuzzleIntegrityError" in error for error in report.errors)
