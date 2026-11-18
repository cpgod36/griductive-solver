"""Isolated puzzle worker; stdout carries newline-delimited JSON checkpoints."""

from dataclasses import asdict
import json
from pathlib import Path
import sys

from .runner import BenchmarkRow, _measure_puzzle


def _emit(row: BenchmarkRow) -> None:
    print(json.dumps(asdict(row)), flush=True)


if __name__ == "__main__":
    _measure_puzzle(Path(sys.argv[1]), _emit)
