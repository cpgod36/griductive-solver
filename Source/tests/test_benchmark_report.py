"""Repeated experiments must preserve failures and compare the same dataset."""

import csv
from dataclasses import replace
import json
from pathlib import Path

import pytest

from benchmark.report import main, summarize_runs
from benchmark.runner import BenchmarkRow


def test_summary_uses_median_and_range_and_keeps_failure_checkpoints():
    solved = BenchmarkRow(
        path="puzzle.json", outcome="SOLVED", size=3, num_primary=9,
        num_auxiliary=0, num_clauses=30, kb_revealed_cards=9,
        sat_calls=16, decisions=0, propagations=95, backtracks=0,
        deduction_steps=8, solver_runtime_seconds=0.002,
        worker_seconds=0.1, runtime_seconds=10,
    )
    timeout = replace(
        solved, outcome="TIMEOUT", num_clauses=None, kb_revealed_cards=None,
        sat_calls=2, deduction_steps=0, worker_seconds=0.05, runtime_seconds=30,
        error="Exceeded 30s",
    )
    rows = summarize_runs([
        [solved], [replace(solved, worker_seconds=0.3)],
        [replace(solved, worker_seconds=0.2)], [timeout],
    ])

    success = next(row for row in rows if row["outcome"] == "SOLVED")
    assert success["runs"] == 3
    assert success["total_runs"] == 4
    assert success["size"] == "3"
    assert success["worker_ms_median"] == pytest.approx(200)
    assert success["worker_ms_min"] == pytest.approx(100)
    assert success["worker_ms_max"] == pytest.approx(300)
    assert "runtime_ms_median" not in success
    assert success["solver_runtime_ms_median"] == pytest.approx(2)
    assert success["propagations"] == "95"
    assert success["decisions"] == "0"
    failure = next(row for row in rows if row["outcome"] == "TIMEOUT")
    assert failure["runs"] == 1
    assert failure["sat_calls"] == "2"
    assert failure["num_clauses"] == "unknown"


def test_summary_exposes_counter_variation_instead_of_averaging_it():
    row = BenchmarkRow(path="p.json", outcome="SOLVED", decisions=2)
    summary = summarize_runs([[row], [replace(row, decisions=4)]])
    assert summary[0]["decisions"] == "2–4"


@pytest.mark.parametrize("runs", [
    [], [[]],
    [[BenchmarkRow(path="a")], [BenchmarkRow(path="b")]],
    [[BenchmarkRow(path="a"), BenchmarkRow(path="a")]],
])
def test_summary_rejects_empty_duplicate_or_different_puzzle_sets(runs):
    with pytest.raises(ValueError):
        summarize_runs(runs)


def test_cli_writes_raw_runs_tables_figures_and_input_fingerprints(tmp_path, capsys):
    puzzles = tmp_path / "puzzles"
    puzzles.mkdir()
    fixture = Path(__file__).parent / "fixtures" / "sample_core_3x3.json"
    (puzzles / "sample.json").write_bytes(fixture.read_bytes())
    # Invalid inputs must remain visible in the report and exit status.
    (puzzles / "broken.json").write_text("not JSON", encoding="utf-8")
    output = tmp_path / "experiment"

    result = main([
        "--puzzles", str(puzzles), "--output", str(output),
        "--repeats", "2", "--timeout", "10",
    ])

    assert result == 1
    for repeat in (1, 2):
        with (output / f"run_{repeat:02d}.csv").open(newline="") as stream:
            assert [row["outcome"] for row in csv.DictReader(stream)] == ["ERROR", "SOLVED"]
    with (output / "summary.csv").open(newline="") as stream:
        summary = list(csv.DictReader(stream))
    assert {row["outcome"] for row in summary} == {"ERROR", "SOLVED"}
    assert all(row["runs"] == "2" for row in summary)
    report = (output / "report.md").read_text(encoding="utf-8")
    assert "ERROR" in report and "SOLVED" in report
    assert "PuzzleFormatError" in report
    assert "4×4" in report
    for name in ("runtime", "search", "encoding"):
        assert (output / f"{name}.png").read_bytes().startswith(b"\x89PNG")
        assert "<svg" in (output / f"{name}.svg").read_text(encoding="utf-8")
    metadata = json.loads((output / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["repeats"] == 2
    assert metadata["timeout_seconds"] == 10
    assert len(metadata["inputs"]) == 2
    assert all(len(item["sha256"]) == 64 for item in metadata["inputs"])
    assert "report.md" in capsys.readouterr().out


def test_cli_all_failures_still_exports_report_and_empty_figures(tmp_path):
    puzzles = tmp_path / "puzzles"
    puzzles.mkdir()
    (puzzles / "broken.json").write_text("not JSON", encoding="utf-8")
    output = tmp_path / "experiment"
    assert main([
        "--puzzles", str(puzzles), "--output", str(output), "--repeats", "1",
    ]) == 1
    assert "Không có lượt SOLVED" in (output / "report.md").read_text(encoding="utf-8")
    assert (output / "encoding.svg").exists()


def test_cli_rejects_invalid_repeats_without_creating_output(tmp_path):
    output = tmp_path / "experiment"
    with pytest.raises(SystemExit) as error:
        main(["--repeats", "0", "--output", str(output)])
    assert error.value.code == 2
    assert not output.exists()


def test_cli_does_not_overwrite_an_existing_experiment(tmp_path):
    marker = tmp_path / "summary.csv"
    marker.write_text("previous experiment", encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main(["--output", str(tmp_path)])
    assert error.value.code == 2
    assert marker.read_text(encoding="utf-8") == "previous experiment"
