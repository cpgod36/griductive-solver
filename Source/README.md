# Griductive Solver — Source

No-guess grid-deduction game solved with propositional logic, automatic CNF encoding, and a hand-written DPLL SAT solver.

## Requirements

- Python **3.10 or newer** (tested on 3.10 and 3.12).
- The packages in `requirements.txt`: `flask` (web GUI), `matplotlib` (experiment charts), `pytest` (tests).

## Setup

Run **every** command in this file from the `Source/` folder.

```bash
# Windows (Command Prompt)
python -m venv .venv
.venv\Scripts\activate

# Windows (PowerShell); if activation is blocked, first run:
#   Set-ExecutionPolicy -Scope Process RemoteSigned
python -m venv .venv
.venv\Scripts\Activate.ps1

# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
```

## Run the Web GUI

```bash
python main.py
```

Then open <http://127.0.0.1:5000> in a browser. Optional flags: `--port` (e.g. `--port 5050` if 5000 is taken, which happens on macOS with AirPlay), `--host`, `--debug`.

How to play:

- Watch or skip (`ESC`) the **221B Mind Palace** opening cutscene, then select a case file from the **Case Archive** (or press **Import JSON** / **Load** to open your own puzzle file in the same format as `puzzles/`).
- Click a face-down card and call it **Innocent** or **Criminal**. The verdict is accepted only if the revealed clues prove it. Otherwise the game answers `NOT_PROVABLE` (neither status is forced yet) or `CONTRADICTED` (the opposite status is forced), and nothing is revealed.
- Click a face-up card to trace crimson evidence yarn to every cell its clue refers to.
- **Hint** (`[H]`) spotlights a character whose status can be proved next and the revealed clues that prove it. **Step** (`[S]`) makes that one deduction. **Auto Solve** (`[A]`) repeats it until the puzzle is solved, or reports that it is stuck (every face-down card is UNKNOWN) or inconsistent.
- **Reset / Restart** (`[R]`) returns to the initial face-up cards, **Field Log** (`[L]`) opens the Clue Inspector & Deduction Proof Log drawer, and **Audio On / Muted** toggles the looping detective soundtrack and procedural foley effects.

## Deduction trace

Prints, for every step, the active clues, the CRIMINAL / INNOCENT / UNKNOWN label of every face-down character, the SAT queries, the verdict and the newly revealed clue:

```bash
python scripts/trace.py puzzles/puzzle_4x4_01.json             # summary per step
python scripts/trace.py puzzles/puzzle_4x4_01.json --queries   # also every SAT query
python scripts/trace.py puzzles/puzzle_4x4_01.json --json benchmark/results/trace.json
```

## Validate the puzzles

Checks that every clue holds, that the complete clue set alone has exactly one solution, and that the puzzle can be solved without guessing from its initial face-up cards; then prints solver statistics:

```bash
python scripts/check_puzzles.py              # every file in puzzles/
python scripts/check_puzzles.py puzzles/puzzle_5x5_01.json
```

## Run the experiments

Runs the agent on every puzzle in its own process (default timeout 30 s) and writes one CSV row per puzzle: primary and auxiliary variables, clauses, SAT calls, decisions, propagations, backtracks, deduction steps and runtime. Failures and timeouts stay in the CSV.

```bash
python -m benchmark                                   # writes benchmark/results/benchmark.csv
python -m benchmark --timeout 60 --output benchmark/results/results.csv
python -m benchmark --timeout 0.3 --output benchmark/results/timeout.csv   # timeout demo, exits with code 1
```

Repeated runs with medians, min-max ranges, charts and machine metadata (the data used in the report):

```bash
python -m benchmark.report --puzzles puzzles --repeats 10 --timeout 30 --output benchmark/results/report
python scripts/make_report_figures.py benchmark/results/report/summary.csv benchmark/results/report/figures
```

Column definitions are in `benchmark/README.md`.

## Puzzle file format

A puzzle is a JSON object. Characters may be listed in any order; display names must increase alphabetically in row-major order (A1, B1, ..., A2, ...). `initial` lists the cards that start face-up. Every character has a `status` and a `clue`; the game never sends the status or clue of a face-down card to the browser.

```json
{
  "name": "Example",
  "size": 3,
  "initial": ["B2"],
  "characters": [
    {"cell": "A1", "name": "Anh", "occupation": "Auditor", "status": "INNOCENT",
     "clue": {"type": "EXACTLY", "k": 1, "region": {"type": "ROW", "row": 1}}},
    ...
  ]
}
```

| Clue `type` | Fields | Meaning |
|---|---|---|
| `FACT` | `cell`, `status` | that cell has that status |
| `SAME`, `DIFFERENT` | `a`, `b` | two distinct cells have the same / different status |
| `EXACTLY`, `AT_LEAST`, `AT_MOST` | `k`, `region` | number of criminals in the region, `0 <= k <= |region|` |
| `PARITY` (extension) | `parity` (`EVEN` or `ODD`), `region` | parity of the number of criminals in the region |
| `COMPARE` (extension) | `relation` (`MORE`, `FEWER` or `EQUAL`), `left`, `right` | compares the criminal counts of two regions |

Regions: `{"type": "ROW", "row": 2}`, `{"type": "COLUMN", "column": "B"}`, `{"type": "NEIGHBORS", "of": "B2"}` (up to 8 surrounding cells) and `{"type": "CELLS", "cells": ["A1", "C3"]}` (non-empty, no duplicates).

Imported files are checked for format, clue validity, consistency with the stated statuses and total CNF size (at most 20,000 clauses). Uniqueness and the no-guess run are checked offline by `scripts/check_puzzles.py`.

## Run the tests

```bash
python -m pytest tests
```

## Project layout

| Folder | Content |
|---|---|
| `deduction/core/` | Board, regions, clues, puzzle loader, public state, `GameEngine` (owns the hidden solution) |
| `deduction/logic/` | CNF encoder, clue evaluator, DPLL solver, uniqueness check, `LogicAgent` (sees only the public state) |
| `deduction/web/` | Flask server and browser interface |
| `puzzles/` | The puzzle set (3×3, 4×4, 5×5) |
| `benchmark/`, `scripts/` | Experiments, trace, puzzle validation |
| `tests/` | Automated tests |

## Graphic and audio assets

Original occupation and UI icons live in `deduction/web/static/assets/icons/occupations.svg`. Layered character portraits live under `deduction/web/static/assets/portraits/layers/` and are composed by `deduction/web/static/js/portraits.js`. Noir opening and study scene plates live under `deduction/web/static/assets/scene/`, atmospheric canvas/yarn/foley effects are implemented in `deduction/web/static/js/fx.js`, and the looping noir background track (`detective_bgm.mp3`, Freesound Community `detective-76553`) lives under `deduction/web/static/assets/audio/`.
