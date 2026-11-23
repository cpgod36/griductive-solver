"""Repeat the existing benchmark and export report tables and static figures."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys

from .runner import (
    BenchmarkRow, DEFAULT_PUZZLES, SOURCE, _validate_timeout, run_benchmark,
)


COUNTERS = (
    "num_primary", "num_auxiliary", "num_clauses", "kb_revealed_cards",
    "sat_calls", "decisions", "propagations", "backtracks", "deduction_steps",
)
TIMES = ("worker", "solver_runtime")


def _counter_range(rows: list[BenchmarkRow], name: str) -> str:
    values = [getattr(row, name) for row in rows]
    if any(value is None for value in values):
        return "unknown"
    low, high = min(values), max(values)
    return str(low) if low == high else f"{low}–{high}"


def summarize_runs(runs: list[list[BenchmarkRow]]) -> list[dict]:
    """Separate outcomes; never mix partial measurements into solved timings."""
    if not runs or not runs[0]:
        raise ValueError("At least one nonempty benchmark run is required")
    paths = {row.path for row in runs[0]}
    if any(len(run) != len(paths) or {row.path for row in run} != paths for run in runs):
        raise ValueError("Every run must contain the same puzzle set, without duplicates")
    summary = []
    for path in sorted(paths):
        attempts = [row for run in runs for row in run if row.path == path]
        for outcome in sorted({row.outcome for row in attempts}):
            rows = [row for row in attempts if row.outcome == outcome]
            record = dict(path=path, puzzle_name=rows[0].puzzle_name, outcome=outcome,
                          size=_counter_range(rows, "size"), runs=len(rows), total_runs=len(runs))
            record.update({name: _counter_range(rows, name) for name in COUNTERS})
            for name in TIMES:
                values = [getattr(row, f"{name}_seconds") * 1000 for row in rows]
                for suffix, value in (("median", median(values)),
                                      ("min", min(values)), ("max", max(values))):
                    record[f"{name}_ms_{suffix}"] = value
            summary.append(record)
    return summary


def _write_figures(runs: list[list[BenchmarkRow]], summary: list[dict], output: Path) -> str:
    # Agg avoids display access on headless machines; no pyplot state is needed.
    import matplotlib
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    solved = [record for record in summary if record["outcome"] == "SOLVED"]
    labels = [Path(record["path"]).stem.removeprefix("puzzle_") for record in solved]
    positions = list(range(len(solved)))
    width = max(9, len(solved) * 1.7)
    runtime = Figure(figsize=(width, 4.6), layout="constrained")
    FigureCanvasAgg(runtime)
    for index, (name, title) in enumerate((
        ("worker", "Worker time (process startup excluded)"), ("solver_runtime", "Agent DPLL time"),
    ), 1):
        axis = runtime.add_subplot(1, 2, index)
        values = [record[f"{name}_ms_median"] for record in solved]
        errors = [[value - record[f"{name}_ms_min"] for record, value in zip(solved, values)],
                  [record[f"{name}_ms_max"] - value for record, value in zip(solved, values)]]
        if solved:
            axis.bar(positions, values, yerr=errors, capsize=4, color="#286a9b")
        else:
            axis.text(0.5, 0.5, "No solved runs", ha="center", transform=axis.transAxes)
        axis.set(title=title, ylabel="Milliseconds (median; whiskers: min–max)")
        axis.set_xticks(positions, labels, rotation=25, ha="right")
        axis.set_ylim(bottom=0)
    runtime.suptitle("Solved runs only — failures remain in the report tables")

    search = Figure(figsize=(width, 7), layout="constrained")
    FigureCanvasAgg(search)
    for index, name in enumerate(("sat_calls", "decisions", "propagations", "backtracks"), 1):
        axis = search.add_subplot(2, 2, index)
        samples = [[getattr(row, name) for run in runs for row in run
                    if row.path == record["path"] and row.outcome == "SOLVED"]
                   for record in solved]
        values = [median(sample) for sample in samples]
        errors = [[value - min(sample) for sample, value in zip(samples, values)],
                  [max(sample) - value for sample, value in zip(samples, values)]]
        if solved:
            axis.bar(positions, values, yerr=errors, capsize=4, color="#2c8064")
        else:
            axis.text(0.5, 0.5, "No solved runs", ha="center", transform=axis.transAxes)
        axis.set(title=name.replace("_", " ").title(), ylabel="Count (median; min–max)")
        axis.set_xticks(positions, labels, rotation=25, ha="right")
        axis.set_ylim(bottom=0, top=max([1, *[max(sample) * 1.15 for sample in samples]]))
    search.suptitle("Agent counters — engine judge excluded; solved runs only")

    encoding = Figure(figsize=(width, 4.6), layout="constrained")
    FigureCanvasAgg(encoding)
    for index, name in enumerate(("num_clauses", "num_auxiliary"), 1):
        axis = encoding.add_subplot(1, 2, index)
        samples = [[getattr(row, name) for run in runs for row in run
                    if row.path == record["path"] and row.outcome == "SOLVED"]
                   for record in solved]
        if solved:
            axis.bar(positions, [median(sample) for sample in samples], color="#856334")
        else:
            axis.text(0.5, 0.5, "No solved runs", ha="center", transform=axis.transAxes)
        axis.set(title=name.replace("_", " ").title(), ylabel="Count (median)")
        axis.set_xticks(positions, labels, rotation=25, ha="right")
        axis.set_ylim(bottom=0)
    encoding.suptitle("Final public KB — initial and proved statuses included")
    for name, figure in (("runtime", runtime), ("search", search), ("encoding", encoding)):
        for extension in ("png", "svg"):
            figure.savefig(output / f"{name}.{extension}", dpi=180)
    return matplotlib.__version__


def _md(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _write_report(runs: list[list[BenchmarkRow]], summary: list[dict], output: Path) -> None:
    counts = Counter(row.outcome for run in runs for row in run)
    lines = [
        "# Kết quả thực nghiệm Griductive", "",
        f"Có {len(runs[0])} puzzle, mỗi puzzle chạy {len(runs)} lần: "
        + ", ".join(f"{key}={value}" for key, value in sorted(counts.items())) + ".", "",
        "## Phương pháp", "",
        "Mỗi lượt dùng tiến trình mới, Agent mới và judge riêng cho GameEngine. "
        "Agent chỉ suy diễn từ trạng thái công khai; mọi lần lật thẻ đi qua submit_verdict. "
        "Thống kê SAT/DPLL lấy từ Agent, không cộng lần kiểm tra lại của judge. "
        "Không chạy song song các lượt đo. Không loại lượt khởi động đầu tiên.", "",
        "Thời gian tính bằng ms, dùng trung vị và khoảng min–max. worker_seconds gồm "
        "đọc puzzle, encoding, suy diễn và judge, không gồm khởi tạo tiến trình; "
        "solver_runtime_seconds chỉ là tổng runtime solver của Agent. runtime_seconds "
        "của tiến trình cha chỉ lưu trong CSV thô, không dùng để so sánh. "
        "Khoảng min–max không phải khoảng tin cậy.", "",
        "Số biến/mệnh đề thuộc KB công khai được encode thành công cuối cùng, gồm "
        "unit cho trạng thái đã lộ, không gồm giả định SAT tạm thời. Bộ đếm hiển thị "
        "giá trị cố định hoặc khoảng khi thay đổi giữa các lượt; unknown là chưa đo được.", "",
        "## Bảng kết quả", "",
        "| Puzzle | N | Kết quả | Lượt / tổng | Biến chính | Biến phụ | Mệnh đề | SAT calls | Decisions | Propagations | Backtracks | Bước |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summary:
        values = [Path(row["path"]).name, row["size"], row["outcome"], f'{row["runs"]}/{row["total_runs"]}']
        values += [row[name] for name in COUNTERS if name != "kb_revealed_cards"]
        lines.append("| " + " | ".join(map(_md, values)) + " |")
    lines += ["", "| Puzzle | Kết quả | Worker ms: trung vị [min–max] | DPLL ms: trung vị [min–max] |",
              "|---|---|---:|---:|"]
    for row in summary:
        values = [Path(row["path"]).name, row["outcome"]]
        values += [f'{row[f"{name}_ms_median"]:.3f} '
                   f'[{row[f"{name}_ms_min"]:.3f}–{row[f"{name}_ms_max"]:.3f}]' for name in TIMES]
        lines.append("| " + " | ".join(map(_md, values)) + " |")
    lines += ["", "## Biểu đồ", "", "![Thời gian](runtime.png)", "",
              "![Thống kê tìm kiếm](search.png)", "", "![Kích thước CNF](encoding.png)", "",
              "Biểu đồ dùng các lượt SOLVED. Mọi kết quả khác vẫn nằm trong bảng và CSV.", "",
              "## Nhận xét", ""]
    solved = [row for run in runs for row in run if row.outcome == "SOLVED"]
    if solved:
        lines += [f"Giải xong {len(solved)}/{sum(map(len, runs))} lượt đo bằng suy diễn, "
                  "không đoán. Số bước không tính các thẻ ngửa ban đầu."]
        if all(row.decisions == row.backtracks == 0 for row in solved):
            lines += ["", "Tất cả lượt SOLVED có decisions = backtracks = 0: "
                      "các truy vấn của Agent được xử lý bằng unit propagation, chưa cần "
                      "rẽ nhánh. Bộ puzzle này chưa đo được chi phí backtracking của DPLL."]
        if all(row.num_auxiliary == 0 for row in solved):
            lines += ["", "KB cuối của các lượt SOLVED không có biến phụ. "
                      "Các số liệu này chưa đánh giá chi phí của encoding có biến phụ."]
        lines += ["", "Thời gian worker và thời gian DPLL có phạm vi đo khác nhau. "
                  "Không dùng chênh lệch hai cột để kết luận encoding chậm, vì chênh lệch "
                  "còn gồm judge và các công việc khác."]
    else:
        lines += ["Không có lượt SOLVED; chưa có số liệu thời gian hoàn thành để so sánh."]
    lines += ["", "## Lỗi và giới hạn", ""]
    failures = {(Path(row.path).name, row.outcome, row.error)
                for run in runs for row in run if row.outcome != "SOLVED"}
    lines += [f"- {_md(name)}: {outcome}; {_md(error) or 'không có verdict tiếp theo'}."
              for name, outcome, error in sorted(failures)] or ["Không có lỗi/timeout trong các lượt đo này."]
    if not any(row.num_primary == 16 for run in runs for row in run):
        lines += ["", "Chưa có kết quả 4×4; chưa đủ bộ thực nghiệm bắt buộc ở mục 4.5. "
                  "Cần Minh cung cấp puzzle 4×4 đã kiểm tra để chạy lại. "
                  "Puzzle 5×5 là bài stress tùy chọn."]
    lines += ["", "Benchmark này không chạy kiểm tra nghiệm duy nhất riêng. "
              "Không suy ra kết quả kiểm tra đó từ nhãn SOLVED. Các lượt TIMEOUT/ERROR "
              "chỉ giữ checkpoint gần nhất; bộ đếm có thể thiếu công việc sau checkpoint. "
              "STUCK là không còn ô bị ép; INCONSISTENT là KB công khai mâu thuẫn.", "",
              "Chỉ so sánh trên cùng bộ puzzle. Các lần lặp không làm tăng số puzzle độc lập; "
              "không suy rộng kết quả này thành độ phức tạp hay hiệu năng trên bàn lớn. "
              "Xem metadata.json để biết môi trường và SHA-256 đầu vào/mã nguồn; "
              "run_*.csv lưu toàn bộ số liệu thô, summary.csv lưu bảng tổng hợp.", ""]
    (output / "report.md").write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--puzzles", type=Path, default=DEFAULT_PUZZLES)
    parser.add_argument("--output", type=Path, default=SOURCE / "benchmark/results/experiment")
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args(argv)
    try:
        if args.repeats < 1:
            raise ValueError("repeats must be a positive integer")
        _validate_timeout(args.timeout)
        paths = sorted(args.puzzles.glob("*.json"))
        if not paths:
            raise ValueError(f"No puzzle JSON files found in {args.puzzles}")
        # Require a new destination so results from different experiments cannot mix.
        args.output.mkdir(parents=True, exist_ok=False)
        code_paths = sorted((SOURCE / "deduction").rglob("*.py"))
        code_paths += sorted((SOURCE / "benchmark").glob("*.py"))
        metadata = {
            "started_at": datetime.now().astimezone().isoformat(),
            "python": sys.version, "platform": platform.platform(),
            "processor": platform.processor() or platform.machine(),
            "repeats": args.repeats, "timeout_seconds": args.timeout,
            "inputs": [{"path": str(path.resolve()), "sha256": sha256(path.read_bytes()).hexdigest()}
                       for path in paths],
            "source_sha256": {str(path.relative_to(SOURCE)): sha256(path.read_bytes()).hexdigest()
                              for path in code_paths},
        }
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=SOURCE,
                              capture_output=True, text=True, check=False)
        metadata["git_head"] = head.stdout.strip() if head.returncode == 0 else None
        # Save provenance before starting, so interrupted experiments retain it.
        metadata_path = args.output / "metadata.json"
        metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        runs = []
        for repeat in range(1, args.repeats + 1):
            rows = run_benchmark(args.puzzles, args.output / f"run_{repeat:02d}.csv", args.timeout)
            runs.append(rows)
            print(f"Run {repeat}/{args.repeats}: "
                  + ", ".join(f"{Path(row.path).name}={row.outcome}" for row in rows), flush=True)
        summary = summarize_runs(runs)
        with (args.output / "summary.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(summary[0]))
            writer.writeheader()
            writer.writerows(summary)
        metadata["matplotlib"] = _write_figures(runs, summary, args.output)
        _write_report(runs, summary, args.output)
        metadata["finished_at"] = datetime.now().astimezone().isoformat()
        metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Report: {args.output / 'report.md'}")
    return 0 if all(row.outcome == "SOLVED" for run in runs for row in run) else 1


if __name__ == "__main__":
    raise SystemExit(main())
