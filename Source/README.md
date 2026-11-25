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
python scripts/trace.py puzzles/puzzle_4x4_01.json --json trace.json
```

## Validate the puzzles

Checks that every clue holds, that the clues plus the initial face-up statuses have exactly one solution, and that the puzzle can be solved without guessing; then prints solver statistics:

```bash
python scripts/check_puzzles.py              # every file in puzzles/
python scripts/check_puzzles.py puzzles/puzzle_5x5_01.json
```

## Run the experiments

Runs the agent on every puzzle in its own process (default timeout 30 s) and writes one CSV row per puzzle: primary and auxiliary variables, clauses, SAT calls, decisions, propagations, backtracks, deduction steps and runtime. Failures and timeouts stay in the CSV.

```bash
python -m benchmark                                   # writes benchmark/results/benchmark.csv
python -m benchmark --timeout 60 --output results.csv
```

Column definitions are in `benchmark/README.md`.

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
