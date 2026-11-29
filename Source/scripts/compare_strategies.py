"""Compare two ways of choosing the next verdict on the same puzzle set.

``classify-all`` is the agent of the experiments: at every step it classifies
every face-down cell (two SAT queries each) and then submits the first forced
cell in row-major order. ``first-forced`` stops classifying as soon as it finds
a forced cell (``LogicAgent.next_forced_verdict``). Both submit the same
verdicts in the same order, so only the cost differs.

Counters are deterministic. The DPLL time is the median over ``--repeats`` runs
and depends on the machine.

Run from ``Source/``::

    python scripts/compare_strategies.py
    python scripts/compare_strategies.py --puzzles puzzles --repeats 5
"""

from __future__ import annotations

import argparse
from pathlib import Path
import statistics
import sys

SOURCE_DIR = Path(__file__).resolve().parents[1]
if str(SOURCE_DIR) not in sys.path:
    sys.path.insert(0, str(SOURCE_DIR))

from deduction.core import GameEngine, load_puzzle  # noqa: E402
from deduction.logic.agent import LogicAgent  # noqa: E402

STRATEGIES = ("classify-all", "first-forced")


def run_once(path: Path, strategy: str) -> tuple[int, int, int, int, float, int, bool]:
    """Solve ``path`` once; return SAT calls, decisions, propagations, backtracks,
    DPLL seconds, accepted steps and whether the puzzle was solved."""
    puzzle = load_puzzle(path)
    engine = GameEngine(puzzle, LogicAgent())
    agent = LogicAgent()
    if strategy == "classify-all":
        trace = agent.solve_with_trace(engine)
        steps, solved = trace.num_steps, trace.is_solved
    else:
        steps = 0
        while True:
            verdict = agent.next_forced_verdict(engine.public_state())
            if verdict is None:
                break
            engine.submit_verdict(*verdict)
            steps += 1
        solved = engine.is_solved
    stats = agent.stats
    return (
        agent.sat_calls,
        stats.decisions,
        stats.propagations,
        stats.backtracks,
        stats.runtime_seconds,
        steps,
        solved,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--puzzles", type=Path, default=SOURCE_DIR / "puzzles")
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args(argv)

    header = "puzzle,strategy,solved,steps,sat_calls,decisions,propagations,backtracks,dpll_ms_median"
    print(header)
    for path in sorted(args.puzzles.glob("*.json")):
        for strategy in STRATEGIES:
            runs = [run_once(path, strategy) for _ in range(max(1, args.repeats))]
            calls, dec, prop, back, _, steps, solved = runs[0]
            median_ms = statistics.median(run[4] for run in runs) * 1000
            print(
                f"{path.stem},{strategy},{solved},{steps},{calls},{dec},{prop},{back},"
                f"{median_ms:.1f}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
