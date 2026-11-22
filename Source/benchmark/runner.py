"""Measure public-state deduction with separate Agent and Engine judge stats."""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass, fields, replace
import json
from math import isfinite
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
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
    size: int | None = None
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
    # Measured inside the worker: load, encode, Agent and judge, without process start-up.
    worker_seconds: float = 0.0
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
        stdout, stderr, returncode = _run_worker(_worker_command(path), timeout_seconds)
        row = _last_checkpoint(stdout, path)
        if returncode is None:
            row = replace(
                row, outcome="TIMEOUT",
                error=f"Exceeded {timeout_seconds:g}s; metrics are from the last checkpoint",
            )
        elif returncode != 0 or row.outcome not in ("SOLVED", "STUCK", "INCONSISTENT", "ERROR"):
            row = replace(
                row, outcome="ERROR",
                error=f"Worker exited with code {returncode} without a valid "
                      f"completion: {stderr.strip()}",
            )
    except (OSError, ValueError, TypeError) as error:
        row = BenchmarkRow(
            path=str(path), outcome="ERROR", error=f"{type(error).__name__}: {error}",
        )
    return replace(row, path=_display_path(path), runtime_seconds=perf_counter() - started)


def _display_path(path: Path) -> str:
    """Path relative to ``Source/`` when possible, so the CSV does not leak local folders."""
    try:
        return path.relative_to(SOURCE).as_posix()
    except ValueError:
        return path.name


def _worker_command(path: Path) -> list[str]:
    """Command that measures one puzzle; tests replace it with a stand-in worker."""
    return [sys.executable, "-m", "benchmark._worker", str(path)]


def _run_worker(command: list[str], timeout_seconds: float) -> tuple[str, str, int | None]:
    """Run a worker and return ``(stdout, stderr, returncode)``; returncode is None on timeout.

    Output goes to temporary files, not pipes. On Windows the venv's
    ``python.exe`` is a launcher that starts the real interpreter as a second
    process. A timeout that kills the launcher while it is starting that process
    can leave it behind, suspended and still holding the output handles; with
    pipes, reading the output would then block forever. Files can always be read.
    """
    # On POSIX a new session lets the whole group be killed at once.
    options = {} if os.name == "nt" else {"start_new_session": True}
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        process = subprocess.Popen(command, cwd=SOURCE, stdout=out, stderr=err, **options)
        try:
            returncode: int | None = process.wait(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            _kill_process_tree(process)
            process.wait()
            returncode = None
        return _read_text(out), _read_text(err), returncode


def _read_text(stream) -> str:
    stream.seek(0)
    return stream.read().decode("utf-8", errors="replace")


def _kill_process_tree(process: subprocess.Popen) -> None:
    """Stop the worker at once, then every process it started."""
    if os.name != "nt":
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return
    # The tree is read before the kill, while every intermediate process is still
    # alive to link it, and again after, to catch a child the worker was still
    # starting when it died.
    before = _windows_descendants(process.pid)
    process.kill()
    for pid in dict.fromkeys(before + _windows_descendants(process.pid)):
        try:
            os.kill(pid, signal.SIGTERM)  # TerminateProcess on Windows.
        except OSError:
            pass


def _windows_descendants(root_pid: int) -> list[int]:
    """PIDs of every process started, directly or not, by ``root_pid``.

    Read from a Toolhelp snapshot. A process keeps its parent id after the parent
    dies, so the leftovers of an already killed launcher are still found.
    """
    import ctypes
    from ctypes import wintypes

    class ProcessEntry(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_void_p),
            ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_char * 260),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    kernel32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    kernel32.Process32First.argtypes = (ctypes.c_void_p, ctypes.POINTER(ProcessEntry))
    kernel32.Process32Next.argtypes = (ctypes.c_void_p, ctypes.POINTER(ProcessEntry))
    kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)

    snapshot = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if snapshot in (None, ctypes.c_void_p(-1).value):
        return []
    children: dict[int, list[int]] = {}
    try:
        entry = ProcessEntry()
        entry.dwSize = ctypes.sizeof(entry)
        more = kernel32.Process32First(snapshot, ctypes.byref(entry))
        while more:
            children.setdefault(entry.th32ParentProcessID, []).append(entry.th32ProcessID)
            more = kernel32.Process32Next(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)

    found: list[int] = []
    frontier = [root_pid]
    seen = {root_pid}
    while frontier:
        for child in children.get(frontier.pop(), []):
            if child not in seen:
                seen.add(child)
                found.append(child)
                frontier.append(child)
    return found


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
            worker_seconds=perf_counter() - started,
            runtime_seconds=perf_counter() - started,
        )
        emit(row)
        return row

    try:
        puzzle = load_puzzle(path)
        row = replace(
            row, puzzle_name=puzzle.name, size=puzzle.size, num_primary=puzzle.size ** 2,
        )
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
            status, verdict = agent.advance(engine)
            if verdict is None:
                return publish(status.value)  # STUCK or INCONSISTENT.
            if not verdict.accepted:
                return publish("ERROR", f"Verdict rejected: {verdict.outcome.value}")
            row = replace(row, deduction_steps=row.deduction_steps + 1)
    except Exception as error:
        return publish("ERROR", f"{type(error).__name__}: {error}")
