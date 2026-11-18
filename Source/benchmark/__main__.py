"""Command-line entry point: python -m benchmark."""

import argparse
from pathlib import Path

from .runner import DEFAULT_OUTPUT, DEFAULT_PUZZLES, run_benchmark


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark no-guess puzzle deduction to CSV.")
    parser.add_argument("--puzzles", type=Path, default=DEFAULT_PUZZLES,
                        help="directory containing puzzle JSON files (default: Source/puzzles)")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT,
                        help="CSV file to write (default: benchmark/results/benchmark.csv)")
    parser.add_argument("--timeout", type=float, default=30.0,
                        help="timeout per puzzle in seconds (default: 30)")
    args = parser.parse_args(argv)
    try:
        rows = run_benchmark(args.puzzles, args.output, args.timeout)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    for row in rows:
        print(f"{Path(row.path).name}: {row.outcome}")
    print(f"Wrote {len(rows)} results to {args.output}")
    return 0 if all(row.outcome == "SOLVED" for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
