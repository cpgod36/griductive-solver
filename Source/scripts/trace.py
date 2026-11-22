"""Print the deduction trace of one puzzle, step by step (spec section 4.4).

For every step it shows the step number, the active clue identifiers (a clue is
identified by the cell of the card that carries it), the label of every
face-down character, the SAT queries, the verdict and the newly revealed clue.
The run never guesses; it ends SOLVED, STUCK, INCONSISTENT or REJECTED.

Run from ``Source/``::

    python scripts/trace.py puzzles/puzzle_4x4_01.json
    python scripts/trace.py puzzles/puzzle_4x4_01.json --queries
    python scripts/trace.py puzzles/puzzle_4x4_01.json --json trace.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

SOURCE_DIR = Path(__file__).resolve().parents[1]
if str(SOURCE_DIR) not in sys.path:
    sys.path.insert(0, str(SOURCE_DIR))

from deduction.core import GameEngine, SatStatus, load_puzzle  # noqa: E402
from deduction.logic.agent import DeductionTrace, LogicAgent  # noqa: E402


def run_trace(path: Path) -> tuple[str, DeductionTrace]:
    """Solve ``path`` without guessing and return the puzzle name and its trace.

    The engine validates verdicts with its own judge, so the trace's SAT counts
    are those of the solving agent only.
    """
    puzzle = load_puzzle(path)
    engine = GameEngine(puzzle, LogicAgent())
    return puzzle.name, LogicAgent().solve_with_trace(engine)


def format_trace(name: str, trace: DeductionTrace, show_queries: bool = False) -> str:
    lines = [f"Puzzle: {name}", f"Initial face-up cards: {', '.join(trace.initial_cards)}", ""]
    for step in trace.steps:
        refuted = [
            f"{q.cell}={q.assumed_status.value[0]}" for q in step.sat_queries
            if q.result_status is SatStatus.UNSAT
        ]
        lines += [
            f"Step {step.step_number}",
            f"  Active clues   : {', '.join(step.active_clues)}",
            f"  Classification : {', '.join(f'{c}={label.value}' for c, label in step.classifications)}",
            f"  Forced cells   : {', '.join(step.forced_cells)}",
            f"  SAT queries    : {len(step.sat_queries)} "
            f"(UNSAT, i.e. refuted assumptions: {', '.join(refuted) or 'none'})",
        ]
        if show_queries:
            for q in step.sat_queries:
                lines.append(
                    f"      KB_t AND {q.cell}={q.assumed_status.value:<9} -> {q.result_status.value:<5}"
                    f" (decisions {q.stats.decisions}, propagations {q.stats.propagations},"
                    f" backtracks {q.stats.backtracks})"
                )
        lines += [
            f"  Verdict        : {step.cell} is {step.status.value}",
            f"  Revealed clue  : {json.dumps(step.newly_revealed_clue.to_dict())}",
            "",
        ]

    stats = trace.total_stats
    lines.append(f"Result: {trace.status.value} after {trace.num_steps} step(s)")
    if trace.rejected_outcome is not None:
        lines.append(f"Engine refused the verdict: {trace.rejected_outcome.value}")
    if trace.final_classifications:
        labels = ", ".join(f"{c}={label.value}" for c, label in trace.final_classifications)
        lines.append(f"Face-down cells at the end: {labels}")
    lines.append(
        f"Totals: {trace.total_sat_calls} SAT calls, {stats.decisions} decisions, "
        f"{stats.propagations} propagations, {stats.backtracks} backtracks, "
        f"{stats.runtime_seconds:.4f} s in DPLL"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print the no-guess deduction trace of a puzzle.")
    parser.add_argument("puzzle", type=Path, help="puzzle JSON file")
    parser.add_argument("--queries", action="store_true", help="list every SAT query")
    parser.add_argument("--json", type=Path, help="also write the full trace as JSON to this file")
    args = parser.parse_args(argv)

    name, trace = run_trace(args.puzzle)
    print(format_trace(name, trace, show_queries=args.queries))
    if args.json is not None:
        payload = {"puzzle": name, **trace.to_dict()}
        args.json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"\nWrote {args.json}")
    return 0 if trace.is_solved else 1


if __name__ == "__main__":
    raise SystemExit(main())
