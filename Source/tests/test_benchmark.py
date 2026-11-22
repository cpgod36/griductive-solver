"""Benchmark metrics, information boundary and per-puzzle failure handling."""

import csv
from dataclasses import asdict
import json
from pathlib import Path
import sys
import threading
import time

import pytest

from deduction.core import GameEngine, load_puzzle
from deduction.logic.agent import LogicAgent
from deduction.logic.encoder import build_knowledge_base
from benchmark.__main__ import main
from benchmark.runner import BenchmarkRow, _measure_puzzle, run_benchmark, run_puzzle


FIXTURES = Path(__file__).parent / "fixtures"


def write_stuck_puzzle(path):
    data = {
        "name": "Stuck example",
        "size": 2,
        "initial": ["A1"],
        "characters": [
            {
                "cell": cell, "name": name, "occupation": "Tester",
                "status": "INNOCENT",
                "clue": {"type": "FACT", "cell": cell, "status": "INNOCENT"},
            }
            for cell, name in zip(("A1", "B1", "A2", "B2"), ("Ana", "Ben", "Cara", "Dan"))
        ],
    }
    path.write_text(json.dumps(data), encoding="utf-8")


def test_metrics_match_agent_with_separate_judge_and_final_public_kb():
    path = FIXTURES / "sample_3x3.json"
    snapshots = []
    row = _measure_puzzle(path, snapshots.append)

    puzzle = load_puzzle(path)
    judge = LogicAgent()
    agent = LogicAgent()
    engine = GameEngine(puzzle, judge)
    steps = agent.solve(engine)
    cnf = build_knowledge_base(engine.public_state())

    assert row.outcome == "SOLVED"
    assert row.puzzle_name == puzzle.name
    assert row.deduction_steps == len(steps) == 8
    assert row.num_primary == cnf.num_primary == 9
    assert row.num_auxiliary == cnf.num_auxiliary > 0
    assert row.num_clauses == cnf.num_clauses
    assert row.kb_revealed_cards == 9
    assert row.kb_scope == "last_encoded_public_kb"
    assert judge.sat_calls > 0
    assert row.sat_calls == agent.sat_calls
    for field in ("decisions", "propagations", "backtracks"):
        assert getattr(row, field) == getattr(agent.stats, field)
    assert 0 <= row.solver_runtime_seconds <= row.runtime_seconds
    assert snapshots[-1] == row
    assert len(snapshots) > 1
    assert snapshots[0].deduction_steps == 0
    assert snapshots[0].kb_revealed_cards == 1


def test_stuck_run_does_not_use_hidden_clues_or_statuses(tmp_path):
    path = tmp_path / "stuck.json"
    write_stuck_puzzle(path)

    row = _measure_puzzle(path, lambda row: None)

    # The complete set of FACT clues determines all cards, but only A1 is public.
    assert row.outcome == "STUCK"
    assert row.deduction_steps == 0
    assert row.kb_revealed_cards == 1
    assert row.num_primary == 4
    assert row.num_auxiliary == 0
    assert row.num_clauses == 2
    assert row.sat_calls == 6


def test_bad_puzzle_records_error_and_completed_agent_statistics(tmp_path):
    data = json.loads((FIXTURES / "sample_core_3x3.json").read_text(encoding="utf-8"))
    data["characters"][0]["status"] = "CRIMINAL"
    path = tmp_path / "wrong_solution.json"
    path.write_text(json.dumps(data), encoding="utf-8")

    row = _measure_puzzle(path, lambda row: None)

    assert row.outcome == "ERROR"
    assert "PuzzleIntegrityError" in row.error
    assert row.deduction_steps == 0
    assert row.sat_calls == 16  # The 8 face-down cells were classified, 2 queries each.
    assert row.kb_revealed_cards == 1


def test_encoding_error_after_reveal_keeps_previous_kb_sizes(tmp_path):
    data = json.loads((FIXTURES / "sample_core_3x3.json").read_text(encoding="utf-8"))
    # The first accepted verdict reveals A1, whose invalid bound is checked by
    # the encoder only after reveal, rather than by the JSON loader.
    data["characters"][0]["clue"] = {
        "type": "EXACTLY", "k": 4, "region": {"type": "ROW", "row": 1},
    }
    path = tmp_path / "bad_revealed_clue.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    initial_state = GameEngine(load_puzzle(path), LogicAgent()).public_state()
    initial_cnf = build_knowledge_base(initial_state)

    row = _measure_puzzle(path, lambda row: None)

    assert row.outcome == "ERROR"
    assert "PuzzleFormatError" in row.error
    assert row.deduction_steps == 1
    assert row.sat_calls == 16  # First step classified 8 cells; the second failed while encoding.
    assert row.kb_revealed_cards == 1
    assert row.num_clauses == initial_cnf.num_clauses


def test_real_worker_solves_puzzle_and_returns_final_metrics():
    row = run_puzzle(FIXTURES / "sample_3x3.json", timeout_seconds=10)
    assert row.outcome == "SOLVED"
    assert row.deduction_steps == 8
    assert row.num_primary == row.kb_revealed_cards == 9
    assert row.num_auxiliary > 0
    assert row.sat_calls > 0
    assert 0 <= row.solver_runtime_seconds <= row.runtime_seconds


def test_timeout_before_first_checkpoint_still_returns_a_row():
    row = run_puzzle(FIXTURES / "sample_3x3.json", timeout_seconds=0.000001)
    assert row.outcome == "TIMEOUT"
    assert row.error
    assert row.num_clauses is None
    assert row.kb_revealed_cards is None
    assert row.runtime_seconds > 0


def test_timeout_keeps_last_complete_checkpoint_in_csv_and_kills_busy_worker(monkeypatch, tmp_path):
    checkpoint = BenchmarkRow(
        path="busy.json", puzzle_name="Busy worker", deduction_steps=2,
        sat_calls=8, decisions=3, propagations=21, backtracks=1,
        num_primary=9, num_auxiliary=1, num_clauses=14, kb_revealed_cards=3,
        solver_runtime_seconds=0.01,
    )
    # End with a partial next record to exercise termination during a write.
    payload = json.dumps(asdict(checkpoint)) + '\n{"path": "'
    script = (
        "import sys, time\n"
        f"sys.stdout.write({payload!r})\n"
        "sys.stdout.flush()\n"
        "time.sleep(60)\n"
    )
    monkeypatch.setattr(
        "benchmark.runner._worker_command", lambda path: [sys.executable, "-c", script]
    )

    (tmp_path / "busy.json").write_text("{}", encoding="utf-8")
    output = tmp_path / "results.csv"
    rows = run_benchmark(tmp_path, output, timeout_seconds=1)
    row = rows[0]

    assert row.outcome == "TIMEOUT"
    for field in (
        "puzzle_name", "deduction_steps", "sat_calls", "decisions", "propagations",
        "backtracks", "num_primary", "num_auxiliary", "num_clauses", "kb_revealed_cards",
        "solver_runtime_seconds",
    ):
        assert getattr(row, field) == getattr(checkpoint, field)
    with output.open(encoding="utf-8", newline="") as stream:
        record = next(csv.DictReader(stream))
    assert record["outcome"] == "TIMEOUT"
    assert record["sat_calls"] == "8"
    assert record["deduction_steps"] == "2"


def test_worker_crash_is_reported_even_without_checkpoint(monkeypatch):
    monkeypatch.setattr(
        "benchmark.runner._worker_command",
        lambda path: [
            sys.executable, "-c", "import sys; sys.stderr.write('worker crashed'); sys.exit(7)",
        ],
    )
    row = run_puzzle(Path("crashed.json"), timeout_seconds=10)
    assert row.outcome == "ERROR"
    assert "7" in row.error
    assert "worker crashed" in row.error


def _finishes_within(seconds, action):
    """Run ``action`` in a daemon thread so a hang fails the test instead of stalling the suite."""
    outcome = {}

    def target():
        outcome["value"] = action()

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(seconds)
    assert not thread.is_alive(), f"still running after {seconds}s"
    return outcome["value"]


def test_timeout_kills_grandchildren_that_hold_the_output_pipe(monkeypatch, tmp_path):
    """A worker's own child inherits stdout; killing only the worker would block the read.

    This is what Windows venv launchers do: ``.venv\\Scripts\\python.exe`` starts the
    real interpreter as a child process.
    """
    checkpoint = BenchmarkRow(path="nested.json", puzzle_name="Nested worker", sat_calls=5)
    heartbeat = tmp_path / "heartbeat.txt"
    # The grandchild appends to a file every 0.1 s for 60 s unless it is killed.
    grandchild = (
        "import sys, time\n"
        "for _ in range(600):\n"
        "    open(sys.argv[1], 'a').write('.')\n"
        "    time.sleep(0.1)\n"
    )
    script = (
        "import subprocess, sys, time\n"
        f"subprocess.Popen([sys.executable, '-c', {grandchild!r}, {str(heartbeat)!r}])\n"
        "time.sleep(1)\n"
        f"sys.stdout.write({json.dumps(asdict(checkpoint)) + chr(10)!r})\n"
        "sys.stdout.flush()\n"
        "time.sleep(60)\n"
    )
    monkeypatch.setattr(
        "benchmark.runner._worker_command", lambda path: [sys.executable, "-c", script]
    )
    started = time.perf_counter()
    row = _finishes_within(30, lambda: run_puzzle(Path("nested.json"), timeout_seconds=3))
    assert row.outcome == "TIMEOUT"
    assert row.puzzle_name == "Nested worker"
    assert row.sat_calls == 5
    assert time.perf_counter() - started < 15

    # The grandchild must be dead too: its heartbeat file stops growing.
    time.sleep(0.5)
    size = heartbeat.stat().st_size
    time.sleep(1)
    assert size > 0
    assert heartbeat.stat().st_size == size


def test_repeated_timeouts_during_worker_startup_never_hang():
    """Regression: a kill during interpreter start-up used to leave the read blocked forever."""

    def run_many():
        return [
            run_puzzle(FIXTURES / "sample_3x3.json", timeout_seconds=0.000001)
            for _ in range(15)
        ]

    rows = _finishes_within(120, run_many)
    assert all(row.outcome == "TIMEOUT" for row in rows)


def test_csv_keeps_errors_and_stuck_runs_and_continues_to_valid_puzzle(tmp_path):
    puzzles = tmp_path / "puzzles"
    puzzles.mkdir()
    (puzzles / "01_bad.json").write_text("invalid JSON", encoding="utf-8")
    write_stuck_puzzle(puzzles / "02_stuck.json")
    (puzzles / "03_valid.json").write_bytes((FIXTURES / "sample_3x3.json").read_bytes())
    output = tmp_path / "results" / "benchmark.csv"

    rows = run_benchmark(puzzles, output, timeout_seconds=10)

    assert [row.outcome for row in rows] == ["ERROR", "STUCK", "SOLVED"]
    with output.open(encoding="utf-8", newline="") as stream:
        records = list(csv.DictReader(stream))
    assert len(records) == 3
    assert [record["outcome"] for record in records] == [row.outcome for row in rows]
    assert records[0]["num_clauses"] == ""
    assert "PuzzleFormatError" in records[0]["error"]
    assert records[1]["sat_calls"] == "6"
    assert records[2]["kb_revealed_cards"] == "9"
    assert records[2]["kb_scope"] == "last_encoded_public_kb"


@pytest.mark.parametrize("timeout", [0, -1, float("nan"), float("inf")])
def test_invalid_timeouts_are_rejected_before_starting_workers(tmp_path, timeout):
    with pytest.raises(ValueError, match="timeout"):
        run_puzzle(FIXTURES / "sample_3x3.json", timeout_seconds=timeout)
    with pytest.raises(ValueError, match="timeout"):
        run_benchmark(FIXTURES, tmp_path / "output.csv", timeout_seconds=timeout)


def test_missing_or_empty_puzzle_directory_is_an_explicit_error(tmp_path):
    with pytest.raises(ValueError, match="No puzzle"):
        run_benchmark(tmp_path, tmp_path / "output.csv")
    with pytest.raises(ValueError, match="No puzzle"):
        run_benchmark(tmp_path / "missing", tmp_path / "output.csv")


def test_cli_runs_every_committed_puzzle_and_reports_csv_location(tmp_path, capsys):
    output = tmp_path / "all.csv"
    puzzle_dir = Path(__file__).resolve().parents[1] / "puzzles"
    result = main(["--puzzles", str(puzzle_dir), "--output", str(output), "--timeout", "10"])

    assert result == 0
    with output.open(encoding="utf-8", newline="") as stream:
        records = list(csv.DictReader(stream))
    assert len(records) == len(list(puzzle_dir.glob("*.json"))) > 0
    assert all(record["outcome"] == "SOLVED" for record in records)
    assert str(output) in capsys.readouterr().out


def test_cli_nonzero_exit_for_failed_puzzle(tmp_path):
    write_stuck_puzzle(tmp_path / "stuck.json")
    result = main(["--puzzles", str(tmp_path), "--output", str(tmp_path / "out.csv")])
    assert result == 1


def test_cli_rejects_invalid_timeout(tmp_path):
    with pytest.raises(SystemExit) as error:
        main(["--timeout", "nan", "--output", str(tmp_path / "out.csv")])
    assert error.value.code == 2


def test_csv_output_cannot_overwrite_a_puzzle(tmp_path):
    path = tmp_path / "stuck.json"
    write_stuck_puzzle(path)
    original = path.read_bytes()
    with pytest.raises(ValueError, match="overwrite"):
        run_benchmark(tmp_path, path)
    assert path.read_bytes() == original
