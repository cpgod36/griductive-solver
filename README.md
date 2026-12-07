<p align="center">
  <img src="docs/images/banner.png" alt="Griductive Solver: a no-guess grid-deduction game solved with propositional logic, CNF and a hand-written DPLL solver" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/web-Flask-000000?logo=flask&logoColor=white" alt="Flask">
  <img src="https://img.shields.io/badge/SAT%20solver-hand--written%20DPLL-8957e5" alt="Hand-written DPLL">
  <img src="https://img.shields.io/badge/tests-717%20passed-2ea44f" alt="717 tests passed">
</p>

<p align="center">
  <b>Every witness tells the truth. Nobody is allowed to guess.</b><br>
  A detective grid-deduction game where every verdict, from you or from the AI, must be <i>proved</i> by a SAT solver before a card turns over.
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#a-look-around">Screenshots</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#results">Results</a> ·
  <a href="docs/report/Report.pdf">Full report (PDF, Vietnamese)</a>
</p>

---

## The game

Each card on an N×N board hides a character who is either **criminal** or **innocent**. A few cards start face-up, and every face-up card shows a true clue:

> *"Exactly 2 criminals in row 2."* · *"Cells A1, B1, C1 have an even number of criminals."* · *"Row 3 has more criminals than row 2."*

To flip another card, you call it **Innocent** or **Criminal**. The game accepts the call only if the clues revealed so far **force** it. A guess, even a lucky one, is rejected as `NOT_PROVABLE`, and a wrong call is rejected as `CONTRADICTED`. Each accepted verdict reveals a new clue, and the case is closed when every card is face-up.

The project builds both sides:

- **The game**: a browser UI where you play the cases yourself, with hints and step-by-step help.
- **The detective**: a logic agent that solves every case the same way a careful human would. It encodes the clues as CNF, asks a hand-written DPLL solver what is entailed, and never guesses.

<p align="center">
  <img src="docs/images/deduction.gif" alt="The agent solving a 4x4 case: each step labels every face-down card C, I or ?, flips a forced card and reveals its clue" width="88%">
  <br>
  <sub>The agent solving <i>Observatory Wing</i> (4×4). At each step it labels every face-down card <b>C</b>riminal, <b>I</b>nnocent or <b>?</b> unknown, flips a forced card and reads the new clue. Result: 13 verdicts, 0 guesses.</sub>
</p>

## A look around

<p align="center">
  <img src="docs/images/ui-intro.jpg" alt="The 221B Mind Palace opening screen" width="100%">
  <br>
  <sub>The <b>221B Mind Palace</b> opening, with a soundtrack (press <code>ESC</code> to skip).</sub>
</p>

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/ui-archive.jpg" alt="Case Archive with nine cases">
      <br><sub><b>Case Archive.</b> Nine hand-made cases from 3×3 to 5×5. You can also import your own puzzle as JSON.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/ui-verdict.jpg" alt="Verdict dialog for a face-down card">
      <br><sub><b>Interrogation.</b> Click a face-down card and call it. The SAT solver checks the call before anything is revealed.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/ui-hint.jpg" alt="Hint showing D1 is provably innocent, with yarn linking the supporting clues">
      <br><sub><b>Hint.</b> Shows the next provable verdict and a minimal set of clues that proves it. Red yarn links each clue to the cells it talks about.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/ui-solved.jpg" alt="Solved board with yarn traced from one clue">
      <br><sub><b>Auto Solve.</b> The agent closes the case one proved verdict at a time. Click any face-up card to trace its clue.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/ui-log.jpg" alt="Field Log with clue inspector and deduction proof log">
      <br><sub><b>Field Log.</b> A clue inspector plus a proof log of every accepted verdict.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/ui-victory.jpg" alt="Case closed dialog">
      <br><sub><b>Case closed.</b> Every suspect proved, nothing guessed.</sub>
    </td>
  </tr>
</table>

Keyboard: <kbd>H</kbd> hint · <kbd>S</kbd> step · <kbd>A</kbd> auto solve · <kbd>R</kbd> restart · <kbd>L</kbd> field log · <kbd>ESC</kbd> close or skip.

## Quick start

You need Python 3.10 or newer.

```bash
git clone https://github.com/cpgod36/griductive-solver.git
cd griductive-solver/Source

python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt

python main.py            # then open http://127.0.0.1:5000
```

Use `python main.py --port 5050` if port 5000 is taken (macOS AirPlay uses it). Run every command from the `Source/` folder.

## How it works

```mermaid
flowchart LR
    P[("puzzle JSON")] --> E["GameEngine<br/>(owns the hidden solution)"]
    E -- "public state only" --> A["LogicAgent"]
    A -- "KB_t" --> C["CNF encoder"]
    C --> D["DPLL solver"]
    D -- "SAT / UNSAT" --> A
    A -- "forced verdict" --> E
    E -- "accept + reveal clue" --> A
    W["Flask web UI"] -- "player verdict" --> E
    E -- "public state" --> W
```

The `GameEngine` is the only component that knows the solution. The agent and the browser only see the **public state**: which cards are face-up, with their statuses and clues. The status and clue of a face-down card are never sent to the browser, and an architecture test makes sure the logic package cannot import the hidden puzzle.

### 1. From clues to CNF

Cell (r, c) on an N×N board becomes the variable $v = (r-1)N + c$, which is true when that character is a criminal. Auxiliary variables are numbered from $N^2+1$. Every clue type is encoded automatically:

| Clue | Example | CNF | Clauses for a region of n cells |
|---|---|---|---|
| `FACT` | B2 is innocent | unit clause $\neg v$ | 1 |
| `SAME` / `DIFFERENT` | A1 and C3 have the same status | $a \leftrightarrow b$ or $a \oplus b$ | 2 |
| `AT_MOST k` | at most 2 criminals in row 1 | every k+1 cells contain an innocent | $\binom{n}{k+1}$ |
| `AT_LEAST k` | at least 1 criminal in column B | every n−k+1 cells contain a criminal | $\binom{n}{n-k+1}$ |
| `EXACTLY k` | exactly 2 criminals around B2 | `AT_LEAST k` ∧ `AT_MOST k` | sum of both |
| `PARITY` *(extension)* | an odd number of criminals in row 3 | Tseitin XOR chain | 4(n−2)+2, with n−2 auxiliaries |
| `COMPARE` *(extension)* | row 3 has more criminals than row 2 | cancel cells in both regions, then one cardinality constraint over the left-only cells and the negated right-only cells | depends on the region sizes |

Regions can be a row, a column, the up-to-8 neighbours of a cell, or any list of cells.

### 2. Entailment by refutation

At step t the knowledge base $KB_t$ is the CNF of the revealed clues plus the known status of every face-up card. For each face-down cell the agent makes two SAT queries:

| $KB_t \land \neg C_i$ | $KB_t \land C_i$ | Label |
|---|---|---|
| UNSAT | SAT | **CRIMINAL** (forced) |
| SAT | UNSAT | **INNOCENT** (forced) |
| SAT | SAT | **UNKNOWN** (not yet decidable) |
| UNSAT | UNSAT | **INCONSISTENT** (the clues contradict each other) |

The agent labels every face-down card, submits the first forced verdict in row-major order, reads the newly revealed clue and repeats. It stops at `SOLVED`, at `STUCK` (every remaining card is UNKNOWN), or at `INCONSISTENT`. It never guesses.

### 3. A hand-written DPLL solver

No SAT library is used. An architecture test fails if `pysat`, `pycosat`, `z3`, `sympy` or a similar package is imported. The solver does:

- unit propagation and conflict detection;
- deterministic branching on the smallest unassigned variable, True before False;
- recursive backtracking;
- statistics for every call: decisions, propagations, backtracks and runtime.

### 4. Hints and uniqueness

- **Hint** takes the next forced verdict and tries removing each revealed clue in turn. It keeps a clue only if the verdict is no longer forced without it, so every clue it shows is needed.
- **Uniqueness check** (offline): solves the complete clue set, adds a blocking clause over the primary variables and solves again. A valid puzzle has exactly one solution and can be solved from its starting cards without guessing.

## Results

All nine puzzles are solved with **zero guesses**. Figures are medians of 10 runs on Python 3.12, on one laptop.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/results-dark.png">
  <img src="docs/images/results-light.png" alt="Left: SAT queries per puzzle for both strategies. Right: median solve time per puzzle on a log scale, from 7.4 ms to 2,805 ms" width="100%">
</picture>

| Puzzle | Grid | Variables (primary + aux) | Clauses | SAT queries | Decisions | Backtracks | Verdicts | Median time |
|---|:-:|:-:|--:|--:|--:|--:|--:|--:|
| `3x3_01` Museum Night Shift | 3×3 | 9 + 0 | 130 | 72 | 0 | 0 | 8 | 7.4 ms |
| `3x3_02` Harbor Warehouse | 3×3 | 9 + 0 | 34 | 72 | 0 | 0 | 8 | 6.6 ms |
| `3x3_03` Station Blackout | 3×3 | 9 + 0 | 30 | 56 | 0 | 0 | 7 | 5.9 ms |
| `3x3_04` Clocktower Vault | 3×3 | 9 + 8 | 88 | 56 | 26 | 2 | 7 | 12.3 ms |
| `4x4_01` Observatory Wing | 4×4 | 16 + 11 | 487 | 182 | 274 | 9 | 13 | 135 ms |
| `4x4_02` Botanical Conservatory | 4×4 | 16 + 9 | 516 | 182 | 606 | 60 | 13 | 196 ms |
| `4x4_03` Grand Opera House | 4×4 | 16 + 12 | 549 | 210 | 327 | 16 | 14 | 343 ms |
| `5x5_01` Central Rail Depot | 5×5 | 25 + 12 | 1,652 | 506 | 2,135 | 121 | 22 | 1,400 ms |
| `5x5_02` Lantern Quarter Market | 5×5 | 25 + 3 | 2,332 | 506 | 1,816 | 88 | 22 | 2,805 ms |

*Variables and clauses are the size of the final public knowledge base.*

The submitted agent classifies **every** face-down card at each step, so it can report a full CRIMINAL / INNOCENT / UNKNOWN picture. Stopping at the first forced card would need 16–224 SAT queries instead of 56–506: about 2.3–3.7× fewer on the 4×4 and 5×5 boards. Run time grows with the board because there are more cards to classify at each step, more steps, and a larger knowledge base.

## Command-line tools

Run these from `Source/`:

```bash
python scripts/trace.py puzzles/puzzle_4x4_01.json            # step-by-step deduction trace
python scripts/trace.py puzzles/puzzle_4x4_01.json --queries  # ... including every SAT query
python scripts/check_puzzles.py                               # uniqueness + no-guess check of all puzzles
python -m benchmark                                           # one CSV row of statistics per puzzle
python scripts/compare_strategies.py --repeats 5              # classify-all vs first-forced
python -m pytest tests                                        # 717 tests
```

The puzzle JSON format, all clue fields and the experiment options are described in [`Source/README.md`](Source/README.md).

## Repository layout

```
.
├── Source/
│   ├── main.py              # starts the web app
│   ├── deduction/
│   │   ├── core/            # board, regions, clues, puzzle loader, GameEngine (hidden solution)
│   │   ├── logic/           # CNF encoder, clue evaluator, DPLL, uniqueness, LogicAgent
│   │   └── web/             # Flask server, templates, CSS/JS, art and audio
│   ├── puzzles/             # the nine cases (3×3, 4×4, 5×5)
│   ├── benchmark/           # experiment runner and report generator
│   ├── scripts/             # trace, puzzle validation, figures, strategy comparison
│   └── tests/               # pytest suite
└── docs/
    ├── report/              # Report.pdf and its LaTeX source (Vietnamese)
    ├── CORE.md              # notes on the core API (Vietnamese)
    └── images/              # pictures used in this README
```

## Team

Built by a team of five students for **Project 2: Griductive Solver** of *CSC14003 Introduction to Artificial Intelligence*, Faculty of Information Technology, University of Science (VNU-HCM), 2026.

| Member | Main work |
|---|---|
| **Phan Chí Cao** (team lead) | Architecture, puzzle format and public state, `GameEngine`, integration |
| **Trần Văn Đức** | Web game: Flask API, card UI, yarn highlighting, Hint / Step / Auto Solve, demo video |
| **Võ Phùng Nhật Long** | CNF encoder for all clue types and both extensions, independent clue evaluator |
| **Lâm Duy Minh** | `LogicAgent`: entailment, deduction loop, trace, Hint; puzzle set and validation |
| **Hoàng Trọng Nghĩa** | DPLL solver and statistics, uniqueness check, experiments and charts |

The full report (problem statement, CNF derivations, experiments and the AI-usage appendix) is in [`docs/report/Report.pdf`](docs/report/Report.pdf), written in Vietnamese.

## Acknowledgments

- The course staff of CSC14003 for the project brief.
- The game idea is inspired by the puzzle game *Griductive*. This is an independent student project and is not affiliated with its creators.
- Background music: *Detective* by sebane1, from [Pixabay](https://pixabay.com/sound-effects/detective-76553/), under the Pixabay Content License.

## License

This repository has no open-source license. All rights are reserved by the authors. You are welcome to read the code and run it to learn from it. Please ask before reusing it elsewhere.
