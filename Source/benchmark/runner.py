"""Measure public-state deduction with separate Agent and Engine judge stats."""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass, fields, replace
import json
from math import isfinite
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from typing import Callable

from deduction.core import GameEngine, load_puzzle
from deduction.logic.agent import LogicAgent
from deduction.logic.encoder import build_knowledge_base


SOURCE = Path(__file__).resolve().parents[1]
DEFAULT_PUZZLES = SOURCE / "puzzles"
DEFAULT_OUTPUT = SOURCE / "benchmark" / "results" / "benchmark.csv"


@dataclass(frozen=True)
class BenchmarkRow:
    """CSV record; unknown CNF sizes remain blank rather than becoming zero."""

    path: str
    puzzle_name: str = ""
    outcome: str = "RUNNING"
    kb_scope: str = "last_encoded_public_kb"
    kb_revealed_cards: int | None = None
    num_primary: int | None = None
    num_auxiliary: int | None = None
    num_clauses: int | None = None
    sat_calls: int = 0
    decisions: int = 0
    propagations: int = 0
    backtracks: int = 0
    deduction_steps: int = 0
    solver_runtime_seconds: float = 0.0
    runtime_seconds: float = 0.0
    error: str = ""


def _validate_timeout(timeout_seconds: float) -> None:
    if not isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise ValueError("timeout must be a finite positive number of seconds")


def run_puzzle(path: str | Path, timeout_seconds: float = 30.0) -> BenchmarkRow:
    """Run one puzzle in a child process with a per-puzzle wall-clock timeout.

    Runtime includes worker startup, loading, encoding, Agent and judge work.
    A timeout retains the last complete checkpoint; an in-progress SAT call
    cannot contribute statistics. Missing checkpoints leave CNF sizes unknown.
    """
    _validate_timeout(timeout_seconds)
    path = Path(path).resolve()
    started = perf_counter()
    try:
        try:
            completed = subprocess.run(
                [sys.executable, "-m", "benchmark._worker", str(path)],
                cwd=SOURCE, capture_output=True, encoding="utf-8", errors="replace",
                timeout=timeout_seconds,
            )
        except subprocess.TimeoutExpired as error:
            # subprocess.run kills and waits for the child before raising.
            row = _last_checkpoint(error.stdout, path)
            row = replace(
                row, outcome="TIMEOUT",
                error=f"Exceeded {timeout_seconds:g}s; metrics are from the last checkpoint",
            )
        else:
            row = _last_checkpoint(completed.stdout, path)
            if completed.returncode != 0 or row.outcome not in ("SOLVED", "STUCK", "ERROR"):
                row = replace(
                    row, outcome="ERROR",
                    error=f"Worker exited with code {completed.returncode} without a valid "
                          f"completion: {completed.stderr.strip()}",
                )
    except (OSError, ValueError, TypeError) as error:
        row = BenchmarkRow(
            path=str(path), outcome="ERROR", error=f"{type(error).__name__}: {error}",
        )
    return replace(row, path=str(path), runtime_seconds=perf_counter() - started)


def _last_checkpoint(output: str | bytes | None, path: Path) -> BenchmarkRow:
    """Ignore a partial last JSON line if a timeout interrupted its write."""
    if isinstance(output, bytes):
        output = output.decode("utf-8", errors="replace")
    complete_lines = [line for line in (output or "").splitlines(keepends=True)
                      if line.endswith("\n")]
    if not complete_lines:
        return BenchmarkRow(path=str(path))
    return BenchmarkRow(**json.loads(complete_lines[-1]))


def run_benchmark(
    puzzle_dir: str | Path = DEFAULT_PUZZLES,
    output_csv: str | Path = DEFAULT_OUTPUT,
    timeout_seconds: float = 30.0,
) -> list[BenchmarkRow]:
    """Run every top-level *.json in filename order, flushing each CSV row.

    Existing output is replaced. Empty/missing directories and invalid timeout
    settings raise ValueError; individual puzzle failures stay in the CSV.
    """
    _validate_timeout(timeout_seconds)
    paths = sorted(Path(puzzle_dir).glob("*.json"))
    if not paths:
        raise ValueError(f"No puzzle JSON files found in {puzzle_dir}")
    output = Path(output_csv)
    if any(output.resolve() == path.resolve() for path in paths):
        raise ValueError("CSV output must not overwrite a puzzle JSON file")
    output.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=[field.name for field in fields(BenchmarkRow)])
        writer.writeheader()
        for path in paths:
            row = run_puzzle(path, timeout_seconds)
            writer.writerow(asdict(row))
            stream.flush()
            rows.append(row)
    return rows


def _measure_puzzle(path: Path, emit: Callable[[BenchmarkRow], None]) -> BenchmarkRow:
    """Publish checkpoints after each public KB build and on termination."""
    started = perf_counter()
    row = BenchmarkRow(path=str(path))
    agent = LogicAgent()

    def publish(outcome: str, error: str = "") -> BenchmarkRow:
        nonlocal row
        stats = agent.stats
        row = replace(
            row, outcome=outcome, error=error, sat_calls=agent.sat_calls,
            decisions=stats.decisions, propagations=stats.propagations,
            backtracks=stats.backtracks, solver_runtime_seconds=stats.runtime_seconds,
            runtime_seconds=perf_counter() - started,
        )
        emit(row)
        return row

    try:
        puzzle = load_puzzle(path)
        row = replace(row, puzzle_name=puzzle.name, num_primary=puzzle.size ** 2)
        # Engine validation must not add SAT calls to the measured Agent.
        engine = GameEngine(puzzle, LogicAgent())
        while True:
            state = engine.public_state()
            cnf = build_knowledge_base(state)
            row = replace(
                row, num_primary=cnf.num_primary, num_auxiliary=cnf.num_auxiliary,
                num_clauses=cnf.num_clauses, kb_revealed_cards=len(state.revealed),
            )
            publish("RUNNING")
            if state.is_solved:
                return publish("SOLVED")
            verdict = agent.step(engine)
            if verdict is None:
                return publish("STUCK")
            if not verdict.accepted:
                return publish("ERROR", f"Verdict rejected: {verdict.outcome.value}")
            row = replace(row, deduction_steps=row.deduction_steps + 1)
    except Exception as error:
        return publish("ERROR", f"{type(error).__name__}: {error}")
