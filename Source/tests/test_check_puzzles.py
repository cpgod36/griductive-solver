from __future__ import annotations

import json
from pathlib import Path

from scripts.check_puzzles import check_puzzle, main

PUZZLES_DIR = Path(__file__).parent.parent / "puzzles"


def test_puzzle_suite_covers_sizes_extensions_and_branching():
    paths = sorted(PUZZLES_DIR.glob("*.json"))
    reports = [check_puzzle(path) for path in paths]

    assert all(report.passed for report in reports)
    sizes = {report.size for report in reports}
    assert {3, 4, 5}.issubset(sizes)

    extensions = {ext for report in reports for ext in report.extensions}
    assert {"PARITY", "COMPARE"}.issubset(extensions)

    assert all(report.max_explicit_cells <= 9 for report in reports)
    assert any(report.size == 4 and report.decisions > 0 for report in reports)
    assert any(report.size == 5 and report.decisions > 0 and report.backtracks > 0 for report in reports)


def test_check_puzzle_flags_stuck_puzzle(tmp_path: Path, sample_data):
    for entry in sample_data["characters"]:
        if entry["cell"] == "B2":
            entry["clue"] = {"type": "SAME", "a": "A1", "b": "C1"}
    stuck_file = tmp_path / "stuck.json"
    stuck_file.write_text(json.dumps(sample_data, ensure_ascii=False), encoding="utf-8")

    report = check_puzzle(stuck_file)

    assert not report.passed
    assert any("STUCK" in error for error in report.errors)
    assert main([str(stuck_file)]) == 1


def test_check_puzzle_flags_non_unique_puzzle(tmp_path: Path, sample_data):
    # Replace every clue with a tautology on A1/B1/C1 so multiple solutions satisfy all clues.
    for entry in sample_data["characters"]:
        entry["clue"] = {"type": "AT_LEAST", "k": 0, "region": {"type": "ROW", "row": 1}}
    ambiguous_file = tmp_path / "ambiguous.json"
    ambiguous_file.write_text(json.dumps(sample_data, ensure_ascii=False), encoding="utf-8")

    report = check_puzzle(ambiguous_file)

    assert not report.passed
    assert report.solution_count == 2
    assert any("expected 1 solution" in error for error in report.errors)


def test_check_puzzles_cli_succeeds_on_valid_puzzle(capsys):
    target = PUZZLES_DIR / "puzzle_3x3_04.json"
    exit_code = main([str(target)])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "puzzle_3x3_04.json" in captured.out
    assert "1/1 passed" in captured.out
