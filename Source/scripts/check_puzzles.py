"""Validate every puzzle in a directory and print solver statistics.

Checks performed on each JSON file:
1. Schema, board bounds, unique and alphabetical row-major character names (``load_puzzle``).
2. Every clue evaluates to True on the puzzle's ground-truth statuses (``evaluate_clue``).
3. The complete clue set alone (without the initial face-up statuses) has
   exactly one solution, matching the ground-truth statuses (``check_uniqueness``).
4. ``LogicAgent`` solves the puzzle completely without guessing from the initial
   face-up cards (``solve_with_trace`` with a separate judge for ``GameEngine``).
5. Explicit ``CELLS`` regions stay within the recommended maximum size (default 9).

Run from ``Source/``::

    python scripts/check_puzzles.py
    python -m scripts.check_puzzles puzzles/
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Sequence

SOURCE_DIR = Path(__file__).resolve().parents[1]
if str(SOURCE_DIR) not in sys.path:
    sys.path.insert(0, str(SOURCE_DIR))

from deduction.core import (  # noqa: E402
    CompareClue,
    CoreError,
    CountClue,
    ExplicitRegion,
    GameEngine,
    ParityClue,
    Puzzle,
    Status,
    load_puzzle,
)
from deduction.logic.agent import DeductionTrace, LogicAgent, TraceStatus  # noqa: E402
from deduction.logic.encoder import build_knowledge_base, variable_for_cell  # noqa: E402
from deduction.logic.evaluator import evaluate_clue  # noqa: E402
from deduction.logic.uniqueness import check_uniqueness  # noqa: E402

DEFAULT_PUZZLES_DIR = SOURCE_DIR / "puzzles"
DEFAULT_MAX_EXPLICIT_CELLS = 9


@dataclass(frozen=True)
class PuzzleReport:
    """Validation result and solver statistics for one puzzle file."""

    path: Path
    name: str
    size: int
    initial_count: int
    extensions: tuple[str, ...]
    max_explicit_cells: int
    all_clues_true: bool
    solution_count: int
    solution_matches_truth: bool
    trace_status: TraceStatus
    steps: int
    num_primary: int
    num_auxiliary: int
    num_clauses: int
    sat_calls: int
    decisions: int
    propagations: int
    backtracks: int
    runtime_seconds: float
    errors: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return not self.errors


def _explicit_region_sizes(puzzle: Puzzle) -> list[int]:
    sizes: list[int] = []
    for character in puzzle.characters:
        clue = character.clue
        if isinstance(clue, (CountClue, ParityClue)):
            if isinstance(clue.region, ExplicitRegion):
                sizes.append(len(clue.region.cells))
        elif isinstance(clue, CompareClue):
            if isinstance(clue.left, ExplicitRegion):
                sizes.append(len(clue.left.cells))
            if isinstance(clue.right, ExplicitRegion):
                sizes.append(len(clue.right.cells))
    return sizes


def _extensions_used(puzzle: Puzzle) -> tuple[str, ...]:
    used: list[str] = []
    if any(isinstance(ch.clue, ParityClue) for ch in puzzle.characters):
        used.append("PARITY")
    if any(isinstance(ch.clue, CompareClue) for ch in puzzle.characters):
        used.append("COMPARE")
    return tuple(used)


def check_puzzle(
    path: Path,
    *,
    max_explicit_cells: int = DEFAULT_MAX_EXPLICIT_CELLS,
) -> PuzzleReport:
    """Run all correctness checks and gather trace statistics for one puzzle."""
    errors: list[str] = []
    puzzle = load_puzzle(path)
    board = puzzle.board

    # 1. Semantic check: every clue must hold on the hidden ground-truth statuses.
    truth = {ch.cell: ch.status for ch in puzzle.characters}
    false_clues = [
        ch.cell
        for ch in puzzle.characters
        if not evaluate_clue(ch.clue, board, truth)
    ]
    all_clues_true = not false_clues
    if false_clues:
        errors.append(f"clues false on ground truth: {', '.join(false_clues)}")

    # 2. Explicit CELLS region size guard.
    explicit_sizes = _explicit_region_sizes(puzzle)
    max_explicit = max(explicit_sizes, default=0)
    if max_explicit > max_explicit_cells:
        errors.append(
            f"CELLS region has {max_explicit} cells (limit {max_explicit_cells})"
        )

    # 3. Complete-clue uniqueness check using the shared uniqueness module. The
    # initial statuses are left out on purpose: the clues alone must fix the solution.
    clues = [(ch.cell, ch.clue) for ch in puzzle.characters]
    uniqueness = check_uniqueness(clues, board, {})
    solution_matches_truth = False
    if uniqueness.first_solution is not None:
        solution_matches_truth = all(
            uniqueness.first_solution[variable_for_cell(ch.cell, board)]
            == (ch.status is Status.CRIMINAL)
            for ch in puzzle.characters
        )
    if uniqueness.solution_count != 1:
        errors.append(f"expected 1 solution, found {uniqueness.solution_count}")
    elif not solution_matches_truth:
        errors.append("unique solution disagrees with puzzle ground-truth statuses")

    # 4. Progressive no-guess deduction run with separate judge and agent instances.
    engine = GameEngine(puzzle, LogicAgent())
    agent = LogicAgent()
    try:
        trace = agent.solve_with_trace(engine)
    except CoreError as error:
        # Keep the row: the checks above already produced useful results.
        errors.append(f"no-guess run raised {type(error).__name__}: {error}")
        trace = DeductionTrace(steps=(), initial_cards=puzzle.initial, status=TraceStatus.REJECTED)
    expected_steps = puzzle.size * puzzle.size - len(puzzle.initial)
    if trace.status is not TraceStatus.SOLVED:
        errors.append(f"no-guess run ended with {trace.status.value} after {trace.num_steps} steps")
    elif trace.num_steps != expected_steps:
        errors.append(f"expected {expected_steps} steps, got {trace.num_steps}")

    # 5. CNF dimensions of the final public KB reached at the end of the run.
    final_kb = build_knowledge_base(engine.public_state())
    stats = trace.total_stats

    return PuzzleReport(
        path=path,
        name=puzzle.name,
        size=puzzle.size,
        initial_count=len(puzzle.initial),
        extensions=_extensions_used(puzzle),
        max_explicit_cells=max_explicit,
        all_clues_true=all_clues_true,
        solution_count=uniqueness.solution_count,
        solution_matches_truth=solution_matches_truth,
        trace_status=trace.status,
        steps=trace.num_steps,
        num_primary=final_kb.num_primary,
        num_auxiliary=final_kb.num_auxiliary,
        num_clauses=final_kb.num_clauses,
        sat_calls=trace.total_sat_calls,
        decisions=stats.decisions,
        propagations=stats.propagations,
        backtracks=stats.backtracks,
        runtime_seconds=stats.runtime_seconds,
        errors=tuple(errors),
    )


def _discover_puzzles(targets: Sequence[str]) -> list[Path]:
    if not targets:
        return sorted(DEFAULT_PUZZLES_DIR.glob("*.json"))
    paths: list[Path] = []
    for raw in targets:
        target = Path(raw)
        if target.is_dir():
            paths.extend(sorted(target.glob("*.json")))
        else:
            paths.append(target)
    return paths


def _format_table(reports: Sequence[PuzzleReport]) -> str:
    headers = (
        "File",
        "Size",
        "Ext",
        "Uniq",
        "Status",
        "Steps",
        "Vars(P+A)",
        "Clauses",
        "Calls",
        "Dec",
        "Prop",
        "Back",
        "MaxCells",
        "Time(s)",
    )
    rows: list[tuple[str, ...]] = []
    for r in reports:
        ext = "+".join(e[0] for e in r.extensions) if r.extensions else "-"
        rows.append(
            (
                r.path.name,
                f"{r.size}x{r.size}",
                ext,
                str(r.solution_count),
                r.trace_status.value,
                str(r.steps),
                f"{r.num_primary}+{r.num_auxiliary}",
                str(r.num_clauses),
                str(r.sat_calls),
                str(r.decisions),
                str(r.propagations),
                str(r.backtracks),
                str(r.max_explicit_cells),
                f"{r.runtime_seconds:.4f}",
            )
        )

    widths = [
        max(len(headers[i]), *(len(row[i]) for row in rows))
        for i in range(len(headers))
    ]

    def fmt(row: tuple[str, ...]) -> str:
        parts = []
        for i, cell in enumerate(row):
            parts.append(cell.ljust(widths[i]) if i < 5 else cell.rjust(widths[i]))
        return "  ".join(parts)

    lines = [
        fmt(headers),
        "  ".join("-" * w for w in widths),
        *(fmt(row) for row in rows),
    ]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate puzzles (uniqueness + no-guess solve) and print solver stats."
    )
    parser.add_argument(
        "paths",
        nargs="*",
        help="Puzzle JSON files or directories (default: Source/puzzles).",
    )
    parser.add_argument(
        "--max-cells",
        type=int,
        default=DEFAULT_MAX_EXPLICIT_CELLS,
        help=f"Maximum allowed size for CELLS regions (default: {DEFAULT_MAX_EXPLICIT_CELLS}).",
    )
    args = parser.parse_args(argv)

    paths = _discover_puzzles(args.paths)
    if not paths:
        print("No puzzle JSON files found.", file=sys.stderr)
        return 1

    reports: list[PuzzleReport] = []
    load_failures: list[tuple[Path, str]] = []
    for path in paths:
        try:
            reports.append(check_puzzle(path, max_explicit_cells=args.max_cells))
        except Exception as error:
            load_failures.append((path, f"{type(error).__name__}: {error}"))

    if reports:
        print(_format_table(reports))
        print()
        print("Ext legend: P = PARITY, C = COMPARE")

    failed = [r for r in reports if not r.passed]
    for path, message in load_failures:
        print(f"FAIL {path.name}: {message}", file=sys.stderr)
    for report in failed:
        print(f"FAIL {report.path.name}: {'; '.join(report.errors)}", file=sys.stderr)

    total = len(paths)
    passed_count = len(reports) - len(failed)
    branching_count = sum(1 for r in reports if r.passed and r.decisions > 0)
    print(
        f"\nSummary: {passed_count}/{total} passed "
        f"({branching_count} puzzle(s) required DPLL branching)."
    )
    return 0 if passed_count == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
