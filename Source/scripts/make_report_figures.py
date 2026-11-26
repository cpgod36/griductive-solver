"""Draw the report figures (Vietnamese labels, vector PDF) from a benchmark summary.

Run from ``Source/``::

    python scripts/make_report_figures.py benchmark/results/<experiment>/summary.csv [output_dir]

The summary comes from ``python -m benchmark.report``. Only SOLVED rows are drawn.
Output: ``thoi_gian.pdf``, ``tim_kiem.pdf`` and ``kich_thuoc.pdf`` in ``output_dir``
(default: a ``figures`` folder next to the summary).
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

BLUE, ORANGE = "#2a78d6", "#eb6834"  # validated categorical slots 1 and 2
INK, MUTED, GRID = "#0b0b0b", "#52514e", "#e4e3df"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9,
    "axes.edgecolor": MUTED,
    "axes.labelcolor": INK,
    "axes.titlesize": 10,
    "axes.titleweight": "bold",
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "pdf.fonttype": 42,
})


def load(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as stream:
        rows = [row for row in csv.DictReader(stream) if row["outcome"] == "SOLVED"]
    rows.sort(key=lambda row: row["path"])
    for row in rows:
        # Same short names as the report tables: puzzle_3x3_01.json -> 3x3_01.
        row["label"] = Path(row["path"]).stem.removeprefix("puzzle_")
    return rows


def _vietnamese_thousands(value: float, _position: int) -> str:
    """Format axis numbers like the report tables: 10.630, not 10630."""
    return f"{value:,.0f}".replace(",", ".")


def style(axis, ylabel: str) -> None:
    axis.set_ylabel(ylabel)
    axis.grid(axis="y", color=GRID, linewidth=0.6)
    axis.set_axisbelow(True)
    axis.tick_params(axis="x", rotation=35)
    for label in axis.get_xticklabels():
        label.set_horizontalalignment("right")


def size_separators(axis, rows: list[dict]) -> None:
    """Thin vertical guides between the 3x3, 4x4 and 5x5 groups."""
    for index in range(1, len(rows)):
        if rows[index]["size"] != rows[index - 1]["size"]:
            axis.axvline(index - 0.5, color=GRID, linewidth=1.0, zorder=0)


def runtime_figure(rows: list[dict], output_dir: Path) -> None:
    figure, axis = plt.subplots(figsize=(6.6, 3.4), layout="constrained")
    x = range(len(rows))
    for offset, prefix, color, marker, name in (
        (-0.12, "worker", BLUE, "o", "Thời gian xử lý của tiến trình đo"),
        (0.12, "solver_runtime", ORANGE, "s", "Thời gian trong DPLL của tác tử"),
    ):
        median = [float(row[f"{prefix}_ms_median"]) for row in rows]
        low = [m - float(row[f"{prefix}_ms_min"]) for row, m in zip(rows, median)]
        high = [float(row[f"{prefix}_ms_max"]) - m for row, m in zip(rows, median)]
        axis.errorbar([i + offset for i in x], median, yerr=[low, high], fmt=marker,
                      color=color, markersize=6, capsize=3, linewidth=1.2, label=name)
    axis.set_yscale("log")
    axis.set_xticks(list(x), [row["label"] for row in rows])
    size_separators(axis, rows)
    style(axis, "Mili giây (thang log)")
    axis.legend(frameon=False, loc="upper left")
    figure.savefig(output_dir / "thoi_gian.pdf")
    plt.close(figure)


def bar_panels(rows: list[dict], panels: list[tuple[str, str]], shape: tuple[int, int],
               size: tuple[float, float], output: Path) -> None:
    figure, axes = plt.subplots(*shape, figsize=size, layout="constrained")
    labels = [row["label"] for row in rows]
    for axis, (column, title) in zip(axes.flat, panels):
        values = [int(row[column]) for row in rows]
        axis.bar(range(len(rows)), values, width=0.6, color=BLUE)
        axis.set_xticks(range(len(rows)), labels)
        axis.set_title(title, loc="left")
        size_separators(axis, rows)
        style(axis, "")
        axis.set_ylim(bottom=0, top=max(1, max(values)) * 1.08)
        axis.yaxis.set_major_formatter(FuncFormatter(_vietnamese_thousands))
    figure.savefig(output)
    plt.close(figure)


def main(argv: list[str]) -> int:
    if len(argv) not in (1, 2):
        print(__doc__)
        return 2
    summary = Path(argv[0])
    output_dir = Path(argv[1]) if len(argv) == 2 else summary.parent / "figures"
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = load(summary)
    runtime_figure(rows, output_dir)
    bar_panels(rows, [("sat_calls", "Số truy vấn SAT"), ("decisions", "Decisions"),
                      ("propagations", "Propagations"), ("backtracks", "Backtracks")],
               (2, 2), (6.6, 5.0), output_dir / "tim_kiem.pdf")
    bar_panels(rows, [("num_clauses", "Số clause của KB cuối"),
                      ("num_auxiliary", "Số biến phụ của KB cuối")],
               (1, 2), (6.6, 2.8), output_dir / "kich_thuoc.pdf")
    print(f"Wrote 3 figures to {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
